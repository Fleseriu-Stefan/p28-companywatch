"""Store private company visits for operators."""

from alembic import op
from sqlalchemy import Column, ForeignKey, String
from sqlalchemy.dialects.mysql import DATETIME

revision = "0007_company_visits"
down_revision = "0006_saved_views"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "company_visits",
        Column("user_id", String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        Column("euid", String(255, collation="utf8mb4_0900_bin"), primary_key=True),
        Column("last_visited_at", DATETIME(fsp=6), nullable=False),
        if_not_exists=True,
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
    )


def downgrade():
    op.drop_table("company_visits")
