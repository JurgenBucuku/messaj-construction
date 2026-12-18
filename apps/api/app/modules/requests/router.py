"""Customer Requests module (staff side): queue, detail, assignment, status, approval."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import DomainError, Forbidden, NotFound
from app.core.rbac import Permission, Role, has_permission
from app.core.security import CurrentUser, is_project_restricted, require
from app.models.catalog import Building, Project, Unit
from app.models.crm import Customer
from app.models.identity import User
from app.models.requests import (
    CustomerRequest,
    CustomerRequestEvent,
    RequestKind,
    RequestRoute,
    RequestStatus,
)
from app.modules.common import customer_name
from app.modules.requests import service

router = APIRouter(prefix="/requests", tags=["customer-requests"])
Db = Annotated[Session, Depends(get_db)]
CanAssign = Annotated[User, Depends(require(Permission.REQUESTS_ASSIGN))]


def _staff(user: CurrentUser) -> User:
    if not (
        has_permission(user.role, Permission.REQUESTS_READ_ALL)
        or has_permission(user.role, Permission.REQUESTS_READ_ASSIGNED)
    ):
        raise Forbidden("auth.forbidden")
    return user


Staff = Annotated[User, Depends(_staff)]


class RequestRow(BaseModel):
    id: uuid.UUID
    reference: str
    kind: RequestKind
    status: RequestStatus
    customer_id: uuid.UUID | None
    customer_name: str
    contact_email: str | None
    contact_phone: str | None
    project_code: str | None
    unit_id: uuid.UUID | None
    unit_code: str | None
    preferred_date: date | None
    preferred_slot: str | None
    assigned_to_id: uuid.UUID | None
    assigned_to_name: str | None
    reservation_id: uuid.UUID | None
    source: str
    created_at: datetime
    updated_at: datetime


class EventOut(BaseModel):
    action: str
    from_status: str | None
    to_status: str | None
    note: str | None
    actor_name: str | None
    created_at: datetime


class RequestDetail(RequestRow):
    proposed_due_date: date | None
    proposed_price_per_m2: Decimal | None
    message: str | None
    decision_note: str | None
    consent_at: datetime | None
    unit_status: str | None
    events: list[EventOut]
    can_approve: bool
    can_assign: bool


def _rows(db: Session, reqs: list[CustomerRequest], *, architect: bool = False) -> list[RequestRow]:
    cust = {
        c.id: c
        for c in db.scalars(
            select(Customer).where(Customer.id.in_({r.customer_id for r in reqs if r.customer_id}))
        )
    }
    units = {
        u.id: (u, b)
        for u, b in db.execute(
            select(Unit, Building)
            .join(Building, Unit.building_id == Building.id)
            .where(Unit.id.in_({r.unit_id for r in reqs if r.unit_id}))
        ).all()
    }
    projects = {
        p.id: p.code
        for p in db.scalars(
            select(Project).where(Project.id.in_({r.project_id for r in reqs if r.project_id}))
        )
    }
    users = {
        u.id: u.full_name
        for u in db.scalars(
            select(User).where(User.id.in_({r.assigned_to_id for r in reqs if r.assigned_to_id}))
        )
    }
    out = []
    for r in reqs:
        c = cust.get(r.customer_id) if r.customer_id else None
        u = units.get(r.unit_id) if r.unit_id else None
        out.append(
            RequestRow(
                id=r.id,
                reference=r.reference,
                kind=r.kind,
                status=r.status,
                customer_id=None if architect else r.customer_id,
                customer_name=""
                if architect
                else (customer_name(c) if c else (r.contact_name or r.contact_email or "")),
                # Architects get the design brief, not the customer's contact details.
                contact_email=None if architect else (c.email if c else r.contact_email),
                contact_phone=None if architect else (c.phone if c else r.contact_phone),
                project_code=projects.get(r.project_id) if r.project_id else None,
                unit_id=r.unit_id,
                unit_code=f"{u[1].code}/{u[0].code}" if u else None,
                preferred_date=r.preferred_date,
                preferred_slot=r.preferred_slot,
                assigned_to_id=r.assigned_to_id,
                assigned_to_name=users.get(r.assigned_to_id) if r.assigned_to_id else None,
                reservation_id=r.reservation_id,
                source=r.source,
                created_at=r.created_at,
                updated_at=r.updated_at,
            )
        )
    return out


@router.get("", response_model=list[RequestRow])
def list_requests(
    db: Db,
    user: Staff,
    status_filter: Annotated[list[RequestStatus] | None, Query()] = None,
    kind: RequestKind | None = None,
    scope: Literal["all", "mine", "unassigned"] = "all",
    project: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> list[RequestRow]:
    q = select(CustomerRequest).order_by(CustomerRequest.created_at.desc()).limit(limit)
    if is_project_restricted(user):
        q = q.where(service.request_scope(user))
        if not has_permission(user.role, Permission.REQUESTS_READ_ALL):
            q = q.where(CustomerRequest.assigned_to_id == user.id)
    if user.role != Role.ADMIN:
        q = q.where(CustomerRequest.kind != RequestKind.ACCOUNT_SUPPORT)
        if user.role != Role.FINANCE:
            q = q.where(CustomerRequest.kind != RequestKind.FINANCIAL)
    if not has_permission(user.role, Permission.REQUESTS_READ_ALL):
        visible = CustomerRequest.assigned_to_id == user.id
        if user.role == Role.FINANCE:
            visible = or_(
                visible,
                (CustomerRequest.kind == RequestKind.FINANCIAL)
                & CustomerRequest.assigned_to_id.is_(None),
            )
        if get_settings().requests_shared_queue and user.role == Role.SALES_AGENT:
            visible = or_(
                visible,
                (CustomerRequest.assigned_to_id.is_(None))
                & (CustomerRequest.status == RequestStatus.NEW)
                & (CustomerRequest.kind != RequestKind.DESIGN_CHANGE),
            )
        q = q.where(visible)
    if user.role == Role.ARCHITECT:
        q = q.where(CustomerRequest.kind == RequestKind.DESIGN_CHANGE)
    if status_filter:
        q = q.where(CustomerRequest.status.in_(status_filter))
    if kind:
        q = q.where(CustomerRequest.kind == kind)
    if scope == "mine":
        q = q.where(CustomerRequest.assigned_to_id == user.id)
    elif scope == "unassigned":
        q = q.where(CustomerRequest.assigned_to_id.is_(None))
    if project:
        q = q.join(Project, CustomerRequest.project_id == Project.id).where(Project.code == project)
    return _rows(db, list(db.scalars(q)), architect=user.role == Role.ARCHITECT)


class RouteIn(BaseModel):
    project_id: uuid.UUID | None = None
    kind: RequestKind
    recipient_id: uuid.UUID
    auto_assign: bool = False


@router.get("/routing", response_model=list[RouteIn])
def list_routes(db: Db, user: CanAssign) -> list[RequestRoute]:
    query = select(RequestRoute).order_by(RequestRoute.id)
    if user.role != Role.ADMIN:
        query = query.where(
            RequestRoute.kind.notin_([RequestKind.ACCOUNT_SUPPORT, RequestKind.FINANCIAL])
        )
    return list(db.scalars(query))


@router.post("/routing", response_model=RouteIn)
def save_route(body: RouteIn, db: Db, user: CanAssign) -> RequestRoute:
    if user.role != Role.ADMIN and body.kind in (
        RequestKind.ACCOUNT_SUPPORT,
        RequestKind.FINANCIAL,
    ):
        raise Forbidden("auth.forbidden")
    recipient = db.get(User, body.recipient_id)
    if (
        not recipient
        or not recipient.is_active
        or recipient.role not in service.eligible_roles(body.kind)
    ):
        raise DomainError("request.assignee_invalid", status_code=422)
    if body.project_id and not db.get(Project, body.project_id):
        raise NotFound("project.not_found")
    rule = db.merge(
        RequestRoute(id=service.route_key(body.kind, body.project_id), **body.model_dump())
    )
    db.commit()
    return rule


class Assignee(BaseModel):
    id: uuid.UUID
    full_name: str
    role: Role


@router.get("/assignees", response_model=list[Assignee])
def assignees(db: Db, _: CanAssign) -> list[User]:
    return list(
        db.scalars(
            select(User)
            .where(
                User.is_active.is_(True),
                User.role.in_(
                    [Role.SALES_AGENT, Role.SALES_MANAGER, Role.FINANCE, Role.ARCHITECT, Role.ADMIN]
                ),
            )
            .order_by(User.role, User.full_name)
        )
    )


@router.get("/{request_id}", response_model=RequestDetail)
def get_request(request_id: uuid.UUID, db: Db, user: Staff) -> RequestDetail:
    req = service.get_for(db, user, request_id)
    service.mark_seen(db, user, req)
    row = _rows(db, [req], architect=user.role == Role.ARCHITECT)[0]
    evs = list(
        db.execute(
            select(CustomerRequestEvent, User.full_name)
            .outerjoin(User, CustomerRequestEvent.actor_id == User.id)
            .where(CustomerRequestEvent.request_id == req.id)
            .order_by(CustomerRequestEvent.created_at)
        ).all()
    )
    unit = db.get(Unit, req.unit_id) if req.unit_id else None
    return RequestDetail(
        **row.model_dump(),
        proposed_due_date=req.proposed_due_date,
        proposed_price_per_m2=req.proposed_price_per_m2,
        message=req.message,
        decision_note=req.decision_note,
        consent_at=req.consent_at,
        unit_status=unit.status.value if unit else None,
        events=[
            EventOut(
                action=e.action,
                from_status=e.from_status,
                to_status=e.to_status,
                note=e.note,
                actor_name=name,
                created_at=e.created_at,
            )
            for e, name in evs
        ],
        can_approve=has_permission(user.role, Permission.REQUESTS_APPROVE),
        can_assign=has_permission(user.role, Permission.REQUESTS_ASSIGN),
    )


class AssignIn(BaseModel):
    user_id: uuid.UUID


@router.post("/{request_id}/assign", response_model=RequestRow)
def assign(
    request_id: uuid.UUID,
    body: AssignIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.REQUESTS_ASSIGN, project_scoped=True))],
) -> RequestRow:
    return _rows(db, [service.assign(db, user, request_id, body.user_id)])[0]


@router.post("/{request_id}/claim", response_model=RequestRow)
def claim(
    request_id: uuid.UUID,
    db: Db,
    user: Annotated[User, Depends(require(Permission.REQUESTS_HANDLE))],
) -> RequestRow:
    return _rows(db, [service.claim(db, user, request_id)])[0]


class StatusIn(BaseModel):
    proposed_due_date: date | None = None
    proposed_price_per_m2: Decimal | None = Field(
        default=None, gt=0, max_digits=14, decimal_places=2
    )
    status: RequestStatus
    note: str | None = Field(default=None, max_length=2000)


@router.post("/{request_id}/status", response_model=RequestRow)
def set_status(
    request_id: uuid.UUID,
    body: StatusIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.REQUESTS_HANDLE, project_scoped=True))],
) -> RequestRow:
    return _rows(
        db,
        [
            service.change_status(
                db,
                user,
                request_id,
                body.status,
                body.note,
                body.proposed_price_per_m2,
                body.proposed_due_date,
            )
        ],
    )[0]


class ApproveIn(BaseModel):
    days: int | None = Field(default=None, ge=1, le=60)
    negotiated_price_per_m2: Decimal | None = Field(default=None, gt=0)
    note: str | None = Field(default=None, max_length=2000)


@router.post("/{request_id}/approve", response_model=RequestRow)
def approve(
    request_id: uuid.UUID,
    body: ApproveIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.REQUESTS_APPROVE, project_scoped=True))],
) -> RequestRow:
    req = service.approve(
        db,
        user,
        request_id,
        days=body.days,
        negotiated_price_per_m2=body.negotiated_price_per_m2,
        note=body.note,
    )
    return _rows(db, [req])[0]
