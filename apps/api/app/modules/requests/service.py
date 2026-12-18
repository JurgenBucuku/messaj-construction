"""Customer Requests: creation, routing, assignment, status flow and reservation approval.

Business rules
- A request never changes inventory. Only `approve_reservation` (REQUESTS_APPROVE) creates
  the Reservation, under row locks, through the normal inventory service.
- One active reservation request per customer and unit (partial unique index + check).
- Every change is appended to customer_request_events.
"""

import secrets
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import ColumnElement, and_, or_, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import mail
from app.core.config import get_settings
from app.core.errors import Conflict, DomainError, Forbidden, NotFound
from app.core.rbac import Permission, Role, has_permission
from app.core.security import is_project_restricted, project_grants, visible_units
from app.models.catalog import Building, Project, ProjectStatus, Unit, UnitStatus
from app.models.identity import ProjectGrant, User
from app.models.requests import (
    ACTIVE_STATUSES,
    CustomerRequest,
    CustomerRequestEvent,
    RequestKind,
    RequestRoute,
    RequestStatus,
)
from app.models.sales import Notification, NotificationChannel, PaymentMethod
from app.modules.common import customer_names, unit_context
from app.modules.inventory.service import reserve_unit
from app.modules.sales.terms import ScheduleItem, compute_terms

S = RequestStatus

# Manual transitions (approval of a reservation has its own endpoint).
_TRANSITIONS: dict[RequestStatus, set[RequestStatus]] = {
    S.NEW: {S.REJECTED, S.CLOSED},
    S.ASSIGNED: {S.IN_PROGRESS, S.REJECTED, S.CLOSED},
    S.IN_PROGRESS: {S.PENDING_APPROVAL, S.REJECTED, S.CLOSED},
    S.PENDING_APPROVAL: {S.IN_PROGRESS, S.REJECTED, S.CLOSED},
    S.APPROVED: {S.CLOSED},
    S.REJECTED: set(),
    S.CLOSED: set(),
    S.CANCELLED: set(),
}
_NON_RESERVATION_APPROVABLE = {RequestKind.DESIGN_CHANGE, RequestKind.FOLLOW_UP}


def new_reference() -> str:
    return f"REQ-{datetime.now(UTC):%y%m%d}-{secrets.token_hex(3).upper()}"


def event(
    db: Session,
    req: CustomerRequest,
    action: str,
    actor_id: uuid.UUID | None,
    *,
    from_status: str | None = None,
    to_status: str | None = None,
    note: str | None = None,
) -> None:
    db.add(
        CustomerRequestEvent(
            request_id=req.id,
            actor_id=actor_id,
            action=action,
            from_status=from_status,
            to_status=to_status,
            note=note,
        )
    )


def _payload(db: Session, req: CustomerRequest) -> dict[str, str | None]:
    """What a notification needs to read on its own: reference, kind, where and who."""
    unit = unit_context(db, {req.unit_id}).get(req.unit_id, {}) if req.unit_id else {}
    project = db.get(Project, req.project_id) if req.project_id else None
    customer = customer_names(db, {req.customer_id}).get(req.customer_id)
    return {
        "request_id": str(req.id),
        "reference": req.reference,
        "kind": req.kind.value,
        "status": req.status.value,
        "project_id": str(req.project_id) if req.project_id else None,
        "project": project.code if project else None,
        "unit": unit.get("unit_code"),
        "customer": customer or req.contact_name,
    }


def notify(
    db: Session, user_ids: set[uuid.UUID], kind: str, req: CustomerRequest, tag: str
) -> None:
    payload = _payload(db, req)
    for uid in user_ids:
        recipient = db.get(User, uid)
        if recipient:
            mail.update_notice(db, recipient, f"{kind}:{req.id}:{tag}:{uid}")
        db.add(
            Notification(
                user_id=uid,
                channel=NotificationChannel.IN_APP,
                kind=kind,
                dedupe_key=f"{kind}:{req.id}:{tag}:{uid}",
                payload=payload,
            )
        )


