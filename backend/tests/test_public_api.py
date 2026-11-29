from codecs import BOM_UTF8
from csv import DictReader
from datetime import UTC, datetime
from hashlib import sha256
from io import BytesIO, StringIO
from secrets import token_urlsafe
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import delete, insert, select, update
from sqlalchemy import text as sql_text

from app.api import onrc
from app.auth.models import api_keys, users
from app.etl.models import companies, publications, saved_views, versions
from app.etl.service import DATASET
from app.main import create_app

PREFIX = "/api/v1"
WEB = "/api/web/v1"
OCTOBER = "2026-10-19"
NOVEMBER = "2026-11-04"


@pytest.fixture
def published_data(engine):
    """Use fictional rows in the isolated MySQL project."""
    ids = sorted((str(uuid4()) for _ in range(3)), reverse=True)
    pointer = publications.c.dataset == DATASET
    owner_id = str(uuid4())
    key = token_urlsafe(32)
    with engine.begin() as connection:
        previous = connection.scalar(select(publications.c.current_version_id).where(pointer))
        connection.execute(
            insert(users).values(
                id=owner_id,
                email=f"{owner_id}@example.test",
                password_hash="unused",
                role="curator",
                active=True,
            )
        )
        connection.execute(
            insert(api_keys).values(
                id=str(uuid4()),
                owner_id=owner_id,
                name="fixture",
                key_prefix=key[:12],
                key_hash=sha256(key.encode()).digest(),
                daily_quota=5000,
            )
        )
        for version, edition, state, report in zip(
            ids,
            (OCTOBER, NOVEMBER, "2026-12-01"),
            ("published", "approved", "review"),
            (
                {
                    "source_records": 8,
                    "accepted_records": 5,
                    "quarantined_records": 2,
                    "excluded_records": 1,
                },
                {"source_records": 20, "accepted_records": 5, "quarantined_records": 0},
                {"source_records": 0, "accepted_records": 0, "quarantined_records": 0},
            ),
            strict=True,
        ):
            connection.execute(
                insert(versions).values(
                    id=version,
                    edition=edition,
                    state=state,
                    report=report,
                    resource_id=version,
                    source_url="https://example.com/onrc",
                    license="CC BY 4.0",
                    source_kind="real",
                    sha256="0" * 64,
                    profile="test",
                    schema_hash="1" * 64,
                    created_at=datetime.now(UTC),
                    manifest={},
                )
            )
        for version, rows in (
            (
                ids[0],
                (
                    ("ROONRC.A", "BRAȘOV alpha", "31/01/2022", "BV"),
                    ("ROONRC.B", "BRAȘOV alpha", "01/12/2021", "BV"),
                    ("ROONRC.C", "BRAȘOV alpha", "01/12/2021 00:00:00", "BV"),
                    ("ROONRC.D", "ALT BRAȘOV", None, "BV"),
                    ("ROONRC.E", "OTHER", None, "CJ"),
                ),
            ),
            (
                ids[1],
                (
                    ("ROONRC.A", "BRAȘOV beta", "31/01/2022", "BV"),
                    ("ROONRC.B", "BRAȘOV alpha", "01/12/2021", "BV"),
                    ("ROONRC.C", "BRAȘOV alpha", "01/12/2021 00:00:00", "BV"),
                    ("ROONRC.E", "OTHER", None, "CJ"),
                    ("ROONRC.F", "NEW", None, None),
                ),
            ),
        ):
            connection.execute(
                insert(companies),
                [
                    dict(
                        version_id=version,
                        euid=euid,
                        name=name,
                        county=county,
                        registration_date=date,
                        legal_form="SRL",
                        locality="CENTRU",
                        cui="42" if euid == "ROONRC.A" else None,
                    )
                    for euid, name, date, county in rows
                ],
            )
        connection.execute(update(publications).where(pointer).values(current_version_id=ids[0]))
    try:
        with TestClient(
            create_app(engine), headers={"X-API-Key": key}, client=("192.0.2.1", 1000)
        ) as client:
            yield client, ids
    finally:
        with engine.begin() as connection:
            connection.execute(
                update(publications).where(pointer).values(current_version_id=previous)
            )
            connection.execute(delete(companies).where(companies.c.version_id.in_(ids)))
            connection.execute(delete(versions).where(versions.c.id.in_(ids)))
            connection.execute(delete(users).where(users.c.id == owner_id))


