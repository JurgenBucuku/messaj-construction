"""Reservation service: the double-booking protection for R10/R11.

Strategy (defence in depth):
  1. `SELECT ... FOR UPDATE` on the unit row serialises concurrent reserve/sell attempts.
  2. The status is re-checked on the server inside that lock (never trust the UI).
  3. A partial unique index (`uq_reservations_active_unit`) makes a second ACTIVE
     reservation impossible even if a code path forgets step 1.
  4. Unit.version (optimistic lock) rejects stale edits from other screens.
Every transition writes an audit event in the same transaction.
"""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import audit
from app.core.config import get_settings
from app.core.errors import Conflict, DomainError, NotFound
from app.models.catalog import Unit, UnitStatus
from app.models.crm import Customer
from app.models.sales import (
    ApprovalStatus,
    Reservation,
    ReservationInstallment,
    ReservationStatus,
    SettlementMethod,
)
from app.modules.sales.terms import MethodSplit, ScheduleItem, compute_terms, validate_schedule


def _apply_terms(
    db: Session,
    reservation: Reservation,
    unit: Unit,
    *,
    negotiated_price_per_m2: Decimal,
    settlement_method: SettlementMethod,
    schedule: list[ScheduleItem],
    planned: MethodSplit | None,
    expected_total: Decimal | None,
) -> None:
    """Snapshot the negotiated terms and the planned schedule on the reservation."""
    terms = compute_terms(
        contract_area=unit.billable_area,
        list_price=unit.list_price,
        negotiated_price_per_m2=negotiated_price_per_m2,
    )
    # The UI computes the total too; the server recomputes and rejects any mismatch.
    if (
        expected_total is not None
        and Decimal(expected_total).quantize(Decimal("0.01")) != terms.agreement_total
    ):
        raise DomainError("pricing.total_mismatch", 422)
    split = validate_schedule(terms.agreement_total, schedule, settlement_method, planned)
    reservation.contract_area = terms.contract_area
    reservation.list_price = terms.list_price
    reservation.list_price_per_m2 = terms.list_price_per_m2
    reservation.negotiated_price_per_m2 = terms.negotiated_price_per_m2
    reservation.agreement_total = terms.agreement_total
    reservation.discount_amount = terms.discount_amount
    reservation.discount_pct = terms.discount_pct
    reservation.currency = unit.currency
    reservation.settlement_method = settlement_method
    reservation.planned_bank_amount = split.bank
    reservation.planned_cash_amount = split.cash
    reservation.planned_clearing_amount = split.clearing
    reservation.approval_status = (
        ApprovalStatus.PENDING if terms.needs_approval else ApprovalStatus.NOT_REQUIRED
    )
    reservation.approved_by = None
    reservation.approved_at = None
    db.flush()
    for old in db.scalars(
        select(ReservationInstallment).where(
            ReservationInstallment.reservation_id == reservation.id
        )
    ):
        db.delete(old)
    db.flush()
    db.add_all(
        ReservationInstallment(
            reservation_id=reservation.id,
            seq=i,
            due_date=it.due_date,
            amount=it.amount,
            planned_method=it.method,
            description=(it.description or "").strip() or None,
        )
        for i, it in enumerate(schedule, start=1)
    )


def _lock_unit(db: Session, unit_id: uuid.UUID) -> Unit:
    unit = db.scalar(select(Unit).where(Unit.id == unit_id).with_for_update())
    if unit is None:
        raise NotFound("unit.not_found")
    return unit


def reserve_unit(
    db: Session,
    *,
    unit_id: uuid.UUID,
    customer_id: uuid.UUID,
    agent_id: uuid.UUID | None,
    days: int | None = None,
    deposit_amount: Decimal | None = None,
    now: datetime | None = None,
    negotiated_price_per_m2: Decimal | None = None,
    settlement_method: SettlementMethod | None = None,
    schedule: list[ScheduleItem] | None = None,
    planned: MethodSplit | None = None,
    expected_total: Decimal | None = None,
    commit: bool = True,
) -> Reservation:
    now = now or datetime.now(UTC)
    if db.get(Customer, customer_id) is None:
        raise NotFound("customer.not_found")
    unit = _lock_unit(db, unit_id)
    if unit.status != UnitStatus.AVAILABLE or unit.is_archived:
        raise Conflict("unit.not_available")

    reservation = Reservation(
        unit_id=unit.id,
        customer_id=customer_id,
        agent_id=agent_id,
        status=ReservationStatus.ACTIVE,
        reserved_at=now,
        expires_at=now + timedelta(days=days or get_settings().reservation_default_days),
        deposit_amount=deposit_amount,
    )
    unit.status = UnitStatus.RESERVED
    db.add(reservation)
    try:
        db.flush()
    except IntegrityError as exc:  # partial unique index hit: someone else won the race
        db.rollback()
        raise Conflict("unit.not_available") from exc
    if negotiated_price_per_m2 is not None:
        try:
            _apply_terms(
                db,
                reservation,
                unit,
                negotiated_price_per_m2=negotiated_price_per_m2,
                settlement_method=settlement_method or SettlementMethod.BANK,
                schedule=schedule or [],
                planned=planned,
                expected_total=expected_total,
            )
        except DomainError:
            db.rollback()
            raise
    audit.record(
        db,
        "reserve",
        unit,
        after={
            "reservation_id": str(reservation.id),
            "negotiated_price_per_m2": str(reservation.negotiated_price_per_m2 or ""),
            "agreement_total": str(reservation.agreement_total or ""),
        },
    )
    if commit:
        db.commit()
    return reservation


