"""Architectural floor-plan change requests (R09): request -> review -> decision -> done."""

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.core import audit
from app.core.errors import Conflict, DomainError, Forbidden, NotFound
from app.core.rbac import TECHNICAL_ROLES, Permission, Role, has_permission
from app.core.security import require, require_project, require_unit, visible_units
from app.models.catalog import ArchitecturalAsset as Asset
from app.models.catalog import Building, MediaAsset, MediaKind, Unit
from app.models.crm import Customer
from app.models.design import (
    ConstructionRelease,
    DesignRequest,
    DesignRequestComment,
    DesignRequestStatus,
    TechnicalDecision,
)
from app.models.identity import User
from app.models.sales import Sale
from app.modules.access import require_customer
from app.modules.common import Db, customer_names, unit_context, user_names
from app.modules.design import assets

router = APIRouter(prefix="/design-requests", tags=["design"])
CanRead = Annotated[User, Depends(require(Permission.DESIGN_READ, project_scoped=True))]

S = DesignRequestStatus
TRANSITIONS: dict[DesignRequestStatus, set[DesignRequestStatus]] = {
    S.OPEN: {S.IN_REVIEW, S.REJECTED},
    S.IN_REVIEW: {S.APPROVED, S.REJECTED, S.OPEN},
    S.APPROVED: {S.DONE, S.IN_REVIEW},
    S.REJECTED: {S.OPEN},
    S.DONE: set(),
}


class DesignIn(BaseModel):
    unit_id: uuid.UUID
    customer_id: uuid.UUID | None = None
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=3, max_length=5000)


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class StatusIn(BaseModel):
    status: DesignRequestStatus
    comment: str | None = Field(default=None, max_length=5000)


class ArchitectureLinkIn(BaseModel):
    original_asset_id: uuid.UUID | None = None
    proposed_asset_id: uuid.UUID
    related_sale_id: uuid.UUID | None = None


class CommentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    body: str
    created_at: datetime
    author_id: uuid.UUID
    author_name: str | None = None


class DesignOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    unit_id: uuid.UUID
    customer_id: uuid.UUID | None
    requested_by: uuid.UUID
    architect_id: uuid.UUID | None
    title: str
    description: str
    status: DesignRequestStatus
    plan_version: int
    created_at: datetime
    updated_at: datetime
    unit_code: str | None = None
    project_code: str | None = None
    project_name: dict[str, Any] | None = None
    customer_name: str | None = None
    requested_by_name: str | None = None
    architect_name: str | None = None
    comments_count: int = 0
    allowed_transitions: list[DesignRequestStatus] = []


class DesignDetail(DesignOut):
    comments: list[CommentOut]


def _enrich(db: Db, items: list[DesignRequest]) -> list[DesignOut]:
    ctx = unit_context(db, {i.unit_id for i in items})
    customers = customer_names(db, {i.customer_id for i in items})
    users = user_names(db, {i.requested_by for i in items} | {i.architect_id for i in items})
    counts = (
        dict(
            db.execute(
                select(DesignRequestComment.request_id, func.count())
                .where(DesignRequestComment.request_id.in_([i.id for i in items]))
                .group_by(DesignRequestComment.request_id)
            ).all()
        )
        if items
        else {}
    )
    out = []
    for i in items:
        u = ctx.get(i.unit_id, {})
        out.append(
            DesignOut.model_validate(i).model_copy(
                update={
                    "unit_code": u.get("unit_code"),
                    "project_code": u.get("project_code"),
                    "project_name": u.get("project_name"),
                    "customer_name": customers.get(i.customer_id),
                    "requested_by_name": users.get(i.requested_by),
                    "architect_name": users.get(i.architect_id),
                    "comments_count": counts.get(i.id, 0),
                    "allowed_transitions": sorted(TRANSITIONS[i.status]),
                }
            )
        )
    return out


def _get(db: Db, request_id: uuid.UUID, user: User) -> DesignRequest:
    r = db.get(DesignRequest, request_id)
    if r is None or (user.role == Role.ARCHITECT and r.architect_id not in (None, user.id)):
        raise NotFound("design.not_found")
    require_unit(db, user, r.unit_id)
    if user.role == Role.SITE_ARCHITECT and r.status not in (S.APPROVED, S.DONE):
        raise NotFound("design.not_found")
    return r


def _detail(db: Db, r: DesignRequest) -> DesignDetail:
    comments = list(
        db.scalars(
            select(DesignRequestComment)
            .where(DesignRequestComment.request_id == r.id)
            .order_by(DesignRequestComment.created_at)
        )
    )
    names = user_names(db, {c.author_id for c in comments})
    return DesignDetail(
        **_enrich(db, [r])[0].model_dump(),
        comments=[
            CommentOut.model_validate(c).model_copy(update={"author_name": names.get(c.author_id)})
            for c in comments
        ],
    )


