"""Customer Portal: the authenticated customer's own records, read-only, plus requests.

Every query is scoped to `user.customer_id`; there is no customer id in any path, so one
customer cannot address another customer's data. Internal notes, discounts, approval
notes, Alpha data and staff identities are never returned. Documents and notes appear
only when staff explicitly marked them customer-visible.
"""

import hashlib
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Request, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import ColumnElement, and_, delete, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core import ratelimit, storage
from app.core.audit import _valid_ip
from app.core.db import get_db
from app.core.errors import Forbidden, NotFound
from app.core.rbac import Permission
from app.core.security import require
from app.models.catalog import Building, Floor, Project, Unit
from app.models.clearing import ClearingAgreement
from app.models.crm import Customer
from app.models.documents import Document, DocumentAccess, DocumentStatus
from app.models.identity import User
from app.models.notes import EntityNote, NoteEntity, NoteVisibility
from app.models.requests import CustomerRequest, Favorite, RequestKind, RequestStatus
from app.models.sales import (
    Contract,
    ContractStatus,
    Installment,
    InstallmentStatus,
    Notification,
    PaymentMethod,
    Receipt,
    Reservation,
    ReservationStatus,
    Sale,
    SaleStatus,
)
from app.modules.common import customer_name
from app.modules.requests import service as requests
from app.modules.sales.service import allocate, collectible, net_collected

router = APIRouter(prefix="/portal", tags=["portal"])
Db = Annotated[Session, Depends(get_db)]


def _customer(user: Annotated[User, Depends(require(Permission.PORTAL_ACCESS))]) -> User:
    if user.customer_id is None:
        raise Forbidden("portal.no_customer")
    return user


Me = Annotated[User, Depends(_customer)]
_LIVE_SALES = (SaleStatus.DRAFT, SaleStatus.CONTRACTED, SaleStatus.COMPLETED)


class PropertyOut(BaseModel):
    sale_id: uuid.UUID
    unit_id: uuid.UUID
    project_code: str
    project_name: dict[str, str]
    building: str
    unit_code: str
    unit_type: str
    typology: str | None
    floor: int
    gross_area: Decimal
    status: SaleStatus
    contract_value: Decimal
    paid: Decimal
    outstanding: Decimal
    signed_at: date | None


class InstallmentOut(BaseModel):
    sale_id: uuid.UUID
    unit_code: str
    seq: int
    due_date: date
    amount: Decimal
    remaining: Decimal
    method: PaymentMethod
    overdue: bool


class PaymentOut(BaseModel):
    unit_code: str
    received_on: date
    amount: Decimal
    method: PaymentMethod
    kind: str


class ReservationOut(BaseModel):
    unit_code: str
    project_code: str
    status: ReservationStatus
    reserved_at: datetime
    expires_at: datetime


class ContractOut(BaseModel):
    id: uuid.UUID
    unit_code: str
    contract_type: str
    number: str
    status: ContractStatus
    signed_at: datetime | None
    rep_number: str | None
    kol_number: str | None
    notarized_on: date | None


class DocumentOut(BaseModel):
    id: uuid.UUID
    doc_type: str
    title: str
    created_at: datetime


class NoteOut(BaseModel):
    title: str | None
    body: str
    created_at: datetime


class Totals(BaseModel):
    contracted: Decimal
    paid: Decimal
    outstanding: Decimal
    overdue: Decimal
    next_due: InstallmentOut | None


class Overview(BaseModel):
    customer_name: str
    reference_code: str | None
    email: str | None
    totals: Totals
    properties: list[PropertyOut]
    upcoming: list[InstallmentOut]
    payments: list[PaymentOut]
    reservations: list[ReservationOut]
    contracts: list[ContractOut]
    documents: list[DocumentOut]
    notes: list[NoteOut]


