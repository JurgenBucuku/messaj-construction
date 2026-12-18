"""Sales & contracts API (R04, R05)."""

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.context import get_context
from app.core.errors import NotFound
from app.core.rbac import Permission, Role, has_permission
from app.core.security import require, require_unit
from app.models.catalog import Building, Unit
from app.models.crm import Customer
from app.models.identity import Company, User
from app.models.notes import NoteEntity
from app.models.sales import (
    Contract,
    ContractStatus,
    ContractType,
    Installment,
    InstallmentStatus,
    PaymentMethod,
    Receipt,
    ReceiptKind,
    Sale,
    SaleStatus,
    SettlementMethod,
)
from app.modules.access import contracts_access, require_customer, require_record, sales_access
from app.modules.common import Db, customer_name, customer_names, unit_context, user_names
from app.modules.notes.router import latest_notes
from app.modules.sales import contracts as contract_service
from app.modules.sales import service
from app.modules.sales.terms import MethodSplit, ScheduleItem

router = APIRouter(tags=["sales"])
CanRead = Annotated[User, Depends(require(Permission.SALES_READ, project_scoped=True))]


class PlanIn(BaseModel):
    down_payment: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    installments: int = Field(ge=0, le=120)
    first_due: date
    interval_months: int = Field(default=1, ge=1, le=12)
    method: PaymentMethod = PaymentMethod.BANK


class ScheduleItemIn(BaseModel):
    due_date: date
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    method: PaymentMethod
    description: str | None = Field(default=None, max_length=200)


class SplitIn(BaseModel):
    bank: Decimal = Field(default=Decimal(0), ge=0, max_digits=14, decimal_places=2)
    cash: Decimal = Field(default=Decimal(0), ge=0, max_digits=14, decimal_places=2)
    clearing: Decimal = Field(default=Decimal(0), ge=0, max_digits=14, decimal_places=2)


def to_items(rows: list[ScheduleItemIn] | None) -> list[ScheduleItem]:
    return [ScheduleItem(r.due_date, r.amount, r.method, r.description) for r in rows or []]


def to_split(split: SplitIn | None) -> MethodSplit | None:
    return MethodSplit(split.bank, split.cash, split.clearing) if split else None


class SaleIn(BaseModel):
    """Either negotiated_price_per_m2 (FR-014) or the legacy final_price; either an explicit
    schedule (FR-015) or the legacy equal-installment plan. Ignored when the unit carries a
    reservation with negotiated terms: those are transferred as agreed."""

    unit_id: uuid.UUID
    customer_id: uuid.UUID
    final_price: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    negotiated_price_per_m2: Decimal | None = Field(
        default=None, gt=0, max_digits=14, decimal_places=2
    )
    plan: PlanIn | None = None
    settlement_method: SettlementMethod | None = None
    schedule: list[ScheduleItemIn] | None = Field(default=None, max_length=240)
    planned_split: SplitIn | None = None


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class ContractIn(BaseModel):
    locale: str = Field(default="sq", pattern="^(sq|en)$")


class ContractTypeIn(BaseModel):
    locale: str = Field(default="sq", pattern="^(sq|en)$")
    contract_type: ContractType = ContractType.PROMISE


class SignIn(BaseModel):
    signed_on: date | None = None


class SaleRow(BaseModel):
    id: uuid.UUID
    reservation_id: uuid.UUID | None = None
    status: SaleStatus
    unit_id: uuid.UUID
    unit_code: str
    floor: int | None
    project_id: uuid.UUID
    project_code: str
    project_name: dict[str, Any]
    customer_id: uuid.UUID
    customer_name: str
    agent_name: str | None
    list_price: Decimal
    final_price: Decimal
    discount: Decimal
    currency: str
    collected: Decimal
    outstanding: Decimal
    overdue: Decimal
    next_due_date: date | None
    contract_status: ContractStatus | None
    contract_number: str | None
    contract_type: ContractType | None = None
    rep_number: str | None = None
    kol_number: str | None = None
    created_at: datetime
    signed_at: date | None
    contract_area: Decimal | None = None
    list_price_per_m2: Decimal | None = None
    negotiated_price_per_m2: Decimal | None = None
    settlement_method: SettlementMethod | None = None
    planned_bank_amount: Decimal | None = None
    planned_cash_amount: Decimal | None = None
    planned_clearing_amount: Decimal | None = None
    unit_released_at: datetime | None = None
    latest_note: str | None = None


