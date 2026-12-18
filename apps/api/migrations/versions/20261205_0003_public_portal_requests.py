"""Public website, unified authentication for customers, Customer Requests, favorites.

Additive and backward compatible: new tables plus NULLable / server-defaulted columns.
Roles are stored as VARCHAR without a CHECK constraint, so CUSTOMER needs no DDL.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TS = sa.DateTime(timezone=True)


def _now(name: str) -> sa.Column:
    return sa.Column(name, TS, server_default=sa.text("now()"), nullable=False)


def upgrade() -> None:
    # ------------------------------------------------------------------ identity
    op.add_column("users", sa.Column("customer_id", sa.UUID(), nullable=True))
    op.add_column("users", sa.Column("email_verified_at", TS, nullable=True))
    op.create_foreign_key("fk_users_customer_id", "users", "customers", ["customer_id"], ["id"])
    op.create_unique_constraint("uq_users_customer_id", "users", ["customer_id"])
    # Existing (staff) accounts were provisioned by an administrator: treat as verified.
    op.execute("UPDATE users SET email_verified_at = created_at WHERE email_verified_at IS NULL")

    op.create_table(
        "auth_tokens",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", TS, nullable=False),
        sa.Column("used_at", TS, nullable=True),
        _now("created_at"),
    )

    # ------------------------------------------------------------------ public content
    op.add_column("projects", sa.Column("slug", sa.String(80), nullable=True))
    op.create_unique_constraint("uq_projects_slug", "projects", ["slug"])
    op.execute("UPDATE projects SET slug = lower(code) WHERE slug IS NULL")
    for name, default in (
        ("is_published", "true"),
        ("is_featured", "false"),
        ("public_show_availability", "true"),
    ):
        op.add_column(
            "projects",
            sa.Column(name, sa.Boolean(), server_default=sa.text(default), nullable=False),
        )
    op.add_column("projects", sa.Column("amenities", postgresql.JSONB(), nullable=True))

    op.add_column(
        "documents",
        sa.Column(
            "customer_visible", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
    )

    # ------------------------------------------------------------------ customer requests
    op.create_table(
        "customer_requests",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("reference", sa.String(20), nullable=False, unique=True),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("customer_id", sa.UUID(), sa.ForeignKey("customers.id"), index=True),
        sa.Column("contact_name", sa.String(200)),
        sa.Column("contact_email", sa.String(254)),
        sa.Column("contact_phone", sa.String(32)),
        sa.Column("project_id", sa.UUID(), sa.ForeignKey("projects.id"), index=True),
        sa.Column("unit_id", sa.UUID(), sa.ForeignKey("units.id"), index=True),
        sa.Column("preferred_date", sa.Date()),
        sa.Column("preferred_slot", sa.String(16)),
        sa.Column("message", sa.Text()),
        sa.Column("assigned_to_id", sa.UUID(), sa.ForeignKey("users.id"), index=True),
        sa.Column("reservation_id", sa.UUID(), sa.ForeignKey("reservations.id")),
        sa.Column("source", sa.String(16), nullable=False, server_default="WEB"),
        sa.Column("locale", sa.String(2), nullable=False, server_default="sq"),
        sa.Column("consent_at", TS),
        sa.Column("closed_at", TS),
        sa.Column("decision_note", sa.Text()),
        _now("created_at"),
        _now("updated_at"),
        sa.CheckConstraint(
            "customer_id IS NOT NULL OR contact_email IS NOT NULL",
            name="ck_customer_requests_has_contact",
        ),
    )
    op.create_index("ix_customer_requests_status", "customer_requests", ["status"])
    op.create_index(
        "uq_active_reservation_request",
        "customer_requests",
        ["customer_id", "unit_id"],
        unique=True,
        postgresql_where=sa.text(
            "kind = 'RESERVATION' AND status IN ('NEW','ASSIGNED','IN_PROGRESS','PENDING_APPROVAL')"
        ),
    )
    op.create_table(
        "customer_request_events",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column(
            "request_id",
            sa.UUID(),
            sa.ForeignKey("customer_requests.id"),
            nullable=False,
            index=True,
        ),
        sa.Column("actor_id", sa.UUID(), sa.ForeignKey("users.id")),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("from_status", sa.String(32)),
        sa.Column("to_status", sa.String(32)),
        sa.Column("note", sa.Text()),
        _now("created_at"),
    )
    op.create_table(
        "favorites",
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("unit_id", sa.UUID(), sa.ForeignKey("units.id"), primary_key=True),
        _now("created_at"),
    )


def downgrade() -> None:
    op.drop_table("favorites")
    op.drop_table("customer_request_events")
    op.drop_index("uq_active_reservation_request", table_name="customer_requests")
    op.drop_index("ix_customer_requests_status", table_name="customer_requests")
    op.drop_table("customer_requests")
    op.drop_column("documents", "customer_visible")
    for name in ("amenities", "public_show_availability", "is_featured", "is_published"):
        op.drop_column("projects", name)
    op.drop_constraint("uq_projects_slug", "projects", type_="unique")
    op.drop_column("projects", "slug")
    op.drop_table("auth_tokens")
    op.drop_constraint("uq_users_customer_id", "users", type_="unique")
    op.drop_constraint("fk_users_customer_id", "users", type_="foreignkey")
    op.drop_column("users", "email_verified_at")
    op.drop_column("users", "customer_id")
