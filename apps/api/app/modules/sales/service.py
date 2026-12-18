"""Sales, contracts, installment plans and collections (R04, R05, R06, R10).

Rules:
  * A unit is sold at most once: unit row lock + status check + partial unique index.
  * A RESERVED unit can only be sold to the customer who holds the active reservation;
    the reservation is then CONVERTED in the same transaction.
  * Money is Decimal, rounded to cents; the last installment absorbs rounding.
  * Receipts are immutable. A correction is a REVERSAL row; installment statuses are
    recomputed from the net collected amount (FIFO by installment sequence).
  * Every payment carries a client idempotency key, so a retry never posts twice.
"""

import calendar
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import audit
from app.core.config import get_settings
from app.core.errors import Conflict, DomainError, Forbidden, NotFound
from app.models.catalog import Unit, UnitStatus
from app.models.crm import Customer
from app.models.sales import (
    ApprovalStatus,
    Contract,
    ContractStatus,
    ContractType,
    Installment,
    InstallmentStatus,
    PaymentMethod,
    Receipt,
    ReceiptKind,
    Reservation,
    ReservationInstallment,
    ReservationStatus,
    Sale,
    SaleStatus,
    SettlementMethod,
)
from app.modules.common import customer_name, money
from app.modules.integrations.alpha.adapter import Capability
from app.modules.integrations.alpha.outbox import enqueue
from app.modules.sales.terms import MethodSplit, ScheduleItem, compute_terms, validate_schedule

OPEN_SALE = (SaleStatus.DRAFT, SaleStatus.CONTRACTED)


@dataclass(frozen=True)
class PlanSpec:
    down_payment: Decimal
    installments: int
    first_due: date
    interval_months: int
    method: PaymentMethod


def add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def build_schedule(total: Decimal, plan: PlanSpec) -> list[tuple[date, Decimal]]:
    total = money(total)
    down = money(plan.down_payment)
    if down < 0 or down > total or plan.installments < 0 or plan.interval_months < 1:
        raise DomainError("sale.invalid_plan", 422)
    if plan.installments == 0 and down != total:
        raise DomainError("sale.invalid_plan", 422)
    schedule: list[tuple[date, Decimal]] = []
    if down > 0:
        schedule.append((plan.first_due, down))
    rest = total - down
    n = plan.installments
    if n and rest > 0:
        each = money(rest / n)
        offset = 1 if down > 0 else 0
        for k in range(n):
            amount = each if k < n - 1 else rest - each * (n - 1)
            schedule.append(
                (add_months(plan.first_due, (k + offset) * plan.interval_months), amount)
            )
    if not schedule or any(a <= 0 for _, a in schedule):
        raise DomainError("sale.invalid_plan", 422)
    return schedule


# --------------------------------------------------------------------------- balances


def net_collected(db: Session, sale_id: uuid.UUID) -> Decimal:
    rows = db.execute(
        select(Receipt.kind, func.coalesce(func.sum(Receipt.amount), 0))
        .where(Receipt.sale_id == sale_id)
        .group_by(Receipt.kind)
    ).all()
    sums = {k: Decimal(v) for k, v in rows}
    return sums.get(ReceiptKind.PAYMENT, Decimal(0)) - sums.get(ReceiptKind.REVERSAL, Decimal(0))


def collectible(inst: Installment) -> bool:
    """Installments settled by cash/bank receipts (clearing ones are settled by compensation)."""
    return (
        inst.status != InstallmentStatus.CANCELLED and inst.planned_method != PaymentMethod.CLEARING
    )


def allocate(installments: list[Installment], net: Decimal) -> dict[uuid.UUID, Decimal]:
    """FIFO: how much of each collectible installment the net cash/bank collection covers.

    Clearing installments are reported as paid in full once marked PAID (compensation
    confirmed), never with money from receipts - so collections are never double-counted.
    """
    remaining = net
    paid: dict[uuid.UUID, Decimal] = {}
    for inst in sorted(installments, key=lambda i: i.seq):
        if inst.status == InstallmentStatus.CANCELLED:
            paid[inst.id] = Decimal(0)
            continue
        if inst.planned_method == PaymentMethod.CLEARING:
            paid[inst.id] = inst.amount if inst.status == InstallmentStatus.PAID else Decimal(0)
            continue
        covered = min(inst.amount, max(remaining, Decimal(0)))
        paid[inst.id] = covered
        remaining -= covered
    return paid