class InstallmentOut(BaseModel):
    id: uuid.UUID
    seq: int
    due_date: date
    amount: Decimal
    paid: Decimal
    status: InstallmentStatus
    planned_method: PaymentMethod
    description: str | None = None
    days_overdue: int


class ReceiptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    sale_id: uuid.UUID
    installment_id: uuid.UUID | None
    kind: ReceiptKind
    reverses_receipt_id: uuid.UUID | None
    amount: Decimal
    currency: str
    method: PaymentMethod
    received_on: date
    bank_reference: str | None
    note: str | None
    created_at: datetime
    recorded_by_name: str | None = None
    reversed: bool = False


class ContractOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    sale_id: uuid.UUID | None
    clearing_agreement_id: uuid.UUID | None = None
    contract_type: ContractType = ContractType.PROMISE
    parent_contract_id: uuid.UUID | None = None
    number: str
    version: int
    template_code: str
    locale: str
    status: ContractStatus
    issued_at: datetime | None
    signed_at: datetime | None
    rep_number: str | None = None
    kol_number: str | None = None
    notarized_on: date | None = None
    notary_name: str | None = None
    reference_number: str | None = None
    contract_area: Decimal | None = None
    price_per_m2: Decimal | None = None
    total_amount: Decimal | None = None
    currency: str = "EUR"
    reason: str | None = None
    review: dict[str, Any] | None = None
    requested_by: uuid.UUID | None = None
    approved_by: uuid.UUID | None = None
    approved_at: datetime | None = None


class PartyOut(BaseModel):
    name: str
    id_number: str | None
    address: str | None
    email: str | None
    phone: str | None


class SaleDetail(SaleRow):
    cancel_reason: str | None
    customer: PartyOut
    seller: PartyOut
    unit: dict[str, Any]
    installments: list[InstallmentOut]
    receipts: list[ReceiptOut]
    contracts: list[ContractOut]


def _today() -> date:
    return datetime.now(UTC).date()


