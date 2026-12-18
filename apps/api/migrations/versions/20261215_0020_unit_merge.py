"""Unit merge lineage: archived source units point to the unit they were combined into."""

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"


def upgrade() -> None:
    op.add_column(
        "units",
        sa.Column("merged_into_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_units_merged_into_id_units", "units", "units", ["merged_into_id"], ["id"]
    )
    op.create_index("ix_units_merged_into_id", "units", ["merged_into_id"])


def downgrade() -> None:
    op.drop_index("ix_units_merged_into_id", table_name="units")
    op.drop_constraint("fk_units_merged_into_id_units", "units", type_="foreignkey")
    op.drop_column("units", "merged_into_id")
