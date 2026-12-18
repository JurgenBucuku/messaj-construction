"""Clearing / compensation agreements (FR-025).

Messaj Construction transfers property units to a partner (contractor, supplier) in exchange for works,
materials or services. Compensation is recorded here, never as a cash/bank Receipt.

  property_value     = sum(ClearingUnit.agreed_value)
  compensation_value = sum(ClearingItem.agreed_value)
  difference         = property_value - compensation_value
                       > 0: the partner owes Messaj Construction the difference
                       < 0: Messaj Construction owes the partner the difference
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
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk, str_enum
from app.models.sales import SettlementMethod


class ClearingStatus(StrEnum):
    DRAFT = "DRAFT"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    ACTIVE = "ACTIVE"
    PARTIALLY_SETTLED = "PARTIALLY_SETTLED"
    FULLY_SETTLED = "FULLY_SETTLED"
    CANCELLED = "CANCELLED"


class ClearingItemCategory(StrEnum):
    CONSTRUCTION_WORKS = "CONSTRUCTION_WORKS"
    MATERIALS = "MATERIALS"
    SUPPLIER_SERVICES = "SUPPLIER_SERVICES"
    CONTRACTOR_SERVICES = "CONTRACTOR_SERVICES"
    OTHER = "OTHER"


class SettlementKind(StrEnum):
    COMPENSATION = "COMPENSATION"  # verified works/goods/services delivered by the partner
    DIFFERENCE_PAYMENT = "DIFFERENCE_PAYMENT"  # cash/bank payment of the remaining difference
    REVERSAL = "REVERSAL"  # correction of an earlier settlement row


class ClearingAgreement(UUIDPk, Timestamps, Base):
    __tablename__ = "clearing_agreements"
    __audited__ = True

    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), index=True)
    number: Mapped[str] = mapped_column(String(32), unique=True)  # CLR-2026-0001
    partner_name: Mapped[str] = mapped_column(String(200))
    partner_tax_id: Mapped[str | None] = mapped_column(String(32))
    # Optional: the partner may also be a customer card (statement aggregation).
    customer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("customers.id"), index=True)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id"), index=True)
    building_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("buildings.id"))
    status: Mapped[ClearingStatus] = mapped_column(
        str_enum(ClearingStatus), default=ClearingStatus.DRAFT, index=True
    )
    agreement_date: Mapped[date] = mapped_column(Date)
    expected_completion: Mapped[date | None] = mapped_column(Date)
    currency: Mapped[str] = mapped_column(String(3), default="EUR")
    difference_settlement_method: Mapped[SettlementMethod | None] = mapped_column(
        str_enum(SettlementMethod)
    )
    alpha_reference: Mapped[str | None] = mapped_column(String(64))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(Text)


class ClearingUnit(UUIDPk, Timestamps, Base):
    """A property unit allocated to the agreement. Active while released_at IS NULL."""

    __tablename__ = "clearing_units"
    __audited__ = True
    __table_args__ = (
        Index(
            "uq_clearing_units_active_unit",
            "unit_id",
            unique=True,
            postgresql_where=text("released_at IS NULL"),
        ),
        CheckConstraint("agreed_value > 0", name="agreed_value_positive"),
    )

    agreement_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("clearing_agreements.id"), index=True
    )
    unit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("units.id"), index=True)
    agreed_value: Mapped[Decimal]
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ClearingItem(UUIDPk, Timestamps, Base):
    """Works, goods or services the partner delivers in exchange."""

    __tablename__ = "clearing_items"
    __audited__ = True
    __table_args__ = (CheckConstraint("agreed_value > 0", name="agreed_value_positive"),)

    agreement_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("clearing_agreements.id"), index=True
    )
    category: Mapped[ClearingItemCategory] = mapped_column(str_enum(ClearingItemCategory))
    description: Mapped[str] = mapped_column(String(300))
    agreed_value: Mapped[Decimal]


class ClearingSettlement(UUIDPk, Timestamps, Base):
    """Immutable settlement row; corrected only by a REVERSAL pointing to the original."""

    __tablename__ = "clearing_settlements"
    __audited__ = True
    __table_args__ = (
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("(kind = 'REVERSAL') = (reverses_id IS NOT NULL)", name="reversal_link"),
        CheckConstraint(
            "kind <> 'DIFFERENCE_PAYMENT' OR method IN ('CASH', 'BANK')", name="difference_method"
        ),
    )

    agreement_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("clearing_agreements.id"), index=True
    )
    item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("clearing_items.id"))
    kind: Mapped[SettlementKind] = mapped_column(str_enum(SettlementKind))
    reverses_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("clearing_settlements.id"), unique=True
    )
    amount: Mapped[Decimal]
    method: Mapped[str | None] = mapped_column(String(16))  # CASH | BANK for difference payments
    settled_on: Mapped[date] = mapped_column(Date, index=True)
    reference: Mapped[str | None] = mapped_column(String(100))
    note: Mapped[str | None] = mapped_column(Text)
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True)