def build_rows(db: Session, sales: list[Sale]) -> list[SaleRow]:
    if not sales:
        return []
    ids = [s.id for s in sales]
    insts: dict[uuid.UUID, list[Installment]] = defaultdict(list)
    for i in db.scalars(select(Installment).where(Installment.sale_id.in_(ids))):
        insts[i.sale_id].append(i)
    net: dict[uuid.UUID, Decimal] = defaultdict(Decimal)
    for r in db.scalars(select(Receipt).where(Receipt.sale_id.in_(ids))):
        net[r.sale_id] += r.amount if r.kind == ReceiptKind.PAYMENT else -r.amount
    contracts: dict[uuid.UUID, Contract] = {}
    for c in db.scalars(
        select(Contract)
        .where(
            Contract.sale_id.in_(ids),
            Contract.contract_type.in_([ContractType.PROMISE, ContractType.FINAL]),
        )
        .order_by(Contract.version)
    ):
        assert c.sale_id is not None
        contracts[c.sale_id] = c  # latest promise/final version wins
    notes = latest_notes(db, NoteEntity.SALE, ids)
    ctx = unit_context(db, {s.unit_id for s in sales})
    customers = customer_names(db, {s.customer_id for s in sales})
    agents = user_names(db, {s.agent_id for s in sales})
    today = _today()
    rows: list[SaleRow] = []
    for s in sales:
        live = [i for i in insts[s.id] if i.status != InstallmentStatus.CANCELLED]
        closed = s.status in (SaleStatus.CANCELLED, SaleStatus.REVOKED)
        paid = service.allocate(live, net[s.id])
        total = sum((i.amount for i in live), Decimal(0))
        overdue = sum(
            (i.amount - paid[i.id] for i in live if i.due_date < today and paid[i.id] < i.amount),
            Decimal(0),
        )
        pending = sorted(i.due_date for i in live if paid[i.id] < i.amount)
        u = ctx[s.unit_id]
        cc = contracts.get(s.id)
        rows.append(
            SaleRow(
                id=s.id,
                reservation_id=s.reservation_id,
                status=s.status,
                unit_id=s.unit_id,
                unit_code=u["unit_code"],
                floor=u["floor"],
                project_id=u["project_id"],
                project_code=u["project_code"],
                project_name=u["project_name"],
                customer_id=s.customer_id,
                customer_name=customers.get(s.customer_id, ""),
                agent_name=agents.get(s.agent_id),
                list_price=s.list_price,
                final_price=s.final_price,
                discount=max(s.list_price - s.final_price, Decimal(0)),
                currency=s.currency,
                collected=net[s.id],
                outstanding=(
                    Decimal(0)
                    if closed
                    else max(total - sum(paid.values(), Decimal(0)), Decimal(0))
                ),
                overdue=Decimal(0) if closed else overdue,
                next_due_date=pending[0] if pending and not closed else None,
                contract_status=cc.status if cc else None,
                contract_number=cc.number if cc else None,
                contract_type=cc.contract_type if cc else None,
                rep_number=cc.rep_number if cc else None,
                kol_number=cc.kol_number if cc else None,
                created_at=s.created_at,
                signed_at=s.signed_at,
                contract_area=s.contract_area,
                list_price_per_m2=s.list_price_per_m2,
                negotiated_price_per_m2=s.negotiated_price_per_m2,
                settlement_method=s.settlement_method,
                planned_bank_amount=s.planned_bank_amount,
                planned_cash_amount=s.planned_cash_amount,
                planned_clearing_amount=s.planned_clearing_amount,
                unit_released_at=s.unit_released_at,
                latest_note=notes.get(s.id),
            )
        )
    return rows


