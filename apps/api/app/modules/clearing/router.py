"""Clearing agreements API (FR-025)."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFound
from app.core.rbac import Permission, has_permission
from app.core.security import require, require_project, require_unit
from app.models.catalog import Project
from app.models.clearing import (
    ClearingAgreement,
    ClearingItem,
    ClearingItemCategory,
    ClearingSettlement,
    ClearingStatus,
    ClearingUnit,
    SettlementKind,
)
from app.models.identity import User
from app.models.notes import NoteEntity
from app.models.sales import Contract, SettlementMethod
from app.modules.access import clearing_access, require_customer, require_record
from app.modules.clearing import service
from app.modules.common import Db, customer_names, unit_context, user_names
from app.modules.notes.router import latest_notes

router = APIRouter(prefix="/clearing-agreements", tags=["clearing"])
CanRead = Annotated[User, Depends(require(Permission.CLEARING_READ, project_scoped=True))]
CanWrite = Annotated[User, Depends(require(Permission.CLEARING_WRITE, project_scoped=True))]


class UnitIn(BaseModel):
    unit_id: uuid.UUID
    agreed_value: Decimal = Field(gt=0, max_digits=14, decimal_places=2)


class ItemIn(BaseModel):
    category: ClearingItemCategory
    description: str = Field(min_length=2, max_length=300)
    agreed_value: Decimal = Field(gt=0, max_digits=14, decimal_places=2)


class AgreementIn(BaseModel):
    partner_name: str = Field(min_length=2, max_length=200)
    partner_tax_id: str | None = Field(default=None, max_length=32)
    customer_id: uuid.UUID | None = None
    project_id: uuid.UUID
    building_id: uuid.UUID | None = None
    agreement_date: date
    expected_completion: date | None = None
    difference_settlement_method: SettlementMethod | None = None
    units: list[UnitIn] = Field(min_length=1, max_length=50)
    items: list[ItemIn] = Field(min_length=1, max_length=100)


class DecisionIn(BaseModel):
    approve: bool
    note: str | None = Field(default=None, max_length=1000)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class SettlementIn(BaseModel):
    kind: SettlementKind
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    settled_on: date
    item_id: uuid.UUID | None = None
    method: str | None = Field(default=None, pattern="^(CASH|BANK)$")
    reference: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=1000)
    idempotency_key: str = Field(min_length=8, max_length=64)


class TotalsOut(BaseModel):
    property_value: Decimal
    compensation_value: Decimal
    difference: Decimal
    compensation_settled: Decimal
    difference_settled: Decimal
    compensation_remaining: Decimal
    difference_remaining: Decimal


class AgreementRow(BaseModel):
    id: uuid.UUID
    number: str
    partner_name: str
    partner_tax_id: str | None
    customer_id: uuid.UUID | None
    customer_name: str | None
    project_id: uuid.UUID
    project_code: str
    building_id: uuid.UUID | None
    status: ClearingStatus
    agreement_date: date
    expected_completion: date | None
    currency: str
    difference_settlement_method: SettlementMethod | None
    alpha_reference: str | None
    units_count: int
    totals: TotalsOut
    latest_note: str | None
    created_at: datetime


class UnitLine(BaseModel):
    id: uuid.UUID
    unit_id: uuid.UUID
    unit_code: str
    floor: int | None
    agreed_value: Decimal
    released_at: datetime | None


class ItemLine(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    category: ClearingItemCategory
    description: str
    agreed_value: Decimal


class SettlementLine(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: SettlementKind
    item_id: uuid.UUID | None
    reverses_id: uuid.UUID | None
    amount: Decimal
    method: str | None
    settled_on: date
    reference: str | None
    note: str | None
    created_at: datetime
    recorded_by_name: str | None = None
    reversed: bool = False


class ContractLine(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    number: str
    contract_type: str
    status: str
    rep_number: str | None
    kol_number: str | None
    notarized_on: date | None


class AgreementDetail(AgreementRow):
    created_by_name: str | None
    approved_by_name: str | None
    approved_at: datetime | None
    cancel_reason: str | None
    units: list[UnitLine]
    items: list[ItemLine]
    settlements: list[SettlementLine]
    contracts: list[ContractLine]


def build_rows(
    db: Session, agreements: list[ClearingAgreement], *, include_notes: bool
) -> list[AgreementRow]:
    if not agreements:
        return []
    projects = {p.id: p.code for p in db.scalars(select(Project))}
    names = customer_names(db, {a.customer_id for a in agreements})
    notes = (
        latest_notes(db, NoteEntity.CLEARING, [a.id for a in agreements]) if include_notes else {}
    )
    counts: dict[uuid.UUID, int] = {}
    for cu in db.scalars(
        select(ClearingUnit).where(ClearingUnit.agreement_id.in_([a.id for a in agreements]))
    ):
        if cu.released_at is None:
            counts[cu.agreement_id] = counts.get(cu.agreement_id, 0) + 1
    rows = []
    for a in agreements:
        t = service.totals(db, a.id)
        rows.append(
            AgreementRow(
                id=a.id,
                number=a.number,
                partner_name=a.partner_name,
                partner_tax_id=a.partner_tax_id,
                customer_id=a.customer_id,
                customer_name=names.get(a.customer_id),
                project_id=a.project_id,
                project_code=projects.get(a.project_id, ""),
                building_id=a.building_id,
                status=a.status,
                agreement_date=a.agreement_date,
                expected_completion=a.expected_completion,
                currency=a.currency,
                difference_settlement_method=a.difference_settlement_method,
                alpha_reference=a.alpha_reference,
                units_count=counts.get(a.id, 0),
                totals=TotalsOut(**t.__dict__),
                latest_note=notes.get(a.id),
                created_at=a.created_at,
            )
        )
    return rows


def _detail(db: Session, a: ClearingAgreement, *, include_notes: bool = True) -> AgreementDetail:
    row = build_rows(db, [a], include_notes=include_notes)[0]
    cunits = list(db.scalars(select(ClearingUnit).where(ClearingUnit.agreement_id == a.id)))
    ctx = unit_context(db, {c.unit_id for c in cunits})
    settlements = list(
        db.scalars(
            select(ClearingSettlement)
            .where(ClearingSettlement.agreement_id == a.id)
            .order_by(ClearingSettlement.created_at)
        )
    )
    reversed_ids = {s.reverses_id for s in settlements if s.reverses_id}
    users = user_names(db, {a.created_by, a.approved_by} | {s.recorded_by for s in settlements})
    return AgreementDetail(
        **row.model_dump(),
        created_by_name=users.get(a.created_by),
        approved_by_name=users.get(a.approved_by),
        approved_at=a.approved_at,
        cancel_reason=a.cancel_reason,
        units=[
            UnitLine(
                id=c.id,
                unit_id=c.unit_id,
                unit_code=ctx[c.unit_id]["unit_code"],
                floor=ctx[c.unit_id]["floor"],
                agreed_value=c.agreed_value,
                released_at=c.released_at,
            )
            for c in cunits
        ],
        items=[
            ItemLine.model_validate(i)
            for i in db.scalars(select(ClearingItem).where(ClearingItem.agreement_id == a.id))
        ],
        settlements=[
            SettlementLine.model_validate(s).model_copy(
                update={
                    "recorded_by_name": users.get(s.recorded_by),
                    "reversed": s.id in reversed_ids,
                }
            )
            for s in settlements
        ],
        contracts=[
            ContractLine.model_validate(c)
            for c in db.scalars(select(Contract).where(Contract.clearing_agreement_id == a.id))
        ],
    )


def _get(db: Session, agreement_id: uuid.UUID) -> ClearingAgreement:
    a = db.get(ClearingAgreement, agreement_id)
    if a is None:
        raise NotFound("clearing.not_found")
    return a


@router.get("", response_model=list[AgreementRow])
def list_agreements(
    db: Db,
    user: CanRead,
    status_filter: Annotated[list[ClearingStatus] | None, Query()] = None,
    project_id: uuid.UUID | None = None,
    unit_id: uuid.UUID | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> list[AgreementRow]:
    query = (
        select(ClearingAgreement)
        .where(ClearingAgreement.id.in_(clearing_access(user)))
        .order_by(ClearingAgreement.agreement_date.desc())
    )
    if unit_id is not None:
        require_unit(db, user, unit_id)
        query = query.where(
            ClearingAgreement.id.in_(
                select(ClearingUnit.agreement_id).where(ClearingUnit.unit_id == unit_id)
            )
        )
    if status_filter:
        query = query.where(ClearingAgreement.status.in_(status_filter))
    if project_id:
        query = query.where(ClearingAgreement.project_id == project_id)
    if q:
        like = f"%{q.strip()}%"
        query = query.where(
            ClearingAgreement.number.ilike(like) | ClearingAgreement.partner_name.ilike(like)
        )
    return build_rows(
        db, list(db.scalars(query)), include_notes=has_permission(user.role, Permission.NOTES_READ)
    )


@router.post("", response_model=AgreementDetail, status_code=status.HTTP_201_CREATED)
def create(body: AgreementIn, db: Db, user: CanWrite) -> AgreementDetail:
    require_project(db, user, body.project_id)
    if body.customer_id is not None:
        require_customer(db, user, body.customer_id)
    for unit in body.units:
        require_unit(db, user, unit.unit_id)
    a = service.create_agreement(
        db,
        company_id=user.company_id,
        created_by=user.id,
        partner_name=body.partner_name,
        partner_tax_id=body.partner_tax_id,
        customer_id=body.customer_id,
        project_id=body.project_id,
        building_id=body.building_id,
        agreement_date=body.agreement_date,
        expected_completion=body.expected_completion,
        difference_settlement_method=body.difference_settlement_method,
        units=[service.UnitSpec(u.unit_id, u.agreed_value) for u in body.units],
        items=[service.ItemSpec(i.category, i.description, i.agreed_value) for i in body.items],
    )
    return _detail(db, a)


@router.get("/{agreement_id}", response_model=AgreementDetail)
def get_agreement(agreement_id: uuid.UUID, db: Db, user: CanRead) -> AgreementDetail:
    require_record(db, clearing_access(user), agreement_id, "clearing.not_found")
    return _detail(
        db, _get(db, agreement_id), include_notes=has_permission(user.role, Permission.NOTES_READ)
    )


@router.post("/{agreement_id}/submit", response_model=AgreementDetail)
def submit(agreement_id: uuid.UUID, db: Db, user: CanWrite) -> AgreementDetail:
    require_record(db, clearing_access(user), agreement_id, "clearing.not_found")
    return _detail(db, service.submit(db, agreement_id=agreement_id))


@router.post("/{agreement_id}/decision", response_model=AgreementDetail)
def decision(
    agreement_id: uuid.UUID,
    body: DecisionIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.CLEARING_APPROVE, project_scoped=True))],
) -> AgreementDetail:
    require_record(db, clearing_access(user), agreement_id, "clearing.not_found")
    a = service.decide(
        db, agreement_id=agreement_id, approver_id=user.id, approve=body.approve, note=body.note
    )
    return _detail(db, a)


@router.post("/{agreement_id}/cancel", response_model=AgreementDetail)
def cancel(
    agreement_id: uuid.UUID,
    body: ReasonIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.CLEARING_APPROVE, project_scoped=True))],
) -> AgreementDetail:
    require_record(db, clearing_access(user), agreement_id, "clearing.not_found")
    return _detail(db, service.cancel(db, agreement_id=agreement_id, reason=body.reason))


@router.post("/{agreement_id}/settlements", response_model=AgreementDetail, status_code=201)
def settle(
    agreement_id: uuid.UUID,
    body: SettlementIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.CLEARING_SETTLE, project_scoped=True))],
) -> AgreementDetail:
    require_record(db, clearing_access(user), agreement_id, "clearing.not_found")
    service.record_settlement(
        db, agreement_id=agreement_id, recorded_by=user.id, **body.model_dump()
    )
    return _detail(db, _get(db, agreement_id))


@router.post("/settlements/{settlement_id}/reverse", response_model=dict[str, Any])
def reverse(
    settlement_id: uuid.UUID,
    body: ReasonIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.CLEARING_SETTLE, project_scoped=True))],
) -> dict[str, Any]:
    require_record(
        db,
        select(ClearingSettlement.id).where(
            ClearingSettlement.agreement_id.in_(clearing_access(user))
        ),
        settlement_id,
        "clearing.not_found",
    )
    rev = service.reverse_settlement(
        db, settlement_id=settlement_id, reason=body.reason, recorded_by=user.id
    )
    return {"id": str(rev.id), "agreement_id": str(rev.agreement_id)}


class ContractIn(BaseModel):
    locale: str = Field(default="sq", pattern="^(sq|en)$")


@router.post("/{agreement_id}/contracts", response_model=AgreementDetail, status_code=201)
def generate_contract(
    agreement_id: uuid.UUID,
    body: ContractIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.CLEARING_WRITE, project_scoped=True))],
) -> AgreementDetail:
    """Clearing Agreement contract document (type CLEARING), with its own Rep./Kol."""
    from datetime import UTC
    from datetime import datetime as dt

    from sqlalchemy import func

    from app.core.errors import Conflict
    from app.models.sales import ContractStatus, ContractType

    require_record(db, clearing_access(user), agreement_id, "clearing.not_found")
    a = _get(db, agreement_id)
    if a.status == ClearingStatus.CANCELLED:
        raise Conflict("clearing.invalid_transition")
    version = (
        db.scalar(select(func.count()).where(Contract.clearing_agreement_id == a.id)) or 0
    ) + 1
    t = service.totals(db, a.id)
    db.add(
        Contract(
            clearing_agreement_id=a.id,
            contract_type=ContractType.CLEARING,
            number=f"BON-CLR-{a.number}-V{version}",
            version=version,
            template_code="BON-CLEARING-STD",
            locale=body.locale,
            status=ContractStatus.ISSUED,
            issued_at=dt.now(UTC),
            total_amount=t.property_value,
            currency=a.currency,
        )
    )
    db.commit()
    return _detail(db, a)
