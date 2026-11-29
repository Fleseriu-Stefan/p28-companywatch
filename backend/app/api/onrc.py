import re
from base64 import urlsafe_b64decode, urlsafe_b64encode
from codecs import BOM_UTF8
from csv import writer
from datetime import date
from functools import partial
from io import StringIO
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import Connection
from sqlalchemy.exc import SQLAlchemyError

from app.api import onrc_queries as queries
from app.api.onrc_exports import XLSX_MEDIA_TYPE, WorkbookFile, xlsx_chunks
from app.api.onrc_models import (
    AggregatesResponse,
    ChangeType,
    Company,
    CompanyFilters,
    CompanyPage,
    CountyCount,
    DiffCounts,
    DiffPage,
    DiffRow,
    EditionQuality,
    LatestDiff,
    LegalFormCount,
    ObservedCompany,
    PublishedVersion,
    QualityCounts,
    VersionsResponse,
    WebCompanyPage,
)
from app.etl.diff import comparison, count_changes
from app.etl.errors import ETLError
from app.etl.models import companies
from app.etl.service import Pipeline, digest_json

ETAG_HEADER = {"ETag": {"schema": {"type": "string"}, "description": "Response validator."}}
ONRC_RESPONSES = {
    200: {"headers": ETAG_HEADER},
    304: {"description": "Representation unchanged.", "headers": ETAG_HEADER},
    404: {"description": "Published version is unavailable."},
    503: {"description": "Published data is temporarily unavailable."},
}
router = APIRouter()
external_router = APIRouter()
web_router = APIRouter()
ENTITY_TAG = re.compile(r'(?:W/)?"[\x21\x23-\x7e\x80-\xff]*"')
IfNoneMatch = Annotated[
    str | None, Header(alias="If-None-Match", description="Cached ETag for conditional GET.")
]
PageLimit = Annotated[int, Query(ge=1, le=200)]
CursorParam = Annotated[str | None, Query(max_length=16384, description="Opaque next_cursor.")]
EuidParam = Annotated[str | None, Query(min_length=1, max_length=255)]
WebSort = Literal["name", "registration_date", "cui_asc", "cui_desc"]


class SearchSelection(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=255)
    name_match: Literal["prefix", "contains"] = "contains"
    cui: str | None = Field(None, min_length=1, max_length=64)
    legal_form: str | None = Field(None, min_length=1, max_length=255)
    county: str | None = Field(None, min_length=1, max_length=255)
    locality: str | None = Field(None, min_length=1, max_length=255)
    sort: Literal["name", "registration_date"] = "name"
    version: UUID | None = None


class SearchParams(SearchSelection):
    limit: int = Field(50, ge=1, le=200)
    cursor: str | None = Field(None, max_length=16384, description="Opaque next_cursor.")


class WebSearchParams(SearchParams):
    sort: WebSort = "name"
    include_total: bool = False


class ExportSearchParams(SearchSelection):
    sort: WebSort = "name"


class PageCursor(BaseModel):
    scope: str
    version_id: UUID
    euid: str = Field(min_length=1, max_length=255)
    sort_value: str | None = None

    def encode(self):
        return urlsafe_b64encode(self.model_dump_json().encode()).decode().rstrip("=")


def decode_cursor(token, scope):
    if token is None:
        return None
    try:
        raw = urlsafe_b64decode(token + "=" * (-len(token) % 4))
        cursor = PageCursor.model_validate_json(raw)
        if cursor.scope == scope and cursor.encode() == token:
            return cursor
    except ValueError:
        pass
    raise HTTPException(422, "Invalid cursor for this query.")


def read_connection(request: Request):
    try:
        # Read the pointer, publication metadata and rows from one MySQL snapshot.
        with request.app.state.engine.connect() as connection:
            yield connection.execution_options(isolation_level="REPEATABLE READ")
    except SQLAlchemyError:
        raise HTTPException(503, "Published data is temporarily unavailable.") from None


Database = Annotated[Connection, Depends(read_connection)]


def cache_headers(request, value):
    tag = f'W/"{digest_json(value)}"'
    cache = "private, no-cache" if getattr(request.state, "external_api", False) else "no-cache"
    return {"ETag": tag, "Cache-Control": cache}


def matches_etag(if_none_match, tag):
    supplied = if_none_match or ""
    return supplied.strip() == "*" or any(
        value.removeprefix("W/") == tag.removeprefix("W/") for value in ENTITY_TAG.findall(supplied)
    )


