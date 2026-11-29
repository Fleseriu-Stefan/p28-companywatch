"""Store the last daily ONRC source check per configured edition."""

from alembic import op
from sqlalchemy import JSON, Column, DateTime, String

revision = "0008_onrc_source_checks"
down_revision = "0007_company_visits"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "onrc_source_checks",
        Column("edition", String(10), primary_key=True),
        Column("checked_at", DateTime, nullable=False),
        Column("result", String(9), nullable=False),
        Column("validators", JSON, nullable=False),
        if_not_exists=True,
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
    )


def downgrade():
    op.drop_table("onrc_source_checks")