def active_installments(db: Session, sale_id: uuid.UUID) -> list[Installment]:
    return list(
        db.scalars(
            select(Installment).where(Installment.sale_id == sale_id).order_by(Installment.seq)
        )
    )


def recompute(db: Session, sale: Sale) -> None:
    """Derive installment statuses and sale completion from the receipts."""
    installments = active_installments(db, sale.id)
    net = net_collected(db, sale.id)
    paid = allocate(installments, net)
    total = Decimal(0)
    clearing_open = any(
        i.planned_method == PaymentMethod.CLEARING
        and i.status not in (InstallmentStatus.PAID, InstallmentStatus.CANCELLED)
        for i in installments
    )
    for inst in installments:
        if not collectible(inst):
            continue
        total += inst.amount
        p = paid[inst.id]
        new = (
            InstallmentStatus.PAID
            if p >= inst.amount
            else InstallmentStatus.PARTIAL
            if p > 0
            else InstallmentStatus.PENDING
        )
        if inst.status != new:
            inst.status = new
    unit = db.get(Unit, sale.unit_id)
    if (
        sale.status == SaleStatus.CONTRACTED
        and net >= total
        and not clearing_open
        and (total > 0 or installments)
    ):
        sale.status = SaleStatus.COMPLETED
        if unit is not None:
            unit.status = UnitStatus.SOLD
    elif sale.status == SaleStatus.COMPLETED and (net < total or clearing_open):
        sale.status = SaleStatus.CONTRACTED
        if unit is not None:
            unit.status = UnitStatus.CONTRACTED


def _lock_sale(db: Session, sale_id: uuid.UUID) -> Sale:
    sale = db.scalar(select(Sale).where(Sale.id == sale_id).with_for_update())
    if sale is None:
        raise NotFound("sale.not_found")
    return sale


# --------------------------------------------------------------------------- sales


