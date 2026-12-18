"""Persist project routing rules and proposed commercial terms."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("customer_requests", sa.Column("proposed_price_per_m2", sa.Numeric(14, 2)))
    op.create_table(
        "request_routes",
        sa.Column("id", sa.String(80), primary_key=True),
        sa.Column("project_id", sa.UUID(), sa.ForeignKey("projects.id")),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("recipient_id", sa.UUID(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("auto_assign", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )


def downgrade() -> None:
    op.drop_table("request_routes")
    op.drop_column("customer_requests", "proposed_price_per_m2")
