"""Installments, receipts and notifications API (R04, R06, R13 corrections)."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import String, cast, or_, select, update

from app.core.errors import NotFound
from app.core.rbac import Permission, has_permission
from app.core.security import CurrentUser, is_project_restricted, require, visible_units
from app.models.catalog import Building, Unit
from app.models.identity import ProjectGrant, User
from app.models.sales import (
    InstallmentStatus,
    Notification,
    PaymentMethod,
    Receipt,
    ReceiptKind,
    Sale,
    SaleStatus,
)
from app.modules.access import require_record, sales_access
from app.modules.collections import service
from app.modules.common import Db, customer_names, unit_context, user_names
from app.modules.sales import service as sales_service

router = APIRouter(tags=["collections"])
CanReadPayments = Annotated[User, Depends(require(Permission.PAYMENTS_READ, project_scoped=True))]


class InstallmentRow(BaseModel):
    id: uuid.UUID
    sale_id: uuid.UUID
    seq: int
    due_date: date
    amount: Decimal
    paid: Decimal
    balance: Decimal
    status: InstallmentStatus
    planned_method: PaymentMethod
    days_overdue: int
    customer_id: uuid.UUID
    customer_name: str
    unit_code: str
    project_id: uuid.UUID
    project_code: str
    sale_status: SaleStatus


class PaymentIn(BaseModel):
    sale_id: uuid.UUID
    installment_id: uuid.UUID | None = None
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    method: PaymentMethod
    received_on: date
    bank_reference: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=1000)
    idempotency_key: str = Field(min_length=8, max_length=64)


class ReverseIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class ReceiptRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    sale_id: uuid.UUID
    kind: ReceiptKind
    reverses_receipt_id: uuid.UUID | None
    amount: Decimal
    method: PaymentMethod
    received_on: date
    bank_reference: str | None
    note: str | None
    created_at: datetime
    unit_code: str | None = None
    project_code: str | None = None
    customer_name: str | None = None
    recorded_by_name: str | None = None


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: str
    payload: dict[str, Any]
    created_at: datetime
    read_at: datetime | None


Scope = Literal["all", "overdue", "today", "month", "upcoming"]


@router.get("/installments", response_model=list[InstallmentRow])
def list_installments(
    db: Db,
    user: CanReadPayments,
    scope: Scope = "all",
    project_id: uuid.UUID | None = None,
    include_paid: bool = False,
) -> list[dict[str, Any]]:
    today = datetime.now(UTC).date()
    query = select(Unit.id).where(Unit.id.in_(visible_units(user)))
    if project_id is not None:
        query = query.join(Building).where(Building.project_id == project_id)
    unit_ids = list(db.scalars(query)) if project_id or is_project_restricted(user) else None
    rows = service.open_installments(db, today, unit_ids)
    if not include_paid:
        rows = [r for r in rows if r["balance"] > 0]
    month = today.strftime("%Y-%m")
    keep = {
        "all": lambda r: True,
        "overdue": lambda r: r["days_overdue"] > 0,
        "today": lambda r: r["due_date"] == today,
        "month": lambda r: r["due_date"].strftime("%Y-%m") == month,
        "upcoming": lambda r: r["due_date"] >= today,
    }[scope]
    return [r for r in rows if keep(r)]


def _receipt_rows(db: Db, receipts: list[Receipt]) -> list[ReceiptRow]:
    sales = {
        s.id: s for s in db.scalars(select(Sale).where(Sale.id.in_({r.sale_id for r in receipts})))
    }
    ctx = unit_context(db, {s.unit_id for s in sales.values()})
    names = customer_names(db, {s.customer_id for s in sales.values()})
    users = user_names(db, {r.recorded_by for r in receipts})
    out = []
    for r in receipts:
        s = sales.get(r.sale_id)
        u = ctx.get(s.unit_id, {}) if s else {}
        out.append(
            ReceiptRow.model_validate(r).model_copy(
                update={
                    "unit_code": u.get("unit_code"),
                    "project_code": u.get("project_code"),
                    "customer_name": names.get(s.customer_id) if s else None,
                    "recorded_by_name": users.get(r.recorded_by),
                }
            )
        )
    return out


@router.get("/receipts", response_model=list[ReceiptRow])
def list_receipts(
    db: Db,
    user: CanReadPayments,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    date_from: date | None = None,
    date_to: date | None = None,
    project_id: uuid.UUID | None = None,
    sale_id: uuid.UUID | None = None,
) -> list[ReceiptRow]:
    q = select(Receipt).where(Receipt.sale_id.in_(sales_access(user)))
    if project_id is not None:
        q = q.join(Sale).join(Unit).join(Building).where(Building.project_id == project_id)
    if sale_id is not None:
        require_record(db, sales_access(user), sale_id, "sale.not_found")
        q = q.where(Receipt.sale_id == sale_id)
    q = q.order_by(Receipt.created_at.desc()).limit(limit)
    if date_from:
        q = q.where(Receipt.received_on >= date_from)
    if date_to:
        q = q.where(Receipt.received_on <= date_to)
    return _receipt_rows(db, list(db.scalars(q)))


@router.post("/receipts", response_model=ReceiptRow, status_code=status.HTTP_201_CREATED)
def record_payment(
    body: PaymentIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.PAYMENTS_RECORD, project_scoped=True))],
) -> ReceiptRow:
    require_record(db, sales_access(user), body.sale_id, "sale.not_found")
    receipt = sales_service.record_payment(db, recorded_by=user.id, **body.model_dump())
    return _receipt_rows(db, [receipt])[0]


@router.post("/receipts/{receipt_id}/reverse", response_model=ReceiptRow)
def reverse_receipt(
    receipt_id: uuid.UUID,
    body: ReverseIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.PAYMENTS_CORRECT, project_scoped=True))],
) -> ReceiptRow:
    require_record(
        db,
        select(Receipt.id).where(Receipt.sale_id.in_(sales_access(user))),
        receipt_id,
        "payment.not_found",
    )
    reversal = sales_service.reverse_receipt(
        db, receipt_id=receipt_id, reason=body.reason, recorded_by=user.id
    )
    return _receipt_rows(db, [reversal])[0]


# ------------------------------------------------------------------------ notifications

_PAYMENT_KINDS = {"installment_due", "installment_overdue", "monthly_collections"}
_RESERVATION_KINDS = {"reservation_expiring"}
_ARCHITECTURE_KINDS = {"asset_review_requested", "asset_published", "asset_rejected"}


def _visible_kinds(user: User) -> set[str]:
    reads_requests = has_permission(user.role, Permission.REQUESTS_READ_ALL) or has_permission(
        user.role, Permission.REQUESTS_READ_ASSIGNED
    )
    if is_project_restricted(user):
        # Request and studio notifications carry project_id, so the scope below filters them.
        kinds: set[str] = {"customer_request"} if reads_requests else set()
        if has_permission(user.role, Permission.ASSETS_VIEW):
            kinds |= _ARCHITECTURE_KINDS
        return kinds
    kinds = set()
    if has_permission(user.role, Permission.PAYMENTS_READ):
        kinds |= _PAYMENT_KINDS
    if has_permission(user.role, Permission.RESERVATIONS_READ):
        kinds |= _RESERVATION_KINDS
    if reads_requests:
        kinds |= {"customer_request"}  # always addressed to a specific user_id
    if has_permission(user.role, Permission.ASSETS_VIEW):
        # Architectural Studio workflow; always addressed to a specific user_id.
        kinds |= _ARCHITECTURE_KINDS
    return kinds


def _notification_scope(user: User):
    recipient = or_(Notification.user_id.is_(None), Notification.user_id == user.id)
    if not is_project_restricted(user):
        return recipient
    projects = select(cast(ProjectGrant.project_id, String)).where(ProjectGrant.user_id == user.id)
    return (Notification.user_id == user.id) & Notification.payload["project_id"].as_string().in_(
        projects
    )


@router.get("/notifications", response_model=list[NotificationOut])
def list_notifications(
    db: Db,
    user: CurrentUser,
    unread_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[Notification]:
    kinds = _visible_kinds(user)
    if not kinds:
        return []
    q = (
        select(Notification)
        .where(Notification.kind.in_(kinds))
        .where(_notification_scope(user))
        .order_by(Notification.created_at.desc())
        .limit(limit)
    )
    if unread_only:
        q = q.where(Notification.read_at.is_(None))
    return list(db.scalars(q))


@router.post("/notifications/run", summary="Generate reminders now (normally a daily job)")
def run_reminders(
    db: Db, _: Annotated[User, Depends(require(Permission.PAYMENTS_RECORD))]
) -> dict[str, int]:
    return service.run_reminders(db)


@router.post("/notifications/{notification_id}/read", response_model=NotificationOut)
def mark_read(notification_id: uuid.UUID, db: Db, user: CurrentUser) -> Notification:
    n = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.kind.in_(_visible_kinds(user)),
            _notification_scope(user),
        )
    )
    if n is None:
        raise NotFound("notification.not_found")
    if n.read_at is None:
        n.read_at = datetime.now(UTC)
        db.commit()
    return n


@router.post("/notifications/read-all", status_code=status.HTTP_204_NO_CONTENT)
def mark_all_read(db: Db, user: CurrentUser) -> None:
    kinds = _visible_kinds(user)
    if kinds:
        db.execute(
            update(Notification)
            .where(Notification.kind.in_(kinds), Notification.read_at.is_(None))
            .where(_notification_scope(user))
            .values(read_at=datetime.now(UTC))
        )
        db.commit()