def create_sale(
    db: Session,
    *,
    unit_id: uuid.UUID,
    customer_id: uuid.UUID,
    agent_id: uuid.UUID | None,
    final_price: Decimal | None = None,
    plan: PlanSpec | None = None,
    negotiated_price_per_m2: Decimal | None = None,
    settlement_method: SettlementMethod | None = None,
    schedule: list[ScheduleItem] | None = None,
    planned: MethodSplit | None = None,
    can_approve_discount: bool = True,
) -> Sale:
    """Create the commercial agreement for a unit.

    * If the unit carries an ACTIVE reservation with negotiated terms, those terms and the
      agreed schedule are transferred as-is (any price passed in is ignored).
    * Otherwise the price comes from `negotiated_price_per_m2` (preferred) or the legacy
      `final_price`, and the schedule from `schedule` or the legacy equal-installment `plan`.
    """
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise NotFound("customer.not_found")
    unit = db.scalar(select(Unit).where(Unit.id == unit_id).with_for_update())
    if unit is None:
        raise NotFound("unit.not_found")
    if unit.is_archived:
        raise Conflict("unit.not_available_for_sale")

    reservation: Reservation | None = None
    if unit.status == UnitStatus.RESERVED:
        reservation = db.scalar(
            select(Reservation)
            .where(Reservation.unit_id == unit.id, Reservation.status == ReservationStatus.ACTIVE)
            .with_for_update()
        )
        if reservation is None or reservation.customer_id != customer_id:
            raise Conflict("unit.not_available_for_sale")
    elif unit.status != UnitStatus.AVAILABLE:
        raise Conflict("unit.not_available_for_sale")

    items: list[ScheduleItem]
    split: MethodSplit
    method: SettlementMethod
    area = ppm2 = list_ppm2 = None
    if reservation is not None and reservation.agreement_total is not None:
        if reservation.approval_status in (ApprovalStatus.PENDING, ApprovalStatus.REJECTED):
            raise Conflict("pricing.approval_required")
        price = reservation.agreement_total
        area = reservation.contract_area
        ppm2 = reservation.negotiated_price_per_m2
        list_ppm2 = reservation.list_price_per_m2
        method = reservation.settlement_method or SettlementMethod.BANK
        items = [
            ScheduleItem(r.due_date, r.amount, r.planned_method, r.description)
            for r in db.scalars(
                select(ReservationInstallment)
                .where(ReservationInstallment.reservation_id == reservation.id)
                .order_by(ReservationInstallment.seq)
            )
        ]
        split = validate_schedule(price, items, method)
    else:
        if negotiated_price_per_m2 is not None:
            terms = compute_terms(
                contract_area=unit.billable_area,
                list_price=unit.list_price,
                negotiated_price_per_m2=negotiated_price_per_m2,
            )
            if terms.needs_approval and not can_approve_discount:
                raise Forbidden("pricing.approval_required")
            price = terms.agreement_total
            area, ppm2, list_ppm2 = (
                terms.contract_area,
                terms.negotiated_price_per_m2,
                terms.list_price_per_m2,
            )
        elif final_price is not None:
            price = money(final_price)
        else:
            raise DomainError("pricing.invalid", 422)
        if schedule:
            method = settlement_method or SettlementMethod.BANK
            items = list(schedule)
        elif plan is not None:
            method = SettlementMethod(plan.method.value)
            items = [ScheduleItem(d, a, plan.method) for d, a in build_schedule(price, plan)]
        else:
            raise DomainError("sale.invalid_plan", 422)
        split = validate_schedule(price, items, method, planned)

    sale = Sale(
        unit_id=unit.id,
        customer_id=customer_id,
        reservation_id=reservation.id if reservation else None,
        agent_id=agent_id,
        status=SaleStatus.DRAFT,
        list_price=unit.list_price or money(price),
        final_price=money(price),
        currency=unit.currency,
        contract_area=area,
        negotiated_price_per_m2=ppm2,
        list_price_per_m2=list_ppm2,
        settlement_method=method,
        planned_bank_amount=split.bank,
        planned_cash_amount=split.cash,
        planned_clearing_amount=split.clearing,
    )
    db.add(sale)
    if reservation is not None:
        reservation.status = ReservationStatus.CONVERTED
        reservation.closed_at = datetime.now(UTC)
        reservation.close_reason = "converted to sale"
    unit.status = UnitStatus.CONTRACTED
    try:
        db.flush()
    except IntegrityError as exc:  # uq_sales_open_unit: someone else sold it first
        db.rollback()
        raise Conflict("unit.not_available_for_sale") from exc
    db.add_all(
        Installment(
            sale_id=sale.id,
            seq=i,
            due_date=it.due_date,
            amount=money(it.amount),
            planned_method=it.method,
            description=it.description,
        )
        for i, it in enumerate(items, start=1)
    )
    audit.record(
        db,
        "sell",
        unit,
        after={
            "sale_id": str(sale.id),
            "price": str(sale.final_price),
            "negotiated_price_per_m2": str(ppm2 or ""),
            "reservation_id": str(reservation.id) if reservation else None,
        },
    )
    enqueue(
        db,
        operation=Capability.UPSERT_CUSTOMER,
        aggregate_type="customer",
        aggregate_id=customer.id,
        version=1,
        payload={"customer_id": str(customer.id), "name": customer_name(customer)},
    )
    db.commit()
    return sale


def convert_reservation(
    db: Session, *, reservation_id: uuid.UUID, agent_id: uuid.UUID | None
) -> Sale:
    """Reservation -> sale, carrying the negotiated terms and agreed schedule."""
    reservation = db.get(Reservation, reservation_id)
    if reservation is None:
        raise NotFound("reservation.not_found")
    if reservation.status != ReservationStatus.ACTIVE:
        raise Conflict("reservation.not_active")
    if reservation.agreement_total is None:
        raise Conflict("reservation.no_terms")
    return create_sale(
        db,
        unit_id=reservation.unit_id,
        customer_id=reservation.customer_id,
        agent_id=reservation.agent_id or agent_id,
    )