def _owned_by(cid: uuid.UUID) -> ColumnElement[bool]:
    """A document belongs to the customer directly, via one of their sales, or via a
    contract of one of their sales. Visibility (customer_visible) is checked separately."""
    sales = select(Sale.id).where(Sale.customer_id == cid)
    clearing = select(ClearingAgreement.id).where(ClearingAgreement.customer_id == cid)
    contracts = select(Contract.id).where(
        or_(Contract.sale_id.in_(sales), Contract.clearing_agreement_id.in_(clearing))
    )
    # Historical records may have inconsistent redundant links. Every populated owner
    # must agree before a portal share can be listed or downloaded.
    return and_(
        or_(
            Document.customer_id == cid,
            Document.sale_id.in_(sales),
            Document.contract_id.in_(contracts),
            Document.clearing_agreement_id.in_(clearing),
        ),
        or_(Document.customer_id.is_(None), Document.customer_id == cid),
        or_(Document.sale_id.is_(None), Document.sale_id.in_(sales)),
        or_(Document.contract_id.is_(None), Document.contract_id.in_(contracts)),
        or_(Document.clearing_agreement_id.is_(None), Document.clearing_agreement_id.in_(clearing)),
    )


@router.get("/overview", response_model=Overview)
def overview(db: Db, user: Me) -> Overview:
    cid = user.customer_id
    assert cid is not None
    c = db.get(Customer, cid)
    today = datetime.now(UTC).date()
    rows = db.execute(
        select(Sale, Unit, Building, Floor, Project)
        .join(Unit, Sale.unit_id == Unit.id)
        .join(Building, Unit.building_id == Building.id)
        .join(Floor, Unit.floor_id == Floor.id)
        .join(Project, Building.project_id == Project.id)
        .where(Sale.customer_id == cid, Sale.status.in_(_LIVE_SALES))
        .order_by(Sale.created_at)
    ).all()
    props: list[PropertyOut] = []
    upcoming: list[InstallmentOut] = []
    overdue_total = Decimal(0)
    codes: dict[uuid.UUID, str] = {}
    for sale, unit, b, fl, p in rows:
        codes[sale.id] = unit.code
        insts = list(
            db.scalars(
                select(Installment)
                .where(
                    Installment.sale_id == sale.id,
                    Installment.status != InstallmentStatus.CANCELLED,
                )
                .order_by(Installment.seq)
            )
        )
        net = net_collected(db, sale.id)
        covered = allocate([i for i in insts if collectible(i)], net)
        for i in insts:
            if not collectible(i):
                continue
            remaining = i.amount - covered.get(i.id, Decimal(0))
            if remaining > 0:
                late = i.due_date < today
                if late:
                    overdue_total += remaining
                upcoming.append(
                    InstallmentOut(
                        sale_id=sale.id,
                        unit_code=unit.code,
                        seq=i.seq,
                        due_date=i.due_date,
                        amount=i.amount,
                        remaining=remaining,
                        method=i.planned_method,
                        overdue=late,
                    )
                )
        props.append(
            PropertyOut(
                sale_id=sale.id,
                unit_id=unit.id,
                project_code=p.code,
                project_name=p.name,
                building=b.code,
                unit_code=unit.code,
                unit_type=unit.unit_type.value,
                typology=unit.typology,
                floor=fl.level,
                gross_area=unit.gross_area,
                status=sale.status,
                contract_value=sale.final_price,
                paid=net,
                outstanding=max(sale.final_price - net, Decimal(0)),
                signed_at=sale.signed_at,
            )
        )
    upcoming.sort(key=lambda x: x.due_date)
    sale_ids = list(codes)
    payments = [
        PaymentOut(
            unit_code=codes[r.sale_id],
            received_on=r.received_on,
            amount=r.amount,
            method=r.method,
            kind=r.kind.value,
        )
        for r in db.scalars(
            select(Receipt)
            .where(Receipt.sale_id.in_(sale_ids))
            .order_by(Receipt.received_on.desc())
        )
    ]
    contracts = [
        ContractOut(
            id=k.id,
            unit_code=codes.get(k.sale_id, "") if k.sale_id else "",
            contract_type=k.contract_type.value,
            number=k.number,
            status=k.status,
            signed_at=k.signed_at,
            rep_number=k.rep_number,
            kol_number=k.kol_number,
            notarized_on=k.notarized_on,
        )
        for k in db.scalars(
            select(Contract)
            .where(
                Contract.sale_id.in_(sale_ids),
                Contract.status.not_in([ContractStatus.DRAFT, ContractStatus.SUPERSEDED]),
            )
            .order_by(Contract.created_at)
        )
    ]
    reservations = [
        ReservationOut(
            unit_code=u.code,
            project_code=p.code,
            status=r.status,
            reserved_at=r.reserved_at,
            expires_at=r.expires_at,
        )
        for r, u, p in db.execute(
            select(Reservation, Unit, Project)
            .join(Unit, Reservation.unit_id == Unit.id)
            .join(Building, Unit.building_id == Building.id)
            .join(Project, Building.project_id == Project.id)
            .where(Reservation.customer_id == cid, Reservation.status == ReservationStatus.ACTIVE)
        ).all()
    ]
    docs = [
        DocumentOut(
            id=d.id, doc_type=d.doc_type.value, title=d.original_filename, created_at=d.created_at
        )
        for d in db.scalars(
            select(Document)
            .where(
                Document.customer_visible.is_(True),
                Document.status == DocumentStatus.AVAILABLE,
                _owned_by(cid),
            )
            .order_by(Document.created_at.desc())
        )
    ]
    notes = [
        NoteOut(title=n.title, body=n.body, created_at=n.created_at)
        for n in db.scalars(
            select(EntityNote)
            .where(
                EntityNote.visibility == NoteVisibility.CUSTOMER_VISIBLE,
                or_(
                    (EntityNote.entity_type == NoteEntity.CUSTOMER) & (EntityNote.entity_id == cid),
                    (EntityNote.entity_type == NoteEntity.SALE)
                    & (EntityNote.entity_id.in_(sale_ids)),
                ),
            )
            .order_by(EntityNote.created_at.desc())
        )
    ]
    contracted = sum((x.contract_value for x in props), Decimal(0))
    paid = sum((x.paid for x in props), Decimal(0))
    return Overview(
        customer_name=customer_name(c),
        reference_code=c.reference_code if c else None,
        email=c.email if c else None,
        totals=Totals(
            contracted=contracted,
            paid=paid,
            outstanding=max(contracted - paid, Decimal(0)),
            overdue=overdue_total,
            next_due=next((i for i in upcoming if not i.overdue), None),
        ),
        properties=props,
        upcoming=upcoming,
        payments=payments,
        reservations=reservations,
        contracts=contracts,
        documents=docs,
        notes=notes,
    )


