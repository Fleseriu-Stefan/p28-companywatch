from datetime import UTC, date, datetime
from secrets import token_hex
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, field_validator
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.api.auth import operator, same_origin, unavailable
from app.api.onrc import Database, IfNoneMatch, WebSort, conditional
from app.api.onrc_queries import PUBLISHED, current_version_id, get_version
from app.etl.models import saved_views, versions

public = APIRouter(prefix="/saved-views")
write = APIRouter(
    prefix="/api/v1/saved-views",
    tags=["Saved views"],
    dependencies=[Depends(operator), Depends(same_origin)],
)


class SearchFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    q: str | None = Field(None, min_length=1, max_length=255)
    form: str | None = Field(None, min_length=1, max_length=255)
    county: str | None = Field(None, min_length=1, max_length=255)
    locality: str | None = Field(None, min_length=1, max_length=255)
    sort: WebSort = "name"

    @field_validator("q")
    @classmethod
    def limit_cui_length(cls, value):
        if value and value.isascii() and value.isdecimal() and len(value) > 64:
            raise ValueError("A CUI can have at most 64 digits.")
        return value


class SelectedGroup(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: str | None = Field(min_length=1, max_length=255)


class AnalysisFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    group_by: Literal["county", "legal_form"]
    filter_value: str | None = Field(None, min_length=1, max_length=255)
    selected_group: SelectedGroup | None = None


class ViewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_id: UUID | None = None


class NewSearch(ViewInput):
    kind: Literal["search"]
    filters: SearchFilters


class NewAnalysis(ViewInput):
    kind: Literal["analysis"]
    filters: AnalysisFilters


class SavedFields(BaseModel):
    slug: str
    created_at: datetime


class SavedViewSummary(SavedFields):
    kind: Literal["search", "analysis"]
    edition: date


class SavedViewsResponse(BaseModel):
    items: list[SavedViewSummary]


class SavedSearch(NewSearch, SavedFields):
    version_id: UUID


class SavedAnalysis(NewAnalysis, SavedFields):
    version_id: UUID


NewView = Annotated[NewSearch | NewAnalysis, Field(discriminator="kind")]
SavedView = Annotated[SavedSearch | SavedAnalysis, Field(discriminator="kind")]
saved_view_model = TypeAdapter(SavedView)


@write.post("", response_model=SavedView, status_code=201)
def save_view(body: NewView, request: Request, response: Response):
    try:
        with request.app.state.engine.begin() as connection:
            version = str(body.version_id) if body.version_id else current_version_id(connection)
            if version is None or get_version(connection, version) is None:
                raise HTTPException(404, "Published version is unavailable.")
            created = datetime.now(UTC)
            row = dict(
                slug=token_hex(12),
                kind=body.kind,
                filters=body.filters.model_dump(),
                version_id=version,
                created_at=created.replace(tzinfo=None),
            )
            connection.execute(saved_views.insert().values(**row))
    except SQLAlchemyError:
        raise unavailable() from None
    response.headers["Cache-Control"] = "no-store"
    return saved_view_model.validate_python(dict(row, created_at=created))


@public.get("", response_model=SavedViewsResponse)
def list_views(
    request: Request, database: Database, response: Response, if_none_match: IfNoneMatch = None
):
    """List the public links and edition metadata of saved views."""
    fields = saved_views.c
    statement = (
        select(fields.slug, fields.kind, versions.c.edition, fields.created_at)
        .join(versions, versions.c.id == fields.version_id)
        .where(PUBLISHED)
        .order_by(fields.created_at.desc(), fields.slug)
    )
    items = [
        SavedViewSummary(
            slug=row.slug,
            kind=row.kind,
            edition=row.edition,
            created_at=row.created_at.replace(tzinfo=UTC),
        )
        for row in database.execute(statement)
    ]
    return conditional(request, response, if_none_match, SavedViewsResponse(items=items))


@public.get("/{slug}", response_model=SavedView)
def load_view(
    slug: Annotated[str, Path(max_length=64)],
    request: Request,
    database: Database,
    response: Response,
    if_none_match: IfNoneMatch = None,
):
    row = (
        database.execute(select(saved_views).where(saved_views.c.slug == slug))
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HTTPException(404, "Saved view is unavailable.")
    saved = saved_view_model.validate_python(
        dict(row, created_at=row["created_at"].replace(tzinfo=UTC))
    )
    return conditional(request, response, if_none_match, saved)
