import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.rbac import Role
from app.models.base import Base, Timestamps, UUIDPk, str_enum


class Company(UUIDPk, Timestamps, Base):
    __tablename__ = "companies"
    __audited__ = True

    name: Mapped[str] = mapped_column(String(200))
    tax_id: Mapped[str | None] = mapped_column(String(32))  # NIPT
    alpha_org_code: Mapped[str | None] = mapped_column(String(64))


class RateWindow(Base):
    __tablename__ = "rate_windows"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    hits: Mapped[int]


class Delivery(UUIDPk, Timestamps, Base):
    __tablename__ = "email_deliveries"
    dedupe_key: Mapped[str] = mapped_column(String(220), unique=True)
    envelope: Mapped[str] = mapped_column(Text)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(default=0)


class User(UUIDPk, Timestamps, Base):
    __tablename__ = "users"
    __audited__ = True
    __audit_exclude__ = frozenset({"password_hash", "mfa_secret", "recovery_hashes"})
    mfa_secret: Mapped[str | None] = mapped_column(String(512))
    recovery_hashes: Mapped[list[str] | None] = mapped_column(JSON)
    mfa_counter: Mapped[int | None]
    session_version: Mapped[int] = mapped_column(default=0, server_default="0")

    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), index=True)
    project_restricted: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    email: Mapped[str] = mapped_column(String(254), unique=True)
    full_name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[Role] = mapped_column(str_enum(Role))
    locale: Mapped[str] = mapped_column(String(2), default="sq")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # CUSTOMER accounts are linked to exactly one CRM customer; staff accounts have none.
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("customers.id"), unique=True, default=None
    )
    email_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )


class LoginSession(UUIDPk, Base):
    __tablename__ = "login_sessions"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    last_active_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ProjectGrant(UUIDPk, Timestamps, Base):
    __tablename__ = "project_grants"
    __audited__ = True

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id"), index=True)

    __table_args__ = (UniqueConstraint("user_id", "project_id"),)


class UnitGrant(UUIDPk, Timestamps, Base):
    __tablename__ = "unit_grants"
    __table_args__ = (UniqueConstraint("user_id", "unit_id"),)
    __audited__ = True

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    unit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("units.id"), index=True)
