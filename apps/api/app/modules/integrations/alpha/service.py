"""Alpha integration use-cases (FR-022): adapter selection, dispatch, reconciliation.

Mode (ALPHA_MODE):
  disabled -> nothing runs
  mock     -> deterministic MockAlphaAdapter (development / staging)
  live     -> LiveAlphaAdapter, only in production; it is inert until schemas are verified
              and WRITEs additionally need ALPHA_WRITE_ENABLED=true
"""

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import Conflict
from app.models.crm import Customer
from app.models.integration import (
    ExternalReference,
    IntegrationOutbox,
    ReconciliationLine,
    SyncRun,
)
from app.models.sales import Installment, InstallmentStatus, Receipt, ReceiptKind, Sale, SaleStatus
from app.modules.integrations.alpha.adapter import (
    AlphaAdapter,
    AlphaAmbiguous,
    AlphaCollection,
    AlphaCustomer,
    AlphaError,
    AlphaInvoiceLine,
    AlphaResult,
    AlphaSalesInvoice,
    Capability,
)
from app.modules.integrations.alpha.mock import MockAlphaAdapter
from app.modules.integrations.alpha.outbox import Sender, dispatch_pending

SYSTEM = "ALPHA"
CUSTOMER = "customer"


def customer_balances(db: Session) -> dict[uuid.UUID, Decimal]:
    """Messaj Construction receivable per customer: open installments minus net cash/bank collections."""
    sales = list(
        db.scalars(
            select(Sale).where(Sale.status.notin_([SaleStatus.CANCELLED, SaleStatus.REVOKED]))
        )
    )
    ids = [s.id for s in sales]
    due: dict[uuid.UUID, Decimal] = defaultdict(Decimal)
    for i in db.scalars(select(Installment).where(Installment.sale_id.in_(ids))):
        if i.status != InstallmentStatus.CANCELLED and i.planned_method.value != "CLEARING":
            due[i.sale_id] += i.amount
    net: dict[uuid.UUID, Decimal] = defaultdict(Decimal)
    for r in db.scalars(select(Receipt).where(Receipt.sale_id.in_(ids))):
        net[r.sale_id] += r.amount if r.kind == ReceiptKind.PAYMENT else -r.amount
    out: dict[uuid.UUID, Decimal] = defaultdict(Decimal)
    for s in sales:
        out[s.customer_id] += max(due[s.id] - net[s.id], Decimal(0))
    return dict(out)


def mappings(db: Session) -> dict[uuid.UUID, ExternalReference]:
    return {
        r.local_id: r
        for r in db.scalars(
            select(ExternalReference).where(
                ExternalReference.system == SYSTEM, ExternalReference.local_type == CUSTOMER
            )
        )
    }


def get_adapter(db: Session) -> AlphaAdapter | None:
    mode = get_settings().alpha_mode
    if mode == "disabled":
        return None
    if mode == "mock":
        balances = customer_balances(db)
        ledger = {
            ref.external_id: balances.get(cid, Decimal(0)) for cid, ref in mappings(db).items()
        }
        mock = MockAlphaAdapter(ledger=ledger)
        # The mock "remote" = documents it already accepted (persisted on the outbox rows).
        for row in db.scalars(
            select(IntegrationOutbox).where(IntegrationOutbox.external_id.is_not(None))
        ):
            assert row.external_id is not None
            mock.sent[row.idempotency_key] = AlphaResult(external_id=row.external_id)
        return mock
    from app.modules.integrations.alpha.live import LiveAlphaAdapter

    return LiveAlphaAdapter()


def set_mapping(db: Session, customer_id: uuid.UUID, external_code: str | None) -> None:
    existing = db.scalar(
        select(ExternalReference).where(
            ExternalReference.system == SYSTEM,
            ExternalReference.local_type == CUSTOMER,
            ExternalReference.local_id == customer_id,
        )
    )
    code = (external_code or "").strip()
    if not code:
        if existing is not None:
            db.delete(existing)
        db.commit()
        return
    clash = db.scalar(
        select(ExternalReference).where(
            ExternalReference.system == SYSTEM,
            ExternalReference.external_type == "klient",
            ExternalReference.external_id == code,
        )
    )
    if clash is not None and clash.local_id != customer_id:
        raise Conflict("integration.code_taken")
    if existing is None:
        db.add(
            ExternalReference(
                system=SYSTEM,
                local_type=CUSTOMER,
                local_id=customer_id,
                external_type="klient",
                external_id=code,
            )
        )
    else:
        existing.external_id = code
    db.commit()


# --------------------------------------------------------------------------- dispatch


def _customer(adapter: AlphaAdapter, row: IntegrationOutbox) -> AlphaResult:
    p = row.payload
    return adapter.upsert_customer(
        AlphaCustomer(
            external_code=p.get("customer_id") or p.get("external_code") or str(row.aggregate_id),
            name=p.get("name", ""),
            tax_id=p.get("tax_id"),
            email=p.get("email"),
            phone=p.get("phone"),
            address=p.get("address"),
        ),
        idempotency_key=row.idempotency_key,
    )


def _invoice(adapter: AlphaAdapter, row: IntegrationOutbox) -> AlphaResult:
    p = row.payload
    amount = Decimal(p.get("amount", "0"))
    return adapter.create_sales_invoice(
        AlphaSalesInvoice(
            customer_external_code=p.get("customer_code", ""),
            issue_date=datetime.now(UTC).date(),
            currency=p.get("currency", "EUR"),
            lines=(
                AlphaInvoiceLine("UNIT", p.get("contract", ""), Decimal(1), amount, Decimal(0)),
            ),
            reference=p.get("contract", row.idempotency_key),
        ),
        idempotency_key=row.idempotency_key,
    )