@router.get("/sales", response_model=list[SaleRow])
def list_sales(
    db: Db,
    user: CanRead,
    status_filter: Annotated[list[SaleStatus] | None, Query()] = None,
    project_id: uuid.UUID | None = None,
    customer_id: uuid.UUID | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> list[SaleRow]:
    query = select(Sale).where(Sale.id.in_(sales_access(user))).order_by(Sale.created_at.desc())
    if status_filter:
        query = query.where(Sale.status.in_(status_filter))
    if customer_id:
        query = query.where(Sale.customer_id == customer_id)
    if project_id:
        query = (
            query.join(Unit, Unit.id == Sale.unit_id)
            .join(Building, Building.id == Unit.building_id)
            .where(Building.project_id == project_id)
        )
    rows = build_rows(db, list(db.scalars(query)))
    if q:
        needle = q.strip().lower()
        rows = [
            r
            for r in rows
            if needle in r.unit_code.lower()
            or needle in r.customer_name.lower()
            or needle in (r.contract_number or "").lower()
        ]
    return rows


def _detail(db: Session, sale: Sale) -> SaleDetail:
    row = build_rows(db, [sale])[0]
    installments = service.active_installments(db, sale.id)
    live = [i for i in installments if i.status != InstallmentStatus.CANCELLED]
    paid = service.allocate(live, service.net_collected(db, sale.id))
    today = _today()
    receipts = list(
        db.scalars(select(Receipt).where(Receipt.sale_id == sale.id).order_by(Receipt.created_at))
    )
    reversed_ids = {r.reverses_receipt_id for r in receipts if r.reverses_receipt_id}
    recorders = user_names(db, {r.recorded_by for r in receipts})
    customer = db.get(Customer, sale.customer_id)
    company = db.scalar(select(Company).limit(1))
    unit = db.get(Unit, sale.unit_id)
    return SaleDetail(
        **row.model_dump(),
        cancel_reason=sale.cancel_reason,
        customer=PartyOut(
            name=customer_name(customer),
            id_number=customer.id_number if customer else None,
            address=customer.address if customer else None,
            email=customer.email if customer else None,
            phone=customer.phone if customer else None,
        ),
        seller=PartyOut(
            name=company.name if company else "Messaj Construction",
            id_number=company.tax_id if company else None,
            address=None,
            email=None,
            phone=None,
        ),
        unit={
            "code": unit.code if unit else "",
            "typology": unit.typology if unit else None,
            "net_area": str(unit.net_area) if unit else None,
            "gross_area": str(unit.gross_area) if unit else None,
            "orientation": unit.orientation if unit else None,
            "unit_type": unit.unit_type if unit else None,
            "billable_area": str(unit.billable_area) if unit else None,
        },
        installments=[
            InstallmentOut(
                id=i.id,
                seq=i.seq,
                due_date=i.due_date,
                amount=i.amount,
                paid=paid.get(i.id, Decimal(0)),
                status=i.status,
                planned_method=i.planned_method,
                description=i.description,
                days_overdue=(
                    (today - i.due_date).days
                    if i.due_date < today
                    and i.status in (InstallmentStatus.PENDING, InstallmentStatus.PARTIAL)
                    else 0
                ),
            )
            for i in installments
        ],
        receipts=[
            ReceiptOut.model_validate(r).model_copy(
                update={
                    "recorded_by_name": recorders.get(r.recorded_by),
                    "reversed": r.id in reversed_ids,
                }
            )
            for r in receipts
        ],
        contracts=[
            ContractOut.model_validate(c)
            for c in db.scalars(
                select(Contract)
                .where(Contract.sale_id == sale.id)
                .order_by(Contract.version.desc())
            )
        ],
    )


@router.get("/sales/{sale_id}", response_model=SaleDetail)
def get_sale(sale_id: uuid.UUID, db: Db, user: CanRead) -> SaleDetail:
    require_record(db, sales_access(user), sale_id, "sale.not_found")
    sale = db.get(Sale, sale_id)
    if sale is None or (user.role == Role.SALES_AGENT and sale.agent_id != user.id):
        raise NotFound("sale.not_found")
    return _detail(db, sale)


@router.post("/sales", response_model=SaleDetail, status_code=status.HTTP_201_CREATED)
def create_sale(
    body: SaleIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.SALES_CREATE, project_scoped=True))],
) -> SaleDetail:
    require_unit(db, user, body.unit_id)
    require_customer(db, user, body.customer_id)
    sale = service.create_sale(
        db,
        unit_id=body.unit_id,
        customer_id=body.customer_id,
        final_price=body.final_price,
        negotiated_price_per_m2=body.negotiated_price_per_m2,
        plan=service.PlanSpec(**body.plan.model_dump()) if body.plan else None,
        settlement_method=body.settlement_method,
        schedule=to_items(body.schedule) or None,
        planned=to_split(body.planned_split),
        agent_id=user.id,
        can_approve_discount=has_permission(user.role, Permission.PRICING_APPROVE),
    )
    return _detail(db, sale)


@router.post("/sales/preview-plan", response_model=list[dict[str, Any]])
def preview_plan(
    body: SaleIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.SALES_CREATE, project_scoped=True))],
) -> list[dict[str, Any]]:
    """Dry-run of the legacy equal-installment schedule shown in the sale form."""
    require_unit(db, user, body.unit_id)
    require_customer(db, user, body.customer_id)
    if body.final_price is None or body.plan is None:
        from app.core.errors import DomainError

        raise DomainError("sale.invalid_plan", 422)
    schedule = service.build_schedule(body.final_price, service.PlanSpec(**body.plan.model_dump()))
    return [{"seq": i, "due_date": d, "amount": a} for i, (d, a) in enumerate(schedule, start=1)]


@router.post("/sales/{sale_id}/cancel", response_model=SaleDetail)
def cancel_sale(
    sale_id: uuid.UUID,
    body: ReasonIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.SALES_CANCEL, project_scoped=True))],
) -> SaleDetail:
    require_record(db, sales_access(user), sale_id, "sale.not_found")
    return _detail(db, service.cancel_sale(db, sale_id=sale_id, reason=body.reason))