@router.get("/documents/{document_id}/download")
def download(document_id: uuid.UUID, request: Request, db: Db, user: Me) -> Response:
    cid = user.customer_id
    assert cid is not None
    d = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.customer_visible.is_(True),
            Document.status == DocumentStatus.AVAILABLE,
            _owned_by(cid),
        )
    )
    if d is None:  # unknown, not shared or not theirs: indistinguishable on purpose
        raise NotFound("document.not_found")
    db.add(
        DocumentAccess(
            document_id=d.id,
            user_id=user.id,
            action="download",
            ip=_valid_ip(request.client.host if request.client else None),
        )
    )
    db.commit()
    data = storage.get_object(d.storage_key)
    safe = "".join(ch for ch in d.original_filename if ch.isalnum() or ch in "._- ")[:120] or "file"
    return Response(
        content=data,
        media_type=d.mime_type,
        headers={
            "Content-Disposition": f'attachment; filename="{safe}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


# ---------------------------------------------------------------------- requests


class MyRequest(BaseModel):
    id: uuid.UUID
    reference: str
    kind: RequestKind
    status: RequestStatus
    unit_id: uuid.UUID | None
    unit_code: str | None
    project_code: str | None
    preferred_date: date | None
    preferred_slot: str | None
    message: str | None
    created_at: datetime
    updated_at: datetime


def _mine(db: Session, reqs: list[CustomerRequest]) -> list[MyRequest]:
    units = {
        u.id: (u.code, p.code)
        for u, p in db.execute(
            select(Unit, Project)
            .join(Building, Unit.building_id == Building.id)
            .join(Project, Building.project_id == Project.id)
            .where(Unit.id.in_({r.unit_id for r in reqs if r.unit_id}))
        ).all()
    }
    projects = {
        p.id: p.code
        for p in db.scalars(
            select(Project).where(Project.id.in_({r.project_id for r in reqs if r.project_id}))
        )
    }
    return [
        MyRequest(
            id=r.id,
            reference=r.reference,
            kind=r.kind,
            status=r.status,
            unit_id=r.unit_id,
            unit_code=units[r.unit_id][0] if r.unit_id in units else None,
            project_code=projects.get(r.project_id) if r.project_id else None,
            preferred_date=r.preferred_date,
            preferred_slot=r.preferred_slot,
            message=r.message,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in reqs
    ]


@router.get("/requests", response_model=list[MyRequest])
def my_requests(db: Db, user: Me) -> list[MyRequest]:
    reqs = list(
        db.scalars(
            select(CustomerRequest)
            .where(CustomerRequest.customer_id == user.customer_id)
            .order_by(CustomerRequest.created_at.desc())
        )
    )
    return _mine(db, reqs)


class NewRequest(BaseModel):
    kind: Literal[
        "RESERVATION",
        "VISIT",
        "INFORMATION",
        "DESIGN_CHANGE",
        "FOLLOW_UP",
        "FINANCIAL",
        "ACCOUNT_SUPPORT",
        "CONTRACT_DOCUMENT",
        "CONTACT",
    ]
    project_id: uuid.UUID | None = None
    unit_id: uuid.UUID | None = None
    message: str | None = Field(default=None, max_length=4000)
    preferred_date: date | None = None
    preferred_slot: Literal["morning", "afternoon", "evening"] | None = None


@router.post("/requests", response_model=MyRequest, status_code=status.HTTP_201_CREATED)
def create_request(
    body: NewRequest,
    db: Db,
    user: Me,
    request: Request,
    idempotency_key: Annotated[str | None, Header(min_length=1, max_length=128)] = None,
) -> MyRequest:
    ratelimit.check(request, f"portal-request:{user.id}")
    if body.kind == "DESIGN_CHANGE":
        # Design changes only for a unit the customer actually holds.
        owned = db.scalar(
            select(Sale.id).where(
                Sale.customer_id == user.customer_id,
                Sale.unit_id == body.unit_id,
                Sale.status.in_(_LIVE_SALES),
            )
        )
        if not owned:
            raise Forbidden("request.not_your_unit")
    req = requests.create(
        db,
        kind=RequestKind(body.kind),
        customer_id=user.customer_id,
        actor_id=user.id,
        unit_id=body.unit_id,
        project_id=body.project_id,
        message=body.message,
        preferred_date=body.preferred_date,
        preferred_slot=body.preferred_slot,
        consent=True,
        locale=user.locale,
        source="PORTAL",
        idempotency_key=idempotency_key,
        request_digest=hashlib.sha256(body.model_dump_json().encode()).hexdigest()
        if idempotency_key
        else None,
    )
    return _mine(db, [req])[0]


@router.post("/requests/{request_id}/cancel", response_model=MyRequest)
def cancel_request(request_id: uuid.UUID, db: Db, user: Me) -> MyRequest:
    assert user.customer_id is not None
    req = requests.cancel_by_customer(db, user.customer_id, request_id, user.id)
    return _mine(db, [req])[0]


# ---------------------------------------------------------------------- favorites


@router.get("/favorites", response_model=list[uuid.UUID])
def favorites(db: Db, user: Me) -> list[uuid.UUID]:
    return list(db.scalars(select(Favorite.unit_id).where(Favorite.user_id == user.id)))


@router.put("/favorites/{unit_id}", status_code=status.HTTP_204_NO_CONTENT)
def add_favorite(unit_id: uuid.UUID, db: Db, user: Me) -> None:
    requests.public_unit(db, unit_id)
    db.execute(insert(Favorite).values(user_id=user.id, unit_id=unit_id).on_conflict_do_nothing())
    db.commit()


@router.delete("/favorites/{unit_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_favorite(unit_id: uuid.UUID, db: Db, user: Me) -> None:
    db.execute(delete(Favorite).where(Favorite.user_id == user.id, Favorite.unit_id == unit_id))
    db.commit()


class PortalNotification(BaseModel):
    id: uuid.UUID
    kind: str
    payload: dict[str, object]
    created_at: datetime
    read_at: datetime | None


@router.get("/notifications", response_model=list[PortalNotification])
def notifications(db: Db, user: Me) -> list[Notification]:
    return list(
        db.scalars(
            select(Notification)
            .where(Notification.user_id == user.id, Notification.kind.like("portal_%"))
            .order_by(Notification.created_at.desc())
            .limit(50)
        )
    )