def publish(engine, version):
    with engine.begin() as connection:
        connection.execute(
            update(versions).where(versions.c.id == version).values(state="published")
        )
        connection.execute(
            update(publications)
            .where(publications.c.dataset == DATASET)
            .values(current_version_id=version)
        )


def euids(response):
    assert response.status_code == 200, response.text
    return [item["euid"] for item in response.json()["items"]]


@pytest.mark.integration
def test_saved_search_is_public_and_pinned_after_publication(published_data, engine):
    published_client, (old, new, review) = published_data
    create_path = PREFIX + "/saved-views"
    public_path = WEB + "/saved-views"
    view = {"kind": "search", "filters": {"q": "42", "county": "BV", "sort": "cui_desc"}}
    saved_slugs = []
    admin_id = str(uuid4())
    key_hash = sha256(published_client.headers["X-API-Key"].encode()).digest()
    with engine.begin() as connection:
        curator_id = connection.scalar(
            select(api_keys.c.owner_id).where(api_keys.c.key_hash == key_hash)
        )
        connection.execute(
            insert(users).values(
                id=admin_id,
                email=f"{admin_id}@example.test",
                password_hash="unused",
                role="admin",
                active=True,
            )
        )
    client_options = {"base_url": "https://testserver", "client": ("192.0.2.1", 1000)}
    try:
        with TestClient(create_app(engine), **client_options) as operator:
            assert operator.post(create_path, json=view).status_code == 401
            for user_id in (curator_id, admin_id):
                session = operator.app.state.sessions.create(user_id, None)
                operator.cookies.set("companywatch_session", session)
                assert (
                    operator.post(
                        create_path, json=view, headers={"Origin": "https://other.example"}
                    ).status_code
                    == 403
                )
                unpublished = operator.post(create_path, json={**view, "version_id": review})
                assert unpublished.status_code == 404
                unsupported = operator.post(create_path, json={**view, "kind": "analysis"})
                assert unsupported.status_code == 422
                response = operator.post(create_path, json=view)
                assert response.status_code == 201, response.text
                saved = response.json()
                saved_slugs.append(saved["slug"])
                assert saved["kind"] == "search" and saved["version_id"] == old
                assert saved["created_at"].endswith("Z")
            assert saved_slugs[0] != saved_slugs[1]
        publish(engine, new)
        with TestClient(create_app(engine), **client_options) as visitor:
            assert visitor.get(public_path + "/unknown").status_code == 404
            for slug in saved_slugs:
                response = visitor.get(f"{public_path}/{slug}")
                assert response.status_code == 200, response.text
                loaded = response.json()
                assert loaded["kind"] == "search" and loaded["version_id"] == old
                assert {key: loaded["filters"][key] for key in view["filters"]} == view["filters"]
            assert visitor.get(WEB + "/companies").json()["version_id"] == new
    finally:
        with engine.begin() as connection:
            for slug in saved_slugs:
                connection.execute(
                    sql_text("DELETE FROM saved_views WHERE slug = :slug"), {"slug": slug}
                )
            connection.execute(delete(users).where(users.c.id == admin_id))


@pytest.mark.integration
def test_saved_analysis_retains_filter_and_published_edition(published_data, engine):
    client, (old, new, review) = published_data
    key_hash = sha256(client.headers["X-API-Key"].encode()).digest()
    with engine.connect() as connection:
        curator_id = connection.scalar(
            select(api_keys.c.owner_id).where(api_keys.c.key_hash == key_hash)
        )
    path = PREFIX + "/saved-views"
    filters = {"group_by": "legal_form", "filter_value": "BV", "selected_group": {"value": "SRL"}}
    view = {"kind": "analysis", "version_id": old, "filters": filters}
    slug = None
    try:
        assert client.post(path, json=view).status_code == 401
        session = client.app.state.sessions.create(curator_id, None)
        client.cookies.set("companywatch_session", session)
        assert client.post(path, json={**view, "version_id": review}).status_code == 404
        invalid = client.post(path, json={**view, "filters": {"group_by": "locality"}})
        assert invalid.status_code == 422
        response = client.post(path, json=view)
        assert response.status_code == 201, response.text
        slug = response.json()["slug"]
        publish(engine, new)
        with TestClient(create_app(engine), client=("192.0.2.2", 1000)) as visitor:
            loaded = visitor.get(f"{WEB}/saved-views/{slug}").json()
            assert loaded["kind"] == "analysis"
            assert loaded["filters"] == filters
            assert loaded["version_id"] == old
            aggregates = visitor.get(f"{WEB}/aggregates", params={"version": loaded["version_id"]})
            assert aggregates.status_code == 200
            assert {
                (row["county"], row["legal_form"]): row["count"]
                for row in aggregates.json()["by_county"]
            } == {("BV", "SRL"): 4, ("CJ", "SRL"): 1}
    finally:
        client.cookies.clear()
        if slug:
            with engine.begin() as connection:
                connection.execute(
                    sql_text("DELETE FROM saved_views WHERE slug = :slug"), {"slug": slug}
                )