@router.post("/sales/{sale_id}/contracts", response_model=ContractOut, status_code=201)
def generate_contract(
    sale_id: uuid.UUID,
    body: ContractTypeIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.CONTRACTS_GENERATE, project_scoped=True))],
) -> Contract:
    require_record(db, sales_access(user), sale_id, "sale.not_found")
    return service.generate_contract(
        db,
        sale_id=sale_id,
        locale=body.locale or get_context().locale,
        contract_type=body.contract_type,
    )


@router.post("/contracts/{contract_id}/sign", response_model=ContractOut)
def sign_contract(
    contract_id: uuid.UUID,
    body: SignIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.SALES_APPROVE, project_scoped=True))],
) -> Contract:
    require_record(db, contracts_access(user), contract_id, "contract.not_found")
    return service.sign_contract(db, contract_id=contract_id, signed_on=body.signed_on)


# --------------------------------------------------------------------------- contract lifecycle


class RegisterIn(BaseModel):
    rep_number: str | None = Field(default=None, max_length=32)
    kol_number: str | None = Field(default=None, max_length=32)
    notarized_on: date | None = None
    notary_name: str | None = Field(default=None, max_length=200)
    reference_number: str | None = Field(default=None, max_length=64)


class AmendmentIn(BaseModel):
    reason: str = Field(min_length=3, max_length=2000)
    locale: str | None = Field(default=None, pattern="^(sq|en)$")


class RevocationIn(BaseModel):
    reason: str = Field(min_length=5, max_length=2000)
    refund_amount: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)


class RevocationDecisionIn(BaseModel):
    approve: bool
    collections_reviewed: bool = False
    installments_reviewed: bool = False
    refund_reviewed: bool = False
    alpha_reviewed: bool = False
    note: str | None = Field(default=None, max_length=2000)


class ReleaseIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)
    refunds_settled: bool = False


class ClearingSettleIn(BaseModel):
    reference: str = Field(min_length=2, max_length=100)
    note: str | None = Field(default=None, max_length=500)


class ContractRow(ContractOut):
    customer_id: uuid.UUID | None = None
    customer_name: str | None = None
    unit_id: uuid.UUID | None = None
    unit_code: str | None = None
    project_id: uuid.UUID | None = None
    project_code: str | None = None
    sale_status: SaleStatus | None = None
    clearing_number: str | None = None
    latest_note: str | None = None
    documents: int = 0


def contract_rows(db: Session, items: list[Contract]) -> list[ContractRow]:
    from sqlalchemy import func

    from app.models.clearing import ClearingAgreement
    from app.models.documents import Document

    sale_ids = {c.sale_id for c in items if c.sale_id}
    sales = {s.id: s for s in db.scalars(select(Sale).where(Sale.id.in_(sale_ids)))}
    clr_ids = {c.clearing_agreement_id for c in items if c.clearing_agreement_id}
    clearing = {
        a.id: a
        for a in db.scalars(select(ClearingAgreement).where(ClearingAgreement.id.in_(clr_ids)))
    }
    ctx = unit_context(db, {s.unit_id for s in sales.values()})
    names = customer_names(
        db,
        {s.customer_id for s in sales.values()} | {a.customer_id for a in clearing.values()},
    )
    notes = latest_notes(db, NoteEntity.CONTRACT, [c.id for c in items])
    doc_counts = dict(
        db.execute(
            select(Document.contract_id, func.count())
            .where(Document.contract_id.in_([c.id for c in items]))
            .group_by(Document.contract_id)
        ).all()
    )
    out = []
    for c in items:
        s = sales.get(c.sale_id) if c.sale_id else None
        a = clearing.get(c.clearing_agreement_id) if c.clearing_agreement_id else None
        u = ctx.get(s.unit_id, {}) if s else {}
        cust = s.customer_id if s else (a.customer_id if a else None)
        out.append(
            ContractRow.model_validate(c).model_copy(
                update={
                    "customer_id": cust,
                    "customer_name": names.get(cust) if cust else (a.partner_name if a else None),
                    "unit_id": s.unit_id if s else None,
                    "unit_code": u.get("unit_code"),
                    "project_id": u.get("project_id") or (a.project_id if a else None),
                    "project_code": u.get("project_code"),
                    "sale_status": s.status if s else None,
                    "clearing_number": a.number if a else None,
                    "latest_note": notes.get(c.id),
                    "documents": doc_counts.get(c.id, 0),
                }
            )
        )
    return out


