"""Encrypted transactional email outbox."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade() -> None:
    op.create_table(
        "email_deliveries",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("dedupe_key", sa.String(220), unique=True, nullable=False),
        sa.Column("envelope", sa.Text(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        *(
            sa.Column(k, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
            for k in ("created_at", "updated_at")
        ),
    )


def downgrade() -> None:
    op.drop_table("email_deliveries")
