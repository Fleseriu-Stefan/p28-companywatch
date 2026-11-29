from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, insert, select, text, update

from app.auth.models import users
from app.auth.sessions import COOKIE
from app.etl.models import companies, publications, versions
from app.etl.service import DATASET
from app.main import create_app

VISITS = "/api/v1/company-visits"
ORIGIN = "https://testserver"


@pytest.fixture
def visits_context(engine):
    version_id = str(uuid4())
    operator_ids = {role: str(uuid4()) for role in ("admin", "curator")}
    euids = [f"ROONRC.VISITS/{index:02}" for index in range(51)]
    with engine.begin() as connection:
        connection.execute(
            insert(users),
            [
                dict(
                    id=user_id,
                    email=f"{user_id}@example.test",
                    password_hash="unused",
                    role=role,
                    active=True,
                )
                for role, user_id in operator_ids.items()
            ],
        )
        connection.execute(
            insert(versions).values(
                id=version_id,
                edition="2026-11-04",
                resource_id=version_id,
                source_url="https://example.test/onrc",
                license="CC BY 4.0",
                source_kind="real",
                sha256="0" * 64,
                profile="test",
                schema_hash="1" * 64,
                state="published",
                created_at=datetime.now(UTC),
                manifest={},
            )
        )
        connection.execute(
            insert(companies),
            [dict(version_id=version_id, euid=euid, name=f"Firma {euid}") for euid in euids],
        )
    try:
        with TestClient(create_app(engine), base_url=ORIGIN) as client:
            yield client, operator_ids, euids
    finally:
        with engine.begin() as connection:
            connection.execute(delete(users).where(users.c.id.in_(operator_ids.values())))
            connection.execute(delete(companies).where(companies.c.version_id == version_id))
            connection.execute(delete(versions).where(versions.c.id == version_id))


def sign_in(client, user_id):
    client.cookies.set(COOKIE, client.app.state.sessions.create(user_id, None))


def record(client, euid):
    response = client.post(VISITS, json={"euid": euid}, headers={"Origin": ORIGIN})
    assert response.status_code == 204, response.text
    assert response.headers["cache-control"] == "no-store"


def history(client):
    response = client.get(VISITS)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()["items"]


@pytest.mark.integration
def test_private_visits_and_clear(visits_context):
    client, operators, euids = visits_context
    for method, arguments in (("GET", {}), ("POST", {"json": {"euid": euids[0]}}), ("DELETE", {})):
        assert client.request(method, VISITS, **arguments).status_code == 401

    sign_in(client, operators["admin"])
    assert history(client) == []
    record(client, euids[0])
    assert history(client)[0]["name"] == f"Firma {euids[0]}"

    sign_in(client, operators["curator"])
    assert history(client) == []
    record(client, euids[1])
    foreign = {"Origin": "https://other.example.test"}
    assert client.post(VISITS, json={"euid": euids[2]}, headers=foreign).status_code == 403
    assert client.delete(VISITS, headers=foreign).status_code == 403
    assert client.post(VISITS, json={"euid": "ROONRC.UNKNOWN"}).status_code == 404
    assert [item["euid"] for item in history(client)] == [euids[1]]

    sign_in(client, operators["admin"])
    assert [item["euid"] for item in history(client)] == [euids[0]]
    cleared = client.delete(VISITS, headers={"Origin": ORIGIN})
    assert cleared.status_code == 204
    assert cleared.headers["cache-control"] == "no-store"
    assert history(client) == []
    sign_in(client, operators["curator"])
    assert [item["euid"] for item in history(client)] == [euids[1]]


@pytest.mark.integration
def test_recent_distinct_visits_are_ordered_and_pruned(engine, visits_context):
    client, operators, euids = visits_context
    sign_in(client, operators["curator"])
    for euid in euids[:-1]:
        record(client, euid)
    before = history(client)
    assert [item["euid"] for item in before] == euids[-2::-1]
    record(client, euids[0])
    refreshed = history(client)
    assert refreshed[0]["euid"] == euids[0]
    assert datetime.fromisoformat(refreshed[0]["last_visited_at"]) > datetime.fromisoformat(
        before[-1]["last_visited_at"]
    )
    assert datetime.fromisoformat(refreshed[0]["last_visited_at"]).tzinfo == UTC

    record(client, euids[-1])
    assert [item["euid"] for item in history(client)] == [euids[-1], euids[0], *euids[-2:1:-1]]
    with engine.connect() as connection:
        assert (
            connection.scalar(
                text("SELECT COUNT(*) FROM company_visits WHERE user_id = :id"),
                {"id": operators["curator"]},
            )
            == 50
        )


@pytest.mark.integration
def test_visit_company_details_follow_current_edition(engine, visits_context):
    client, operators, euids = visits_context
    sign_in(client, operators["curator"])
    for euid in euids[:3]:
        record(client, euid)

    pointer = publications.c.dataset == DATASET
    current = str(uuid4())
    with engine.begin() as connection:
        previous = connection.scalar(select(publications.c.current_version_id).where(pointer))
        historical_id = connection.scalar(
            select(companies.c.version_id).where(companies.c.euid == euids[0])
        )
        historical = (
            connection.execute(select(versions).where(versions.c.id == historical_id))
            .mappings()
            .one()
        )
        connection.execute(
            update(companies)
            .where(companies.c.version_id == historical_id)
            .values(cui="999", county="Județ vechi", locality="Localitate veche")
        )
        connection.execute(
            insert(versions).values(
                dict(historical, id=current, resource_id=current, edition="2026-11-05")
            )
        )
        connection.execute(
            insert(companies),
            [
                dict(
                    version_id=current,
                    euid=euids[0],
                    name="Firma actuală",
                    cui="42",
                    county="Brașov",
                    locality="Brașov",
                ),
                dict(
                    version_id=current,
                    euid=euids[1],
                    name="Firma fără județ",
                    cui=None,
                    county=None,
                    locality="Codlea",
                ),
            ],
        )
        connection.execute(update(publications).where(pointer).values(current_version_id=current))
    try:
        visits = {visit["euid"]: visit for visit in history(client)}
        details = ("cui", "county", "locality")
        assert tuple(visits[euids[0]][field] for field in details) == ("42", "Brașov", "Brașov")
        assert tuple(visits[euids[1]][field] for field in details) == (None, None, "Codlea")
        assert tuple(visits[euids[2]][field] for field in details) == (None, None, None)
    finally:
        with engine.begin() as connection:
            connection.execute(
                update(publications).where(pointer).values(current_version_id=previous)
            )
            connection.execute(delete(companies).where(companies.c.version_id == current))
            connection.execute(delete(versions).where(versions.c.id == current))