@router.get("/contracts", response_model=list[ContractRow])
def list_contracts(
    db: Db,
    user: CanRead,
    q: Annotated[str | None, Query(max_length=100)] = None,
    rep: Annotated[str | None, Query(max_length=32)] = None,
    kol: Annotated[str | None, Query(max_length=32)] = None,
    project_id: uuid.UUID | None = None,
    customer_id: uuid.UUID | None = None,
    unit_id: uuid.UUID | None = None,
    contract_type: Annotated[list[ContractType] | None, Query()] = None,
    status_filter: Annotated[list[ContractStatus] | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 500,
) -> list[ContractRow]:
    """Contracts register (FR-016): search by Rep./Kol., number, customer or unit."""
    query = (
        select(Contract)
        .where(Contract.id.in_(contracts_access(user)))
        .order_by(Contract.created_at.desc())
        .limit(limit)
    )
    if unit_id is not None:
        require_unit(db, user, unit_id)
        query = query.where(Contract.sale_id.in_(select(Sale.id).where(Sale.unit_id == unit_id)))
    if rep:
        query = query.where(Contract.rep_number.ilike(f"%{rep.strip()}%"))
    if kol:
        query = query.where(Contract.kol_number.ilike(f"%{kol.strip()}%"))
    if contract_type:
        query = query.where(Contract.contract_type.in_(contract_type))
    if status_filter:
        query = query.where(Contract.status.in_(status_filter))
    if customer_id:
        query = query.join(Sale, Sale.id == Contract.sale_id).where(Sale.customer_id == customer_id)
    rows = contract_rows(db, list(db.scalars(query)))
    if project_id:
        rows = [r for r in rows if r.project_id == project_id]
    if q:
        n = q.strip().lower()
        rows = [
            r
            for r in rows
            if n in r.number.lower()
            or n in (r.rep_number or "").lower()
            or n in (r.kol_number or "").lower()
            or n in (r.customer_name or "").lower()
            or n in (r.unit_code or "").lower()
            or n in (r.notary_name or "").lower()
        ]
    return rows


def _contract(db: Session, contract_id: uuid.UUID) -> ContractRow:
    c = db.get(Contract, contract_id)
    if c is None:
        raise NotFound("contract.not_found")
    return contract_rows(db, [c])[0]


@router.get("/contracts/{contract_id}", response_model=ContractRow)
def get_contract(contract_id: uuid.UUID, db: Db, user: CanRead) -> ContractRow:
    require_record(db, contracts_access(user), contract_id, "contract.not_found")
    if user.role == Role.SALES_AGENT and not db.scalar(
        select(Contract.id).join(Sale).where(Contract.id == contract_id, Sale.agent_id == user.id)
    ):
        raise NotFound("contract.not_found")
    return _contract(db, contract_id)


@router.patch("/contracts/{contract_id}/register", response_model=ContractRow)
def update_register(
    contract_id: uuid.UUID,
    body: RegisterIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.CONTRACTS_REGISTER, project_scoped=True))],
) -> ContractRow:
    require_record(db, contracts_access(user), contract_id, "contract.not_found")
    contract_service.update_register(
        db, contract_id=contract_id, fields=body.model_dump(exclude_unset=True)
    )
    return _contract(db, contract_id)


@router.post("/contracts/{contract_id}/final", response_model=ContractRow, status_code=201)
def create_final(
    contract_id: uuid.UUID,
    body: ContractIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.CONTRACTS_GENERATE, project_scoped=True))],
) -> ContractRow:
    require_record(db, contracts_access(user), contract_id, "contract.not_found")
    final = contract_service.create_final(db, promise_id=contract_id, locale=body.locale)
    return _contract(db, final.id)


