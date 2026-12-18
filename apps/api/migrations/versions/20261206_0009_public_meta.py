"""Project public metadata column and the staging-illustration flag on architectural assets.

SEO texts and the public project contact were kept inside ``projects.amenities`` (next to
the amenity lists); they move to a dedicated ``public_meta`` column. The data is copied,
never dropped: downgrade moves it back.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

KEYS = (
    "seo_title_sq",
    "seo_title_en",
    "seo_description_sq",
    "seo_description_en",
    "public_contact",
)
_KEY_LIST = ", ".join(f"'{k}'" for k in KEYS)


def upgrade() -> None:
    op.add_column("projects", sa.Column("public_meta", JSONB()))
    op.add_column(
        "architectural_assets",
        sa.Column("illustrative", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    # Copy the metadata keys out of amenities, then remove them from amenities.
    op.execute(
        """
        UPDATE projects SET public_meta = (
            SELECT jsonb_object_agg(key, value) FROM jsonb_each(amenities)
            WHERE key IN ('seo_title_sq', 'seo_title_en', 'seo_description_sq',
                          'seo_description_en', 'public_contact')
        )
        WHERE amenities ?| array['seo_title_sq', 'seo_title_en', 'seo_description_sq',
                                 'seo_description_en', 'public_contact']
        """
    )
    op.execute(
        """
        UPDATE projects SET amenities = amenities - array['seo_title_sq', 'seo_title_en',
            'seo_description_sq', 'seo_description_en', 'public_contact']
        WHERE amenities IS NOT NULL
        """
    )
    op.execute("UPDATE projects SET amenities = NULL WHERE amenities = '{}'::jsonb")


def downgrade() -> None:
    op.execute(
        "UPDATE projects SET amenities = coalesce(amenities, '{}'::jsonb) || public_meta "
        "WHERE public_meta IS NOT NULL"
    )
    op.drop_column("architectural_assets", "illustrative")
    op.drop_column("projects", "public_meta")