def _lock_active(db: Session, reservation_id: uuid.UUID) -> Reservation:
    reservation = db.scalar(
        select(Reservation).where(Reservation.id == reservation_id).with_for_update()
    )
    if reservation is None:
        raise NotFound("reservation.not_found")
    if reservation.status != ReservationStatus.ACTIVE:
        raise Conflict("reservation.not_active")
    return reservation


def update_terms(
    db: Session,
    *,
    reservation_id: uuid.UUID,
    negotiated_price_per_m2: Decimal,
    settlement_method: SettlementMethod,
    schedule: list[ScheduleItem],
    planned: MethodSplit | None,
    expected_total: Decimal | None,
    reason: str,
) -> Reservation:
    """Renegotiate an active reservation. Re-triggers approval; the change is audited."""
    if not reason or not reason.strip():
        raise DomainError("validation.reason_required", 422)
    reservation = _lock_active(db, reservation_id)
    unit = _lock_unit(db, reservation.unit_id)
    before = {
        "negotiated_price_per_m2": str(reservation.negotiated_price_per_m2 or ""),
        "agreement_total": str(reservation.agreement_total or ""),
        "settlement_method": str(reservation.settlement_method or ""),
    }
    db.info["audit_reason"] = reason.strip()
    _apply_terms(
        db,
        reservation,
        unit,
        negotiated_price_per_m2=negotiated_price_per_m2,
        settlement_method=settlement_method,
        schedule=schedule,
        planned=planned,
        expected_total=expected_total,
    )
    audit.record(
        db,
        "price_change",
        reservation,
        before=before,
        after={
            "negotiated_price_per_m2": str(reservation.negotiated_price_per_m2),
            "agreement_total": str(reservation.agreement_total),
            "settlement_method": str(reservation.settlement_method),
        },
        reason=reason.strip(),
    )
    db.commit()
    db.info.pop("audit_reason", None)
    return reservation


def decide_discount(
    db: Session,
    *,
    reservation_id: uuid.UUID,
    approver_id: uuid.UUID,
    approve: bool,
    note: str | None,
) -> Reservation:
    """Sales manager approves or rejects a discount above the configured threshold."""
    reservation = _lock_active(db, reservation_id)
    if reservation.approval_status != ApprovalStatus.PENDING:
        raise Conflict("pricing.no_pending_approval")
    if reservation.agent_id == approver_id:
        raise Conflict("pricing.self_approval")  # four-eyes principle
    reservation.approval_status = ApprovalStatus.APPROVED if approve else ApprovalStatus.REJECTED
    reservation.approved_by = approver_id
    reservation.approved_at = datetime.now(UTC)
    reservation.approval_note = (note or "").strip() or None
    audit.record(
        db,
        "discount_approved" if approve else "discount_rejected",
        reservation,
        after={"discount_pct": str(reservation.discount_pct)},
        reason=reservation.approval_note,
    )
    db.commit()
    return reservation


def planned_schedule(db: Session, reservation_id: uuid.UUID) -> list[ReservationInstallment]:
    return list(
        db.scalars(
            select(ReservationInstallment)
            .where(ReservationInstallment.reservation_id == reservation_id)
            .order_by(ReservationInstallment.seq)
        )
    )


def release_reservation(
    db: Session,
    *,
    reservation_id: uuid.UUID,
    reason: str,
    status: ReservationStatus = ReservationStatus.RELEASED,
    now: datetime | None = None,
) -> Reservation:
    if not reason or not reason.strip():
        raise DomainError("validation.reason_required", 422)
    reservation = db.scalar(
        select(Reservation).where(Reservation.id == reservation_id).with_for_update()
    )
    if reservation is None:
        raise NotFound("reservation.not_found")
    if reservation.status != ReservationStatus.ACTIVE:
        raise Conflict("reservation.not_active")
    unit = _lock_unit(db, reservation.unit_id)

    reservation.status = status
    reservation.closed_at = now or datetime.now(UTC)
    reservation.close_reason = reason.strip()
    if unit.status == UnitStatus.RESERVED:
        unit.status = UnitStatus.AVAILABLE
    db.info["audit_reason"] = reason.strip()
    audit.record(db, status.value.lower(), unit, after={"reservation_id": str(reservation.id)})
    db.commit()
    db.info.pop("audit_reason", None)
    return reservation


MAX_RESERVATION_DAYS = 90


def extend_reservation(
    db: Session, *, reservation_id: uuid.UUID, days: int, reason: str
) -> Reservation:
    """Push the expiry date forward; total length is capped and the reason is audited."""
    if not reason or not reason.strip():
        raise DomainError("validation.reason_required", 422)
    reservation = db.scalar(
        select(Reservation).where(Reservation.id == reservation_id).with_for_update()
    )
    if reservation is None:
        raise NotFound("reservation.not_found")
    if reservation.status != ReservationStatus.ACTIVE:
        raise Conflict("reservation.not_active")
    new_expiry = reservation.expires_at + timedelta(days=days)
    if new_expiry - reservation.reserved_at > timedelta(days=MAX_RESERVATION_DAYS):
        raise Conflict("reservation.extend_limit")
    db.info["audit_reason"] = reason.strip()
    reservation.expires_at = new_expiry
    db.commit()
    db.info.pop("audit_reason", None)
    return reservation


def expire_due_reservations(db: Session, now: datetime | None = None) -> int:
    """Scheduled job (R11): release every ACTIVE reservation past its expiry date."""
    now = now or datetime.now(UTC)
    due = db.scalars(
        select(Reservation.id).where(
            Reservation.status == ReservationStatus.ACTIVE, Reservation.expires_at <= now
        )
    ).all()
    for rid in due:
        release_reservation(
            db, reservation_id=rid, reason="expired", status=ReservationStatus.EXPIRED, now=now
        )
    return len(due)