@pytest.mark.integration
def test_csv_exports_all_matching_rows_from_the_selected_edition(published_data, engine):
    client, (old, new, review) = published_data
    names = ['=Brașov, "A"', "+Brașov B", "-Brașov C", "@Brașov D"]
    with engine.begin() as connection:
        for suffix, name in zip("ABCD", names, strict=True):
            connection.execute(
                update(companies)
                .where(companies.c.version_id == old, companies.c.euid == f"ROONRC.{suffix}")
                .values(name=name)
            )
    publish(engine, new)
    params = dict(
        name="brasov",
        county="BV",
        locality="CENTRU",
        legal_form="SRL",
        sort="registration_date",
        version=old,
    )
    results = euids(client.get(WEB + "/companies", params={**params, "limit": 2}))
    path = WEB + "/companies/export.csv"
    response = client.get(path, params=params)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert response.headers["content-disposition"].endswith('.csv"')
    assert response.content.startswith(BOM_UTF8)
    rows = list(DictReader(StringIO(response.content.decode("utf-8-sig"))))
    assert [row["euid"] for row in rows] == results + ["ROONRC.A", "ROONRC.D"]
    assert {row["euid"]: row["name"] for row in rows} == {
        f"ROONRC.{suffix}": "'" + name for suffix, name in zip("ABCD", names, strict=True)
    }
    assert rows[0]["registration_date"] == "2021-12-01"
    assert rows[-1]["registration_date"] == ""
    assert client.get(path, params={**params, "version": review}).status_code == 404
    empty = client.get(path, params={**params, "cui": "123"})
    assert empty.status_code == 200
    assert len(empty.content.splitlines()) == 1