def conditional(request, response, if_none_match, body, current=None):
    headers = cache_headers(request, [current, body.model_dump(mode="json")])
    if matches_etag(if_none_match, headers["ETag"]):
        return Response(status_code=304, headers=headers)
    response.headers.update(headers)
    return body


@router.get("/versions", response_model=VersionsResponse)
def list_versions(
    request: Request, database: Database, response: Response, if_none_match: IfNoneMatch = None
):
    """List the available ONRC editions and identify the current one."""
    current = queries.current_version_id(database)
    items = [
        PublishedVersion(
            version_id=version["id"],
            edition=version["edition"],
            source=queries.edition_source(version),
            counts=QualityCounts.model_validate(version["report"] or {}),
            current=version["id"] == current,
        )
        for version in queries.published_versions(database)
    ]
    return conditional(request, response, if_none_match, VersionsResponse(items=items), current)


@external_router.get("/companies", response_model=CompanyPage)
def list_companies(
    request: Request,
    database: Database,
    response: Response,
    query: Annotated[SearchParams, Query()],
    if_none_match: IfNoneMatch = None,
):
    """Search a published snapshot. Repeat the same query settings with next_cursor."""
    return search_page(request, database, response, query, if_none_match)


@web_router.get("/companies", response_model=WebCompanyPage | CompanyPage)
def search_web(
    request: Request,
    database: Database,
    response: Response,
    query: Annotated[WebSearchParams, Query()],
    if_none_match: IfNoneMatch = None,
):
    """Search published companies with an optional exact first-page total."""
    return search_page(
        request, database, response, query, if_none_match, include_total=query.include_total
    )


def search_page(request, database, response, query, if_none_match, *, include_total=False):
    scope = digest_json(
        ["companies", query.model_dump(mode="json", exclude={"cursor", "include_total"})]
    )
    cursor = decode_cursor(query.cursor, scope)
    if (
        cursor
        and query.sort in {"cui_asc", "cui_desc"}
        and cursor.sort_value is not None
        and not re.fullmatch(r"[0-9]{1,64}", cursor.sort_value)
    ):
        raise HTTPException(422, "Invalid cursor for this query.")
    explicit = str(query.version) if query.version else None
    if cursor and explicit and str(cursor.version_id) != explicit:
        raise HTTPException(422, "Invalid cursor for this version.")
    current = queries.current_version_id(database) if explicit is None and cursor is None else None
    version = str(cursor.version_id) if cursor else explicit or current
    if not version or queries.get_version(database, version) is None:
        raise HTTPException(404, "Published version is unavailable.")
    selection = queries.company_selection(version, query)
    statement = queries.company_search(selection, query, cursor).limit(query.limit + 1)
    rows = database.execute(statement).mappings().all()
    page = rows[: query.limit]
    next_cursor = None
    if len(rows) > query.limit:
        last = page[-1]
        next_cursor = PageCursor(
            scope=scope,
            version_id=version,
            euid=last["euid"],
            sort_value=str(last["sort_value"]) if last["sort_value"] is not None else None,
        ).encode()
    payload = dict(
        version_id=version,
        items=[Company.model_validate(item) for item in page],
        next_cursor=next_cursor,
    )
    if include_total:
        body = WebCompanyPage(
            **payload, total=queries.company_total(database, selection) if cursor is None else None
        )
    else:
        body = CompanyPage(**payload)
    return conditional(request, response, if_none_match, body, current)


def csv_cell(value):
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def csv_chunks(result):
    buffer = StringIO(newline="")
    csv = writer(buffer)
    csv.writerow(Company.model_fields)
    with result:
        yield BOM_UTF8 + buffer.getvalue().encode("utf-8")
        for batch in result.mappings().partitions(256):
            buffer.seek(0)
            buffer.truncate()
            for row in batch:
                company = Company.model_validate(row).model_dump(mode="json")
                csv.writerow(csv_cell(value) for value in company.values())
            yield buffer.getvalue().encode("utf-8")


@web_router.get(
    "/companies/export.csv",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/csv": {"schema": {"type": "string"}}}}},
)
def export_search_csv(
    request: Request,
    database: Database,
    query: Annotated[ExportSearchParams, Query()],
    if_none_match: IfNoneMatch = None,
):
    """Download all matches from a published edition in the requested search order."""
    return export_search(
        request,
        database,
        query,
        if_none_match,
        extension="csv",
        cache_key="search-csv-v1",
        media_type="text/csv",
        chunks=csv_chunks,
    )


