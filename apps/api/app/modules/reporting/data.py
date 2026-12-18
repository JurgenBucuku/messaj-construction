"""Shared, consistent datasets for dashboards, the Reports Center and customer statements.

Every figure is derived here from the same rules, so the dashboard, a report preview, its
XLSX/PDF export and a customer statement can never disagree:

* Contracted sales value: Sale.final_price of sales not CANCELLED/REVOKED - counted once
  per commercial agreement, regardless of how many contracts (promise, final, amendments).
* Actual collections: receipts (PAYMENT - REVERSAL), CASH or BANK only.
* Clearing compensation: clearing settlements and settled CLEARING installments - never
  mixed into cash/bank collections.
* Expected collections: unpaid balance of each live installment after FIFO allocation of
  net receipts, by its planned method and due date (no double counting of partials).
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.models.catalog import Building, Entrance, Floor, Project, Unit, UnitStatus
from app.models.clearing import (
    ClearingAgreement,
    ClearingSettlement,
    ClearingStatus,
    SettlementKind,
)
from app.models.sales import (
    Installment,
    InstallmentStatus,
    PaymentMethod,
    Receipt,
    ReceiptKind,
    Sale,
    SaleStatus,
)
from app.modules.sales.service import allocate

LIVE_SALE = (SaleStatus.DRAFT, SaleStatus.CONTRACTED, SaleStatus.COMPLETED)

# Inventory lifecycle: one definition used everywhere (section 5 of the v8 scope).
AVAILABLE = frozenset({UnitStatus.AVAILABLE})  # can be reserved right now
UNSOLD = frozenset({UnitStatus.AVAILABLE, UnitStatus.RESERVED, UnitStatus.BLOCKED})
COMMITTED = frozenset({UnitStatus.CONTRACTED, UnitStatus.SOLD, UnitStatus.CLEARING})


def unit_index(
    db: Session,
    project_id: uuid.UUID | None = None,
    *,
    authorized_projects: set[uuid.UUID] | None = None,
    authorized_units: set[uuid.UUID] | None = None,
) -> dict[uuid.UUID, dict[str, Any]]:
    query = (
        select(Unit, Building, Project, Floor.level, Entrance.code)
        .join(Building, Building.id == Unit.building_id)
        .join(Project, Project.id == Building.project_id)
        .join(Floor, Floor.id == Unit.floor_id)
        .outerjoin(Entrance, Entrance.id == Unit.entrance_id)
    )
    if project_id is not None:
        query = query.where(Project.id == project_id)
    if authorized_projects is not None:
        query = query.where(Project.id.in_(authorized_projects))
    if authorized_units is not None:
        query = query.where(Unit.id.in_(authorized_units))
    rows = db.execute(query).all()
    return {
        u.id: {
            "unit": u,
            "unit_code": u.code,
            "unit_type": u.unit_type.value,
            "typology": u.typology,
            "status": u.status.value,
            "net_area": u.net_area,
            "gross_area": u.gross_area,
            "billable_area": u.billable_area,
            "list_price": u.list_price,
            "currency": u.currency,
            "floor": level,
            "entrance": ecode,
            "building_id": b.id,
            "building_code": b.code,
            "project_id": p.id,
            "project_code": p.code,
            "project_name": p.name,
        }
        for u, b, p, level, ecode in rows
    }


@dataclass
class InstallmentLine:
    id: uuid.UUID
    sale_id: uuid.UUID
    seq: int
    due_date: date
    amount: Decimal
    paid: Decimal
    balance: Decimal
    method: PaymentMethod
    status: InstallmentStatus
    customer_id: uuid.UUID
    unit_id: uuid.UUID
    description: str | None


@dataclass
class Ledger:
    sales: dict[uuid.UUID, Sale] = field(default_factory=dict)
    installments: list[InstallmentLine] = field(default_factory=list)
    receipts: list[Receipt] = field(default_factory=list)
    net_by_sale: dict[uuid.UUID, Decimal] = field(default_factory=dict)


def ledger(
    db: Session,
    *,
    include_closed_receipts: bool = True,
    unit_ids: set[uuid.UUID] | None = None,
    customer_id: uuid.UUID | None = None,
    sale_ids: set[uuid.UUID] | None = None,
) -> Ledger:
    """All sales, their installment balances (live sales only) and every receipt."""
    out = Ledger()
    query = select(Sale)
    if unit_ids is not None:
        query = query.where(Sale.unit_id.in_(unit_ids))
    if customer_id is not None:
        query = query.where(Sale.customer_id == customer_id)
    if sale_ids is not None:
        query = query.where(Sale.id.in_(sale_ids))
    out.sales = {s.id: s for s in db.scalars(query)}
    out.receipts = list(db.scalars(select(Receipt).where(Receipt.sale_id.in_(list(out.sales)))))
    net: dict[uuid.UUID, Decimal] = defaultdict(Decimal)
    for r in out.receipts:
        net[r.sale_id] += r.amount if r.kind == ReceiptKind.PAYMENT else -r.amount
    out.net_by_sale = dict(net)
    by_sale: dict[uuid.UUID, list[Installment]] = defaultdict(list)
    live_ids = [s.id for s in out.sales.values() if s.status in LIVE_SALE]
    for i in db.scalars(select(Installment).where(Installment.sale_id.in_(live_ids))):
        if i.status != InstallmentStatus.CANCELLED:
            by_sale[i.sale_id].append(i)
    for sale_id, items in by_sale.items():
        sale = out.sales[sale_id]
        paid = allocate(items, net.get(sale_id, Decimal(0)))
        for i in sorted(items, key=lambda x: x.seq):
            out.installments.append(
                InstallmentLine(
                    id=i.id,
                    sale_id=sale_id,
                    seq=i.seq,
                    due_date=i.due_date,
                    amount=i.amount,
                    paid=paid[i.id],
                    balance=i.amount - paid[i.id],
                    method=i.planned_method,
                    status=i.status,
                    customer_id=sale.customer_id,
                    unit_id=sale.unit_id,
                    description=i.description,
                )
            )
    return out


def receipt_amount(r: Receipt) -> Decimal:
    return r.amount if r.kind == ReceiptKind.PAYMENT else -r.amount


def clearing_settled(db: Session) -> dict[uuid.UUID, Decimal]:
    """agreement id -> net compensation settled (COMPENSATION - its reversals)."""
    rows = list(db.scalars(select(ClearingSettlement)))
    by_id = {r.id: r for r in rows}
    out: dict[uuid.UUID, Decimal] = defaultdict(Decimal)
    for r in rows:
        if r.kind == SettlementKind.COMPENSATION:
            out[r.agreement_id] += r.amount
        elif r.kind == SettlementKind.REVERSAL and r.reverses_id in by_id:
            if by_id[r.reverses_id].kind == SettlementKind.COMPENSATION:
                out[r.agreement_id] -= r.amount
    return dict(out)


def active_clearing(
    db: Session,
    project_ids: set[uuid.UUID] | None = None,
) -> list[ClearingAgreement]:
    query = select(ClearingAgreement).where(ClearingAgreement.status != ClearingStatus.CANCELLED)
    if project_ids is not None:
        query = query.where(ClearingAgreement.project_id.in_(project_ids))
    return list(db.scalars(query))


def ensure_single_currency(currencies: Iterable[str]) -> None:
    if len(set(currencies)) > 1:
        raise DomainError("report.mixed_currency", 422)