def watchers(db: Session, req: CustomerRequest) -> set[uuid.UUID]:
    """Staff who may open this request (same rule as the queue): its assignee, everyone who
    reads the whole queue, Finance for unassigned financial requests, and sales agents while
    the request waits in the shared queue. Project-restricted users only for their projects."""
    staff = db.scalars(
        select(User).where(
            User.is_active.is_(True),
            User.customer_id.is_(None),
            User.role.in_(eligible_roles(req.kind)),
        )
    )
    return {
        u.id
        for u in staff
        if can_see(u, req)
        and (
            not is_project_restricted(u)
            or db.scalar(
                select(CustomerRequest.id).where(CustomerRequest.id == req.id, request_scope(u))
            )
            is not None
        )
    }


def _customer_user(db: Session, customer_id: uuid.UUID | None) -> set[uuid.UUID]:
    if customer_id is None:
        return set()
    uid = db.scalar(select(User.id).where(User.customer_id == customer_id))
    return {uid} if uid else set()


def public_unit(db: Session, unit_id: uuid.UUID) -> tuple[Unit, Project]:
    """A unit visitors may act on: published project, not withheld by management."""
    row = db.execute(
        select(Unit, Project)
        .join(Building, Unit.building_id == Building.id)
        .join(Project, Building.project_id == Project.id)
        .where(
            Unit.id == unit_id,
            Project.is_published.is_(True),
            Project.status.in_(
                (ProjectStatus.PLANNING, ProjectStatus.IN_SALES, ProjectStatus.COMPLETED)
            ),
        )
    ).first()
    if row is None or row[0].status == UnitStatus.BLOCKED:
        raise NotFound("unit.not_found")
    return row[0], row[1]


def eligible_roles(kind: RequestKind) -> set[Role]:
    if kind == RequestKind.ACCOUNT_SUPPORT:
        return {Role.ADMIN}
    if kind == RequestKind.FINANCIAL:
        return {Role.ADMIN, Role.FINANCE}
    if kind == RequestKind.DESIGN_CHANGE:
        return {Role.ADMIN, Role.ARCHITECT, Role.SALES_MANAGER}
    return {Role.ADMIN, Role.SALES_MANAGER, Role.SALES_AGENT}


def route_key(kind: RequestKind, project_id: uuid.UUID | None) -> str:
    return f"{project_id or 'default'}:{kind.value}"


def request_scope(user: User) -> ColumnElement[bool]:
    return or_(
        CustomerRequest.unit_id.in_(visible_units(user)),
        and_(
            CustomerRequest.unit_id.is_(None), CustomerRequest.project_id.in_(project_grants(user))
        ),
    )


def _in_project_scope(db: Session, user: User, project_id: uuid.UUID | None) -> bool:
    if not is_project_restricted(user):
        return True
    return (
        project_id is not None
        and db.scalar(project_grants(user).where(ProjectGrant.project_id == project_id)) is not None
    )


def _route(db: Session, project: Project | None, kind: RequestKind) -> tuple[User | None, bool]:
    rule = db.get(RequestRoute, route_key(kind, project.id)) if project else None
    rule = rule or db.get(RequestRoute, route_key(kind, None))
    if rule:
        recipient = db.get(User, rule.recipient_id)
        if (
            recipient
            and recipient.is_active
            and _in_project_scope(db, recipient, project.id if project else None)
            and recipient.role in eligible_roles(kind)
        ):
            return recipient, rule.auto_assign
        return None, False
    email = get_settings().request_routing.get(project.code) if project else None
    if not email:
        return None, False
    return db.scalar(
        select(User).where(
            User.email == email.lower(),
            User.is_active.is_(True),
            User.role.in_(eligible_roles(kind)),
            User.project_restricted.is_(False),
        )
    ), True


