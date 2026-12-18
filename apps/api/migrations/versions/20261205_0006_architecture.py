"""Private architectural media versions and normalized polygon mappings."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0006"
down_revision = "0005"


def upgrade() -> None:
    op.create_table(
        "architectural_assets",
        sa.Column("id", sa.UUID(), sa.ForeignKey("media_assets.id"), primary_key=True),
        sa.Column(
            "building_id", sa.UUID(), sa.ForeignKey("buildings.id"), nullable=False, index=True
        ),
        sa.Column("entrance_id", sa.UUID(), sa.ForeignKey("entrances.id")),
        sa.Column("floor_id", sa.UUID(), sa.ForeignKey("floors.id")),
        sa.Column("unit_id", sa.UUID(), sa.ForeignKey("units.id")),
        sa.Column("filename", sa.String(200), nullable=False),
        sa.Column("width", sa.Integer()),
        sa.Column("height", sa.Integer()),
        *(sa.Column(k, sa.Integer(), nullable=False) for k in ("version", "revision", "position")),
        sa.Column("published", sa.Boolean(), nullable=False),
        sa.Column("polygons", JSONB(), nullable=False),
        *(
            sa.Column(k, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
            for k in ("created_at", "updated_at")
        ),
    )


def downgrade() -> None:
    op.drop_table("architectural_assets")
