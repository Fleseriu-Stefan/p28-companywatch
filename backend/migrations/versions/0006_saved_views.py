"""Store saved views pinned to published versions."""

from alembic import op
from sqlalchemy import JSON, Column, ForeignKey, String
from sqlalchemy.dialects.mysql import DATETIME

revision = "0006_saved_views"
down_revision = "0005_schema_review"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "saved_views",
        Column("slug", String(64), primary_key=True),
        Column("kind", String(16), nullable=False),
        Column("filters", JSON, nullable=False),
        Column("version_id", String(36), ForeignKey("etl_versions.id"), nullable=False),
        Column("created_at", DATETIME(fsp=6), nullable=False),
        if_not_exists=True,
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
    )


def downgrade():
    op.drop_table("saved_views")
