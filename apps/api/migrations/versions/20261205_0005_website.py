"""Public website settings and bank payment due date."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "website_content",
        sa.Column("id", sa.String(10), primary_key=True),
        sa.Column("content", JSONB(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.add_column("customer_requests", sa.Column("proposed_due_date", sa.Date()))
    op.add_column(
        "projects",
        sa.Column("public_price_total", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "projects",
        sa.Column("public_price_per_m2", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "projects", sa.Column("public_map", sa.Boolean(), nullable=False, server_default=sa.true())
    )
    op.add_column(
        "projects", sa.Column("featured_order", sa.Integer(), nullable=False, server_default="0")
    )


def downgrade() -> None:
    op.drop_column("projects", "public_price_total")
    op.drop_column("projects", "public_price_per_m2")
    op.drop_column("projects", "public_map")
    op.drop_column("projects", "featured_order")
    op.drop_table("website_content")
    op.drop_column("customer_requests", "proposed_due_date")
