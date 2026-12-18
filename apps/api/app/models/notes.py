"""Notes on business records (FR-017): reservations, sales, contracts, customers, clearing.

A note is INTERNAL (staff only) unless explicitly marked CUSTOMER_VISIBLE. Internal notes
are never returned by public or customer-facing endpoints.
"""

import uuid
from enum import StrEnum

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk, str_enum


class NoteEntity(StrEnum):
    RESERVATION = "reservation"
    SALE = "sale"
    CONTRACT = "contract"
    CUSTOMER = "customer"
    CLEARING = "clearing"
    REQUEST = "request"


class NoteVisibility(StrEnum):
    INTERNAL = "INTERNAL"
    CUSTOMER_VISIBLE = "CUSTOMER_VISIBLE"


class EntityNote(UUIDPk, Timestamps, Base):
    __tablename__ = "entity_notes"
    __audited__ = True
    __table_args__ = (Index("ix_entity_notes_entity", "entity_type", "entity_id"),)

    entity_type: Mapped[NoteEntity] = mapped_column(str_enum(NoteEntity))
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    author_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    visibility: Mapped[NoteVisibility] = mapped_column(
        str_enum(NoteVisibility), default=NoteVisibility.INTERNAL
    )
    body: Mapped[str] = mapped_column(Text)
    title: Mapped[str | None] = mapped_column(String(200))