@web_router.get(
    "/companies/export.xlsx",
    response_class=StreamingResponse,
    responses={
        200: {"content": {XLSX_MEDIA_TYPE: {"schema": {"type": "string", "format": "binary"}}}}
    },
)
def export_search_xlsx(
    request: Request,
    database: Database,
    query: Annotated[ExportSearchParams, Query()],
    output: WorkbookFile,
    if_none_match: IfNoneMatch = None,
):
    """Create an Excel workbook of all matches in one published edition."""
    return export_search(
        request,
        database,
        query,
        if_none_match,
        extension="xlsx",
        cache_key="search-xlsx-v2",
        media_type=XLSX_MEDIA_TYPE,
        chunks=partial(xlsx_chunks, output=output),
    )


def export_search(
    request, database, query, if_none_match, *, extension, cache_key, media_type, chunks
):
    version_id = str(query.version) if query.version else queries.current_version_id(database)
    version = queries.get_version(database, version_id) if version_id else None
    if version is None:
        raise HTTPException(404, "Published version is unavailable.")
    headers = cache_headers(request, [cache_key, version_id, query.model_dump(mode="json")])
    if matches_etag(if_none_match, headers["ETag"]):
        return Response(status_code=304, headers=headers)
    filename = f"companywatch-{version['edition']}.{extension}"
    headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    selection = queries.company_selection(version_id, query)
    statement = queries.company_search(selection, query, None).execution_options(yield_per=256)
    return StreamingResponse(
        chunks(database.execute(statement)), media_type=media_type, headers=headers
    )


@web_router.get("/company-filters", response_model=CompanyFilters)
def company_filters(
    request: Request,
    database: Database,
    response: Response,
    version: UUID,
    if_none_match: IfNoneMatch = None,
):
    """List the filter values present in one published version."""
    version_id = str(version)
    if queries.get_version(database, version_id) is None:
        raise HTTPException(404, "Published version is unavailable.")
    body = CompanyFilters(
        version_id=version_id,
        legal_forms=queries.company_filter_values(database, version_id, companies.c.legal_form),
        counties=queries.company_filter_values(database, version_id, companies.c.county),
        localities=queries.company_filter_values(database, version_id, companies.c.locality),
    )
    return conditional(request, response, if_none_match, body)


@router.get("/companies/{euid:path}", response_model=ObservedCompany)
def company_history(
    request: Request,
    database: Database,
    response: Response,
    euid: Annotated[str, Path(min_length=1, max_length=255)],
    as_of: Annotated[str | None, Query(pattern=r"^\d{4}-\d{2}-\d{2}$")] = None,
    if_none_match: IfNoneMatch = None,
):
    """Read an observed state at an edition date or in the current published snapshot."""
    current = None
    if as_of is None:
        current = queries.current_version_id(database)
        version = queries.get_version(database, current) if current else None
    else:
        try:
            requested = date.fromisoformat(as_of)
        except ValueError:
            raise HTTPException(422, "as_of must be a calendar date in YYYY-MM-DD form.") from None
        version = queries.version_as_of(database, requested.isoformat())

    if version is None:
        body = ObservedCompany(status="unavailable")
    else:
        row = queries.lookup_company(database, version["id"], euid)
        edition = version["edition"]
        if row is not None and as_of is not None:
            valid_from, valid_to = queries.observed_interval(database, edition, euid)
        else:
            valid_from, valid_to = edition, queries.next_edition(database, edition)
        body = ObservedCompany(
            status="present" if row else "absent",
            version_id=version["id"],
            source=queries.edition_source(version),
            valid_from=valid_from,
            valid_to=valid_to,
            company=Company.model_validate(row) if row else None,
        )
    return conditional(request, response, if_none_match, body, current)


@external_router.get("/versions/{a}/diff/{b}", response_model=DiffPage)
def version_diff(
    request: Request,
    response: Response,
    a: UUID,
    b: UUID,
    change_type: ChangeType | None = None,
    cursor: CursorParam = None,
    limit: PageLimit = 50,
    if_none_match: IfNoneMatch = None,
):
    """Compare the first published version with the second in EUID order."""
    return diff_page(request, response, a, b, change_type, cursor, limit, if_none_match)


