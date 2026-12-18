"""Architectural Studio: review workflow metadata and polygon alignment state."""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

COLUMNS = (
    ("submitted_by", lambda: sa.Column("submitted_by", sa.UUID(), sa.ForeignKey("users.id"))),
    ("submitted_at", lambda: sa.Column("submitted_at", sa.DateTime(timezone=True))),
    ("reviewed_by", lambda: sa.Column("reviewed_by", sa.UUID(), sa.ForeignKey("users.id"))),
    ("reviewed_at", lambda: sa.Column("reviewed_at", sa.DateTime(timezone=True))),
    # NOT_REQUIRED | INHERITED | REALIGNMENT_REQUIRED | CONFIRMED (replacement of a published
    # drawing); NULL for first versions.
    ("alignment", lambda: sa.Column("alignment", sa.String(24))),
)


def upgrade() -> None:
    for _, column in COLUMNS:
        op.add_column("architectural_assets", column())
    op.execute(
        "UPDATE architectural_assets SET review_status = 'PENDING_REVIEW' "
        "WHERE review_status = 'SUBMITTED'"
    )
    # Seeded/staging assets created after 0010 were published without a review state.
    op.execute(
        "UPDATE architectural_assets SET review_status = 'PUBLISHED' "
        "WHERE published AND review_status = 'DRAFT'"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE architectural_assets SET review_status = 'SUBMITTED' "
        "WHERE review_status = 'PENDING_REVIEW'"
    )
    for name, _ in reversed(COLUMNS):
        op.drop_column("architectural_assets", name)
