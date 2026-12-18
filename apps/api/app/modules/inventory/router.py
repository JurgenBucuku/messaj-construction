import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.rbac import Permission, Role
from app.core.security import require, require_unit
from app.models.catalog import Building, Entrance, Unit
from app.models.identity import User
from app.models.notes import NoteEntity
from app.models.sales import (
    ApprovalStatus,
    PaymentMethod,
    Reservation,
    ReservationStatus,
    SettlementMethod,
)
from app.modules.access import require_customer, require_record, reservations_access
from app.modules.common import customer_names, unit_context, user_names
from app.modules.inventory import service
from app.modules.notes.router import latest_notes
from app.modules.sales.router import ScheduleItemIn, SplitIn, to_items, to_split

router = APIRouter(prefix="/reservations", tags=["reservations"])
Db = Annotated[Session, Depends(get_db)]


class ReservationIn(BaseModel):
    unit_id: uuid.UUID
    customer_id: uuid.UUID
    days: int | None = Field(default=None, ge=1, le=90)
    deposit_amount: Decimal | None = Field(default=None, gt=0)
    # FR-014/015 (optional for backward compatibility with simple holds)
    negotiated_price_per_m2: Decimal | None = Field(
        default=None, gt=0, max_digits=14, decimal_places=2
    )
    expected_total: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    settlement_method: SettlementMethod | None = None
    schedule: list[ScheduleItemIn] | None = Field(default=None, max_length=240)
    planned_split: SplitIn | None = None
    note: str | None = Field(default=None, max_length=5000)


class TermsIn(BaseModel):
    negotiated_price_per_m2: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    expected_total: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    settlement_method: SettlementMethod
    schedule: list[ScheduleItemIn] = Field(min_length=1, max_length=240)
    planned_split: SplitIn | None = None
    reason: str = Field(min_length=3, max_length=500)


class DecisionIn(BaseModel):
    approve: bool
    note: str | None = Field(default=None, max_length=1000)


class PlannedLine(BaseModel):
    seq: int
    due_date: date
    amount: Decimal
    planned_method: PaymentMethod
    description: str | None


class ReleaseIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class ExtendIn(BaseModel):
    days: int = Field(ge=1, le=60)
    reason: str = Field(min_length=3, max_length=500)


class ReservationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    unit_id: uuid.UUID
    customer_id: uuid.UUID
    agent_id: uuid.UUID | None
    status: ReservationStatus
    reserved_at: datetime
    expires_at: datetime
    deposit_amount: Decimal | None
    closed_at: datetime | None
    close_reason: str | None
    unit_code: str | None = None
    floor: int | None = None
    project_code: str | None = None
    project_name: dict[str, Any] | None = None
    customer_name: str | None = None
    agent_name: str | None = None
    # location
    building_code: str | None = None
    entrance_code: str | None = None
    unit_type: str | None = None
    typology: str | None = None
    net_area: Decimal | None = None
    gross_area: Decimal | None = None
    # negotiated terms
    contract_area: Decimal | None = None
    list_price: Decimal | None = None
    list_price_per_m2: Decimal | None = None
    negotiated_price_per_m2: Decimal | None = None
    agreement_total: Decimal | None = None
    discount_amount: Decimal | None = None
    discount_pct: Decimal | None = None
    currency: str = "EUR"
    settlement_method: SettlementMethod | None = None
    planned_bank_amount: Decimal | None = None
    planned_cash_amount: Decimal | None = None
    planned_clearing_amount: Decimal | None = None
    approval_status: ApprovalStatus = ApprovalStatus.NOT_REQUIRED
    approved_by_name: str | None = None
    approved_at: datetime | None = None
    approval_note: str | None = None
    latest_note: str | None = None
    schedule: list[PlannedLine] = []


def _enrich(
    db: Session, rows: list[Reservation], with_schedule: bool = False
) -> list[ReservationOut]:
    ctx = unit_context(db, {r.unit_id for r in rows})
    customers = customer_names(db, {r.customer_id for r in rows})
    agents = user_names(db, {r.agent_id for r in rows} | {r.approved_by for r in rows})
    notes = latest_notes(db, NoteEntity.RESERVATION, [r.id for r in rows])
    units = {
        u.id: (u, bcode, ecode)
        for u, bcode, ecode in db.execute(
            select(Unit, Building.code, Entrance.code)
            .join(Building, Building.id == Unit.building_id)
            .outerjoin(Entrance, Entrance.id == Unit.entrance_id)
            .where(Unit.id.in_({r.unit_id for r in rows}))
        ).all()
    }
    out = []
    for r in rows:
        o = ReservationOut.model_validate(r)
        if r.unit_id in units:
            unit, bcode, ecode = units[r.unit_id]
            o.building_code, o.entrance_code = bcode, ecode
            o.unit_type, o.typology = unit.unit_type.value, unit.typology
            o.net_area, o.gross_area = unit.net_area, unit.gross_area
        o.approved_by_name = agents.get(r.approved_by)
        o.latest_note = notes.get(r.id)
        if with_schedule:
            o.schedule = [
                PlannedLine.model_validate(p, from_attributes=True)
                for p in service.planned_schedule(db, r.id)
            ]
        u = ctx.get(r.unit_id, {})
        o.unit_code, o.floor = u.get("unit_code"), u.get("floor")
        o.project_code, o.project_name = u.get("project_code"), u.get("project_name")
        o.customer_name = customers.get(r.customer_id)
        o.agent_name = agents.get(r.agent_id)
        out.append(o)
    return out