def create(
    db: Session,
    *,
    kind: RequestKind,
    customer_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    unit_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    message: str | None = None,
    preferred_date: date | None = None,
    preferred_slot: str | None = None,
    contact_name: str | None = None,
    contact_email: str | None = None,
    contact_phone: str | None = None,
    consent: bool = False,
    locale: str = "sq",
    source: str = "WEB",
    idempotency_key: str | None = None,
    request_digest: str | None = None,
) -> CustomerRequest:
    if idempotency_key is not None:
        if customer_id is None or request_digest is None:
            raise Forbidden("auth.login_required")
        # Serialize concurrent retries while keeping the existing request transaction atomic.
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:scope, 0))"),
            {"scope": f"customer-request:{customer_id}:{idempotency_key}"},
        )
        existing = db.scalar(
            select(CustomerRequest).where(
                CustomerRequest.customer_id == customer_id,
                CustomerRequest.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            if existing.request_digest != request_digest:
                raise Conflict("request.duplicate")
            return existing
    project: Project | None = db.get(Project, project_id) if project_id else None
    if project_id is not None and project is None:
        raise NotFound("project.not_found")
    if unit_id is not None:
        unit, project = public_unit(db, unit_id)
        if project_id is not None and project_id != project.id:
            raise NotFound("unit.not_found")
        if kind == RequestKind.RESERVATION and unit.status != UnitStatus.AVAILABLE:
            raise Conflict("unit.not_available")
    elif kind == RequestKind.RESERVATION:
        raise DomainError("request.unit_required", status_code=422)
    if kind == RequestKind.RESERVATION and customer_id is None:
        raise Forbidden("auth.login_required")
    if preferred_date is not None and preferred_date < datetime.now(UTC).date():
        raise DomainError("request.date_in_past", status_code=422)
    if customer_id is not None and kind == RequestKind.RESERVATION:
        dup = db.scalar(
            select(CustomerRequest.id).where(
                CustomerRequest.customer_id == customer_id,
                CustomerRequest.unit_id == unit_id,
                CustomerRequest.kind == RequestKind.RESERVATION,
                CustomerRequest.status.in_(ACTIVE_STATUSES),
            )
        )
        if dup:
            raise Conflict("request.duplicate")

    req = CustomerRequest(
        reference=new_reference(),
        idempotency_key=idempotency_key,
        request_digest=request_digest,
        kind=kind,
        status=S.NEW,
        customer_id=customer_id,
        unit_id=unit_id,
        project_id=project.id if project else None,
        message=(message or "").strip()[:4000] or None,
        preferred_date=preferred_date,
        preferred_slot=preferred_slot,
        contact_name=contact_name,
        contact_email=contact_email.lower().strip() if contact_email else None,
        contact_phone=contact_phone,
        consent_at=datetime.now(UTC) if consent else None,
        locale=locale if locale in ("sq", "en") else "sq",
        source=source,
    )
    db.add(req)
    try:
        db.flush()
    except IntegrityError as exc:  # concurrent duplicate caught by the partial unique index
        db.rollback()
        raise Conflict("request.duplicate") from exc
    event(db, req, "created", actor_id, to_status=S.NEW.value)
    routed, automatic = _route(db, project, kind)
    if routed and automatic and kind != RequestKind.DESIGN_CHANGE:
        req.assigned_to_id = routed.id
        event(
            db,
            req,
            "auto_assigned",
            None,
            from_status="NEW",
            to_status="NEW",
            note=routed.full_name,
        )
    recipients = watchers(db, req) | ({routed.id} if routed else set())
    notify(db, recipients, "customer_request", req, "new")
    db.commit()
    return req


# ---------------------------------------------------------------------- staff visibility


def can_see(user: User, req: CustomerRequest) -> bool:
    if req.kind in (
        RequestKind.FINANCIAL,
        RequestKind.ACCOUNT_SUPPORT,
    ) and user.role not in eligible_roles(req.kind):
        return False
    if (
        req.kind == RequestKind.FINANCIAL
        and user.role == Role.FINANCE
        and req.assigned_to_id is None
    ):
        return True
    if has_permission(user.role, Permission.REQUESTS_READ_ALL):
        return True
    if not has_permission(user.role, Permission.REQUESTS_READ_ASSIGNED):
        return False
    if req.assigned_to_id == user.id:
        return True
    shared = (
        get_settings().requests_shared_queue
        and user.role == Role.SALES_AGENT
        and req.assigned_to_id is None
        and req.status == S.NEW
        and req.kind
        not in (RequestKind.DESIGN_CHANGE, RequestKind.FINANCIAL, RequestKind.ACCOUNT_SUPPORT)
    )
    return shared


def get_for(
    db: Session, user: User, request_id: uuid.UUID, *, lock: bool = False
) -> CustomerRequest:
    q = select(CustomerRequest).where(CustomerRequest.id == request_id)
    if is_project_restricted(user):
        q = q.where(request_scope(user))
        if not has_permission(user.role, Permission.REQUESTS_READ_ALL):
            q = q.where(CustomerRequest.assigned_to_id == user.id)
    if lock:
        q = q.with_for_update()
    req = db.scalar(q)
    if req is None or not can_see(user, req):
        raise NotFound("request.not_found")
    return req


def mark_seen(db: Session, user: User, req: CustomerRequest) -> None:
    """Opening a request reads the viewer's notifications about it."""
    result = db.execute(
        update(Notification)
        .where(
            Notification.user_id == user.id,
            Notification.kind == "customer_request",
            Notification.payload["request_id"].as_string() == str(req.id),
            Notification.read_at.is_(None),
        )
        .values(read_at=datetime.now(UTC))
    )
    if result.rowcount:  # type: ignore[attr-defined]
        db.commit()


def _eligible(assignee: User, req: CustomerRequest) -> bool:
    return assignee.is_active and assignee.role in eligible_roles(req.kind)


def assign(
    db: Session, actor: User, request_id: uuid.UUID, assignee_id: uuid.UUID
) -> CustomerRequest:
    req = get_for(db, actor, request_id, lock=True)
    if req.status not in ACTIVE_STATUSES:
        raise Conflict("request.closed")
    assignee = db.get(User, assignee_id)
    if (
        assignee is None
        or not _eligible(assignee, req)
        or (
            is_project_restricted(assignee)
            and db.scalar(
                select(CustomerRequest.id).where(
                    CustomerRequest.id == req.id, request_scope(assignee)
                )
            )
            is None
        )
    ):
        raise DomainError("request.assignee_invalid", status_code=422)
    before = req.status
    req.assigned_to_id = assignee.id
    if req.status == S.NEW:
        req.status = S.ASSIGNED
    event(
        db,
        req,
        "assigned",
        actor.id,
        from_status=before.value,
        to_status=req.status.value,
        note=assignee.full_name,
    )
    notify(db, {assignee.id}, "customer_request", req, f"assigned-{secrets.token_hex(2)}")
    db.commit()
    return req


def claim(db: Session, actor: User, request_id: uuid.UUID) -> CustomerRequest:
    """A sales agent takes an unassigned request from the shared queue."""
    req = get_for(db, actor, request_id, lock=True)
    if req.assigned_to_id is not None and not (
        req.status == S.NEW and req.assigned_to_id == actor.id
    ):
        raise Conflict("request.already_assigned")
    return assign(db, actor, request_id, actor.id)


def change_status(
    db: Session,
    actor: User,
    request_id: uuid.UUID,
    to: RequestStatus,
    note: str | None,
    proposed_price: Decimal | None = None,
    due_date: date | None = None,
) -> CustomerRequest:
    req = get_for(db, actor, request_id, lock=True)
    if (
        not has_permission(actor.role, Permission.REQUESTS_ASSIGN)
        and req.assigned_to_id != actor.id
    ):
        raise Forbidden("request.not_assigned_to_you")
    if to not in _TRANSITIONS[req.status]:
        raise Conflict("request.invalid_transition")
    if to == S.PENDING_APPROVAL and req.kind == RequestKind.RESERVATION:
        if (
            not proposed_price
            or due_date is None
            or due_date < datetime.now(UTC).date()
            or not note
            or not note.strip()
        ):
            raise DomainError("request.agreement_required", status_code=422)
        req.proposed_due_date = due_date
        req.proposed_price_per_m2 = proposed_price
    if (
        to == S.REJECTED
        and req.status == S.PENDING_APPROVAL
        and not has_permission(actor.role, Permission.REQUESTS_APPROVE)
    ):
        raise Forbidden("auth.forbidden")
    if to == S.APPROVED:
        raise Conflict("request.invalid_transition")
    before = req.status
    req.status = to
    if to in (S.REJECTED, S.CLOSED):
        req.closed_at = datetime.now(UTC)
        req.decision_note = note
    event(db, req, "status", actor.id, from_status=before.value, to_status=to.value, note=note)
    notify(
        db,
        _customer_user(db, req.customer_id),
        "portal_request_update",
        req,
        f"{to.value}-{secrets.token_hex(8)}",
    )
    db.commit()
    return req


def approve(
    db: Session,
    actor: User,
    request_id: uuid.UUID,
    *,
    days: int | None = None,
    negotiated_price_per_m2: Decimal | None = None,
    note: str | None = None,
) -> CustomerRequest:
    """Approve a request. For RESERVATION this creates the Reservation transactionally:
    request row lock -> unit row lock (inside reserve_unit) -> single commit."""
    if not has_permission(actor.role, Permission.REQUESTS_APPROVE):
        raise Forbidden("auth.forbidden")
    req = get_for(db, actor, request_id, lock=True)
    if req.status not in ACTIVE_STATUSES:
        raise Conflict("request.closed")
    if req.status != S.PENDING_APPROVAL:
        raise Conflict("request.invalid_transition")
    before = req.status
    if req.kind == RequestKind.RESERVATION:
        if req.proposed_price_per_m2 is None or negotiated_price_per_m2 not in (
            None,
            req.proposed_price_per_m2,
        ):
            raise Conflict("request.agreement_required")
        if req.customer_id is None or req.unit_id is None:
            raise Conflict("request.incomplete")
        req.status = S.APPROVED
        req.closed_at = datetime.now(UTC)
        req.decision_note = note
        event(
            db, req, "approved", actor.id, from_status=before.value, to_status="APPROVED", note=note
        )
        notify(db, _customer_user(db, req.customer_id), "portal_request_update", req, "APPROVED")
        # reserve_unit locks the unit, re-checks AVAILABLE and commits everything above too.
        unit = db.get(Unit, req.unit_id)
        if not unit or not req.proposed_due_date:
            raise Conflict("request.agreement_required")
        terms = compute_terms(
            contract_area=unit.billable_area,
            list_price=unit.list_price,
            negotiated_price_per_m2=req.proposed_price_per_m2,
        )
        reservation = reserve_unit(
            db,
            unit_id=req.unit_id,
            customer_id=req.customer_id,
            agent_id=req.assigned_to_id or actor.id,
            days=days,
            negotiated_price_per_m2=req.proposed_price_per_m2,
            schedule=[
                ScheduleItem(req.proposed_due_date, terms.agreement_total, PaymentMethod.BANK)
            ],
            commit=False,
        )
        req.reservation_id = reservation.id
        db.commit()
        return req
    if req.kind not in _NON_RESERVATION_APPROVABLE:
        raise Conflict("request.not_approvable")
    req.status = S.APPROVED
    req.closed_at = datetime.now(UTC)
    req.decision_note = note
    event(db, req, "approved", actor.id, from_status=before.value, to_status="APPROVED", note=note)
    notify(db, _customer_user(db, req.customer_id), "portal_request_update", req, "APPROVED")
    db.commit()
    return req


def cancel_by_customer(
    db: Session, customer_id: uuid.UUID, request_id: uuid.UUID, actor_id: uuid.UUID
) -> CustomerRequest:
    req = db.scalar(
        select(CustomerRequest).where(CustomerRequest.id == request_id).with_for_update()
    )
    if req is None or req.customer_id != customer_id:
        raise NotFound("request.not_found")
    if req.status not in ACTIVE_STATUSES:
        raise Conflict("request.closed")
    before = req.status
    req.status = S.CANCELLED
    req.closed_at = datetime.now(UTC)
    event(db, req, "cancelled", actor_id, from_status=before.value, to_status="CANCELLED")
    notify(db, watchers(db, req), "customer_request", req, "cancelled")
    db.commit()
    return req
