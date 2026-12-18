"""Add property assignments and enforce receipt installment ownership."""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"


def upgrade() -> None:
    op.create_table(
        "unit_grants",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("unit_id", sa.Uuid(), sa.ForeignKey("units.id"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("user_id", "unit_id"),
    )
    op.create_index("ix_unit_grants_user_id", "unit_grants", ["user_id"])
    op.create_index("ix_unit_grants_unit_id", "unit_grants", ["unit_id"])
    op.create_unique_constraint("uq_installments_id_sale_id", "installments", ["id", "sale_id"])
    op.create_foreign_key(
        "fk_receipts_installment_sale",
        "receipts",
        "installments",
        ["installment_id", "sale_id"],
        ["id", "sale_id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_receipts_installment_sale", "receipts", type_="foreignkey")
    op.drop_constraint("uq_installments_id_sale_id", "installments", type_="unique")
    op.drop_table("unit_grants")
