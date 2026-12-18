"""Enforce property hierarchy and persist scoped request replay keys."""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("project_restricted", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.create_table(
        "project_grants",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("user_id", "project_id"),
    )
    op.create_index("ix_project_grants_user_id", "project_grants", ["user_id"])
    op.create_index("ix_project_grants_project_id", "project_grants", ["project_id"])
    for table in ("floors", "entrances"):
        op.create_unique_constraint(f"uq_{table}_id_building_id", table, ["id", "building_id"])
    for key, parent in (("floor", "floors"), ("entrance", "entrances")):
        op.create_foreign_key(
            f"fk_units_{key}_building",
            "units",
            parent,
            [f"{key}_id", "building_id"],
            ["id", "building_id"],
        )
    op.add_column("customer_requests", sa.Column("idempotency_key", sa.String(128)))
    op.add_column("customer_requests", sa.Column("request_digest", sa.String(64)))
    op.create_unique_constraint(
        "uq_customer_requests_customer_id_idempotency_key",
        "customer_requests",
        ["customer_id", "idempotency_key"],
    )


def downgrade() -> None:
    op.drop_table("project_grants")
    op.drop_column("users", "project_restricted")
    op.drop_constraint(
        "uq_customer_requests_customer_id_idempotency_key",
        "customer_requests",
        type_="unique",
    )
    op.drop_column("customer_requests", "request_digest")
    op.drop_column("customer_requests", "idempotency_key")
    for key in ("floor", "entrance"):
        op.drop_constraint(f"fk_units_{key}_building", "units", type_="foreignkey")
    for table in ("floors", "entrances"):
        op.drop_constraint(f"uq_{table}_id_building_id", table, type_="unique")
