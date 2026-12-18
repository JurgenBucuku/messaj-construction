"""Manual project authoring: archive flags on the project hierarchy, project documents."""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"

ARCHIVABLE = ("buildings", "entrances", "floors", "units")


def upgrade() -> None:
    for table in ARCHIVABLE:
        op.add_column(
            table,
            sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
    op.add_column("documents", sa.Column("project_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_documents_project_id_projects", "documents", "projects", ["project_id"], ["id"]
    )
    op.create_index("ix_documents_project_id", "documents", ["project_id"])


def downgrade() -> None:
    op.drop_index("ix_documents_project_id", table_name="documents")
    op.drop_constraint("fk_documents_project_id_projects", "documents", type_="foreignkey")
    op.drop_column("documents", "project_id")
    for table in ARCHIVABLE:
        op.drop_column(table, "is_archived")
