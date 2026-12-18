"""R04/R05/R06/R10: sale creation, contract signing, payments, reversals (needs PostgreSQL)."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, DomainError
from app.models import Installment, Receipt, Reservation, Unit
from app.models.catalog import UnitStatus
from app.models.sales import (
    InstallmentStatus,
    PaymentMethod,
    ReceiptKind,
    ReservationStatus,
    SaleStatus,
)
from app.modules.collections.service import run_reminders
from app.modules.inventory.service import reserve_unit
from app.modules.sales import service
from tests.factories import make_world

pytestmark = pytest.mark.db

PLAN = service.PlanSpec(
    down_payment=Decimal("30000"),
    installments=3,
    first_due=date(2026, 1, 31),
    interval_months=1,
    method=PaymentMethod.BANK,
)


def test_schedule_absorbs_rounding_and_clamps_month_end() -> None:
    schedule = service.build_schedule(Decimal("100000"), PLAN)
    assert [a for _, a in schedule] == [
        Decimal("30000.00"),
        Decimal("23333.33"),
        Decimal("23333.33"),
        Decimal("23333.34"),
    ]
    assert sum(a for _, a in schedule) == Decimal("100000.00")
    assert [d for d, _ in schedule][1] == date(2026, 2, 28)


def test_invalid_plan_is_rejected() -> None:
    bad = service.PlanSpec(Decimal("10"), 0, date(2026, 1, 1), 1, PaymentMethod.CASH)
    with pytest.raises(DomainError):
        service.build_schedule(Decimal("100"), bad)


def _sale(db: Session, w: dict) -> object:
    return service.create_sale(
        db,
        unit_id=w["unit"].id,
        customer_id=w["customers"][0].id,
        final_price=Decimal("100000"),
        plan=PLAN,
        agent_id=None,
    )


def test_sale_locks_unit_and_second_sale_conflicts(db: Session) -> None:
    w = make_world(db)
    sale = _sale(db, w)
    assert db.get(Unit, w["unit"].id).status == UnitStatus.CONTRACTED
    assert len(db.scalars(select(Installment).where(Installment.sale_id == sale.id)).all()) == 4
    with pytest.raises(Conflict):
        _sale(db, w)


def test_reserved_unit_only_sold_to_reservation_holder(db: Session) -> None:
    w = make_world(db)
    a, b = w["customers"]
    res = reserve_unit(db, unit_id=w["unit"].id, customer_id=a.id, agent_id=None)
    with pytest.raises(Conflict):
        service.create_sale(
            db,
            unit_id=w["unit"].id,
            customer_id=b.id,
            final_price=Decimal("1"),
            plan=PLAN,
            agent_id=None,
        )
    sale = service.create_sale(
        db,
        unit_id=w["unit"].id,
        customer_id=a.id,
        final_price=Decimal("100000"),
        plan=PLAN,
        agent_id=None,
    )
    assert sale.reservation_id == res.id
    assert db.get(Reservation, res.id).status == ReservationStatus.CONVERTED


def _pay(db: Session, sale_id: object, amount: str, key: str) -> Receipt:
    return service.record_payment(
        db,
        sale_id=sale_id,
        amount=Decimal(amount),
        method=PaymentMethod.CASH,
        received_on=date(2026, 2, 1),
        idempotency_key=key,
        recorded_by=None,
    )


def test_payment_is_idempotent_and_allocated_fifo(db: Session) -> None:
    w = make_world(db)
    sale = _sale(db, w)
    first = _pay(db, sale.id, "40000", "key-00000001")
    again = _pay(db, sale.id, "40000", "key-00000001")  # retry / double click
    assert first.id == again.id
    assert len(db.scalars(select(Receipt)).all()) == 1
    statuses = [
        i.status
        for i in db.scalars(
            select(Installment).where(Installment.sale_id == sale.id).order_by(Installment.seq)
        )
    ]
    assert statuses == [
        InstallmentStatus.PAID,
        InstallmentStatus.PARTIAL,
        InstallmentStatus.PENDING,
        InstallmentStatus.PENDING,
    ]


def test_overpayment_rejected(db: Session) -> None:
    w = make_world(db)
    sale = _sale(db, w)
    with pytest.raises(Conflict):
        _pay(db, sale.id, "100000.01", "key-00000002")


def test_bank_payment_requires_reference(db: Session) -> None:
    w = make_world(db)
    sale = _sale(db, w)
    with pytest.raises(DomainError):
        service.record_payment(
            db,
            sale_id=sale.id,
            amount=Decimal("10"),
            method=PaymentMethod.BANK,
            received_on=date(2026, 2, 1),
            idempotency_key="key-00000003",
            recorded_by=None,
        )


def test_full_payment_completes_signed_sale_and_reversal_reopens_it(db: Session) -> None:
    w = make_world(db)
    sale = _sale(db, w)
    contract = service.generate_contract(db, sale_id=sale.id, locale="sq")
    service.sign_contract(db, contract_id=contract.id)
    receipt = _pay(db, sale.id, "100000", "key-00000004")
    db.refresh(sale)
    assert sale.status == SaleStatus.COMPLETED
    assert db.get(Unit, w["unit"].id).status == UnitStatus.SOLD

    reversal = service.reverse_receipt(
        db, receipt_id=receipt.id, reason="wrong amount", recorded_by=None
    )
    assert reversal.kind == ReceiptKind.REVERSAL
    db.refresh(sale)
    assert sale.status == SaleStatus.CONTRACTED
    assert db.get(Unit, w["unit"].id).status == UnitStatus.CONTRACTED
    with pytest.raises(Conflict):
        service.reverse_receipt(db, receipt_id=receipt.id, reason="again", recorded_by=None)


def test_cancel_sale_frees_unit(db: Session) -> None:
    w = make_world(db)
    sale = _sale(db, w)
    service.cancel_sale(db, sale_id=sale.id, reason="customer withdrew")
    assert db.get(Unit, w["unit"].id).status == UnitStatus.AVAILABLE
    assert all(
        i.status == InstallmentStatus.CANCELLED
        for i in db.scalars(select(Installment).where(Installment.sale_id == sale.id))
    )


def test_reminders_are_deduplicated(db: Session) -> None:
    w = make_world(db)
    _sale(db, w)
    first = run_reminders(db, today=date(2026, 3, 15))
    second = run_reminders(db, today=date(2026, 3, 15))
    assert first["overdue"] == 2  # Jan 31 + Feb 28 are past due
    assert second["overdue"] == 0 and second["monthly"] == 0
