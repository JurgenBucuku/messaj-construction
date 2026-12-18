"""Customer Requests from the public website and the Customer Portal.

A request never reserves or blocks inventory by itself: only an authorised staff approval
creates the Reservation, transactionally, through the normal inventory service.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk, str_enum


class RequestKind(StrEnum):
    RESERVATION = "RESERVATION"
    INFORMATION = "INFORMATION"
    VISIT = "VISIT"
    FOLLOW_UP = "FOLLOW_UP"
    DESIGN_CHANGE = "DESIGN_CHANGE"
    FINANCIAL = "FINANCIAL"
    CONTRACT_DOCUMENT = "CONTRACT_DOCUMENT"
    ACCOUNT_SUPPORT = "ACCOUNT_SUPPORT"
    CONTACT = "CONTACT"  # public contact form (may be anonymous)


class RequestStatus(StrEnum):
    NEW = "NEW"
    ASSIGNED = "ASSIGNED"
    IN_PROGRESS = "IN_PROGRESS"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CLOSED = "CLOSED"
    CANCELLED = "CANCELLED"  # withdrawn by the customer


ACTIVE_STATUSES = (
    RequestStatus.NEW,
    RequestStatus.ASSIGNED,
    RequestStatus.IN_PROGRESS,
    RequestStatus.PENDING_APPROVAL,
)


class CustomerRequest(UUIDPk, Timestamps, Base):
    __tablename__ = "customer_requests"
    __audited__ = True
    __table_args__ = (
        # One active reservation request per customer and unit (race-safe, enforced by PG).
        Index(
            "uq_active_reservation_request",
            "customer_id",
            "unit_id",
            unique=True,
            postgresql_where=text(
                "kind = 'RESERVATION' AND status IN "
                "('NEW','ASSIGNED','IN_PROGRESS','PENDING_APPROVAL')"
            ),
        ),
        Index("ix_customer_requests_status", "status"),
        UniqueConstraint("customer_id", "idempotency_key"),
        CheckConstraint(
            "customer_id IS NOT NULL OR contact_email IS NOT NULL",
            name="ck_customer_requests_has_contact",
        ),
    )

    idempotency_key: Mapped[str | None] = mapped_column(String(128), default=None)
    request_digest: Mapped[str | None] = mapped_column(String(64), default=None)
    __audit_exclude__ = frozenset({"idempotency_key", "request_digest"})

    reference: Mapped[str] = mapped_column(String(20), unique=True)
    kind: Mapped[RequestKind] = mapped_column(str_enum(RequestKind))
    status: Mapped[RequestStatus] = mapped_column(
        str_enum(RequestStatus), default=RequestStatus.NEW
    )
    customer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("customers.id"), index=True)
    # Contact details for anonymous inquiries (no account yet).
    contact_name: Mapped[str | None] = mapped_column(String(200))
    contact_email: Mapped[str | None] = mapped_column(String(254))
    contact_phone: Mapped[str | None] = mapped_column(String(32))
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id"), index=True)
    unit_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("units.id"), index=True)
    preferred_date: Mapped[date | None] = mapped_column(Date)
    preferred_slot: Mapped[str | None] = mapped_column(String(16))  # morning | afternoon | evening
    message: Mapped[str | None] = mapped_column(Text)
    assigned_to_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    reservation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("reservations.id"))
    source: Mapped[str] = mapped_column(String(16), default="WEB")
    locale: Mapped[str] = mapped_column(String(2), default="sq")
    consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    proposed_due_date: Mapped[date | None]
    proposed_price_per_m2: Mapped[Decimal | None]
    decision_note: Mapped[str | None] = mapped_column(Text)


class CustomerRequestEvent(UUIDPk, Base):
    """Append-only history: creation, assignment, status changes, approvals."""

    __tablename__ = "customer_request_events"

    request_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customer_requests.id"), index=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(32))
    from_status: Mapped[str | None] = mapped_column(String(32))
    to_status: Mapped[str | None] = mapped_column(String(32))
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


class RequestRoute(Timestamps, Base):
    __tablename__ = "request_routes"
    __audited__ = True

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id"))
    kind: Mapped[RequestKind] = mapped_column(str_enum(RequestKind))
    recipient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    auto_assign: Mapped[bool] = mapped_column(default=False)


class Favorite(Base):
    __tablename__ = "favorites"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    unit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("units.id"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


class AuthTokenKind(StrEnum):
    VERIFY_EMAIL = "VERIFY_EMAIL"
    RESET_PASSWORD = "RESET_PASSWORD"  # noqa: S105 - token kind, not a secret


class AuthToken(UUIDPk, Base):
    """Single-use, hashed (SHA-256) tokens for email verification and password reset."""

    __tablename__ = "auth_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[AuthTokenKind] = mapped_column(str_enum(AuthTokenKind))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


__all__ = [
    "ACTIVE_STATUSES",
    "AuthToken",
    "AuthTokenKind",
    "CustomerRequest",
    "CustomerRequestEvent",
    "Favorite",
    "RequestKind",
    "RequestStatus",
]
