from decimal import Decimal

from sqlalchemy import Integer, Numeric, and_, case, func, or_, select

from app.api.onrc_models import EditionSource, QualityCounts
from app.etl.diff import FIELDS
from app.etl.models import companies, publications, versions
from app.etl.service import DATASET

PUBLISHED = (versions.c.state == "published") & (versions.c.source_kind == "real")
NAME_COLLATION = "utf8mb4_0900_ai_ci"


def current_version_id(connection):
    return connection.scalar(
        select(versions.c.id)
        .join(publications, publications.c.current_version_id == versions.c.id)
        .where(publications.c.dataset == DATASET, PUBLISHED)
    )


def published_versions(connection):
    return (
        connection.execute(
            select(
                versions.c.id,
                versions.c.edition,
                versions.c.report,
                versions.c.resource_id,
                versions.c.source_url,
                versions.c.license,
            )
            .where(PUBLISHED)
            .order_by(versions.c.edition, versions.c.id)
        )
        .mappings()
        .all()
    )


def edition_source(version):
    return EditionSource(
        resource_id=version["resource_id"], url=version["source_url"], license=version["license"]
    )


def get_version(connection, version_id):
    return (
        connection.execute(select(versions).where(PUBLISHED, versions.c.id == version_id))
        .mappings()
        .one_or_none()
    )


def version_as_of(connection, edition):
    return (
        connection.execute(
            select(versions)
            .where(PUBLISHED, versions.c.edition <= edition)
            .order_by(versions.c.edition.desc(), versions.c.id.desc())
            .limit(1)
        )
        .mappings()
        .one_or_none()
    )


def previous_version_id(connection, edition):
    return connection.scalar(
        select(versions.c.id)
        .where(PUBLISHED, versions.c.edition < edition)
        .order_by(versions.c.edition.desc(), versions.c.id.desc())
        .limit(1)
    )


def next_edition(connection, edition):
    return connection.scalar(
        select(func.min(versions.c.edition)).where(PUBLISHED, versions.c.edition > edition)
    )


def lookup_company(connection, version_id, euid):
    return (
        connection.execute(
            select(companies).where(companies.c.version_id == version_id, companies.c.euid == euid)
        )
        .mappings()
        .one_or_none()
    )


def observed_interval(connection, edition, euid):
    # Keep one snapshot per date, including dates where this EUID is absent.
    editions = (
        select(versions.c.edition, func.max(versions.c.id).label("version_id"))
        .where(PUBLISHED)
        .group_by(versions.c.edition)
        .subquery()
    )
    fields = companies.c
    order = editions.c.edition
    changed = or_(
        *(
            ~fields[field].is_not_distinct_from(func.lag(fields[field]).over(order_by=order))
            for field in FIELDS
        )
    )
    boundaries = (
        select(
            order,
            func.lead(order).over(order_by=order).label("next_edition"),
            case((changed, 1), else_=0).label("starts_interval"),
        )
        .select_from(
            editions.outerjoin(
                companies, (fields.version_id == editions.c.version_id) & (fields.euid == euid)
            )
        )
        .subquery()
    )
    # Each change, including presence/absence, starts a new interval.
    grouped = select(
        boundaries.c.edition,
        boundaries.c.next_edition,
        func.sum(boundaries.c.starts_interval)
        .over(order_by=boundaries.c.edition, rows=(None, 0))
        .label("interval_id"),
    ).subquery()
    intervals = select(
        grouped.c.edition,
        func.min(grouped.c.edition).over(partition_by=grouped.c.interval_id).label("valid_from"),
        func.last_value(grouped.c.next_edition)
        .over(partition_by=grouped.c.interval_id, order_by=grouped.c.edition, rows=(None, None))
        .label("valid_to"),
    ).subquery()
    return connection.execute(
        select(intervals.c.valid_from, intervals.c.valid_to).where(intervals.c.edition == edition)
    ).one()


def company_selection(version_id, query):
    fields = companies.c
    name = fields.name.collate(NAME_COLLATION)
    statement = select(companies).where(fields.version_id == version_id)
    if query.name is not None:
        match = name.startswith if query.name_match == "prefix" else name.contains
        statement = statement.where(match(query.name, autoescape=True))
    for column in (fields.cui, fields.legal_form, fields.county, fields.locality):
        value = getattr(query, column.name)
        if value is not None:
            statement = statement.where(column == value)
    return statement


def company_total(connection, selection):
    return connection.scalar(selection.with_only_columns(func.count(), maintain_column_froms=True))


def company_filter_values(connection, version_id, column):
    return connection.scalars(
        select(column)
        .where(companies.c.version_id == version_id, column.is_not(None), column != "")
        .distinct()
        .order_by(column)
    ).all()


def company_search(selection, query, cursor):
    fields = companies.c
    numeric_cui = query.sort in {"cui_asc", "cui_desc"}
    descending = query.sort == "cui_desc"
    # ETL retains DD/MM/YYYY with an optional time. Sort on the calendar date.
    if query.sort == "registration_date":
        sort_key = func.date_format(
            func.str_to_date(func.substring_index(fields.registration_date, " ", 1), "%d/%m/%Y"),
            "%Y-%m-%d",
        )
    elif numeric_cui:
        sort_key = case(
            (fields.cui.regexp_match(r"^[0-9]*[1-9][0-9]*$"), fields.cui.cast(Numeric(64, 0)))
        )
    else:
        sort_key = fields.name.collate(NAME_COLLATION)
    statement = selection.add_columns(sort_key.label("sort_value"))
    if cursor:
        after_euid = fields.euid > cursor.euid
        if cursor.sort_value is None:
            statement = statement.where(sort_key.is_(None), after_euid)
        else:
            value = Decimal(cursor.sort_value) if numeric_cui else cursor.sort_value
            after_value = sort_key < value if descending else sort_key > value
            statement = statement.where(
                or_(
                    after_value,
                    and_(sort_key == value, after_euid),
                    sort_key.is_(None),
                )
            )
    direction = sort_key.desc() if descending else sort_key.asc()
    return statement.order_by(sort_key.is_(None), direction, fields.euid).limit(query.limit + 1)


def group_counts(connection, version_ids, *, by_county=False):
    dimensions = [companies.c.legal_form]
    if by_county:
        dimensions.append(companies.c.county)
    grouping = [versions.c.edition, companies.c.version_id, *dimensions]
    statement = (
        select(*grouping, func.count().label("count"))
        .join(versions, versions.c.id == companies.c.version_id)
        .where(companies.c.version_id.in_(version_ids))
        .group_by(*grouping)
        .order_by(*grouping)
    )
    return connection.execute(statement).mappings().all()


def quality_aggregates(connection, version_ids):
    def count(key):
        value = func.json_unquote(func.json_extract(versions.c.report, f"$.{key}"))
        return func.nullif(value, "null").cast(Integer)

    counts = [func.sum(count(key)).label(key) for key in QualityCounts.model_fields]
    by_edition = (
        connection.execute(
            select(versions.c.edition, versions.c.id.label("version_id"), *counts)
            .where(versions.c.id.in_(version_ids))
            .group_by(versions.c.edition, versions.c.id)
            .order_by(versions.c.edition, versions.c.id)
        )
        .mappings()
        .all()
    )
    rate = count("quarantined_records").cast(Numeric(30, 15)) / func.nullif(
        count("source_records"), 0
    )
    average = connection.scalar(select(func.avg(rate)).where(versions.c.id.in_(version_ids)))
    return by_edition, average
