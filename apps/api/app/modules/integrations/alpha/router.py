"""Alpha Integration screen API (FR-022). Credentials never leave the backend."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.errors import Conflict
from app.core.rbac import Permission
from app.core.security import require
from app.models.crm import Customer
from app.models.identity import User
from app.models.integration import IntegrationOutbox, OutboxStatus, SyncRun
from app.modules.common import Db, customer_name, user_names
from app.modules.integrations.alpha import outbox, service

router = APIRouter(prefix="/integrations/alpha", tags=["alpha"])
CanManage = Annotated[User, Depends(require(Permission.INTEGRATIONS_MANAGE))]


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: str
    mode: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    counts: dict[str, Any]
    error: str | None
    triggered_by_name: str | None = None


class StatusOut(BaseModel):
    mode: str
    write_enabled: bool
    base_host: str | None
    credentials_configured: bool
    capabilities: list[str]
    connection: str
    last_run: RunOut | None
    last_reconciliation: RunOut | None
    outbox: dict[str, int]
    mapped_customers: int
    customers_with_balance: int


class MappingRow(BaseModel):
    customer_id: uuid.UUID
    customer_name: str
    reference_code: str | None
    external_code: str | None
    last_synced_at: datetime | None
    messaj_balance: Decimal


class MappingIn(BaseModel):
    external_code: str | None = Field(default=None, max_length=128)


class ReconLine(BaseModel):
    customer_id: uuid.UUID
    customer_name: str
    external_code: str | None
    messaj_balance: Decimal
    alpha_balance: Decimal | None
    difference: Decimal | None
    status: str
    detail: str | None


class ReconOut(BaseModel):
    run: RunOut | None
    lines: list[ReconLine]


class OutboxRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    operation: str
    aggregate_type: str
    aggregate_id: uuid.UUID
    status: OutboxStatus
    attempts: int
    idempotency_key: str
    external_id: str | None
    last_error: str | None
    sent_at: datetime | None
    confirmed_at: datetime | None
    created_at: datetime


def _run_out(db: Db, run: SyncRun | None) -> RunOut | None:
    if run is None:
        return None
    names = user_names(db, {run.triggered_by})
    return RunOut.model_validate(run).model_copy(
        update={"triggered_by_name": names.get(run.triggered_by)}
    )


@router.get("/status", response_model=StatusOut)
def status(db: Db, _: CanManage) -> StatusOut:
    s = get_settings()
    adapter = service.get_adapter(db)
    connection = "disabled"
    if s.alpha_mode == "mock":
        connection = "mock provider (no network)"
    elif s.alpha_mode == "live" and adapter is not None:
        connection = adapter.ping() if hasattr(adapter, "ping") else "unknown"
    last = db.scalar(select(SyncRun).order_by(SyncRun.started_at.desc()).limit(1))
    last_rec, _lines = service.latest_lines(db)
    counts = dict(
        db.execute(
            select(IntegrationOutbox.status, func.count()).group_by(IntegrationOutbox.status)
        ).all()
    )
    balances = service.customer_balances(db)
    return StatusOut(
        mode=s.alpha_mode,
        write_enabled=s.alpha_write_enabled,
        base_host=urlparse(s.alpha_base_url).hostname if s.alpha_base_url else None,
        credentials_configured=bool(s.alpha_username and s.alpha_password),
        capabilities=sorted(c.value for c in adapter.capabilities()) if adapter else [],
        connection=connection,
        last_run=_run_out(db, last),
        last_reconciliation=_run_out(db, last_rec),
        outbox={str(k.value if hasattr(k, "value") else k): v for k, v in counts.items()},
        mapped_customers=len(service.mappings(db)),
        customers_with_balance=sum(1 for v in balances.values() if v > 0),
    )


@router.get("/mappings", response_model=list[MappingRow])
def list_mappings(db: Db, _: CanManage) -> list[MappingRow]:
    maps = service.mappings(db)
    balances = service.customer_balances(db)
    customers = db.scalars(
        select(Customer).where(Customer.is_archived.is_(False)).order_by(Customer.last_name)
    )
    return [
        MappingRow(
            customer_id=c.id,
            customer_name=customer_name(c),
            reference_code=c.reference_code,
            external_code=maps[c.id].external_id if c.id in maps else None,
            last_synced_at=maps[c.id].last_synced_at if c.id in maps else None,
            messaj_balance=balances.get(c.id, Decimal(0)),
        )
        for c in customers
    ]


@router.put("/mappings/{customer_id}", response_model=dict[str, str | None])
def put_mapping(
    customer_id: uuid.UUID, body: MappingIn, db: Db, _: CanManage
) -> dict[str, str | None]:
    service.ensure_customer_exists(db, customer_id)
    service.set_mapping(db, customer_id, body.external_code)
    return {"customer_id": str(customer_id), "external_code": body.external_code}


@router.post("/reconcile", response_model=RunOut)
def reconcile(db: Db, user: CanManage) -> RunOut:
    run = service.run_reconciliation(db, user.id)
    out = _run_out(db, run)
    assert out is not None
    return out


@router.get("/reconciliation", response_model=ReconOut)
def reconciliation(db: Db, _: CanManage, only_issues: bool = False) -> ReconOut:
    run, lines = service.latest_lines(db)
    names = {
        c.id: customer_name(c)
        for c in db.scalars(
            select(Customer).where(Customer.id.in_({ln.customer_id for ln in lines}))
        )
    }
    out = [
        ReconLine(
            customer_id=ln.customer_id,
            customer_name=names.get(ln.customer_id, ""),
            external_code=ln.external_code,
            messaj_balance=ln.messaj_balance,
            alpha_balance=ln.alpha_balance,
            difference=ln.difference,
            status=ln.status,
            detail=ln.detail,
        )
        for ln in lines
        if not only_issues or ln.status != "MATCH"
    ]
    order = {"DIFFERENCE": 0, "REMOTE_STATUS_UNKNOWN": 1, "UNMAPPED": 2, "MATCH": 3}
    out.sort(key=lambda r: (order.get(r.status, 9), r.customer_name))
    return ReconOut(run=_run_out(db, run), lines=out)


@router.get("/documents", response_model=list[OutboxRow])
def documents(
    db: Db,
    _: CanManage,
    status_filter: Annotated[list[OutboxStatus] | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> list[IntegrationOutbox]:
    q = select(IntegrationOutbox).order_by(IntegrationOutbox.created_at.desc()).limit(limit)
    if status_filter:
        q = q.where(IntegrationOutbox.status.in_(status_filter))
    return list(db.scalars(q))


@router.post("/dispatch", response_model=RunOut)
def dispatch(db: Db, user: CanManage) -> RunOut:
    """Send due documents. In mock mode they go to the mock provider; live WRITEs stay
    blocked while ALPHA_WRITE_ENABLED=false."""
    out = _run_out(db, service.run_dispatch(db, user.id))
    assert out is not None
    return out


@router.post("/documents/{item_id}/verify", response_model=OutboxRow)
def verify(item_id: uuid.UUID, db: Db, _: CanManage) -> IntegrationOutbox:
    adapter = service.get_adapter(db)
    if adapter is None:
        raise Conflict("integration.disabled")
    return outbox.verify(db, adapter, item_id)


@router.post("/documents/{item_id}/requeue", response_model=OutboxRow)
def requeue(item_id: uuid.UUID, db: Db, _: CanManage) -> IntegrationOutbox:
    return outbox.requeue(db, item_id)


@router.get("/runs", response_model=list[RunOut])
def runs(db: Db, _: CanManage, limit: Annotated[int, Query(ge=1, le=200)] = 30) -> list[RunOut]:
    items = list(db.scalars(select(SyncRun).order_by(SyncRun.started_at.desc()).limit(limit)))
    return [r for r in (_run_out(db, i) for i in items) if r is not None]