@pytest.mark.integration
def test_xlsx_exports_the_csv_selection_with_native_dates_and_literal_text(published_data, engine):
    client, (old, new, review) = published_data
    names = ['=Brașov, "A"', "+Brașov B", "-Brașov C", "@Brașov D"]
    with engine.begin() as connection:
        for suffix, name in zip("ABCD", names, strict=True):
            connection.execute(
                update(companies)
                .where(companies.c.version_id == old, companies.c.euid == f"ROONRC.{suffix}")
                .values(name=name, registration="#N/A")
            )
    publish(engine, new)
    params = dict(
        name="brasov",
        county="BV",
        locality="CENTRU",
        legal_form="SRL",
        sort="registration_date",
        version=old,
    )
    csv_response = client.get(WEB + "/companies/export.csv", params=params)
    csv_rows = list(DictReader(StringIO(csv_response.content.decode("utf-8-sig"))))
    path = WEB + "/companies/export.xlsx"
    response = client.get(path, params=params)
    assert response.status_code == 200
    assert response.headers["content-type"] == (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    filename = f'attachment; filename="companywatch-{OCTOBER}.xlsx"'
    assert response.headers["content-disposition"] == filename
    workbook = load_workbook(BytesIO(response.content))
    sheet = workbook.active
    rows = list(sheet.iter_rows())
    header = [cell.value for cell in rows[0]]
    assert header == [
        "EUID",
        "CUI",
        "Nr. înmatriculare",
        "Denumire",
        "Formă juridică",
        "Județ",
        "Localitate",
        "Data înmatriculării",
    ]
    assert all(cell.font.bold for cell in rows[0])
    assert sheet.freeze_panes == "A2"
    fields = [{key: cell for key, cell in zip(csv_rows[0], row, strict=True)} for row in rows[1:]]
    assert [row["euid"].value for row in fields] == [row["euid"] for row in csv_rows]
    assert len(fields) == len(names)
    for row in fields:
        assert row["name"].data_type == "s"
        assert row["name"].value == names["ABCD".index(row["euid"].value[-1])]
        assert row["registration"].data_type == "s"
        assert row["registration"].value == "#N/A"
    assert fields[0]["registration_date"].data_type == "d"
    assert fields[0]["registration_date"].value == datetime(2021, 12, 1)
    assert fields[0]["registration_date"].number_format == "dd.mm.yyyy"
    assert fields[-1]["registration_date"].value is None
    etag = response.headers["etag"]
    conditional = client.get(path, params=params, headers={"If-None-Match": etag})
    assert conditional.status_code == 304
    assert client.get(path, params={**params, "version": review}).status_code == 404
    empty = client.get(path, params={**params, "cui": "123"})
    assert empty.status_code == 200
    assert list(load_workbook(BytesIO(empty.content)).active.values) == [tuple(header)]


@pytest.mark.integration
def test_public_saved_views_directory_lists_both_kinds_and_pinned_editions(published_data, engine):
    _, (old, new, _) = published_data
    search_slug, analysis_slug = uuid4().hex, uuid4().hex
    path = WEB + "/saved-views"
    with TestClient(create_app(engine), client=("192.0.2.2", 1000)) as visitor:
        assert visitor.get(path).json() == {"items": []}
        with engine.begin() as connection:
            connection.execute(
                insert(saved_views),
                [
                    dict(
                        slug=search_slug,
                        kind="search",
                        version_id=old,
                        filters={"q": "42"},
                        created_at=datetime(2026, 11, 20, 9),
                    ),
                    dict(
                        slug=analysis_slug,
                        kind="analysis",
                        version_id=new,
                        filters={"group_by": "county"},
                        created_at=datetime(2026, 11, 21, 10),
                    ),
                ],
            )
        try:
            publish(engine, new)
            response = visitor.get(path)
            assert response.status_code == 200, response.text
            assert response.json() == {
                "items": [
                    {
                        "slug": analysis_slug,
                        "kind": "analysis",
                        "edition": NOVEMBER,
                        "created_at": "2026-11-21T10:00:00Z",
                    },
                    {
                        "slug": search_slug,
                        "kind": "search",
                        "edition": OCTOBER,
                        "created_at": "2026-11-20T09:00:00Z",
                    },
                ]
            }
            cached = visitor.get(path, headers={"If-None-Match": response.headers["etag"]})
            assert cached.status_code == 304
            assert visitor.get(f"{path}/{search_slug}").json()["version_id"] == old
            assert visitor.get(f"{path}/{analysis_slug}").json()["version_id"] == new
        finally:
            with engine.begin() as connection:
                connection.execute(
                    delete(saved_views).where(saved_views.c.slug.in_((search_slug, analysis_slug)))
                )


@pytest.mark.integration
def test_web_filter_choices_and_pinned_search_total(published_data, engine):
    client, (old, new, review) = published_data
    filters = WEB + "/company-filters"
    assert client.get(filters, params={"version": review}).status_code == 404
    choices = client.get(filters, params={"version": old})
    assert choices.status_code == 200
    assert choices.json() == {
        "version_id": old,
        "legal_forms": ["SRL"],
        "counties": ["BV", "CJ"],
        "localities": ["CENTRU"],
    }

    path = WEB + "/companies"
    params = {
        "county": "BV",
        "locality": "CENTRU",
        "legal_form": "SRL",
        "limit": 2,
        "include_total": True,
    }
    first = client.get(path, params=params)
    assert euids(first) == ["ROONRC.D", "ROONRC.A"]
    assert first.json()["total"] == 4
    publish(engine, new)
    next_page = client.get(path, params={**params, "cursor": first.json()["next_cursor"]})
    assert euids(next_page) == ["ROONRC.B", "ROONRC.C"]
    assert next_page.json()["version_id"] == old
    assert next_page.json()["total"] is None
    assert client.get(path, params=params).json()["total"] == 3
    assert client.get(path, params={**params, "locality": "UNAVAILABLE"}).json()["total"] == 0
    assert "total" not in client.get(PREFIX + "/companies").json()


@pytest.mark.integration
@pytest.mark.parametrize(
    ("sort", "expected"),
    [
        ("cui_asc", ["ROONRC.A", "ROONRC.B", "ROONRC.C", "ROONRC.D", "ROONRC.E"]),
        ("cui_desc", ["ROONRC.C", "ROONRC.A", "ROONRC.B", "ROONRC.D", "ROONRC.E"]),
    ],
)
def test_web_cui_order_is_numeric_and_cursor_handles_ties(published_data, engine, sort, expected):
    client, (old, _, _) = published_data
    with engine.begin() as connection:
        for euid, cui in (
            ("ROONRC.A", "2"),
            ("ROONRC.B", "002"),
            ("ROONRC.C", "100"),
            ("ROONRC.D", "0"),
        ):
            connection.execute(
                update(companies)
                .where(companies.c.version_id == old, companies.c.euid == euid)
                .values(cui=cui)
            )
    params = {"version": old, "sort": sort, "limit": 1}
    path = WEB + "/companies"
    actual = []
    while len(actual) < 5:
        page = client.get(path, params=params)
        actual.extend(euids(page))
        cursor = page.json()["next_cursor"]
        if cursor is None:
            break
        params["cursor"] = cursor
    assert actual == expected
    assert cursor is None


@pytest.mark.integration
def test_web_diff_for_one_exact_euid(published_data, engine):
    client, (old, new, review) = published_data
    publish(engine, new)
    name = "ROONRC.J01/4/2020"
    with engine.begin() as connection:
        connection.execute(
            update(companies)
            .where(companies.c.version_id == old, companies.c.euid == "ROONRC.D")
            .values(euid=name)
        )
    path = f"{WEB}/versions/{old}/diff/{new}"
    removed = client.get(path, params={"euid": name})
    assert euids(removed) == [name]
    assert removed.json()["items"][0]["change_type"] == "removed"
    assert removed.json()["next_cursor"] is None
    assert euids(client.get(path, params={"euid": name.lower()})) == []
    modified = client.get(path, params={"euid": "ROONRC.A"})
    assert euids(modified) == ["ROONRC.A"]
    assert modified.json()["items"][0]["changed_fields"] == ["name"]
    assert (
        client.get(f"{WEB}/versions/{old}/diff/{review}", params={"euid": name}).status_code == 404
    )
    cursor = client.get(path, params={"limit": 1}).json()["next_cursor"]
    assert client.get(path, params={"euid": name, "limit": 1, "cursor": cursor}).status_code == 422


@pytest.mark.integration
def test_web_diff_pages_all_changes_in_euid_order(published_data, engine):
    client, (old, new, _) = published_data
    publish(engine, new)
    path = f"{WEB}/versions/{old}/diff/{new}"
    params = {"change_type": "changed", "limit": 2}
    first = client.get(path, params=params)
    assert euids(first) == ["ROONRC.A", "ROONRC.D"]
    modified, removed = first.json()["items"]
    assert modified["change_type"] == "modified" and modified["changed_fields"] == ["name"]
    assert removed["change_type"] == "removed" and removed["current"] is None
    cursor = first.json()["next_cursor"]
    assert cursor
    assert client.get(path, params={"limit": 2, "cursor": cursor}).status_code == 422
    last = client.get(path, params={**params, "cursor": cursor})
    assert euids(last) == ["ROONRC.F"]
    assert last.json()["items"][0]["change_type"] == "added"
    assert last.json()["items"][0]["previous"] is None
    assert last.json()["next_cursor"] is None
    external = f"{PREFIX}/versions/{old}/diff/{new}"
    assert client.get(external, params=params).status_code == 422


@pytest.mark.integration
def test_web_diff_summary_uses_current_and_previous_published_editions(published_data, engine):
    client, (old, new, _) = published_data
    path = WEB + "/diff/summary"
    first = client.get(path)
    assert first.status_code == 200
    assert first.json() == {"comparison": None}
    publish(engine, new)
    response = client.get(path, headers={"If-None-Match": first.headers["ETag"]})
    assert response.status_code == 200
    assert response.json() == {
        "comparison": {
            "previous_version_id": old,
            "current_version_id": new,
            "added": 1,
            "removed": 1,
            "modified": 1,
        }
    }
    assert client.get(path, headers={"If-None-Match": response.headers["ETag"]}).status_code == 304


@pytest.mark.integration
def test_web_diff_summary_reuses_counts_for_the_same_published_pair(
    published_data, engine, monkeypatch
):
    client, (_, new, replacement) = published_data
    count_changes = MagicMock(wraps=onrc.count_changes)
    monkeypatch.setattr(onrc, "count_changes", count_changes)
    path = WEB + "/diff/summary"
    publish(engine, new)
    first = client.get(path)
    assert first.status_code == 200
    assert client.get(path).json() == first.json()
    assert client.get(path, headers={"If-None-Match": first.headers["ETag"]}).status_code == 304
    assert count_changes.call_count == 1
    publish(engine, replacement)
    next_summary = client.get(path, headers={"If-None-Match": first.headers["ETag"]})
    assert next_summary.status_code == 200
    assert next_summary.json()["comparison"]["current_version_id"] == replacement
    assert count_changes.call_count == 2


@pytest.mark.integration
def test_search_sort_and_cursor_survive_publication(published_data, engine):
    client, (old, new, _) = published_data
    path = PREFIX + "/companies"
    params = {
        "name": "brasov",
        "name_match": "prefix",
        "county": "BV",
        "locality": "CENTRU",
        "legal_form": "SRL",
        "limit": 1,
    }
    first = client.get(path, params=params)
    assert euids(first) == ["ROONRC.A"]
    cursor = first.json()["next_cursor"]
    assert client.get(path, params={**params, "cursor": cursor, "county": "CJ"}).status_code == 422
    assert client.get(path, params={**params, "cursor": "invalid"}).status_code == 422
    assert client.get(path, params={"version": new}).status_code == 404
    assert client.get(path, params={"limit": 201}).status_code == 422
    assert euids(client.get(path, params={"cui": "42"})) == ["ROONRC.A"]
    assert euids(client.get(path, params={"name": "%"})) == []
    assert euids(client.get(path, params={"name": "brasov"})) == [
        "ROONRC.D",
        "ROONRC.A",
        "ROONRC.B",
        "ROONRC.C",
    ]
    date_params = {"version": old, "sort": "registration_date", "limit": 2}
    dates = client.get(path, params=date_params)
    assert euids(dates) == ["ROONRC.B", "ROONRC.C"]
    dates = client.get(path, params={**date_params, "cursor": dates.json()["next_cursor"]})
    assert euids(dates) == ["ROONRC.A", "ROONRC.D"]
    assert euids(
        client.get(path, params={**date_params, "cursor": dates.json()["next_cursor"]})
    ) == [
        "ROONRC.E",
    ]

    publish(engine, new)
    all_seen = euids(first)
    while cursor:
        page = client.get(path, params={**params, "cursor": cursor})
        assert page.json()["version_id"] == old
        all_seen.extend(euids(page))
        cursor = page.json()["next_cursor"]
    assert all_seen == ["ROONRC.A", "ROONRC.B", "ROONRC.C"]
    assert client.get(path, params=params).json()["version_id"] == new


@pytest.mark.integration
def test_as_of_history_groups_consecutive_observed_values(published_data, engine):
    client, (old, new, later) = published_data
    december = "2026-12-01"
    with engine.begin() as connection:
        for version, euid in ((new, "ROONRC.A"), (new, "ROONRC.B"), (old, "ROONRC.D")):
            row = (
                connection.execute(
                    select(companies).where(
                        companies.c.version_id == version, companies.c.euid == euid
                    )
                )
                .mappings()
                .one()
            )
            values = dict(row, version_id=later)
            if euid == "ROONRC.B":
                values["name"] = row["name"].lower()
            connection.execute(insert(companies).values(**values))
    publish(engine, new)
    publish(engine, later)

    observations = (
        ("B", OCTOBER, old, "present", OCTOBER, december),
        ("B", NOVEMBER, new, "present", OCTOBER, december),
        ("B", december, later, "present", december, None),
        ("A", OCTOBER, old, "present", OCTOBER, NOVEMBER),
        ("A", december, later, "present", NOVEMBER, None),
        ("D", OCTOBER, old, "present", OCTOBER, NOVEMBER),
        ("D", NOVEMBER, new, "absent", NOVEMBER, december),
        ("D", december, later, "present", december, None),
    )
    for suffix, when, version, status, start, end in observations:
        response = client.get(f"{PREFIX}/companies/ROONRC.{suffix}", params={"as_of": when})
        assert response.status_code == 200, response.text
        observed = response.json()
        assert observed["version_id"] == observed["source"]["resource_id"] == version
        assert (observed["status"], observed["valid_from"], observed["valid_to"]) == (
            status,
            start,
            end,
        ), (suffix, when)


@pytest.mark.integration
def test_observed_history(published_data, engine):
    client, (old, new, _) = published_data
    publish(engine, new)
    path = PREFIX + "/companies/ROONRC.D"
    assert client.get(path, params={"as_of": "2026-10-18"}).json()["status"] == "unavailable"
    for when in (OCTOBER, "2026-11-03"):
        observed = client.get(path, params={"as_of": when}).json()
        assert observed["status"] == "present"
        assert observed["version_id"] == old
        assert observed["valid_from"] == OCTOBER
        assert observed["valid_to"] == NOVEMBER
        assert observed["source"]["url"] == "https://example.com/onrc"
    for params in ({}, {"as_of": NOVEMBER}, {"as_of": "2027-01-01"}):
        absent = client.get(path, params=params).json()
        assert absent["status"] == "absent"
        assert absent["version_id"] == new
        assert absent["valid_from"] == NOVEMBER
        assert absent["valid_to"] is None
        assert absent["company"] is None
    assert client.get(path, params={"as_of": "2026-02-31"}).status_code == 422
    assert client.get(path, params={"as_of": "1793750400"}).status_code == 422
    assert client.get(PREFIX + "/companies/roOnrc.a").json()["status"] == "absent"
    # ASGI decodes percent-encoded slashes before FastAPI matches the route.
    with engine.begin() as connection:
        connection.execute(
            update(companies)
            .where(companies.c.version_id == old, companies.c.euid == "ROONRC.D")
            .values(euid="ROONRC.J01/4/2020")
        )
    encoded = PREFIX + "/companies/ROONRC.J01%2F4%2F2020"
    assert client.get(encoded, params={"as_of": OCTOBER}).json()["status"] == "present"


@pytest.mark.integration
def test_diff_pages_and_aggregates(published_data, engine):
    client, (old, new, third) = published_data
    path = f"{PREFIX}/versions/{old}/diff/{new}"
    assert client.get(path).status_code == 404
    publish(engine, new)
    first = client.get(path, params={"limit": 2})
    assert euids(first) == ["ROONRC.A", "ROONRC.B"]
    modified = first.json()["items"][0]
    assert modified["change_type"] == "modified"
    assert modified["previous"]["name"] == "BRAȘOV alpha"
    assert modified["current"]["name"] == "BRAȘOV beta"
    assert modified["changed_fields"] == ["name"]
    second = client.get(path, params={"limit": 2, "cursor": first.json()["next_cursor"]})
    assert euids(second) == ["ROONRC.C", "ROONRC.D"]
    assert second.json()["items"][0]["change_type"] == "unchanged"
    assert second.json()["items"][1]["current"] is None
    third_page = client.get(path, params={"limit": 2, "cursor": second.json()["next_cursor"]})
    assert euids(third_page) == ["ROONRC.E", "ROONRC.F"]
    assert third_page.json()["items"][1]["previous"] is None
    assert third_page.json()["next_cursor"] is None
    filtered = client.get(path, params={"change_type": "removed"})
    assert euids(filtered) == ["ROONRC.D"]
    assert filtered.json()["items"][0]["change_type"] == "removed"
    assert client.get(path, params={"limit": 201}).status_code == 422

    url = PREFIX + "/aggregates"
    aggregate = client.get(
        url, params=[("version", old), ("version", old), ("version", new)]
    ).json()
    assert [(group["edition"], group["count"]) for group in aggregate["by_legal_form"]] == [
        (OCTOBER, 5),
        (NOVEMBER, 5),
    ]
    assert any(group["county"] is None and group["count"] == 1 for group in aggregate["by_county"])
    assert [
        (row["quarantined_records"], row["excluded_records"])
        for row in aggregate["quality_by_edition"]
    ] == [(2, 1), (0, None)]
    assert aggregate["average_quarantine_rate"] == 0.125
    publish(engine, third)
    zero = client.get(url, params={"version": third}).json()
    assert zero["quality_by_edition"][0]["accepted_records"] == 0
    assert zero["average_quarantine_rate"] is None


@pytest.mark.integration
def test_etags_follow_current_and_keep_explicit_versions_stable(published_data, engine):
    client, (old, new, third) = published_data
    publish(engine, new)
    latest = ["/versions", "/companies?limit=1", "/companies/ROONRC.A", "/aggregates"]
    pinned = [
        f"/companies?version={old}",
        f"/versions/{old}/diff/{new}",
        f"/aggregates?version={old}",
        f"/companies/ROONRC.A?as_of={OCTOBER}",
    ]
    tags = {}
    for path in latest + pinned:
        response = client.get(PREFIX + path)
        assert response.status_code == 200
        tag = tags[path] = response.headers["etag"]
        cached = client.get(PREFIX + path, headers={"If-None-Match": f'"other", {tag}'})
        assert cached.status_code == 304
        assert cached.headers["etag"] == tag
        assert cached.content == b""

    publish(engine, third)
    for path in latest + pinned:
        response = client.get(PREFIX + path, headers={"If-None-Match": tags[path]})
        if path in latest:
            assert response.status_code == 200
            assert response.headers["etag"] != tags[path]
        else:
            assert response.status_code == 304
            assert response.headers["etag"] == tags[path]


@pytest.mark.integration
def test_same_edition_tie_breaking_and_latest_validator(published_data, engine):
    client, (old, _, replacement) = published_data
    url = PREFIX + "/aggregates"
    first = client.get(url)
    with engine.begin() as connection:
        connection.execute(
            update(versions).where(versions.c.id == replacement).values(edition=OCTOBER)
        )
    publish(engine, replacement)
    after = client.get(url, headers={"If-None-Match": first.headers["etag"]})
    assert after.status_code == 200
    assert after.json() == first.json()
    assert after.headers["etag"] != first.headers["etag"]
    assert client.get(url, params=[("version", old), ("version", replacement)]).status_code == 422
    path = PREFIX + "/companies/ROONRC.A"
    assert client.get(path).json()["version_id"] == replacement
    assert client.get(path, params={"as_of": OCTOBER}).json()["version_id"] == old


def test_openapi_documents_public_routes():
    with TestClient(create_app(MagicMock())) as client:
        paths = client.get("/openapi.json").json()["paths"]
    for path in (
        "/versions",
        "/companies",
        "/companies/{euid}",
        "/versions/{a}/diff/{b}",
        "/aggregates",
    ):
        operation = paths[PREFIX + path]["get"]
        assert "ETag" in operation["responses"]["200"]["headers"]
        assert "304" in operation["responses"]
        assert "If-None-Match" in {p["name"] for p in operation["parameters"]}
        assert "$ref" in operation["responses"]["200"]["content"]["application/json"]["schema"]


@pytest.mark.integration
def test_normalized_company_values_on_both_mounts(published_data, engine):
    client, (old, new, _) = published_data
    publish(engine, new)
    with engine.begin() as connection:
        bad_values = (("ROONRC.A", old, "0"), ("ROONRC.A", new, "-9"), ("ROONRC.B", old, "bad"))
        for euid, version, cui in bad_values:
            connection.execute(
                update(companies)
                .where(companies.c.euid == euid, companies.c.version_id == version)
                .values(cui=cui)
            )

    for suffix, params in (
        ("/companies", {"version": old, "sort": "registration_date"}),
        ("/companies/ROONRC.A", {"as_of": OCTOBER}),
        (f"/versions/{old}/diff/{new}", {"change_type": "modified"}),
    ):
        external = client.get(PREFIX + suffix, params=params)
        web = client.get("/api/web/v1" + suffix, params=params)
        assert external.status_code == web.status_code == 200
        assert external.json() == web.json()
        assert external.headers["cache-control"] == "private, no-cache"
        assert web.headers["cache-control"] == "no-cache"
        body = external.json()
        if suffix == "/companies":
            first, second = body["items"][:2]
            assert first["cui"] is None
            assert first["registration_date"] == second["registration_date"] == "2021-12-01"
        elif suffix.startswith("/companies/"):
            assert body["company"]["cui"] is None
            assert body["company"]["registration_date"] == "2022-01-31"
        else:
            first = body["items"][0]
            assert "cui" in first["changed_fields"]
            for side in ("previous", "current"):
                assert first[side]["cui"] is None
                assert first[side]["registration_date"] == "2022-01-31"
