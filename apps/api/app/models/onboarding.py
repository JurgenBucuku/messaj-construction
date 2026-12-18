"""Project onboarding: import batches (dry run -> confirm) and versioned contract templates.

Binary files live in object storage (``imports/`` and ``contract-templates/`` namespaces);
PostgreSQL keeps metadata, validation results and the exact plan that was confirmed.
"""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class ImportKind(StrEnum):
    INVENTORY = "INVENTORY"
    ASSET_MANIFEST = "ASSET_MANIFEST"
    ARCHITECTURE_CONFIG = "ARCHITECTURE_CONFIG"


class ImportStatus(StrEnum):
    VALIDATED = "VALIDATED"  # dry run done, nothing written yet
    APPLIED = "APPLIED"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"


class ImportBatch(UUIDPk, Timestamps, Base):
    __tablename__ = "import_batches"
    __audited__ = True

    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id"), index=True)
    kind: Mapped[str] = mapped_column(String(24))
    status: Mapped[str] = mapped_column(String(16), default=ImportStatus.VALIDATED)
    filename: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    storage_key: Mapped[str] = mapped_column(String(500))
    summary: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    issues: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    plan: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    applied_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TemplateStatus(StrEnum):
    DRAFT = "DRAFT"  # uploaded and validated, not yet used for new contracts
    ACTIVE = "ACTIVE"  # the version used for new contracts of its code
    RETIRED = "RETIRED"


class ContractTemplate(UUIDPk, Timestamps, Base):
    __tablename__ = "contract_templates"
    __audited__ = True
    __table_args__ = (UniqueConstraint("company_id", "code", "version"),)

    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), index=True)
    code: Mapped[str] = mapped_column(String(64))  # e.g. promise_sq
    contract_type: Mapped[str] = mapped_column(String(24))
    locale: Mapped[str] = mapped_column(String(2), default="sq")
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default=TemplateStatus.DRAFT)
    filename: Mapped[str] = mapped_column(String(200))
    storage_key: Mapped[str] = mapped_column(String(500), unique=True)
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    placeholders: Mapped[list[str]] = mapped_column(JSONB, default=list)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
