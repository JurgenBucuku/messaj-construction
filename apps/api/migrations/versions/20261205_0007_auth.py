"""Staff MFA, session revocation and shared request throttling."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade() -> None:
    op.add_column("users", sa.Column("mfa_secret", sa.String(512)))
    op.add_column("users", sa.Column("mfa_counter", sa.Integer()))
    op.add_column("users", sa.Column("recovery_hashes", sa.JSON()))
    op.add_column(
        "users", sa.Column("session_version", sa.Integer(), nullable=False, server_default="0")
    )
    op.create_table(
        "rate_windows",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("expires", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("hits", sa.Integer(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("rate_windows")
    for key in ("mfa_secret", "mfa_counter", "recovery_hashes", "session_version"):
        op.drop_column("users", key)
