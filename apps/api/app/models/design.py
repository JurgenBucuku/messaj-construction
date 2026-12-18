"""Architectural floor-plan change requests (R09)."""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk, str_enum


class DesignRequestStatus(StrEnum):
    OPEN = "OPEN"
    IN_REVIEW = "IN_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    DONE = "DONE"


class DesignRequest(UUIDPk, Timestamps, Base):
    __tablename__ = "design_requests"
    __audited__ = True

    unit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("units.id"), index=True)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("customers.id"))
    requested_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    architect_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[DesignRequestStatus] = mapped_column(
        str_enum(DesignRequestStatus), default=DesignRequestStatus.OPEN
    )
    plan_version: Mapped[int] = mapped_column(Integer, default=1)
    original_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("architectural_assets.id")
    )
    proposed_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("architectural_assets.id"), index=True
    )
    approved_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("architectural_assets.id")
    )
    related_sale_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sales.id"))


class DesignRequestComment(UUIDPk, Timestamps, Base):
    __tablename__ = "design_request_comments"

    request_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("design_requests.id"), index=True)
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)


class DesignRequestAttachment(UUIDPk, Timestamps, Base):
    __tablename__ = "design_request_attachments"

    request_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("design_requests.id"), index=True)
    media_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("media_assets.id"))


class TechnicalDecision(UUIDPk, Timestamps, Base):
    __tablename__ = "architectural_technical_decisions"
    __audited__ = True
    __table_args__ = (UniqueConstraint("asset_id", "revision"),)

    asset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("architectural_assets.id"))
    revision: Mapped[int] = mapped_column(Integer)
    reviewer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    approved: Mapped[bool] = mapped_column(Boolean)
    comment: Mapped[str] = mapped_column(Text)


class ConstructionRelease(UUIDPk, Timestamps, Base):
    __tablename__ = "construction_releases"
    __audited__ = True
    __table_args__ = (UniqueConstraint("asset_id", "recipient_id"),)

    asset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("architectural_assets.id"))
    technical_revision: Mapped[int] = mapped_column(Integer)
    issuer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    recipient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    note: Mapped[str] = mapped_column(Text)
    superseded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("construction_releases.id")
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