@router.post("/contracts/{contract_id}/amendments", response_model=ContractRow, status_code=201)
def create_amendment(
    contract_id: uuid.UUID,
    body: AmendmentIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.CONTRACTS_GENERATE, project_scoped=True))],
) -> ContractRow:
    require_record(db, contracts_access(user), contract_id, "contract.not_found")
    amd = contract_service.create_amendment(
        db, parent_id=contract_id, reason=body.reason, locale=body.locale
    )
    return _contract(db, amd.id)


@router.post("/contracts/{contract_id}/cancel", response_model=ContractRow)
def cancel_contract(
    contract_id: uuid.UUID,
    body: ReasonIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.CONTRACTS_GENERATE, project_scoped=True))],
) -> ContractRow:
    require_record(db, contracts_access(user), contract_id, "contract.not_found")
    contract_service.cancel(db, contract_id=contract_id, reason=body.reason)
    return _contract(db, contract_id)


@router.post("/contracts/{contract_id}/revocation", response_model=ContractRow, status_code=201)
def request_revocation(
    contract_id: uuid.UUID,
    body: RevocationIn,
    db: Db,
    user: Annotated[
        User, Depends(require(Permission.CONTRACTS_REVOKE_REQUEST, project_scoped=True))
    ],
) -> ContractRow:
    require_record(db, contracts_access(user), contract_id, "contract.not_found")
    rev = contract_service.request_revocation(
        db,
        contract_id=contract_id,
        reason=body.reason,
        refund_amount=body.refund_amount,
        requested_by=user.id,
        locale=get_context().locale,
    )
    return _contract(db, rev.id)


@router.post("/contracts/{contract_id}/revocation-decision", response_model=ContractRow)
def decide_revocation(
    contract_id: uuid.UUID,
    body: RevocationDecisionIn,
    db: Db,
    user: Annotated[
        User, Depends(require(Permission.CONTRACTS_REVOKE_APPROVE, project_scoped=True))
    ],
) -> ContractRow:
    require_record(db, contracts_access(user), contract_id, "contract.not_found")
    contract_service.decide_revocation(
        db,
        revocation_id=contract_id,
        approver_id=user.id,
        approve=body.approve,
        review={f: getattr(body, f) for f in contract_service.REVIEW_FLAGS},
        note=body.note,
    )
    return _contract(db, contract_id)


@router.get("/sales/{sale_id}/revocation-review", response_model=dict[str, Any])
def revocation_review(sale_id: uuid.UUID, db: Db, user: CanRead) -> dict[str, Any]:
    require_record(db, sales_access(user), sale_id, "sale.not_found")
    sale = db.get(Sale, sale_id)
    if sale is None:
        raise NotFound("sale.not_found")
    return contract_service.financial_review(db, sale)


@router.post("/sales/{sale_id}/release-unit", response_model=SaleDetail)
def release_unit(
    sale_id: uuid.UUID,
    body: ReleaseIn,
    db: Db,
    user: Annotated[
        User, Depends(require(Permission.CONTRACTS_REVOKE_APPROVE, project_scoped=True))
    ],
) -> SaleDetail:
    require_record(db, sales_access(user), sale_id, "sale.not_found")
    sale = contract_service.release_unit(
        db, sale_id=sale_id, reason=body.reason, refunds_settled=body.refunds_settled
    )
    return _detail(db, sale)


@router.post("/installments/{installment_id}/clearing-settle", response_model=dict[str, str])
def settle_clearing_installment(
    installment_id: uuid.UUID,
    body: ClearingSettleIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.CLEARING_SETTLE, project_scoped=True))],
) -> dict[str, str]:
    require_record(
        db,
        select(Installment.id).where(Installment.sale_id.in_(sales_access(user))),
        installment_id,
        "installment.not_found",
    )
    inst = service.settle_clearing_installment(
        db, installment_id=installment_id, reference=body.reference, note=body.note
    )
    return {"id": str(inst.id), "status": inst.status.value}
