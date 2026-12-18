"""CRM: customers, contact history and their deals (R08)."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select, text, true
from sqlalchemy.orm import Session

from app.core.errors import Conflict, Forbidden, NotFound
from app.core.rbac import Permission, Role
from app.core.security import is_project_restricted, require, visible_units
from app.models.crm import ActivityKind, Customer, CustomerActivity, CustomerKind
from app.models.identity import User
from app.models.sales import Reservation, Sale, SaleStatus
from app.modules.access import customers_access, reservations_access, sales_access
from app.modules.common import Db, customer_name, unit_context, user_names

router = APIRouter(prefix="/customers", tags=["crm"])
CanRead = Annotated[User, Depends(require(Permission.CUSTOMERS_READ, project_scoped=True))]
CanWrite = Annotated[User, Depends(require(Permission.CUSTOMERS_WRITE))]


class CustomerIn(BaseModel):
    kind: CustomerKind = CustomerKind.PERSON
    first_name: str | None = Field(default=None, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    company_name: str | None = Field(default=None, max_length=200)
    id_number: str | None = Field(default=None, max_length=32)
    # Syntax check only: EmailStr rejects reserved test domains used by the demo data.
    email: str | None = Field(default=None, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    phone: str | None = Field(default=None, max_length=32)
    address: str | None = Field(default=None, max_length=300)
    preferred_locale: str = Field(default="sq", pattern="^(sq|en)$")
    notes: str | None = Field(default=None, max_length=5000)


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    reference_code: str | None = None
    kind: CustomerKind
    first_name: str | None
    last_name: str | None
    company_name: str | None
    id_number: str | None
    email: str | None
    phone: str | None
    address: str | None
    preferred_locale: str
    notes: str | None
    owner_id: uuid.UUID | None
    is_archived: bool
    created_at: datetime
    display_name: str = ""


class CustomerRow(CustomerOut):
    reservations: int = 0
    sales: int = 0
    sales_value: Decimal = Decimal(0)


class ActivityIn(BaseModel):
    kind: ActivityKind
    note: str = Field(min_length=1, max_length=5000)


class ActivityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: ActivityKind
    note: str
    occurred_at: datetime
    user_id: uuid.UUID | None
    user_name: str | None = None


class DealOut(BaseModel):
    kind: str
    id: uuid.UUID
    status: str
    unit_id: uuid.UUID
    unit_code: str
    project_code: str
    amount: Decimal | None
    date: datetime


class CustomerDetail(CustomerOut):
    activities: list[ActivityOut]
    deals: list[DealOut]


def _out(c: Customer, cls: type[CustomerOut] = CustomerOut) -> CustomerOut:
    out = cls.model_validate(c)
    out.display_name = customer_name(c)
    return out


@router.get("", response_model=list[CustomerRow])
def list_customers(
    db: Db,
    user: CanRead,
    q: Annotated[str | None, Query(max_length=100)] = None,
    include_archived: bool = False,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> list[CustomerRow]:
    query = _visible(user)
    if not include_archived:
        query = query.where(Customer.is_archived.is_(False))
    if q:
        like = f"%{q.strip()}%"
        query = query.where(
            or_(
                Customer.first_name.ilike(like),
                Customer.last_name.ilike(like),
                Customer.company_name.ilike(like),
                Customer.email.ilike(like),
                Customer.phone.ilike(like),
                Customer.id_number.ilike(like),
                Customer.reference_code.ilike(like),
            )
        )
    customers = list(
        db.scalars(query.order_by(Customer.last_name, Customer.first_name).limit(limit))
    )
    ids = [c.id for c in customers]
    res_counts = dict(
        db.execute(
            select(Reservation.customer_id, func.count())
            .where(Reservation.customer_id.in_(ids), Reservation.id.in_(reservations_access(user)))
            .group_by(Reservation.customer_id)
        ).all()
    )
    sale_stats = {
        cid: (n, v)
        for cid, n, v in db.execute(
            select(Sale.customer_id, func.count(), func.coalesce(func.sum(Sale.final_price), 0))
            .where(
                Sale.customer_id.in_(ids),
                Sale.id.in_(sales_access(user)),
                Sale.status.notin_((SaleStatus.CANCELLED, SaleStatus.REVOKED)),
            )
            .group_by(Sale.customer_id)
        ).all()
    }
    rows: list[CustomerRow] = []
    for c in customers:
        row = _out(c, CustomerRow)
        assert isinstance(row, CustomerRow)
        row.reservations = res_counts.get(c.id, 0)
        row.sales, row.sales_value = sale_stats.get(c.id, (0, Decimal(0)))
        rows.append(row)
    return rows


def _validate_customer_identity(
    db: Session, body: CustomerIn, *, existing_id: uuid.UUID | None = None
) -> None:
    identity = (body.id_number or "").strip().upper()
    if not identity:
        return
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:identity, 0))"),
        {"identity": f"customer-identity:{identity}"},
    )
    query = select(Customer.id).where(func.upper(func.trim(Customer.id_number)) == identity)
    if existing_id is not None:
        query = query.where(Customer.id != existing_id)
    if db.scalar(query.limit(1)) is not None:
        raise Conflict("customer.duplicate_identity")


@router.post("", response_model=CustomerOut, status_code=status.HTTP_201_CREATED)
def create_customer(body: CustomerIn, db: Db, user: CanWrite) -> CustomerOut:
    _validate_customer_identity(db, body)
    c = Customer(company_id=user.company_id, owner_id=user.id, **body.model_dump())
    db.add(c)
    db.flush()
    c.reference_code = next_reference(db)
    db.commit()
    return _out(c)


def next_reference(db: Db) -> str:
    last = db.scalar(
        select(func.max(Customer.reference_code)).where(Customer.reference_code.like("CUS-%"))
    )
    n = int(last[4:]) + 1 if last and last[4:].isdigit() else 1
    return f"CUS-{n:05d}"


def _visible(user: User):
    return select(Customer).where(Customer.id.in_(customers_access(user)))


def _get(db: Db, customer_id: uuid.UUID, user: User) -> Customer:
    c = db.scalar(_visible(user).where(Customer.id == customer_id))
    if c is None:
        raise NotFound("customer.not_found")
    return c


@router.get("/{customer_id}", response_model=CustomerDetail)
def get_customer(customer_id: uuid.UUID, db: Db, user: CanRead) -> CustomerDetail:
    c = _get(db, customer_id, user)
    acts = list(
        db.scalars(
            select(CustomerActivity)
            .where(
                CustomerActivity.customer_id == customer_id,
                CustomerActivity.user_id == user.id if is_project_restricted(user) else true(),
            )
            .order_by(CustomerActivity.occurred_at.desc())
        )
    )
    names = user_names(db, {a.user_id for a in acts})
    reservations = list(
        db.scalars(
            select(Reservation).where(
                Reservation.customer_id == c.id, Reservation.id.in_(reservations_access(user))
            )
        )
    )
    sales = list(
        db.scalars(select(Sale).where(Sale.customer_id == c.id, Sale.id.in_(sales_access(user))))
    )
    ctx = unit_context(db, {r.unit_id for r in reservations} | {s.unit_id for s in sales})
    deals = [
        DealOut(
            kind="reservation",
            id=r.id,
            status=r.status,
            unit_id=r.unit_id,
            unit_code=ctx[r.unit_id]["unit_code"],
            project_code=ctx[r.unit_id]["project_code"],
            amount=r.deposit_amount,
            date=r.reserved_at,
        )
        for r in reservations
    ] + [
        DealOut(
            kind="sale",
            id=s.id,
            status=s.status,
            unit_id=s.unit_id,
            unit_code=ctx[s.unit_id]["unit_code"],
            project_code=ctx[s.unit_id]["project_code"],
            amount=s.final_price,
            date=s.created_at,
        )
        for s in sales
    ]
    deals.sort(key=lambda d: d.date, reverse=True)
    base = _out(c)
    if is_project_restricted(user):
        base.notes = None
    return CustomerDetail(
        **base.model_dump(),
        activities=[
            ActivityOut.model_validate(a).model_copy(update={"user_name": names.get(a.user_id)})
            for a in acts
        ],
        deals=deals,
    )


@router.patch("/{customer_id}", response_model=CustomerOut)
def update_customer(
    customer_id: uuid.UUID, body: CustomerIn, db: Db, user: CanWrite
) -> CustomerOut:
    c = _get(db, customer_id, user)
    _validate_customer_identity(db, body, existing_id=c.id)
    for key, value in body.model_dump().items():
        setattr(c, key, value)
    db.commit()
    return _out(c)


@router.post(
    "/{customer_id}/activities", response_model=ActivityOut, status_code=status.HTTP_201_CREATED
)
def add_activity(customer_id: uuid.UUID, body: ActivityIn, db: Db, user: CanWrite) -> ActivityOut:
    _get(db, customer_id, user)
    a = CustomerActivity(customer_id=customer_id, user_id=user.id, kind=body.kind, note=body.note)
    db.add(a)
    db.commit()
    db.refresh(a)
    return ActivityOut.model_validate(a).model_copy(update={"user_name": user.full_name})


@router.get("/{customer_id}/statement", response_model=dict[str, Any])
def customer_statement(
    customer_id: uuid.UUID,
    db: Db,
    user: Annotated[User, Depends(require(Permission.CUSTOMERS_READ, project_scoped=True))],
    project_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Complete customer card (FR-021). Financial sections need payments/sales read;
    documents, notes and Alpha data are included only for roles allowed to see them."""
    from app.core.rbac import has_permission
    from app.models.documents import Document
    from app.models.notes import EntityNote, NoteEntity
    from app.modules.documents.router import document_rows
    from app.modules.integrations.alpha.service import customer_alpha
    from app.modules.notes.router import note_rows
    from app.modules.reporting.center import Filters, statement
    from app.modules.sales.router import contract_rows

    c = _get(db, customer_id, user)
    can = lambda p: has_permission(user.role, p)  # noqa: E731
    out: dict[str, Any] = {"customer": _out(c).model_dump()}
    if is_project_restricted(user) or user.role == Role.SALES_AGENT:
        filters = Filters(
            project_id=project_id, authorized_units=set(db.scalars(visible_units(user)))
        )
        st = statement(db, customer_id, filters=filters, actor=user)
        out["customer"]["notes"] = None
        if can(Permission.PAYMENTS_READ):
            return out | st
        return out | {"properties": st["properties"], "reservations": st["reservations"]}
    if project_id is not None:
        if not (can(Permission.SALES_READ) and can(Permission.PAYMENTS_READ)):
            raise Forbidden("auth.forbidden")
        return out | statement(db, customer_id, filters=Filters(project_id=project_id))
    if can(Permission.SALES_READ) and can(Permission.PAYMENTS_READ):
        out.update(statement(db, customer_id))
    elif can(Permission.SALES_READ):
        st = statement(db, customer_id)
        out.update({k: st[k] for k in ("properties", "reservations")})
    if can(Permission.SALES_READ):
        from app.models.sales import Contract

        sale_ids = list(db.scalars(select(Sale.id).where(Sale.customer_id == customer_id)))
        out["contracts"] = [
            r.model_dump()
            for r in contract_rows(
                db,
                list(
                    db.scalars(
                        select(Contract)
                        .where(Contract.sale_id.in_(sale_ids))
                        .order_by(Contract.created_at.desc())
                    )
                ),
            )
        ]
    if can(Permission.DOCUMENTS_READ):
        out["documents"] = [
            d.model_dump()
            for d in document_rows(
                db,
                list(
                    db.scalars(
                        select(Document)
                        .where(Document.customer_id == customer_id)
                        .order_by(Document.created_at.desc())
                    )
                ),
            )
        ]
    if can(Permission.NOTES_READ):
        sale_ids = list(db.scalars(select(Sale.id).where(Sale.customer_id == customer_id)))
        res_ids = list(
            db.scalars(select(Reservation.id).where(Reservation.customer_id == customer_id))
        )
        notes = list(
            db.scalars(
                select(EntityNote)
                .where(
                    (
                        (EntityNote.entity_type == NoteEntity.CUSTOMER)
                        & (EntityNote.entity_id == c.id)
                    )
                    | (
                        (EntityNote.entity_type == NoteEntity.SALE)
                        & EntityNote.entity_id.in_(sale_ids)
                    )
                    | (
                        (EntityNote.entity_type == NoteEntity.RESERVATION)
                        & EntityNote.entity_id.in_(res_ids)
                    )
                )
                .order_by(EntityNote.created_at.desc())
            )
        )
        out["notes"] = [n.model_dump() for n in note_rows(db, notes)]
    if can(Permission.INTEGRATIONS_MANAGE) or can(Permission.PAYMENTS_READ):
        out["alpha"] = customer_alpha(db, customer_id)
    acts = list(
        db.scalars(
            select(CustomerActivity)
            .where(CustomerActivity.customer_id == customer_id)
            .order_by(CustomerActivity.occurred_at.desc())
        )
    )
    names = user_names(db, {a.user_id for a in acts})
    out["activities"] = [
        ActivityOut.model_validate(a)
        .model_copy(update={"user_name": names.get(a.user_id)})
        .model_dump()
        for a in acts
    ]
    return out
