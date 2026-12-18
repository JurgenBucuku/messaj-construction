"""Transactional outbox + external id mapping for the AlphaWeb accounting adapter."""

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk, str_enum


class OutboxStatus(StrEnum):
    """Synchronisation state of one outgoing document (FR-022).

    Only PENDING and FAILED are picked up automatically. A WRITE whose outcome is unknown
    (timeout, ambiguous reply) goes to REMOTE_STATUS_UNKNOWN and is NEVER retried blindly:
    it must first be verified with a READ, and an empty READ is not proof of absence.
    """

    NOT_SYNCED = "NOT_SYNCED"  # prepared but not approved for sending
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    SENT = "SENT"  # legacy: sent before confirmation states existed
    SENT_UNCONFIRMED = "SENT_UNCONFIRMED"  # remote accepted, not yet read back
    CONFIRMED = "CONFIRMED"  # read back from Alpha with its external id
    NEEDS_REVIEW = "NEEDS_REVIEW"  # a human must decide (e.g. inconclusive verification)
    REMOTE_STATUS_UNKNOWN = "REMOTE_STATUS_UNKNOWN"  # timeout/ambiguous on a WRITE
    VERIFIED_NOT_FOUND = "VERIFIED_NOT_FOUND"  # authoritative lookup: document absent
    FAILED = "FAILED"  # will be retried with backoff (only for definite, retryable errors)
    DEAD = "DEAD"  # gave up; needs a human
    SKIPPED = "SKIPPED"  # operation not supported by the verified API


class IntegrationOutbox(UUIDPk, Timestamps, Base):
    """Written in the SAME transaction as the business change (sale, receipt, customer)."""

    __tablename__ = "integration_outbox"

    target: Mapped[str] = mapped_column(String(32), default="ALPHA")
    operation: Mapped[str] = mapped_column(String(64))  # upsert_customer | create_invoice | ...
    aggregate_type: Mapped[str] = mapped_column(String(64))
    aggregate_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    payload: Mapped[dict[str, Any]]
    # Deterministic: "<operation>:<aggregate_id>:<version>" -> the same event is never sent twice.
    idempotency_key: Mapped[str] = mapped_column(String(200), unique=True)
    status: Mapped[OutboxStatus] = mapped_column(
        str_enum(OutboxStatus), default=OutboxStatus.PENDING, index=True
    )
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_error: Mapped[str | None] = mapped_column(Text)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    external_id: Mapped[str | None] = mapped_column(String(128))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ExternalReference(UUIDPk, Timestamps, Base):
    """Maps a local record to its id in an external system (e.g. Alpha customer code)."""

    __tablename__ = "external_references"
    __table_args__ = (
        UniqueConstraint("system", "local_type", "local_id"),
        UniqueConstraint("system", "external_type", "external_id"),
    )

    system: Mapped[str] = mapped_column(String(32))
    local_type: Mapped[str] = mapped_column(String(64))
    local_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    external_type: Mapped[str] = mapped_column(String(64))
    external_id: Mapped[str] = mapped_column(String(128))
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SyncRun(UUIDPk, Timestamps, Base):
    """History of synchronisation / reconciliation runs (FR-022)."""

    __tablename__ = "integration_sync_runs"

    target: Mapped[str] = mapped_column(String(32), default="ALPHA")
    kind: Mapped[str] = mapped_column(String(32))  # reconcile | dispatch | ping
    mode: Mapped[str] = mapped_column(String(16))  # mock | live | disabled
    status: Mapped[str] = mapped_column(String(16))  # OK | PARTIAL | FAILED
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    counts: Mapped[dict[str, Any]]
    error: Mapped[str | None] = mapped_column(Text)
    triggered_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


class ReconciliationLine(UUIDPk, Base):
    """Messaj Construction vs Alpha customer balance for one run.

    status: MATCH | DIFFERENCE | UNMAPPED | REMOTE_STATUS_UNKNOWN
    """

    __tablename__ = "integration_reconciliation_lines"

    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("integration_sync_runs.id"), index=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), index=True)
    external_code: Mapped[str | None] = mapped_column(String(128))
    messaj_balance: Mapped[Decimal]
    alpha_balance: Mapped[Decimal | None]
    difference: Mapped[Decimal | None]
    status: Mapped[str] = mapped_column(String(32))
    detail: Mapped[str | None] = mapped_column(Text)
