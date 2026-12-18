"""Declare document purpose, exact release links and view mapping policy."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0014"
down_revision = "0013"


def upgrade() -> None:
    op.add_column("architectural_assets", sa.Column("document_purpose", sa.String(24)))
    op.add_column("architectural_assets", sa.Column("document_for_id", sa.Uuid()))
    op.create_foreign_key(
        "fk_architectural_assets_document_for_id",
        "architectural_assets",
        "architectural_assets",
        ["document_for_id"],
        ["id"],
    )
    op.create_index(
        "ix_architectural_assets_document_for_id", "architectural_assets", ["document_for_id"]
    )
    op.add_column(
        "architectural_assets",
        sa.Column("common_entrances", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "architectural_assets",
        sa.Column(
            "mapping_exclusions", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
    )


def downgrade() -> None:
    op.drop_column("architectural_assets", "mapping_exclusions")
    op.drop_column("architectural_assets", "common_entrances")
    op.drop_index("ix_architectural_assets_document_for_id", table_name="architectural_assets")
    op.drop_constraint(
        "fk_architectural_assets_document_for_id", "architectural_assets", type_="foreignkey"
    )
    op.drop_column("architectural_assets", "document_for_id")
    op.drop_column("architectural_assets", "document_purpose")
