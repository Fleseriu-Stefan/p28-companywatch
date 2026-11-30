"""Store a reason for failed ONRC source checks."""

from alembic import context, op
from sqlalchemy import Column, String, inspect

revision = "0009_source_check_reason"
down_revision = "0008_onrc_source_checks"
branch_labels = None
depends_on = None


def upgrade():
    if not context.is_offline_mode():
        columns = inspect(op.get_bind()).get_columns("onrc_source_checks")
        if any(column["name"] == "reason" for column in columns):
            return
    op.add_column("onrc_source_checks", Column("reason", String(32)))


def downgrade():
    op.drop_column("onrc_source_checks", "reason")