def settle_clearing_installment(
    db: Session, *, installment_id: uuid.UUID, reference: str, note: str | None
) -> Installment:
    """Confirm a CLEARING installment as compensated. Creates no cash/bank receipt."""
    if not reference.strip():
        raise DomainError("validation.reason_required", 422)
    inst = db.scalar(select(Installment).where(Installment.id == installment_id).with_for_update())
    if inst is None:
        raise NotFound("installment.not_found")
    if inst.planned_method != PaymentMethod.CLEARING or inst.status in (
        InstallmentStatus.PAID,
        InstallmentStatus.CANCELLED,
    ):
        raise Conflict("installment.not_clearing")
    sale = _lock_sale(db, inst.sale_id)
    if sale.status not in OPEN_SALE:
        raise Conflict("sale.invalid_state")
    db.info["audit_reason"] = f"clearing {reference.strip()} {note or ''}".strip()
    inst.status = InstallmentStatus.PAID
    db.flush()
    recompute(db, sale)
    db.commit()
    db.info.pop("audit_reason", None)
    return inst


def cancel_sale(db: Session, *, sale_id: uuid.UUID, reason: str) -> Sale:
    if not reason.strip():
        raise DomainError("validation.reason_required", 422)
    sale = _lock_sale(db, sale_id)
    if sale.status not in OPEN_SALE:
        raise Conflict("sale.invalid_state")
    if db.scalar(
        select(Contract.id).where(
            Contract.sale_id == sale.id,
            Contract.status.in_([ContractStatus.SIGNED, ContractStatus.FINALIZED]),
        )
    ):
        # A signed promise/final contract is undone only by an approved revocation.
        raise Conflict("sale.use_revocation")
    unit = db.scalar(select(Unit).where(Unit.id == sale.unit_id).with_for_update())
    db.info["audit_reason"] = reason.strip()
    sale.status = SaleStatus.CANCELLED
    sale.cancelled_at = datetime.now(UTC)
    sale.cancel_reason = reason.strip()
    for inst in active_installments(db, sale.id):
        if inst.status in (InstallmentStatus.PENDING, InstallmentStatus.PARTIAL):
            inst.status = InstallmentStatus.CANCELLED
    for c in db.scalars(select(Contract).where(Contract.sale_id == sale.id)):
        if c.status in (
            ContractStatus.DRAFT,
            ContractStatus.ISSUED,
            ContractStatus.PENDING_APPROVAL,
        ):
            c.status = ContractStatus.VOID
    if unit is not None:
        unit.status = UnitStatus.AVAILABLE
        audit.record(db, "cancel_sale", unit, after={"sale_id": str(sale.id)})
    db.commit()
    db.info.pop("audit_reason", None)
    return sale


# --------------------------------------------------------------------------- contracts
# Contract lifecycle lives in app/modules/sales/contracts.py; these names stay for callers.


def generate_contract(
    db: Session,
    *,
    sale_id: uuid.UUID,
    locale: str,
    template_code: str | None = None,
    contract_type: ContractType = ContractType.PROMISE,
) -> Contract:
    from app.modules.sales import contracts

    return contracts.generate(
        db, sale_id=sale_id, locale=locale, template_code=template_code, contract_type=contract_type
    )


def sign_contract(
    db: Session, *, contract_id: uuid.UUID, signed_on: date | None = None
) -> Contract:
    from app.modules.sales import contracts

    return contracts.sign(db, contract_id=contract_id, signed_on=signed_on)


# --------------------------------------------------------------------------- receipts


