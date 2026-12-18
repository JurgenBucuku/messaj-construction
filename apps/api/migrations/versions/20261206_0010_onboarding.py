"""Project onboarding: import batches, versioned contract templates, asset review metadata."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def _stamps() -> list[sa.Column]:
    return [
        sa.Column(k, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
        for k in ("created_at", "updated_at")
    ]


def upgrade() -> None:
    op.create_table(
        "import_batches",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column(
            "company_id", sa.UUID(), sa.ForeignKey("companies.id"), nullable=False, index=True
        ),
        sa.Column("project_id", sa.UUID(), sa.ForeignKey("projects.id"), index=True),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("filename", sa.String(200), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False, index=True),
        sa.Column("storage_key", sa.String(500), nullable=False),
        sa.Column("summary", JSONB(), nullable=False),
        sa.Column("issues", JSONB(), nullable=False),
        sa.Column("plan", JSONB(), nullable=False),
        sa.Column("created_by", sa.UUID(), sa.ForeignKey("users.id")),
        sa.Column("applied_by", sa.UUID(), sa.ForeignKey("users.id")),
        sa.Column("applied_at", sa.DateTime(timezone=True)),
        *_stamps(),
    )
    op.create_table(
        "contract_templates",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column(
            "company_id", sa.UUID(), sa.ForeignKey("companies.id"), nullable=False, index=True
        ),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("contract_type", sa.String(24), nullable=False),
        sa.Column("locale", sa.String(2), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("filename", sa.String(200), nullable=False),
        sa.Column("storage_key", sa.String(500), nullable=False, unique=True),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("placeholders", JSONB(), nullable=False),
        sa.Column("created_by", sa.UUID(), sa.ForeignKey("users.id")),
        *_stamps(),
        sa.UniqueConstraint("company_id", "code", "version"),
    )
    op.add_column("units", sa.Column("notes", sa.Text()))
    op.add_column(
        "contracts", sa.Column("template_id", sa.UUID(), sa.ForeignKey("contract_templates.id"))
    )
    op.add_column("contracts", sa.Column("template_version", sa.Integer()))
    for _name, column in (
        ("page_count", sa.Column("page_count", sa.Integer())),
        (
            "source_asset_id",
            sa.Column("source_asset_id", sa.UUID(), sa.ForeignKey("architectural_assets.id")),
        ),
        (
            "review_status",
            sa.Column("review_status", sa.String(16), nullable=False, server_default="DRAFT"),
        ),
        ("review_note", sa.Column("review_note", sa.String(500))),
        (
            "processing_status",
            sa.Column("processing_status", sa.String(24), nullable=False, server_default="READY"),
        ),
    ):
        op.add_column("architectural_assets", column)
    op.execute("UPDATE architectural_assets SET review_status = 'PUBLISHED' WHERE published")


def downgrade() -> None:
    for name in (
        "processing_status",
        "review_note",
        "review_status",
        "source_asset_id",
        "page_count",
    ):
        op.drop_column("architectural_assets", name)
    op.drop_column("units", "notes")
    op.drop_column("contracts", "template_version")
    op.drop_column("contracts", "template_id")
    op.drop_table("contract_templates")
    op.drop_table("import_batches")
