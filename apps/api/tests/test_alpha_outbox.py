import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.integration import IntegrationOutbox, OutboxStatus
from app.modules.integrations.alpha.adapter import AlphaAdapter, AlphaResult, Capability
from app.modules.integrations.alpha.mock import MockAlphaAdapter
from app.modules.integrations.alpha.outbox import dispatch_pending, enqueue

pytestmark = pytest.mark.db


def _send_customer(adapter: AlphaAdapter, row: IntegrationOutbox) -> AlphaResult:
    from app.modules.integrations.alpha.adapter import AlphaCustomer

    return adapter.upsert_customer(
        AlphaCustomer(**row.payload), idempotency_key=row.idempotency_key
    )


def test_outbox_is_idempotent_and_dispatches(db: Session) -> None:
    cid = uuid.uuid4()
    payload = {
        "external_code": str(cid),
        "name": "Demo",
        "tax_id": None,
        "email": None,
        "phone": None,
        "address": None,
    }
    for _ in range(2):  # same event enqueued twice (retry, double click) -> one row
        enqueue(
            db,
            operation=Capability.UPSERT_CUSTOMER,
            aggregate_type="customer",
            aggregate_id=cid,
            version=1,
            payload=payload,
        )
    enqueue(
        db,
        operation=Capability.RECORD_COST,
        aggregate_type="cost",
        aggregate_id=cid,
        version=1,
        payload={},
    )
    db.commit()
    assert len(db.scalars(select(IntegrationOutbox)).all()) == 2

    adapter = MockAlphaAdapter()
    assert dispatch_pending(db, adapter, {"upsert_customer": _send_customer}) == 2
    statuses = {r.operation: r.status for r in db.scalars(select(IntegrationOutbox))}
    assert statuses == {
        "upsert_customer": OutboxStatus.CONFIRMED,
        "record_cost": OutboxStatus.SKIPPED,
    }
    assert len(adapter.sent) == 1
