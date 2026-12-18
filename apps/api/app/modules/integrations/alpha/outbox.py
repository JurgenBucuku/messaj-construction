"""Outbox enqueue + dispatcher with retry/backoff. Run by a scheduled worker."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import Conflict, NotFound
from app.models.integration import IntegrationOutbox, OutboxStatus
from app.modules.integrations.alpha.adapter import (
    WRITE_CAPABILITIES,
    AlphaAdapter,
    AlphaAmbiguous,
    AlphaError,
    AlphaResult,
    Capability,
    LookupState,
    UnsupportedOperation,
)

MAX_ATTEMPTS = 8


def enqueue(
    db: Session,
    *,
    operation: Capability,
    aggregate_type: str,
    aggregate_id: uuid.UUID,
    version: int,
    payload: dict[str, Any],
) -> None:
    """Add an outbox row in the caller's transaction. Re-enqueueing the same version is a no-op."""
    key = f"{operation}:{aggregate_id}:{version}"
    db.execute(
        insert(IntegrationOutbox)
        .values(
            id=uuid.uuid4(),
            target="ALPHA",
            operation=operation.value,
            aggregate_type=aggregate_type,
            aggregate_id=aggregate_id,
            payload=payload,
            idempotency_key=key,
            status=OutboxStatus.PENDING.value,
            attempts=0,
        )
        .on_conflict_do_nothing(index_elements=["idempotency_key"])
    )


def _backoff(attempts: int) -> timedelta:
    return timedelta(seconds=min(30 * 2**attempts, 6 * 3600))


Sender = Callable[[AlphaAdapter, IntegrationOutbox], AlphaResult]


def _writes_allowed(adapter: AlphaAdapter) -> bool:
    """Live WRITEs need ALPHA_WRITE_ENABLED=true; the mock provider never reaches Alpha."""
    from app.modules.integrations.alpha.mock import MockAlphaAdapter

    return isinstance(adapter, MockAlphaAdapter) or get_settings().alpha_write_enabled


def _confirm(adapter: AlphaAdapter, row: IntegrationOutbox, now: datetime) -> None:
    """Read the document back. Only a positive READ confirms it."""
    if Capability.READ_DOCUMENT not in adapter.capabilities():
        return  # stays SENT_UNCONFIRMED until it can be verified
    try:
        found = adapter.find_document(row.idempotency_key)
    except AlphaError:
        return
    if found.state == LookupState.FOUND:
        row.status, row.confirmed_at = OutboxStatus.CONFIRMED, now
        row.external_id = found.external_id or row.external_id


def dispatch_pending(
    db: Session, adapter: AlphaAdapter, senders: dict[str, Sender], batch: int = 50
) -> int:
    """Send due outbox rows. `FOR UPDATE SKIP LOCKED` lets several workers run safely.

    * definite, retryable error  -> FAILED with backoff (picked up again)
    * ambiguous outcome (timeout) -> REMOTE_STATUS_UNKNOWN, never retried automatically
    * live writes disabled        -> row left PENDING, nothing is sent
    """
    now = datetime.now(UTC)
    rows = db.scalars(
        select(IntegrationOutbox)
        .where(
            IntegrationOutbox.status.in_([OutboxStatus.PENDING, OutboxStatus.FAILED]),
            IntegrationOutbox.next_attempt_at <= func.now(),
        )
        .order_by(IntegrationOutbox.created_at)
        .limit(batch)
        .with_for_update(skip_locked=True)
    ).all()
    processed = 0
    for row in rows:
        try:
            cap = Capability(row.operation)
        except ValueError:
            row.status, row.last_error = OutboxStatus.SKIPPED, "unknown operation"
            continue
        if cap in WRITE_CAPABILITIES and not _writes_allowed(adapter):
            row.last_error = "Alpha WRITE disabled (ALPHA_WRITE_ENABLED=false)"
            continue
        processed += 1
        row.attempts += 1
        try:
            if cap not in adapter.capabilities() or row.operation not in senders:
                raise UnsupportedOperation(cap)
            result = senders[row.operation](adapter, row)
            row.status, row.sent_at, row.last_error = OutboxStatus.SENT_UNCONFIRMED, now, None
            row.external_id = result.external_id
            _confirm(adapter, row, now)
        except UnsupportedOperation as exc:
            row.status, row.last_error = OutboxStatus.SKIPPED, str(exc)
        except AlphaAmbiguous as exc:
            row.status, row.last_error = OutboxStatus.REMOTE_STATUS_UNKNOWN, str(exc)[:2000]
        except AlphaError as exc:
            dead = not exc.retryable or row.attempts >= MAX_ATTEMPTS
            row.status = OutboxStatus.DEAD if dead else OutboxStatus.FAILED
            row.last_error = str(exc)[:2000]
            row.next_attempt_at = now + _backoff(row.attempts)
    db.commit()
    return processed


def verify(db: Session, adapter: AlphaAdapter, item_id: uuid.UUID) -> IntegrationOutbox:
    """Resolve an uncertain row by READ. An empty or partial READ is not proof of absence."""
    row = db.scalar(
        select(IntegrationOutbox).where(IntegrationOutbox.id == item_id).with_for_update()
    )
    if row is None:
        raise NotFound("integration.not_found")
    if row.status not in (
        OutboxStatus.REMOTE_STATUS_UNKNOWN,
        OutboxStatus.SENT_UNCONFIRMED,
        OutboxStatus.NEEDS_REVIEW,
    ):
        raise Conflict("integration.invalid_state")
    now = datetime.now(UTC)
    try:
        found = adapter.find_document(row.idempotency_key)
    except UnsupportedOperation:
        row.status, row.last_error = OutboxStatus.NEEDS_REVIEW, "READ not supported: check manually"
        db.commit()
        return row
    except AlphaError as exc:
        row.last_error = f"verification failed: {exc}"[:2000]
        db.commit()
        return row
    if found.state == LookupState.FOUND:
        row.status, row.confirmed_at = OutboxStatus.CONFIRMED, now
        row.external_id = found.external_id or row.external_id
        row.last_error = None
    elif found.state == LookupState.NOT_FOUND_VERIFIED:
        row.status, row.last_error = OutboxStatus.VERIFIED_NOT_FOUND, None
    else:
        row.status = OutboxStatus.NEEDS_REVIEW
        row.last_error = "inconclusive READ: not treated as absent"
    db.commit()
    return row


def requeue(db: Session, item_id: uuid.UUID) -> IntegrationOutbox:
    """Manual resend: only for rows proven absent, failed definitively or never sent."""
    row = db.scalar(
        select(IntegrationOutbox).where(IntegrationOutbox.id == item_id).with_for_update()
    )
    if row is None:
        raise NotFound("integration.not_found")
    if row.status not in (
        OutboxStatus.VERIFIED_NOT_FOUND,
        OutboxStatus.FAILED,
        OutboxStatus.DEAD,
        OutboxStatus.NOT_SYNCED,
    ):
        # REMOTE_STATUS_UNKNOWN / NEEDS_REVIEW must be verified first: no blind retry.
        raise Conflict("integration.verify_first")
    row.status, row.next_attempt_at, row.last_error = OutboxStatus.PENDING, datetime.now(UTC), None
    db.commit()
    return row
