"""Scanned contracts and supporting documents (FR-024).

Files live in the private S3 bucket; rows here hold metadata only. A new upload starts in
QUARANTINE and becomes AVAILABLE only after the malware scan passes. Nothing is deleted:
a replacement creates a new version (old one SUPERSEDED), removal is a controlled ARCHIVE.
"""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk, str_enum


class DocumentType(StrEnum):
    PROMISE_CONTRACT = "PROMISE_CONTRACT"
    FINAL_CONTRACT = "FINAL_CONTRACT"
    REVOCATION = "REVOCATION"
    AMENDMENT = "AMENDMENT"
    CLEARING_AGREEMENT = "CLEARING_AGREEMENT"
    ID_DOCUMENT = "ID_DOCUMENT"
    PAYMENT_PROOF = "PAYMENT_PROOF"
    WORKS_CERTIFICATE = "WORKS_CERTIFICATE"
    OWNERSHIP_CERTIFICATE = "OWNERSHIP_CERTIFICATE"
    OTHER = "OTHER"


class DocumentStatus(StrEnum):
    QUARANTINE = "QUARANTINE"  # uploaded, waiting for the malware scan
    AVAILABLE = "AVAILABLE"
    REJECTED = "REJECTED"  # scan failed / infected: never downloadable
    SUPERSEDED = "SUPERSEDED"  # replaced by a newer version
    ARCHIVED = "ARCHIVED"


class Document(UUIDPk, Timestamps, Base):
    __tablename__ = "documents"
    __audited__ = True

    doc_type: Mapped[DocumentType] = mapped_column(str_enum(DocumentType))
    status: Mapped[DocumentStatus] = mapped_column(
        str_enum(DocumentStatus), default=DocumentStatus.QUARANTINE, index=True
    )
    contract_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("contracts.id"), index=True)
    sale_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sales.id"), index=True)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("customers.id"), index=True)
    unit_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("units.id"), index=True)
    clearing_agreement_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("clearing_agreements.id"), index=True
    )
    # Project-level documents (permits, specifications, brochures); versioned like the rest.
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.id"), index=True, default=None
    )
    original_filename: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    storage_key: Mapped[str] = mapped_column(String(500), unique=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    replaces_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("documents.id"))
    scan_result: Mapped[str | None] = mapped_column(String(200))
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    archived_reason: Mapped[str | None] = mapped_column(Text)
    # Shown in the Customer Portal only when staff explicitly mark it (default: private).
    customer_visible: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )


class DocumentAccess(UUIDPk, Base):
    """Who viewed/downloaded which document, when and from where."""

    __tablename__ = "document_access_log"

    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id"), index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(32))  # upload | download | preview | archive
    ip: Mapped[str | None] = mapped_column(INET)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
