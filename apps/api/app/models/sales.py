"""Reservations, sales, contracts, installment plans and receipts (R04-R06, R10, R11, FR-014..023).

Three separate concepts (never mixed):
  * commercial agreement  -> Reservation terms, then Sale (one per unit, carries the value)
  * legal documents       -> Contract rows (promise, final, amendment, revocation ...) of a Sale
  * financial transactions-> Installment (planned) and Receipt (actual cash/bank collection)

Integrity rules enforced in the database, not only in code:
  * at most one ACTIVE reservation per unit          (partial unique index)
  * at most one open (not cancelled/revoked) sale    (partial unique index)
  * a unit is never in a reservation/sale AND a clearing allocation at once (trigger)
  * amounts are positive NUMERIC(14,2)               (check constraints)
  * receipts are never deleted; corrections are REVERSAL rows pointing to the original
  * negotiated terms are snapshots: later list-price changes never touch them
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Area, Base, Timestamps, UUIDPk, str_enum


class ReservationStatus(StrEnum):
    ACTIVE = "ACTIVE"
    CONVERTED = "CONVERTED"  # became a sale
    EXPIRED = "EXPIRED"
    RELEASED = "RELEASED"
    CANCELLED = "CANCELLED"


class SaleStatus(StrEnum):
    DRAFT = "DRAFT"
    CONTRACTED = "CONTRACTED"
    COMPLETED = "COMPLETED"  # fully paid / handed over
    CANCELLED = "CANCELLED"
    REVOKED = "REVOKED"  # promise of sale revoked by an approved revocation agreement


class ContractType(StrEnum):
    PROMISE = "PROMISE"  # Promise of Sale Agreement (kontratë premtimi)
    FINAL = "FINAL"  # Final Sales Agreement
    REVOCATION = "REVOCATION"  # Revocation Agreement
    AMENDMENT = "AMENDMENT"  # Amendment / Addendum
    CLEARING = "CLEARING"  # Clearing (compensation) agreement


class ContractStatus(StrEnum):
    DRAFT = "DRAFT"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    ISSUED = "ISSUED"  # generated, awaiting signature
    SIGNED = "SIGNED"  # signed / active
    SUPERSEDED = "SUPERSEDED"  # replaced by a newer version before signature
    FINALIZED = "FINALIZED"  # promise fulfilled by a signed final contract
    REVOKED = "REVOKED"  # promise revoked by an approved revocation
    CANCELLED = "CANCELLED"
    VOID = "VOID"  # legacy: contract of a cancelled sale


class PaymentMethod(StrEnum):
    CASH = "CASH"
    BANK = "BANK"
    # Planned only: settled through a clearing/compensation agreement, never a collection.
    CLEARING = "CLEARING"


class SettlementMethod(StrEnum):
    BANK = "BANK"
    CASH = "CASH"
    MIXED = "MIXED"
    CLEARING = "CLEARING"


class ApprovalStatus(StrEnum):
    NOT_REQUIRED = "NOT_REQUIRED"
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class InstallmentStatus(StrEnum):
    PENDING = "PENDING"
    PARTIAL = "PARTIAL"
    PAID = "PAID"
    CANCELLED = "CANCELLED"


class ReceiptKind(StrEnum):
    PAYMENT = "PAYMENT"
    REVERSAL = "REVERSAL"


class Reservation(UUIDPk, Timestamps, Base):
    __tablename__ = "reservations"
    __audited__ = True
    __table_args__ = (
        Index(
            "uq_reservations_active_unit",
            "unit_id",
            unique=True,
            postgresql_where=text("status = 'ACTIVE'"),
        ),
        CheckConstraint("expires_at > reserved_at", name="expiry_after_start"),
    )

    unit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("units.id"), index=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), index=True)
    agent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    status: Mapped[ReservationStatus] = mapped_column(
        str_enum(ReservationStatus), default=ReservationStatus.ACTIVE, index=True
    )
    reserved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    deposit_amount: Mapped[Decimal | None]
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    close_reason: Mapped[str | None] = mapped_column(Text)

    # --- negotiated commercial terms (FR-014); NULL on reservations made before v8 ---
    contract_area: Mapped[Decimal | None] = mapped_column(Area)
    list_price: Mapped[Decimal | None]  # unit list price at the time of reservation
    list_price_per_m2: Mapped[Decimal | None]
    negotiated_price_per_m2: Mapped[Decimal | None]
    agreement_total: Mapped[Decimal | None]
    discount_amount: Mapped[Decimal | None]
    discount_pct: Mapped[Decimal | None] = mapped_column(Numeric(7, 3))
    currency: Mapped[str] = mapped_column(String(3), default="EUR", server_default="EUR")
    # --- payment agreement (FR-015) ---
    settlement_method: Mapped[SettlementMethod | None] = mapped_column(str_enum(SettlementMethod))
    planned_bank_amount: Mapped[Decimal | None]
    planned_cash_amount: Mapped[Decimal | None]
    planned_clearing_amount: Mapped[Decimal | None]
    # --- discount approval ---
    approval_status: Mapped[ApprovalStatus] = mapped_column(
        str_enum(ApprovalStatus),
        default=ApprovalStatus.NOT_REQUIRED,
        server_default=ApprovalStatus.NOT_REQUIRED.value,
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approval_note: Mapped[str | None] = mapped_column(Text)


class ReservationInstallment(UUIDPk, Timestamps, Base):
    """Planned payment schedule agreed at reservation; copied to the sale on conversion."""

    __tablename__ = "reservation_installments"
    __audited__ = True
    __table_args__ = (
        UniqueConstraint("reservation_id", "seq"),
        CheckConstraint("amount > 0", name="amount_positive"),
    )

    reservation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reservations.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    due_date: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal]
    planned_method: Mapped[PaymentMethod] = mapped_column(str_enum(PaymentMethod))
    description: Mapped[str | None] = mapped_column(String(200))


class Sale(UUIDPk, Timestamps, Base):
    __tablename__ = "sales"
    __audited__ = True
    __table_args__ = (
        Index(
            "uq_sales_open_unit",
            "unit_id",
            unique=True,
            postgresql_where=text("status NOT IN ('CANCELLED', 'REVOKED')"),
        ),
        CheckConstraint("final_price > 0", name="final_price_positive"),
    )

    unit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("units.id"), index=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), index=True)
    reservation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("reservations.id"))
    agent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    status: Mapped[SaleStatus] = mapped_column(str_enum(SaleStatus), default=SaleStatus.DRAFT)
    list_price: Mapped[Decimal]
    final_price: Mapped[Decimal]
    currency: Mapped[str] = mapped_column(String(3), default="EUR")
    signed_at: Mapped[date | None] = mapped_column(Date)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    # Snapshot of the negotiated terms (FR-014/015), copied from the reservation.
    contract_area: Mapped[Decimal | None] = mapped_column(Area)
    list_price_per_m2: Mapped[Decimal | None]
    negotiated_price_per_m2: Mapped[Decimal | None]
    settlement_method: Mapped[SettlementMethod | None] = mapped_column(str_enum(SettlementMethod))
    planned_bank_amount: Mapped[Decimal | None]
    planned_cash_amount: Mapped[Decimal | None]
    planned_clearing_amount: Mapped[Decimal | None]
    unit_released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Contract(UUIDPk, Timestamps, Base):
    __tablename__ = "contracts"
    __audited__ = True
    __table_args__ = (
        UniqueConstraint("sale_id", "version"),
        CheckConstraint(
            "sale_id IS NOT NULL OR clearing_agreement_id IS NOT NULL", name="has_agreement"
        ),
        Index("ix_contracts_rep_kol", "rep_number", "kol_number"),
    )

    # The commercial agreement: a Sale, or (for CLEARING contracts) a clearing agreement.
    sale_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sales.id"), index=True)
    clearing_agreement_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("clearing_agreements.id"), index=True
    )
    contract_type: Mapped[ContractType] = mapped_column(
        str_enum(ContractType), default=ContractType.PROMISE, server_default="PROMISE"
    )
    parent_contract_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("contracts.id"))
    number: Mapped[str] = mapped_column(String(48), unique=True)  # e.g. BON-2026-0001
    version: Mapped[int] = mapped_column(Integer, default=1)
    template_code: Mapped[str] = mapped_column(String(64))
    locale: Mapped[str] = mapped_column(String(2), default="sq")
    status: Mapped[ContractStatus] = mapped_column(
        str_enum(ContractStatus), default=ContractStatus.DRAFT
    )
    document_media_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("media_assets.id"))
    # DOCX template version used to generate this contract (kept even if the template changes).
    template_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("contract_templates.id"), default=None
    )
    template_version: Mapped[int | None] = mapped_column(Integer, default=None)
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Notarial register (FR-016). Strings: preserve the notary's original formatting.
    # NOT unique: numbering restarts per notary and per year.
    rep_number: Mapped[str | None] = mapped_column(String(32))
    kol_number: Mapped[str | None] = mapped_column(String(32))
    notarized_on: Mapped[date | None] = mapped_column(Date)
    notary_name: Mapped[str | None] = mapped_column(String(200))
    reference_number: Mapped[str | None] = mapped_column(String(64))
    # Terms snapshot printed on the contract.
    contract_area: Mapped[Decimal | None] = mapped_column(Area)
    price_per_m2: Mapped[Decimal | None]
    total_amount: Mapped[Decimal | None]
    currency: Mapped[str] = mapped_column(String(3), default="EUR", server_default="EUR")
    # Revocation workflow (FR-023).
    reason: Mapped[str | None] = mapped_column(Text)
    review: Mapped[dict[str, Any] | None]
    requested_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Installment(UUIDPk, Timestamps, Base):
    __tablename__ = "installments"
    __audited__ = True
    __table_args__ = (
        UniqueConstraint("sale_id", "seq"),
        UniqueConstraint("id", "sale_id"),
        CheckConstraint("amount > 0", name="amount_positive"),
    )

    sale_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sales.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    due_date: Mapped[date] = mapped_column(Date, index=True)
    amount: Mapped[Decimal]
    planned_method: Mapped[PaymentMethod] = mapped_column(str_enum(PaymentMethod))
    description: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[InstallmentStatus] = mapped_column(
        str_enum(InstallmentStatus), default=InstallmentStatus.PENDING
    )


class Receipt(UUIDPk, Timestamps, Base):
    """A cash/bank collection. Immutable once posted; corrected only by a REVERSAL row."""

    __tablename__ = "receipts"
    __audited__ = True
    __table_args__ = (
        ForeignKeyConstraint(
            ["installment_id", "sale_id"],
            ["installments.id", "installments.sale_id"],
            name="fk_receipts_installment_sale",
        ),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint(
            "(kind = 'REVERSAL') = (reverses_receipt_id IS NOT NULL)", name="reversal_link"
        ),
        # Clearing compensation is never a cash/bank collection (FR-015/025).
        CheckConstraint("method IN ('CASH', 'BANK')", name="collection_method"),
    )

    sale_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sales.id"), index=True)
    installment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("installments.id"))
    kind: Mapped[ReceiptKind] = mapped_column(str_enum(ReceiptKind), default=ReceiptKind.PAYMENT)
    reverses_receipt_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("receipts.id"), unique=True
    )
    amount: Mapped[Decimal]
    currency: Mapped[str] = mapped_column(String(3), default="EUR")
    method: Mapped[PaymentMethod] = mapped_column(str_enum(PaymentMethod))
    received_on: Mapped[date] = mapped_column(Date, index=True)
    bank_reference: Mapped[str | None] = mapped_column(String(100))
    note: Mapped[str | None] = mapped_column(Text)
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    # Client-supplied key so a double-click / retry never records the same payment twice.
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True)


class NotificationChannel(StrEnum):
    IN_APP = "IN_APP"
    EMAIL = "EMAIL"


class Notification(UUIDPk, Base):
    """Collection reminders and reservation expiry alerts (R06, R11).

    `dedupe_key` (e.g. "installment-due:<id>:2026-12-01") guarantees a reminder is
    produced at most once even if the scheduler runs twice.
    """

    __tablename__ = "notifications"

    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    channel: Mapped[NotificationChannel] = mapped_column(str_enum(NotificationChannel))
    kind: Mapped[str] = mapped_column(String(64))
    dedupe_key: Mapped[str] = mapped_column(String(200), unique=True)
    payload: Mapped[dict[str, Any]]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
