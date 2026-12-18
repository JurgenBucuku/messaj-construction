"""Clearing / compensation agreements (FR-025).

Workflow: DRAFT -> PENDING_APPROVAL -> ACTIVE -> PARTIALLY_SETTLED -> FULLY_SETTLED,
plus controlled cancellation (only while nothing has been settled).

Inventory protection is the same as for sales: each unit row is locked FOR UPDATE, must be
AVAILABLE, and the partial unique index + allocation trigger reject any conflicting
reservation, sale or second clearing allocation. Units are allocated from the DRAFT stage,
so nobody can sell them while the agreement is being negotiated.

Settlement:
  compensation_settled  = verified works/goods/services (COMPENSATION rows - reversals)
  difference_settled    = cash/bank payments of the remaining difference
FULLY_SETTLED only when compensation_settled >= compensation_value AND
difference_settled >= |difference|. Compensation is never a cash/bank collection.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import audit
from app.core.errors import Conflict, DomainError, NotFound
from app.models.catalog import Building, Unit, UnitStatus
from app.models.clearing import (
    ClearingAgreement,
    ClearingItem,
    ClearingItemCategory,
    ClearingSettlement,
    ClearingStatus,
    ClearingUnit,
    SettlementKind,
)
from app.models.sales import SettlementMethod
from app.modules.common import money

OPEN = (ClearingStatus.ACTIVE, ClearingStatus.PARTIALLY_SETTLED)


@dataclass(frozen=True)
class UnitSpec:
    unit_id: uuid.UUID
    agreed_value: Decimal


@dataclass(frozen=True)
class ItemSpec:
    category: ClearingItemCategory
    description: str
    agreed_value: Decimal


@dataclass(frozen=True)
class Totals:
    property_value: Decimal
    compensation_value: Decimal
    difference: Decimal  # > 0 partner owes Messaj Construction, < 0 Messaj Construction owes partner
    compensation_settled: Decimal
    difference_settled: Decimal
    compensation_remaining: Decimal
    difference_remaining: Decimal


def totals(db: Session, agreement_id: uuid.UUID) -> Totals:
    prop = db.scalar(
        select(func.coalesce(func.sum(ClearingUnit.agreed_value), 0)).where(
            ClearingUnit.agreement_id == agreement_id
        )
    )
    comp = db.scalar(
        select(func.coalesce(func.sum(ClearingItem.agreed_value), 0)).where(
            ClearingItem.agreement_id == agreement_id
        )
    )
    settled = {
        SettlementKind.COMPENSATION: Decimal(0),
        SettlementKind.DIFFERENCE_PAYMENT: Decimal(0),
    }
    rows = list(
        db.scalars(
            select(ClearingSettlement).where(ClearingSettlement.agreement_id == agreement_id)
        )
    )
    by_id = {r.id: r for r in rows}
    for r in rows:
        if r.kind == SettlementKind.REVERSAL:
            original = by_id.get(r.reverses_id) if r.reverses_id else None
            if original is not None:
                settled[original.kind] -= r.amount
        else:
            settled[r.kind] += r.amount
    prop_d, comp_d = Decimal(prop or 0), Decimal(comp or 0)
    diff = prop_d - comp_d
    cs, ds = settled[SettlementKind.COMPENSATION], settled[SettlementKind.DIFFERENCE_PAYMENT]
    return Totals(
        property_value=prop_d,
        compensation_value=comp_d,
        difference=diff,
        compensation_settled=cs,
        difference_settled=ds,
        compensation_remaining=max(comp_d - cs, Decimal(0)),
        difference_remaining=max(abs(diff) - ds, Decimal(0)),
    )


def _lock(db: Session, agreement_id: uuid.UUID) -> ClearingAgreement:
    a = db.scalar(
        select(ClearingAgreement).where(ClearingAgreement.id == agreement_id).with_for_update()
    )
    if a is None:
        raise NotFound("clearing.not_found")
    return a


def _next_number(db: Session, year: int) -> str:
    prefix = f"CLR-{year}-"
    count = db.scalar(select(func.count()).where(ClearingAgreement.number.like(f"{prefix}%")))
    return f"{prefix}{(count or 0) + 1:04d}"


def create_agreement(
    db: Session,
    *,
    company_id: uuid.UUID,
    created_by: uuid.UUID | None,
    partner_name: str,
    partner_tax_id: str | None,
    customer_id: uuid.UUID | None,
    project_id: uuid.UUID,
    building_id: uuid.UUID | None,
    agreement_date: date,
    expected_completion: date | None,
    difference_settlement_method: SettlementMethod | None,
    units: list[UnitSpec],
    items: list[ItemSpec],
) -> ClearingAgreement:
    if not partner_name.strip():
        raise DomainError("clearing.invalid", 422)
    if not units or not items:
        raise DomainError("clearing.units_and_items_required", 422)
    if len({u.unit_id for u in units}) != len(units):
        raise DomainError("clearing.duplicate_unit", 422)
    if any(money(u.agreed_value) <= 0 for u in units) or any(
        money(i.agreed_value) <= 0 for i in items
    ):
        raise DomainError("schedule.negative", 422)
    agreement = ClearingAgreement(
        company_id=company_id,
        number=_next_number(db, agreement_date.year),
        partner_name=partner_name.strip(),
        partner_tax_id=(partner_tax_id or "").strip() or None,
        customer_id=customer_id,
        project_id=project_id,
        building_id=building_id,
        status=ClearingStatus.DRAFT,
        agreement_date=agreement_date,
        expected_completion=expected_completion,
        difference_settlement_method=difference_settlement_method,
        created_by=created_by,
    )
    db.add(agreement)
    db.flush()
    # Lock in a stable order so two agreements competing for units cannot deadlock.
    for spec in sorted(units, key=lambda u: str(u.unit_id)):
        unit = db.scalar(select(Unit).where(Unit.id == spec.unit_id).with_for_update())
        if unit is None:
            db.rollback()
            raise NotFound("unit.not_found")
        project_of_unit = db.scalar(
            select(Building.project_id).where(Building.id == unit.building_id)
        )
        if project_of_unit != project_id:
            db.rollback()
            raise DomainError("clearing.unit_other_project", 422)
        if unit.status != UnitStatus.AVAILABLE or unit.is_archived:
            db.rollback()
            raise Conflict("clearing.unit_not_available")
        unit.status = UnitStatus.CLEARING
        db.add(
            ClearingUnit(
                agreement_id=agreement.id, unit_id=unit.id, agreed_value=money(spec.agreed_value)
            )
        )
        audit.record(db, "clearing_allocate", unit, after={"agreement_id": str(agreement.id)})
    db.add_all(
        ClearingItem(
            agreement_id=agreement.id,
            category=i.category,
            description=i.description.strip()[:300],
            agreed_value=money(i.agreed_value),
        )
        for i in items
    )
    try:
        db.flush()
    except IntegrityError as exc:  # unique index / allocation trigger: someone was faster
        db.rollback()
        raise Conflict("clearing.unit_not_available") from exc
    db.commit()
    return agreement


def submit(db: Session, *, agreement_id: uuid.UUID) -> ClearingAgreement:
    a = _lock(db, agreement_id)
    if a.status != ClearingStatus.DRAFT:
        raise Conflict("clearing.invalid_transition")
    a.status = ClearingStatus.PENDING_APPROVAL
    db.commit()
    return a


def decide(
    db: Session, *, agreement_id: uuid.UUID, approver_id: uuid.UUID, approve: bool, note: str | None
) -> ClearingAgreement:
    a = _lock(db, agreement_id)
    if a.status != ClearingStatus.PENDING_APPROVAL:
        raise Conflict("clearing.invalid_transition")
    if a.created_by == approver_id:
        raise Conflict("clearing.self_approval")
    db.info["audit_reason"] = (note or "").strip() or None
    if approve:
        a.status = ClearingStatus.ACTIVE
        a.approved_by, a.approved_at = approver_id, datetime.now(UTC)
    else:
        a.status = ClearingStatus.DRAFT  # back to the author for changes
    db.commit()
    db.info.pop("audit_reason", None)
    return a


def cancel(db: Session, *, agreement_id: uuid.UUID, reason: str) -> ClearingAgreement:
    """Controlled cancellation: allowed only while nothing is settled; units return to stock."""
    if not reason or len(reason.strip()) < 3:
        raise DomainError("validation.reason_required", 422)
    a = _lock(db, agreement_id)
    if a.status in (ClearingStatus.CANCELLED, ClearingStatus.FULLY_SETTLED):
        raise Conflict("clearing.invalid_transition")
    t = totals(db, a.id)
    if t.compensation_settled > 0 or t.difference_settled > 0:
        raise Conflict("clearing.has_settlements")
    now = datetime.now(UTC)
    db.info["audit_reason"] = reason.strip()
    for cu in db.scalars(
        select(ClearingUnit).where(
            ClearingUnit.agreement_id == a.id, ClearingUnit.released_at.is_(None)
        )
    ):
        unit = db.scalar(select(Unit).where(Unit.id == cu.unit_id).with_for_update())
        cu.released_at = now
        if unit is not None and unit.status == UnitStatus.CLEARING:
            unit.status = UnitStatus.AVAILABLE
            audit.record(db, "clearing_release", unit, after={"agreement_id": str(a.id)})
    a.status = ClearingStatus.CANCELLED
    a.cancelled_at = now
    a.cancel_reason = reason.strip()
    db.commit()
    db.info.pop("audit_reason", None)
    return a


def _derive_status(db: Session, a: ClearingAgreement) -> None:
    t = totals(db, a.id)
    if t.compensation_remaining == 0 and t.difference_remaining == 0:
        a.status = ClearingStatus.FULLY_SETTLED
    elif t.compensation_settled > 0 or t.difference_settled > 0:
        a.status = ClearingStatus.PARTIALLY_SETTLED
    else:
        a.status = ClearingStatus.ACTIVE


def record_settlement(
    db: Session,
    *,
    agreement_id: uuid.UUID,
    kind: SettlementKind,
    amount: Decimal,
    settled_on: date,
    idempotency_key: str,
    recorded_by: uuid.UUID | None,
    item_id: uuid.UUID | None = None,
    method: str | None = None,
    reference: str | None = None,
    note: str | None = None,
) -> ClearingSettlement:
    existing = db.scalar(
        select(ClearingSettlement).where(ClearingSettlement.idempotency_key == idempotency_key)
    )
    if existing is not None:
        return existing
    if kind == SettlementKind.REVERSAL:
        raise DomainError("clearing.invalid", 422)
    a = _lock(db, agreement_id)
    if a.status not in OPEN:
        raise Conflict("clearing.not_active")
    amount = money(amount)
    if amount <= 0:
        raise DomainError("schedule.negative", 422)
    t = totals(db, a.id)
    if kind == SettlementKind.COMPENSATION:
        if amount > t.compensation_remaining:
            raise Conflict("clearing.exceeds_remaining")
        if (
            item_id is not None
            and db.scalar(
                select(ClearingItem.id).where(
                    ClearingItem.id == item_id, ClearingItem.agreement_id == a.id
                )
            )
            is None
        ):
            raise NotFound("clearing.item_not_found")
        method = None
    else:
        if method not in ("CASH", "BANK"):
            raise DomainError("clearing.method_required", 422)
        if amount > t.difference_remaining:
            raise Conflict("clearing.exceeds_remaining")
    row = ClearingSettlement(
        agreement_id=a.id,
        item_id=item_id,
        kind=kind,
        amount=amount,
        method=method,
        settled_on=settled_on,
        reference=(reference or "").strip() or None,
        note=(note or "").strip() or None,
        recorded_by=recorded_by,
        idempotency_key=idempotency_key,
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        winner = db.scalar(
            select(ClearingSettlement).where(ClearingSettlement.idempotency_key == idempotency_key)
        )
        if winner is None:
            raise
        return winner
    _derive_status(db, a)
    db.commit()
    return row


def reverse_settlement(
    db: Session, *, settlement_id: uuid.UUID, reason: str, recorded_by: uuid.UUID | None
) -> ClearingSettlement:
    if not reason or len(reason.strip()) < 3:
        raise DomainError("validation.reason_required", 422)
    original = db.scalar(
        select(ClearingSettlement).where(ClearingSettlement.id == settlement_id).with_for_update()
    )
    if original is None:
        raise NotFound("clearing.settlement_not_found")
    if original.kind == SettlementKind.REVERSAL or db.scalar(
        select(ClearingSettlement.id).where(ClearingSettlement.reverses_id == original.id)
    ):
        raise Conflict("receipt.already_reversed")
    a = _lock(db, original.agreement_id)
    db.info["audit_reason"] = reason.strip()
    rev = ClearingSettlement(
        agreement_id=a.id,
        item_id=original.item_id,
        kind=SettlementKind.REVERSAL,
        reverses_id=original.id,
        amount=original.amount,
        method=original.method,
        settled_on=datetime.now(UTC).date(),
        note=reason.strip(),
        recorded_by=recorded_by,
        idempotency_key=f"reversal:{original.id}",
    )
    db.add(rev)
    db.flush()
    if a.status in (ClearingStatus.PARTIALLY_SETTLED, ClearingStatus.FULLY_SETTLED):
        _derive_status(db, a)
    db.commit()
    db.info.pop("audit_reason", None)
    return rev