def _technical_view[T: DesignOut](item: T, user: User) -> T:
    if user.role in TECHNICAL_ROLES:
        item.customer_id = None
        item.customer_name = None
    return item


@router.get("", response_model=list[DesignOut])
def list_requests(
    db: Db,
    user: CanRead,
    status_filter: DesignRequestStatus | None = None,
    unit_id: uuid.UUID | None = None,
) -> list[DesignOut]:
    q = (
        select(DesignRequest)
        .where(DesignRequest.unit_id.in_(visible_units(user)))
        .order_by(DesignRequest.updated_at.desc())
    )
    if user.role == Role.ARCHITECT:
        q = q.where((DesignRequest.architect_id == user.id) | DesignRequest.architect_id.is_(None))
    if unit_id is not None:
        require_unit(db, user, unit_id)
        q = q.where(DesignRequest.unit_id == unit_id)
    if user.role == Role.SITE_ARCHITECT:
        q = q.where(DesignRequest.status.in_((S.APPROVED, S.DONE)))
    if status_filter:
        q = q.where(DesignRequest.status == status_filter)
    rows = _enrich(db, list(db.scalars(q)))
    return [_technical_view(row, user) for row in rows]


@router.post("", response_model=DesignDetail, status_code=status.HTTP_201_CREATED)
def create_request(
    body: DesignIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.DESIGN_CREATE, project_scoped=True))],
) -> DesignDetail:
    require_unit(db, user, body.unit_id)
    if db.get(Unit, body.unit_id) is None:
        raise NotFound("unit.not_found")
    if body.customer_id and db.get(Customer, body.customer_id) is None:
        raise NotFound("customer.not_found")
    if body.customer_id is not None:
        require_customer(db, user, body.customer_id)
    r = DesignRequest(requested_by=user.id, **body.model_dump())
    db.add(r)
    db.commit()
    return _technical_view(_detail(db, r), user)


@router.get("/{request_id}", response_model=DesignDetail)
def get_request(request_id: uuid.UUID, db: Db, user: CanRead) -> DesignDetail:
    return _technical_view(_detail(db, _get(db, request_id, user)), user)


def _can_link(user: User) -> bool:
    return has_permission(user.role, Permission.DESIGN_REVIEW) or has_permission(
        user.role, Permission.ASSETS_PUBLISH
    )


def _plan_candidates(db: Db, unit_id: uuid.UUID, building: Building) -> list[Asset]:
    return list(
        db.scalars(
            select(Asset)
            .join(MediaAsset, MediaAsset.id == Asset.id)
            .where(
                Asset.unit_id == unit_id,
                Asset.building_id == building.id,
                MediaAsset.project_id == building.project_id,
                MediaAsset.kind == MediaKind.UNIT_PLAN,
                *assets._asset_hierarchy(),
            )
            .order_by(Asset.version.desc())
        )
    )


@router.get("/{request_id}/architecture")
def design_architecture(request_id: uuid.UUID, db: Db, user: CanRead) -> dict[str, Any]:
    change = _get(db, request_id, user)
    unit = db.get(Unit, change.unit_id)
    building = db.get(Building, unit.building_id) if unit else None
    if building is None:
        raise NotFound("design.not_found")
    release_info = []
    if change.approved_asset_id:
        releases = (
            select(ConstructionRelease)
            .join(Asset, Asset.id == ConstructionRelease.asset_id)
            .where(
                Asset.document_for_id == change.approved_asset_id,
                Asset.building_id == building.id,
                Asset.unit_id == change.unit_id,
            )
            .order_by(ConstructionRelease.created_at.desc())
        )
        if user.role == Role.SITE_ARCHITECT:
            require_project(db, user, building.project_id)
            releases = releases.where(ConstructionRelease.recipient_id == user.id)
        release_info = [
            {
                "id": r.id,
                "asset_id": r.asset_id,
                "issued_at": r.created_at,
                "superseded_by_id": r.superseded_by_id,
            }
            for r in db.scalars(releases.limit(50))
        ]
    if user.role == Role.SITE_ARCHITECT:
        return {"releases": release_info, "can_link": False}
    originals, proposals = [], []
    rows = _plan_candidates(db, change.unit_id, building)
    by_id = {a.id: a for a in rows}
    proposed = by_id.get(change.proposed_asset_id) if change.proposed_asset_id else None
    decision = None
    if proposed:
        decision = db.scalar(
            select(TechnicalDecision).where(
                TechnicalDecision.asset_id == proposed.id,
                TechnicalDecision.revision
                == (proposed.approved_technical_revision or proposed.revision),
            )
        )
    for a in rows:
        row = {"id": a.id, "filename": a.filename, "version": a.version, "status": a.review_status}
        if a.review_status in ("PUBLISHED", "SUPERSEDED"):
            originals.append(row)
        if a.review_status in ("DRAFT", "REJECTED"):
            proposals.append(row)
    return {
        "can_link": _can_link(user),
        "original_asset_id": change.original_asset_id,
        "proposed_asset_id": change.proposed_asset_id,
        "approved_asset_id": change.approved_asset_id,
        "related_sale_id": change.related_sale_id
        if has_permission(user.role, Permission.SALES_READ)
        else None,
        "originals": originals if _can_link(user) else [],
        "proposals": proposals if _can_link(user) else [],
        "decision": {
            "approved": decision.approved,
            "revision": decision.revision,
            "at": decision.created_at,
        }
        if decision
        else None,
        "releases": release_info,
    }


