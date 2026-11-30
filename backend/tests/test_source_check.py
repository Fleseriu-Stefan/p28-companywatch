from datetime import datetime, timedelta

import httpx
import pytest
from sqlalchemy import select

from app.etl.source import SOURCES


@pytest.mark.parametrize(
    ("etag", "size", "checksum", "network_error", "expected"),
    [
        ('"original"', 695782068, "a" * 64, False, "unchanged"),
        ('"new"', 695782068, "a" * 64, False, "changed"),
        ('"original"', 695782069, "a" * 64, False, "changed"),
        ('"original"', 695782068, "b" * 64, False, "changed"),
        ('"original"', 695782068, "a" * 64, True, "error"),
    ],
)
def test_catalog_check_uses_validators_without_fetching_csv(
    etag, size, checksum, network_error, expected
):
    from app.etl.source_check import check_source

    source = SOURCES["2026-10-19"]
    requests = []
    baseline = {"etag": '"original"', "size": source.size, "hash": "a" * 64}

    def fake_catalog(request):
        requests.append(request)
        if request.url.path == "/api/3/action/package_show":
            assert request.method == "GET"
            assert request.url.params["id"] == source.package_id
            if network_error:
                raise httpx.ConnectError("synthetic connection failure")
            return httpx.Response(
                200,
                json={
                    "success": True,
                    "result": {
                        "id": source.package_id,
                        "resources": [{"id": source.resource_id, "size": size, "hash": checksum}],
                    },
                },
            )
        assert request.method == "HEAD"
        assert str(request.url) == source.url
        return httpx.Response(200, headers={"ETag": etag})

    with httpx.Client(transport=httpx.MockTransport(fake_catalog)) as client:
        status, validators, reason = check_source(client, source, baseline)

    assert status == expected
    assert reason == ("request_error" if network_error else None)
    assert [request.method for request in requests] == (
        ["GET"] if network_error else ["GET", "HEAD"]
    )
    if network_error:
        assert validators == baseline
    else:
        assert validators == {"etag": etag, "size": size, "hash": checksum}


@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        ("timeout", "connect_timeout"),
        ("http", "http_503"),
        ("invalid", "invalid_source_response"),
        ("missing", "missing_validators"),
    ],
)
def test_check_source_classifies_errors(failure, reason):
    from app.etl.source_check import check_source

    source = SOURCES["2026-10-19"]
    baseline = {"size": source.size}

    def catalog(request):
        if request.method == "HEAD":
            return httpx.Response(200)
        if failure == "timeout":
            raise httpx.ConnectTimeout("synthetic timeout")
        if failure == "http":
            return httpx.Response(503)
        if failure == "invalid":
            return httpx.Response(200, content=b"not JSON")
        return httpx.Response(
            200,
            json={
                "success": True,
                "result": {"id": source.package_id, "resources": [{"id": source.resource_id}]},
            },
        )

    with httpx.Client(transport=httpx.MockTransport(catalog)) as client:
        assert check_source(client, source, baseline) == ("error", baseline, reason)


@pytest.mark.integration
def test_daily_results_survive_restart_and_failed_check(engine, caplog):
    from app.etl.models import source_checks
    from app.etl.source_check import check_due_sources

    source = SOURCES["2026-10-19"]
    now = datetime(2026, 11, 29, 12)
    size = source.size
    editions = {edition.package_id: edition for edition in SOURCES.values()}
    fail = False
    consulted = []

    def catalog(request):
        consulted.append(request.method)
        if fail:
            raise httpx.ConnectTimeout("synthetic timeout")
        if request.method == "HEAD":
            return httpx.Response(200)
        edition = editions[request.url.params["id"]]
        resource_size = size if edition == source else edition.size
        return httpx.Response(
            200,
            json={
                "success": True,
                "result": {
                    "id": edition.package_id,
                    "resources": [{"id": edition.resource_id, "size": resource_size}],
                },
            },
        )

    def latest():
        with engine.connect() as connection:
            return (
                connection.execute(
                    select(source_checks).where(source_checks.c.edition == source.edition)
                )
                .mappings()
                .one()
            )

    try:
        with httpx.Client(transport=httpx.MockTransport(catalog)) as client:
            check_due_sources(engine, client, now)
        assert latest()["result"] == "unchanged"
        assert latest()["reason"] is None
        consulted.clear()
        with httpx.Client(transport=httpx.MockTransport(catalog)) as client:
            check_due_sources(engine, client, now + timedelta(hours=23))
            assert consulted == []
            fail = True
            check_due_sources(engine, client, now + timedelta(days=1))
            assert latest()["result"] == "error"
            assert latest()["reason"] == "connect_timeout"
            assert latest()["validators"]["size"] == size
            fail = False
            size += 1
            check_due_sources(engine, client, now + timedelta(days=2))
        result = latest()
        assert result["result"] == "changed"
        assert result["reason"] is None
        assert result["checked_at"] == now + timedelta(days=2)
        assert result["validators"]["size"] == size
        warnings = [
            record.args
            for record in caplog.records
            if record.name == "app.etl.source_check" and record.levelname == "WARNING"
        ]
        assert warnings == [(edition, "connect_timeout") for edition in SOURCES]
        assert "synthetic timeout" not in caplog.text
    finally:
        with engine.begin() as connection:
            connection.execute(source_checks.delete())
