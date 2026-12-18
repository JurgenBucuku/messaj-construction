"""Record technical decisions, design links and issued construction versions."""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"


def _reference(table: str, column: str, target: str) -> None:
    op.add_column(table, sa.Column(column, sa.Uuid(), nullable=True))
    op.create_foreign_key(f"fk_{table}_{column}_{target}", table, target, [column], ["id"])


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)
        for name in ("created_at", "updated_at")
    ]


def upgrade() -> None:
    _reference("architectural_assets", "technical_reviewer_id", "users")
    op.add_column("architectural_assets", sa.Column("approved_technical_revision", sa.Integer()))
    for column in ("original_asset_id", "proposed_asset_id", "approved_asset_id"):
        _reference("design_requests", column, "architectural_assets")
    _reference("design_requests", "related_sale_id", "sales")
    op.create_index(
        "ix_design_requests_proposed_asset_id", "design_requests", ["proposed_asset_id"]
    )
    op.create_table(
        "architectural_technical_decisions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("asset_id", sa.Uuid(), sa.ForeignKey("architectural_assets.id"), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("reviewer_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("approved", sa.Boolean(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("asset_id", "revision"),
    )
    op.create_table(
        "construction_releases",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("asset_id", sa.Uuid(), sa.ForeignKey("architectural_assets.id"), nullable=False),
        sa.Column("technical_revision", sa.Integer(), nullable=False),
        sa.Column("issuer_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("recipient_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("superseded_by_id", sa.Uuid(), sa.ForeignKey("construction_releases.id")),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True)),
        *_timestamps(),
        sa.UniqueConstraint("asset_id", "recipient_id"),
    )
    op.create_index(
        "ix_construction_releases_recipient_id", "construction_releases", ["recipient_id"]
    )


def downgrade() -> None:
    op.drop_table("construction_releases")
    op.drop_table("architectural_technical_decisions")
    op.drop_index("ix_design_requests_proposed_asset_id", table_name="design_requests")
    for column in (
        "related_sale_id",
        "approved_asset_id",
        "proposed_asset_id",
        "original_asset_id",
    ):
        op.drop_column("design_requests", column)
    op.drop_column("architectural_assets", "approved_technical_revision")
    op.drop_column("architectural_assets", "technical_reviewer_id")