@web_router.get("/versions/{a}/diff/{b}", response_model=DiffPage)
def version_diff_web(
    request: Request,
    response: Response,
    a: UUID,
    b: UUID,
    change_type: ChangeType | Literal["changed"] | None = None,
    cursor: CursorParam = None,
    limit: PageLimit = 50,
    euid: EuidParam = None,
    if_none_match: IfNoneMatch = None,
):
    """Read a published diff, optionally restricted to one exact EUID."""
    return diff_page(request, response, a, b, change_type, cursor, limit, if_none_match, euid=euid)


def diff_page(request, response, a, b, change_type, cursor, limit, if_none_match, *, euid=None):
    scope_parts = ["diff", str(a), str(b), change_type, limit]
    if euid is not None:
        scope_parts.append(euid)
    scope = digest_json(scope_parts)
    position = decode_cursor(cursor, scope)
    if position and position.version_id != b:
        raise HTTPException(422, "Invalid cursor for this version.")
    try:
        pipeline = Pipeline(request.app.state.engine)
        with pipeline.diff_details(
            str(a),
            str(b),
            after=position.euid if position else None,
            change_type=change_type,
            limit=limit + 1,
            euid=euid,
        ) as changes:
            rows = list(changes)
    except ETLError as error:
        if str(error) not in {"published_versions_required", "synthetic_not_allowed"}:
            raise
        raise HTTPException(404, "Published version is unavailable.") from None
    except SQLAlchemyError:
        raise HTTPException(503, "Published data is temporarily unavailable.") from None
    page = rows[:limit]
    next_cursor = None
    if len(rows) > limit:
        next_cursor = PageCursor(scope=scope, version_id=b, euid=page[-1]["euid"]).encode()
    body = DiffPage(
        previous_version_id=str(a),
        current_version_id=str(b),
        items=[DiffRow.model_validate(row) for row in page],
        next_cursor=next_cursor,
    )
    return conditional(request, response, if_none_match, body)


@web_router.get("/diff/summary", response_model=LatestDiff)
def latest_diff(
    request: Request, database: Database, response: Response, if_none_match: IfNoneMatch = None
):
    """Summarize the current published version and its nearest earlier published edition."""
    current_id = queries.current_version_id(database)
    current = queries.get_version(database, current_id) if current_id else None
    previous = queries.previous_version_id(database, current["edition"]) if current else None
    summary = None
    if previous:
        summary = request.app.state.latest_diff
        if (
            summary is None
            or str(summary.previous_version_id) != previous
            or str(summary.current_version_id) != current_id
        ):
            added, removed, modified = count_changes(database, *comparison(previous, current_id))
            summary = DiffCounts(
                previous_version_id=previous,
                current_version_id=current_id,
                added=added,
                removed=removed,
                modified=modified,
            )
            request.app.state.latest_diff = summary
    return conditional(request, response, if_none_match, LatestDiff(comparison=summary), current_id)


@router.get("/aggregates", response_model=AggregatesResponse)
def aggregates(
    request: Request,
    database: Database,
    response: Response,
    version: Annotated[
        list[UUID] | None, Query(description="Repeat to select exact versions.")
    ] = None,
    if_none_match: IfNoneMatch = None,
):
    """Count companies and combine public quality measures across selected editions."""
    published = queries.published_versions(database)
    requested = {str(item) for item in version or []}
    if requested - {row["id"] for row in published}:
        raise HTTPException(404, "Published version is unavailable.")
    selected = {}
    for row in published:
        if requested and row["id"] not in requested:
            continue
        if requested and row["edition"] in selected:
            raise HTTPException(422, "Select at most one version per edition.")
        # Incoming versions are sorted by edition and ID. The last ID wins ties.
        selected[row["edition"]] = row["id"]
    version_ids = list(selected.values())
    quality, average = queries.quality_aggregates(database, version_ids)
    body = AggregatesResponse(
        by_legal_form=[
            LegalFormCount.model_validate(row)
            for row in queries.group_counts(database, version_ids)
        ],
        by_county=[
            CountyCount.model_validate(row)
            for row in queries.group_counts(database, version_ids, by_county=True)
        ],
        quality_by_edition=[EditionQuality.model_validate(row) for row in quality],
        average_quarantine_rate=average,
    )
    current = None if requested else queries.current_version_id(database)
    return conditional(request, response, if_none_match, body, current)
