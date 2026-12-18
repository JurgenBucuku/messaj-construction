"""Administration: user accounts (R13) and the Alpha integration outbox."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.core.errors import Conflict, NotFound
from app.core.rbac import PROJECT_ASSIGNED_PROFILES, Permission, Role
from app.core.security import hash_password, is_project_restricted, require
from app.models.catalog import Project, Unit, WebsiteContent
from app.models.identity import ProjectGrant, UnitGrant, User
from app.models.integration import IntegrationOutbox, OutboxStatus
from app.modules.common import Db

router = APIRouter(tags=["admin"])
CanManageUsers = Annotated[User, Depends(require(Permission.USERS_MANAGE))]
CanManageIntegrations = Annotated[User, Depends(require(Permission.INTEGRATIONS_MANAGE))]
# Public website content belongs to public:manage (Sales Manager, Administrator), not to
# user administration.
CanManageWebsite = Annotated[User, Depends(require(Permission.PUBLIC_CONTENT_MANAGE))]
HTTPS = r"^(https://[^\s]+)?$"

EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class LandingCopy(BaseModel):
    title: str = Field(default="", max_length=140)
    introduction: str = Field(default="", max_length=800)
    about: str = Field(default="", max_length=2000)
    contact: str = Field(default="", max_length=500)
    explore_label: str = Field(default="", max_length=80)
    find_label: str = Field(default="", max_length=80)
    social_url: str = Field(default="", max_length=500, pattern=HTTPS)
    experience: str = Field(default="", max_length=100)
    # Public company contact details (shown only when filled in).
    phone: str = Field(default="", max_length=40, pattern=r"^[0-9+() .-]*$")
    email: str = Field(default="", max_length=254, pattern=r"^([^@\s]+@[^@\s]+\.[^@\s]+)?$")
    office_address: str = Field(default="", max_length=300)
    facebook_url: str = Field(default="", max_length=500, pattern=HTTPS)
    instagram_url: str = Field(default="", max_length=500, pattern=HTTPS)
    linkedin_url: str = Field(default="", max_length=500, pattern=HTTPS)
    youtube_url: str = Field(default="", max_length=500, pattern=HTTPS)
    # Statistics: computed from published inventory; years are entered explicitly.
    show_stats: bool = True
    years_experience: int | None = Field(default=None, ge=0, le=200)
    hero_image_url: str = Field(default="", max_length=1000, pattern=r"^(https://[^\s]+)?$")
    hero_video_url: str = Field(default="", max_length=1000, pattern=r"^(https://[^\s]+)?$")


class SiteCopy(BaseModel):
    sq: LandingCopy
    en: LandingCopy


@router.get("/website/draft", response_model=SiteCopy | None)
def website_draft(db: Db, _: CanManageWebsite) -> dict[str, Any] | None:
    draft = db.get(WebsiteContent, "draft")
    return draft.content if draft else None


@router.post("/website/draft", response_model=SiteCopy)
def save_website(body: SiteCopy, db: Db, _: CanManageWebsite, publish: bool = False) -> SiteCopy:
    db.merge(WebsiteContent(id="draft", content=body.model_dump()))
    if publish:
        db.merge(WebsiteContent(id="published", content=body.model_dump()))
    db.commit()
    return body


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: str
    full_name: str
    role: Role
    locale: str
    is_active: bool
    created_at: datetime


class UserIn(BaseModel):
    email: str = Field(max_length=254, pattern=EMAIL)
    full_name: str = Field(min_length=2, max_length=200)
    role: Role
    locale: str = Field(default="sq", pattern="^(sq|en)$")
    password: str = Field(min_length=10, max_length=128)


class UserPatch(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    role: Role | None = None
    locale: str | None = Field(default=None, pattern="^(sq|en)$")
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=10, max_length=128)


class OutboxOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    operation: str
    aggregate_type: str
    aggregate_id: uuid.UUID
    payload: dict[str, Any]
    status: OutboxStatus
    attempts: int
    next_attempt_at: datetime
    last_error: str | None
    sent_at: datetime | None
    created_at: datetime


@router.get("/users", response_model=list[UserOut])
def list_users(db: Db, _: CanManageUsers) -> list[User]:
    return list(db.scalars(select(User).order_by(User.role, User.full_name)))


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(body: UserIn, db: Db, admin: CanManageUsers) -> User:
    email = body.email.lower().strip()
    if db.scalar(select(User.id).where(User.email == email)):
        raise Conflict("user.email_taken")
    user = User(
        company_id=admin.company_id,
        email=email,
        full_name=body.full_name.strip(),
        role=body.role,
        locale=body.locale,
        password_hash=hash_password(body.password),
    )
    db.add(user)
    db.commit()
    return user


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: uuid.UUID, body: UserPatch, db: Db, admin: CanManageUsers) -> User:
    user = db.get(User, user_id, with_for_update=True)
    if user is None:
        raise NotFound("user.not_found")
    if user.id == admin.id and (
        body.is_active is False or (body.role is not None and body.role != Role.ADMIN)
    ):
        raise Conflict("user.cannot_change_self")
    if body.role is not None and body.role != user.role:
        for grant in db.scalars(select(ProjectGrant).where(ProjectGrant.user_id == user.id)):
            db.delete(grant)
        for unit_grant in db.scalars(select(UnitGrant).where(UnitGrant.user_id == user.id)):
            db.delete(unit_grant)
        if body.role in PROJECT_ASSIGNED_PROFILES:
            user.project_restricted = True
    for key in ("full_name", "role", "locale", "is_active"):
        value = getattr(body, key)
        if value is not None:
            setattr(user, key, value)
    if body.password:
        user.password_hash = hash_password(body.password)
    db.commit()
    return user


@router.get("/integrations/outbox", response_model=list[OutboxOut])
def list_outbox(
    db: Db, _: CanManageIntegrations, status_filter: OutboxStatus | None = None
) -> list[IntegrationOutbox]:
    q = select(IntegrationOutbox).order_by(IntegrationOutbox.created_at.desc()).limit(200)
    if status_filter:
        q = q.where(IntegrationOutbox.status == status_filter)
    return list(db.scalars(q))


@router.get("/integrations/outbox/summary")
def outbox_summary(db: Db, _: CanManageIntegrations) -> dict[str, int]:
    rows = db.execute(
        select(IntegrationOutbox.status, func.count()).group_by(IntegrationOutbox.status)
    ).all()
    return {s.value: 0 for s in OutboxStatus} | {s: n for s, n in rows}


@router.post("/integrations/outbox/{item_id}/retry", response_model=OutboxOut)
def retry_outbox(item_id: uuid.UUID, db: Db, _: CanManageIntegrations) -> IntegrationOutbox:
    item = db.get(IntegrationOutbox, item_id)
    if item is None:
        raise NotFound("notification.not_found")
    if item.status in (OutboxStatus.FAILED, OutboxStatus.DEAD):
        item.status = OutboxStatus.PENDING
        item.next_attempt_at = datetime.now(UTC)
        db.commit()
    return item


class ProjectAccess(BaseModel):
    restricted: bool
    project_ids: set[uuid.UUID] = Field(default_factory=set, max_length=500)
    unit_ids: set[uuid.UUID] = Field(default_factory=set, max_length=500)


@router.get("/users/{user_id}/projects", response_model=ProjectAccess)
def get_project_access(user_id: uuid.UUID, db: Db, _: CanManageUsers) -> ProjectAccess:
    user = db.get(User, user_id)
    if user is None:
        raise NotFound("user.not_found")
    ids = set(db.scalars(select(ProjectGrant.project_id).where(ProjectGrant.user_id == user_id)))
    units = set(db.scalars(select(UnitGrant.unit_id).where(UnitGrant.user_id == user_id)))
    return ProjectAccess(restricted=is_project_restricted(user), project_ids=ids, unit_ids=units)


@router.put("/users/{user_id}/projects", response_model=ProjectAccess)
def set_project_access(
    user_id: uuid.UUID,
    body: ProjectAccess,
    db: Db,
    _: CanManageUsers,
) -> ProjectAccess:
    user = db.get(User, user_id, with_for_update=True)
    if user is None:
        raise NotFound("user.not_found")
    if user.role in (Role.ADMIN, Role.CUSTOMER) or (
        not body.restricted
        and (body.project_ids or body.unit_ids or user.role in PROJECT_ASSIGNED_PROFILES)
    ):
        raise Conflict("auth.forbidden")
    existing_projects = set(db.scalars(select(Project.id).where(Project.id.in_(body.project_ids))))
    if existing_projects != body.project_ids:
        raise NotFound("project.not_found")
    existing_units = set(db.scalars(select(Unit.id).where(Unit.id.in_(body.unit_ids))))
    if existing_units != body.unit_ids:
        raise NotFound("unit.not_found")
    grants = {
        grant.project_id: grant
        for grant in db.scalars(select(ProjectGrant).where(ProjectGrant.user_id == user_id))
    }
    for project_id in grants.keys() - body.project_ids:
        db.delete(grants[project_id])
    for project_id in body.project_ids - grants.keys():
        db.add(ProjectGrant(user_id=user_id, project_id=project_id))
    units = {
        grant.unit_id: grant
        for grant in db.scalars(select(UnitGrant).where(UnitGrant.user_id == user_id))
    }
    for unit_id in units.keys() - body.unit_ids:
        db.delete(units[unit_id])
    for unit_id in body.unit_ids - units.keys():
        db.add(UnitGrant(user_id=user_id, unit_id=unit_id))
    user.project_restricted = body.restricted
    db.commit()
    return body
