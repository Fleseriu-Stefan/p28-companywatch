from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.api.auth import Operator, operator, same_origin, unavailable
from app.api.onrc_queries import PUBLISHED, current_version_id
from app.auth.models import company_visits, users
from app.etl.models import companies, versions

router = APIRouter(
    prefix="/api/v1/company-visits",
    tags=["Company visits"],
    dependencies=[Depends(operator)],
    responses={401: {"description": "An active operator session is required."}},
)
MAX_VISITS = 50
PRIVATE = {"Cache-Control": "no-store"}
visit = company_visits.c
NEWEST_FIRST = (visit.last_visited_at.desc(), visit.euid)


class VisitInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    euid: str = Field(min_length=1, max_length=255)


class Visit(BaseModel):
    euid: str
    name: str
    last_visited_at: datetime
    cui: str | None
    county: str | None
    locality: str | None


class VisitList(BaseModel):
    items: list[Visit]


def published_company(euid):
    return (
        select(companies.c.euid, companies.c.name)
        .join(versions, versions.c.id == companies.c.version_id)
        .where(PUBLISHED, companies.c.euid == euid)
        .order_by(versions.c.edition.desc(), versions.c.id.desc())
        .limit(1)
    )


def lock_active_user(connection, user_id):
    # Serialize visit writes and recheck deactivation under the same account lock.
    active_user = select(users.c.id).where(users.c.id == user_id, users.c.active.is_(True))
    if connection.scalar(active_user.with_for_update()) is None:
        raise HTTPException(401, "Sign in to continue.")


@router.get("", response_model=VisitList)
def list_visits(request: Request, response: Response, user: Operator):
    latest_name = (
        published_company(visit.euid).with_only_columns(companies.c.name).scalar_subquery()
    )
    current_company = companies.alias("current_company")
    current_fields = current_company.c
    statement = (
        select(
            visit.euid,
            func.coalesce(latest_name, visit.euid).label("name"),
            visit.last_visited_at,
            current_fields.cui,
            current_fields.county,
            current_fields.locality,
        )
        .select_from(company_visits)
        .where(visit.user_id == user["id"])
        .order_by(*NEWEST_FIRST)
        .limit(MAX_VISITS)
    )
    try:
        with request.app.state.engine.connect() as connection:
            version_id = current_version_id(connection)
            rows = connection.execute(
                statement.outerjoin(
                    current_company,
                    (current_fields.euid == visit.euid) & (current_fields.version_id == version_id),
                )
            ).all()
    except SQLAlchemyError:
        raise unavailable() from None
    response.headers.update(PRIVATE)
    return VisitList(
        items=[
            Visit(
                euid=row.euid,
                name=row.name,
                last_visited_at=row.last_visited_at.replace(tzinfo=UTC),
                cui=row.cui or None,
                county=row.county or None,
                locality=row.locality or None,
            )
            for row in rows
        ]
    )


@router.post("", status_code=204, dependencies=[Depends(same_origin)])
def record_visit(body: VisitInput, request: Request, user: Operator):
    user_id = user["id"]
    try:
        with request.app.state.engine.begin() as connection:
            lock_active_user(connection, user_id)
            if connection.scalar(published_company(body.euid)) is None:
                raise HTTPException(404, "Published company is unavailable.")
            now = datetime.now(UTC).replace(tzinfo=None)
            record = insert(company_visits).values(
                user_id=user_id, euid=body.euid, last_visited_at=now
            )
            connection.execute(record.on_duplicate_key_update(last_visited_at=now))
            oldest = connection.scalars(
                select(visit.euid)
                .where(visit.user_id == user_id)
                .order_by(*NEWEST_FIRST)
                .offset(MAX_VISITS)
            ).all()
            if oldest:
                connection.execute(
                    company_visits.delete().where(visit.user_id == user_id, visit.euid.in_(oldest))
                )
    except SQLAlchemyError:
        raise unavailable() from None
    return Response(status_code=204, headers=PRIVATE)


@router.delete("", status_code=204, dependencies=[Depends(same_origin)])
def clear_visits(request: Request, user: Operator):
    user_id = user["id"]
    try:
        with request.app.state.engine.begin() as connection:
            lock_active_user(connection, user_id)
            connection.execute(company_visits.delete().where(visit.user_id == user_id))
    except SQLAlchemyError:
        raise unavailable() from None
    return Response(status_code=204, headers=PRIVATE)
