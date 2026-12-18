"""Notes and commercial agreement history (FR-017).

Access rule: to read/write notes of an entity the user needs notes:read/notes:write AND the
read permission of that entity type. Internal notes are staff-only; no customer-facing
endpoint ever returns them (there is none in this API; a future portal must filter on
visibility = CUSTOMER_VISIBLE and on ownership).
"""

import uuid
from collections.abc import Iterable
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import Forbidden, NotFound
from app.core.rbac import Permission, has_permission
from app.core.security import is_project_restricted, require
from app.models.identity import User
from app.models.notes import EntityNote, NoteEntity, NoteVisibility
from app.modules.access import (
    clearing_access,
    contracts_access,
    customers_access,
    require_record,
    reservations_access,
    sales_access,
)
from app.modules.common import Db, user_names
from app.modules.requests.service import get_for

router = APIRouter(prefix="/notes", tags=["notes"])

ENTITY_PERMISSION = {
    NoteEntity.RESERVATION: Permission.RESERVATIONS_READ,
    NoteEntity.SALE: Permission.SALES_READ,
    NoteEntity.CONTRACT: Permission.SALES_READ,
    NoteEntity.CUSTOMER: Permission.CUSTOMERS_READ,
    NoteEntity.CLEARING: Permission.CLEARING_READ,
    NoteEntity.REQUEST: Permission.REQUESTS_HANDLE,
}


class NoteIn(BaseModel):
    entity_type: NoteEntity
    entity_id: uuid.UUID
    body: str = Field(min_length=1, max_length=5000)
    title: str | None = Field(default=None, max_length=200)
    visibility: NoteVisibility = NoteVisibility.INTERNAL


class NotePatch(BaseModel):
    body: str = Field(min_length=1, max_length=5000)
    title: str | None = Field(default=None, max_length=200)
    visibility: NoteVisibility | None = None


class NoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    entity_type: NoteEntity
    entity_id: uuid.UUID
    title: str | None
    body: str
    visibility: NoteVisibility
    author_id: uuid.UUID | None
    author_name: str | None = None
    created_at: datetime
    updated_at: datetime


def _check(db: Session, user: User, entity: NoteEntity, entity_id: uuid.UUID) -> None:
    if not has_permission(user.role, ENTITY_PERMISSION[entity]):
        raise Forbidden("auth.forbidden")
    scopes = {
        NoteEntity.RESERVATION: reservations_access,
        NoteEntity.SALE: sales_access,
        NoteEntity.CONTRACT: contracts_access,
        NoteEntity.CLEARING: clearing_access,
        NoteEntity.CUSTOMER: customers_access,
    }
    if entity == NoteEntity.REQUEST:
        get_for(db, user, entity_id)
    elif entity == NoteEntity.CUSTOMER and is_project_restricted(user):
        # A master-customer note can contain information from several properties.
        raise Forbidden("auth.forbidden")
    else:
        require_record(db, scopes[entity](user), entity_id, "note.not_found")


def note_rows(db: Session, notes: list[EntityNote]) -> list[NoteOut]:
    names = user_names(db, {n.author_id for n in notes})
    return [
        NoteOut.model_validate(n).model_copy(update={"author_name": names.get(n.author_id)})
        for n in notes
    ]


def latest_notes(db: Session, entity: NoteEntity, ids: Iterable[Any]) -> dict[Any, str]:
    """entity id -> body of its most recent note (for the Notes column in tables)."""
    ids = list({i for i in ids if i})
    if not ids:
        return {}
    out: dict[Any, str] = {}
    for n in db.scalars(
        select(EntityNote)
        .where(EntityNote.entity_type == entity, EntityNote.entity_id.in_(ids))
        .order_by(EntityNote.created_at)
    ):
        out[n.entity_id] = n.body
    return out


@router.get("", response_model=list[NoteOut])
def list_notes(
    db: Db,
    user: Annotated[User, Depends(require(Permission.NOTES_READ, project_scoped=True))],
    entity_type: NoteEntity,
    entity_id: uuid.UUID,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> list[NoteOut]:
    _check(db, user, entity_type, entity_id)
    notes = list(
        db.scalars(
            select(EntityNote)
            .where(EntityNote.entity_type == entity_type, EntityNote.entity_id == entity_id)
            .order_by(EntityNote.created_at.desc())
            .limit(limit)
        )
    )
    return note_rows(db, notes)


@router.post("", response_model=NoteOut, status_code=status.HTTP_201_CREATED)
def create_note(
    body: NoteIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.NOTES_WRITE, project_scoped=True))],
) -> NoteOut:
    _check(db, user, body.entity_type, body.entity_id)
    n = EntityNote(author_id=user.id, **body.model_dump())
    db.add(n)
    db.commit()
    return note_rows(db, [n])[0]


@router.patch("/{note_id}", response_model=NoteOut)
def update_note(
    note_id: uuid.UUID,
    body: NotePatch,
    db: Db,
    user: Annotated[User, Depends(require(Permission.NOTES_WRITE, project_scoped=True))],
) -> NoteOut:
    n = db.get(EntityNote, note_id)
    if n is None:
        raise NotFound("note.not_found")
    _check(db, user, n.entity_type, n.entity_id)
    # Authors edit their own notes; administrators may correct any (audited either way).
    if n.author_id != user.id and not has_permission(user.role, Permission.SETTINGS_MANAGE):
        raise Forbidden("auth.forbidden")
    n.body = body.body
    n.title = body.title
    if body.visibility is not None:
        n.visibility = body.visibility
    db.commit()
    return note_rows(db, [n])[0]