@router.get("", response_model=list[ReservationOut])
def list_reservations(
    db: Db,
    user: Annotated[User, Depends(require(Permission.RESERVATIONS_READ, project_scoped=True))],
    status_filter: ReservationStatus | None = None,
    customer_id: uuid.UUID | None = None,
) -> list[ReservationOut]:
    q = (
        select(Reservation)
        .where(Reservation.id.in_(reservations_access(user)))
        .order_by(Reservation.expires_at)
    )
    if status_filter:
        q = q.where(Reservation.status == status_filter)
    if customer_id:
        q = q.where(Reservation.customer_id == customer_id)
    return _enrich(db, list(db.scalars(q)))


@router.post(
    "",
    response_model=ReservationOut,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"description": "Unit is not available (already reserved or sold)"}},
)
def create_reservation(
    body: ReservationIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.RESERVATIONS_CREATE, project_scoped=True))],
) -> ReservationOut:
    require_unit(db, user, body.unit_id)
    require_customer(db, user, body.customer_id)
    r = service.reserve_unit(
        db,
        unit_id=body.unit_id,
        customer_id=body.customer_id,
        agent_id=user.id,
        days=body.days,
        deposit_amount=body.deposit_amount,
        negotiated_price_per_m2=body.negotiated_price_per_m2,
        settlement_method=body.settlement_method,
        schedule=to_items(body.schedule),
        planned=to_split(body.planned_split),
        expected_total=body.expected_total,
    )
    if body.note and body.note.strip():
        from app.models.notes import EntityNote

        db.add(
            EntityNote(
                entity_type=NoteEntity.RESERVATION,
                entity_id=r.id,
                author_id=user.id,
                body=body.note.strip(),
            )
        )
        db.commit()
    return _enrich(db, [r], with_schedule=True)[0]


@router.post("/{reservation_id}/release", response_model=ReservationOut)
def release(
    reservation_id: uuid.UUID,
    body: ReleaseIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.RESERVATIONS_RELEASE, project_scoped=True))],
) -> ReservationOut:
    require_record(db, reservations_access(user), reservation_id, "reservation.not_found")
    r = service.release_reservation(db, reservation_id=reservation_id, reason=body.reason)
    return _enrich(db, [r])[0]


@router.post("/{reservation_id}/extend", response_model=ReservationOut)
def extend(
    reservation_id: uuid.UUID,
    body: ExtendIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.RESERVATIONS_EXTEND, project_scoped=True))],
) -> ReservationOut:
    require_record(db, reservations_access(user), reservation_id, "reservation.not_found")
    r = service.extend_reservation(
        db, reservation_id=reservation_id, days=body.days, reason=body.reason
    )
    return _enrich(db, [r])[0]


@router.get("/{reservation_id}", response_model=ReservationOut)
def get_reservation(
    reservation_id: uuid.UUID,
    db: Db,
    user: Annotated[User, Depends(require(Permission.RESERVATIONS_READ, project_scoped=True))],
) -> ReservationOut:
    require_record(db, reservations_access(user), reservation_id, "reservation.not_found")
    r = db.get(Reservation, reservation_id)
    if r is None or (user.role == Role.SALES_AGENT and r.agent_id != user.id):
        from app.core.errors import NotFound

        raise NotFound("reservation.not_found")
    return _enrich(db, [r], with_schedule=True)[0]


@router.put("/{reservation_id}/terms", response_model=ReservationOut)
def update_terms(
    reservation_id: uuid.UUID,
    body: TermsIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.RESERVATIONS_CREATE, project_scoped=True))],
) -> ReservationOut:
    require_record(db, reservations_access(user), reservation_id, "reservation.not_found")
    r = service.update_terms(
        db,
        reservation_id=reservation_id,
        negotiated_price_per_m2=body.negotiated_price_per_m2,
        settlement_method=body.settlement_method,
        schedule=to_items(body.schedule),
        planned=to_split(body.planned_split),
        expected_total=body.expected_total,
        reason=body.reason,
    )
    return _enrich(db, [r], with_schedule=True)[0]


@router.post("/{reservation_id}/discount-decision", response_model=ReservationOut)
def discount_decision(
    reservation_id: uuid.UUID,
    body: DecisionIn,
    db: Db,
    user: Annotated[User, Depends(require(Permission.PRICING_APPROVE, project_scoped=True))],
) -> ReservationOut:
    require_record(db, reservations_access(user), reservation_id, "reservation.not_found")
    r = service.decide_discount(
        db, reservation_id=reservation_id, approver_id=user.id, approve=body.approve, note=body.note
    )
    return _enrich(db, [r], with_schedule=True)[0]


@router.post("/{reservation_id}/convert", status_code=status.HTTP_201_CREATED)
def convert(
    reservation_id: uuid.UUID,
    db: Db,
    user: Annotated[User, Depends(require(Permission.SALES_CREATE, project_scoped=True))],
) -> dict[str, str]:
    """Reservation -> sale with the negotiated terms and agreed schedule (FR-014/015)."""
    require_record(db, reservations_access(user), reservation_id, "reservation.not_found")
    from app.modules.sales import service as sales_service

    sale = sales_service.convert_reservation(db, reservation_id=reservation_id, agent_id=user.id)
    return {"sale_id": str(sale.id)}
