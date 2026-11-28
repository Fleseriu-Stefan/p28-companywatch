"""Store inspectable source schemas and backfill the proven strict parser profile."""

from alembic import op
from sqlalchemy import JSON, BigInteger, Column, ForeignKey, MetaData, String, Table
from sqlalchemy.dialects.mysql import DATETIME
from sqlalchemy.schema import CreateTable

revision = "0005_schema_review"
down_revision = "0004_auth_access"
branch_labels = None
depends_on = None

metadata = MetaData()
Table("etl_versions", metadata, Column("id", String(36), primary_key=True))
schemas = Table(
    "etl_version_schemas",
    metadata,
    Column("version_id", ForeignKey("etl_versions.id", ondelete="CASCADE"), primary_key=True),
    Column("schema", JSON, nullable=False),
    Column("mapping", JSON, nullable=False),
    Column("changes", JSON, nullable=False),
    Column("candidates", JSON, nullable=False),
    Column("schema_state", String(16), nullable=False),
    Column("revision", BigInteger, nullable=False),
    Column("approved_at", DATETIME(fsp=6)),
    mysql_engine="InnoDB",
    mysql_charset="utf8mb4",
)


def upgrade():
    # MySQL commits DDL independently. This also allows the backfill to resume.
    op.execute(CreateTable(schemas, if_not_exists=True))
    op.execute(
        """
        INSERT INTO etl_version_schemas
            (version_id, `schema`, mapping, changes, candidates, schema_state, revision)
        SELECT v.id,
            JSON_OBJECT('separator', '^', 'encoding', 'utf-8-sig', 'columns',
                JSON_ARRAY('DENUMIRE', 'CUI', 'COD_INMATRICULARE', 'DATA_INMATRICULARE',
                    'EUID', 'FORMA_JURIDICA', 'ADR_TARA', 'ADR_JUDET', 'ADR_LOCALITATE',
                    'ADR_DEN_STRADA', 'ADR_NR_STRADA', 'ADR_BLOC', 'ADR_SCARA', 'ADR_ETAJ',
                    'ADR_APARTAMENT', 'ADR_COD_POSTAL', 'ADR_SECTOR', 'ADR_COMPLETARE',
                    'WEB', 'TARA_FIRMA_MAMA')),
            JSON_OBJECT('euid', 'EUID', 'cui', 'CUI', 'registration', 'COD_INMATRICULARE',
                'name', 'DENUMIRE', 'legal_form', 'FORMA_JURIDICA', 'county', 'ADR_JUDET',
                'locality', 'ADR_LOCALITATE', 'registration_date', 'DATA_INMATRICULARE',
                'parent_company_country', 'TARA_FIRMA_MAMA'),
            JSON_OBJECT(), JSON_OBJECT(), 'validated', 0
        FROM etl_versions v
        LEFT JOIN etl_version_schemas s ON s.version_id = v.id
        WHERE s.version_id IS NULL AND v.state IN ('review', 'approved', 'published')
            AND JSON_UNQUOTE(JSON_EXTRACT(v.report, '$.full_file_validated')) = 'true'
            AND (
                (v.profile = 'onrc-pj-v1' AND v.schema_hash =
                    'e0be8c149e856493ac45e1b237d909fd33a27bf7d3f5b1ed5291449b1ac60eb2')
                OR (v.profile = 'onrc-pj-subset-v1' AND
                    JSON_UNQUOTE(JSON_EXTRACT(v.report, '$.schema_hash')) = v.schema_hash)
            )
        """
    )


def downgrade():
    op.drop_table(schemas.name)