@router.put("/{request_id}/architecture")
def link_architecture(
    request_id: uuid.UUID, body: ArchitectureLinkIn, db: Db, user: CanRead
) -> dict[str, Any]:
    if not _can_link(user):
        raise Forbidden("auth.forbidden")
    change = _get(db, request_id, user)
    unit = db.get(Unit, change.unit_id)
    if unit is None:
        raise NotFound("design.not_found")
    building = db.scalar(select(Building).where(Building.id == unit.building_id).with_for_update())
    if building is None:
        raise NotFound("design.not_found")
    db.refresh(change)
    candidates = {a.id: a for a in _plan_candidates(db, change.unit_id, building)}
    proposed = candidates.get(body.proposed_asset_id)
    original_id = body.original_asset_id or change.original_asset_id
    original = candidates.get(original_id) if original_id else None
    if not proposed or proposed.review_status not in ("DRAFT", "REJECTED"):
        raise DomainError("asset.design_link", 422)
    if original_id and (
        not original
        or original.review_status not in ("PUBLISHED", "SUPERSEDED")
        or change.original_asset_id not in (None, original_id)
    ):
        raise DomainError("asset.design_link", 422)
    if body.related_sale_id:
        if not has_permission(user.role, Permission.SALES_READ):
            raise Forbidden("auth.forbidden")
        sale = db.get(Sale, body.related_sale_id)
        if not sale or sale.unit_id != unit.id or sale.customer_id != change.customer_id:
            raise DomainError("asset.design_link", 422)
        require_customer(db, user, sale.customer_id)
        change.related_sale_id = sale.id
    change.original_asset_id = original_id
    change.proposed_asset_id = proposed.id
    audit.record(
        db,
        "design_revision_link",
        change,
        after={
            "original_asset_id": str(original_id) if original_id else None,
            "proposed_asset_id": str(proposed.id),
            "related_sale_id": str(change.related_sale_id) if change.related_sale_id else None,
        },
    )
    db.commit()
    return design_architecture(request_id, db, user)


@router.post("/{request_id}/comments", response_model=DesignDetail, status_code=201)
def add_comment(request_id: uuid.UUID, body: CommentIn, db: Db, user: CanRead) -> DesignDetail:
    if user.role == Role.SITE_ARCHITECT:
        raise Forbidden("auth.forbidden")
    r = _get(db, request_id, user)
    db.add(DesignRequestComment(request_id=r.id, author_id=user.id, body=body.body.strip()))
    db.commit()
    return _technical_view(_detail(db, r), user)


@router.post("/{request_id}/status", response_model=DesignDetail)
def change_status(
    request_id: uuid.UUID,
    body: StatusIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.DESIGN_REVIEW, project_scoped=True))],
) -> DesignDetail:
    r = db.scalar(select(DesignRequest).where(DesignRequest.id == request_id).with_for_update())
    if r is None or (user.role == Role.ARCHITECT and r.architect_id not in (None, user.id)):
        raise NotFound("design.not_found")
    require_unit(db, user, r.unit_id)
    if body.status not in TRANSITIONS[r.status]:
        raise Conflict("design.invalid_transition")
    previous = r.status
    r.status = body.status
    if body.status == S.IN_REVIEW and r.architect_id is None:
        r.architect_id = user.id
    if body.status == S.DONE:
        r.plan_version += 1
    if body.comment and body.comment.strip():
        db.add(DesignRequestComment(request_id=r.id, author_id=user.id, body=body.comment.strip()))
    audit.record(db, "design_status", r, before={"status": previous}, after={"status": r.status})
    db.commit()
    return _technical_view(_detail(db, r), user)