def record_payment(
    db: Session,
    *,
    sale_id: uuid.UUID,
    amount: Decimal,
    method: PaymentMethod,
    received_on: date,
    idempotency_key: str,
    recorded_by: uuid.UUID | None,
    installment_id: uuid.UUID | None = None,
    bank_reference: str | None = None,
    note: str | None = None,
) -> Receipt:
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:scope, 0))"),
        {"scope": f"receipt:{idempotency_key}"},
    )
    existing = db.scalar(select(Receipt).where(Receipt.idempotency_key == idempotency_key))
    if existing is not None:
        if (
            existing.kind != ReceiptKind.PAYMENT
            or existing.sale_id != sale_id
            or existing.installment_id != installment_id
            or existing.amount != money(amount)
            or existing.method != method
            or existing.received_on != received_on
            or existing.bank_reference != ((bank_reference or "").strip() or None)
        ):
            raise Conflict("payment.idempotency_conflict")
        return existing
    if method == PaymentMethod.CLEARING:
        # Compensation is never a collection: settle it through the clearing workflow.
        raise DomainError("payment.clearing_not_collection", 422)
    if method == PaymentMethod.BANK and not (bank_reference or "").strip():
        raise DomainError("payment.bank_reference_required", 422)
    cash_limit = get_settings().cash_max_per_receipt
    if method == PaymentMethod.CASH and cash_limit is not None and money(amount) > cash_limit:
        raise DomainError("payment.cash_limit", 422)
    sale = _lock_sale(db, sale_id)
    if sale.status not in OPEN_SALE:
        raise Conflict("sale.invalid_state")
    installments = active_installments(db, sale.id)
    if installment_id is not None and installment_id not in {i.id for i in installments}:
        raise NotFound("installment.not_found")
    # Only cash/bank installments can be paid by a receipt; no credit balance is supported.
    total = sum((i.amount for i in installments if collectible(i)), Decimal(0))
    amount = money(amount)
    if amount <= 0 or amount > total - net_collected(db, sale.id):
        raise Conflict("payment.exceeds_balance")
    receipt = Receipt(
        sale_id=sale.id,
        installment_id=installment_id,
        kind=ReceiptKind.PAYMENT,
        amount=amount,
        currency=sale.currency,
        method=method,
        received_on=received_on,
        bank_reference=(bank_reference or "").strip() or None,
        note=(note or "").strip() or None,
        recorded_by=recorded_by,
        idempotency_key=idempotency_key,
    )
    db.add(receipt)
    db.flush()
    recompute(db, sale)
    enqueue(
        db,
        operation=Capability.RECORD_COLLECTION,
        aggregate_type="receipt",
        aggregate_id=receipt.id,
        version=1,
        payload={
            "sale_id": str(sale.id),
            "amount": str(amount),
            "method": method.value,
            "received_on": received_on.isoformat(),
        },
    )
    db.commit()
    return receipt


def reverse_receipt(
    db: Session, *, receipt_id: uuid.UUID, reason: str, recorded_by: uuid.UUID | None
) -> Receipt:
    if not reason.strip():
        raise DomainError("validation.reason_required", 422)
    original = db.scalar(select(Receipt).where(Receipt.id == receipt_id).with_for_update())
    if original is None:
        raise NotFound("receipt.not_found")
    if original.kind != ReceiptKind.PAYMENT:
        raise Conflict("receipt.not_reversible")
    if db.scalar(select(Receipt.id).where(Receipt.reverses_receipt_id == original.id)):
        raise Conflict("receipt.already_reversed")
    sale = _lock_sale(db, original.sale_id)
    db.info["audit_reason"] = reason.strip()
    reversal = Receipt(
        sale_id=sale.id,
        installment_id=original.installment_id,
        kind=ReceiptKind.REVERSAL,
        reverses_receipt_id=original.id,
        amount=original.amount,
        currency=original.currency,
        method=original.method,
        received_on=datetime.now(UTC).date(),
        note=reason.strip(),
        recorded_by=recorded_by,
        idempotency_key=f"reversal:{original.id}",
    )
    db.add(reversal)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise Conflict("receipt.already_reversed") from exc
    recompute(db, sale)
    db.commit()
    db.info.pop("audit_reason", None)
    return reversal
