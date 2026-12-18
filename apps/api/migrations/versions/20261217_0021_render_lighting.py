"""Lighting of a facade render: DAY, or the same camera at DUSK or at NIGHT."""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"


def upgrade() -> None:
    op.add_column(
        "architectural_assets",
        sa.Column("lighting", sa.String(8), nullable=False, server_default="DAY"),
    )
    op.create_check_constraint(
        "ck_architectural_assets_lighting",
        "architectural_assets",
        "lighting IN ('DAY','DUSK','NIGHT')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_architectural_assets_lighting", "architectural_assets", type_="check")
    op.drop_column("architectural_assets", "lighting")