def _collection(adapter: AlphaAdapter, row: IntegrationOutbox) -> AlphaResult:
    p = row.payload
    return adapter.record_collection(
        AlphaCollection(
            customer_external_code=p.get("customer_code", ""),
            invoice_external_id=None,
            amount=Decimal(p.get("amount", "0")),
            currency=p.get("currency", "EUR"),
            method=p.get("method", "BANK"),
            received_on=date.fromisoformat(
                p.get("received_on", datetime.now(UTC).date().isoformat())
            ),
            reference=row.idempotency_key,
        ),
        idempotency_key=row.idempotency_key,
    )


SENDERS: dict[str, Sender] = {
    Capability.UPSERT_CUSTOMER.value: _customer,
    Capability.CREATE_SALES_INVOICE.value: _invoice,
    Capability.RECORD_COLLECTION.value: _collection,
}


def run_dispatch(db: Session, user_id: uuid.UUID | None) -> SyncRun:
    adapter = get_adapter(db)
    run = SyncRun(
        kind="dispatch",
        mode=get_settings().alpha_mode,
        status="OK",
        started_at=datetime.now(UTC),
        counts={},
        triggered_by=user_id,
    )
    if adapter is None:
        run.status, run.error = "FAILED", "Alpha integration disabled"
    else:
        try:
            run.counts = {"processed": dispatch_pending(db, adapter, SENDERS)}
        except AlphaError as exc:
            run.status, run.error = "FAILED", str(exc)[:2000]
    run.finished_at = datetime.now(UTC)
    db.add(run)
    db.commit()
    return run


# --------------------------------------------------------------------------- reconciliation


def run_reconciliation(
    db: Session, user_id: uuid.UUID | None, adapter: AlphaAdapter | None = None
) -> SyncRun:
    """Compare every customer's Messaj Construction balance with Alpha (READ only, never writes)."""
    adapter = adapter or get_adapter(db)
    run = SyncRun(
        kind="reconcile",
        mode=get_settings().alpha_mode,
        status="OK",
        started_at=datetime.now(UTC),
        counts={},
        triggered_by=user_id,
    )
    db.add(run)
    db.flush()
    counts: dict[str, Any] = defaultdict(int)
    if adapter is None or Capability.READ_CUSTOMER_BALANCE not in adapter.capabilities():
        run.status = "FAILED"
        run.error = "READ of customer balances is not available in this mode"
        run.finished_at = datetime.now(UTC)
        db.commit()
        return run
    balances = customer_balances(db)
    maps = mappings(db)
    customer_ids = set(balances) | set(maps)
    for cid in sorted(customer_ids, key=str):
        messaj = balances.get(cid, Decimal(0))
        ref = maps.get(cid)
        line = ReconciliationLine(run_id=run.id, customer_id=cid, messaj_balance=messaj)
        if ref is None:
            line.status = "UNMAPPED"
        else:
            line.external_code = ref.external_id
            try:
                remote = adapter.get_customer_balance(ref.external_id)
            except AlphaAmbiguous as exc:
                remote, line.detail = None, str(exc)[:500]
            except AlphaError as exc:
                remote, line.detail = None, str(exc)[:500]
            if remote is None:
                # Empty READ: unknown, never assumed to be zero or "customer missing".
                line.status = "REMOTE_STATUS_UNKNOWN"
                line.detail = line.detail or "no balance returned by Alpha"
            else:
                line.alpha_balance = remote.balance
                line.difference = remote.balance - messaj
                line.status = "MATCH" if line.difference == 0 else "DIFFERENCE"
                ref.last_synced_at = datetime.now(UTC)
        counts[line.status] += 1
        db.add(line)
    run.counts = dict(counts)
    run.status = "PARTIAL" if counts.get("REMOTE_STATUS_UNKNOWN") else "OK"
    run.finished_at = datetime.now(UTC)
    db.commit()
    return run


def latest_lines(db: Session) -> tuple[SyncRun | None, list[ReconciliationLine]]:
    run = db.scalar(
        select(SyncRun)
        .where(SyncRun.kind == "reconcile")
        .order_by(SyncRun.started_at.desc())
        .limit(1)
    )
    if run is None:
        return None, []
    return run, list(
        db.scalars(select(ReconciliationLine).where(ReconciliationLine.run_id == run.id))
    )


def customer_alpha(db: Session, customer_id: uuid.UUID) -> dict[str, Any]:
    ref = mappings(db).get(customer_id)
    line = db.scalar(
        select(ReconciliationLine)
        .join(SyncRun, SyncRun.id == ReconciliationLine.run_id)
        .where(ReconciliationLine.customer_id == customer_id)
        .order_by(SyncRun.started_at.desc())
        .limit(1)
    )
    return {
        "mode": get_settings().alpha_mode,
        "mapped": ref is not None,
        "external_code": ref.external_id if ref else None,
        "last_synced_at": ref.last_synced_at if ref else None,
        "messaj_balance": line.messaj_balance if line else None,
        "alpha_balance": line.alpha_balance if line else None,
        "difference": line.difference if line else None,
        "status": line.status if line else None,
    }


def ensure_customer_exists(db: Session, customer_id: uuid.UUID) -> None:
    if db.get(Customer, customer_id) is None:
        from app.core.errors import NotFound

        raise NotFound("customer.not_found")
