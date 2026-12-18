"""Add architectural view identity and optional region records to existing assets."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0015"
down_revision = "0014"


def upgrade() -> None:
    op.add_column(
        "architectural_assets",
        sa.Column("view_key", sa.String(48), nullable=False, server_default="default"),
    )
    op.add_column("architectural_assets", sa.Column("regions", JSONB()))
    op.add_column("architectural_assets", sa.Column("svg_original_sha256", sa.String(64)))


def downgrade() -> None:
    op.drop_column("architectural_assets", "svg_original_sha256")
    op.drop_column("architectural_assets", "regions")
    op.drop_column("architectural_assets", "view_key")
