import csv
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api import auth as auth_api
from app.etl import service, subset
from app.etl.errors import ETLError
from app.etl.models import attempts, companies, publications, versions
from app.etl.service import DATASET, Pipeline
from app.etl.source import HEADER, RETAINED, SOURCES, later_source
from app.main import create_app
from tests.etl_fixtures import csv_file, row, source
from tests.test_auth import BASE_URL, LOGIN, PEER, REVIEW, WEB
from tests.test_auth import auth as auth_fixture  # noqa: F401

REVIEWS = "/api/v1/curator/schema-reviews"

pytestmark = pytest.mark.integration


def artifact(path, header, *, separator="^", encoding="utf-8-sig"):
    values = row(9051)
    for name in ("Cod fiscal", "CIF", "cod_fiscal"):
        values[name] = values["CUI"]
    with path.open("w", encoding=encoding, newline="") as handle:
        writer = csv.writer(handle, delimiter=separator, quoting=csv.QUOTE_NONE)
        writer.writerow(header)
        writer.writerow([values.get(key, "") for key in header])
    return path


@pytest.fixture
def pipeline(engine, monkeypatch):
    pipeline = Pipeline(engine, minimum_rows=1, allow_synthetic=True)
    monkeypatch.setattr(auth_api, "Pipeline", lambda engine: pipeline)
    with engine.connect() as connection:
        previous = connection.scalar(select(publications.c.current_version_id))
        existing = set(connection.scalars(select(versions.c.id)))
    yield pipeline
    with engine.begin() as connection:
        created = set(connection.scalars(select(versions.c.id))) - existing
        connection.execute(publications.update().values(current_version_id=previous))
        for table in (attempts, companies):
            connection.execute(table.delete().where(table.c.version_id.in_(created)))
        connection.execute(versions.delete().where(versions.c.id.in_(created)))


def test_renamed_column_requires_curator_and_revalidation(engine, pipeline, auth, tmp_path):
    admin, _, curator, password = auth
    old = pipeline.ingest(csv_file(tmp_path / "old.csv", [row(9051)]), source())
    old_approval = pipeline.approve(old, pipeline.report(old)["report_hash"])
    pipeline.publish(old, old_approval)
    old_report = pipeline.report(old)
    renamed = tuple("Cod fiscal" if name == "CUI" else name for name in HEADER)
    path = artifact(tmp_path / "renamed.csv", renamed)
    version = pipeline.stage(path, source("2026-11-29"))
    with pytest.raises(ETLError, match="approval_required"):
        pipeline.publish(version, old_approval)
    with engine.connect() as connection:
        assert (
            connection.scalar(select(companies.c.euid).where(companies.c.version_id == version))
            is None
        )

    detail = f"{REVIEW}/{version}/schema"
    edit = f"{REVIEWS}/{version}/mapping"
    confirm = f"{REVIEWS}/{version}/approve"
    with TestClient(create_app(engine), base_url=BASE_URL) as client:
        assert client.get(REVIEWS).status_code == 401
        assert admin.get(REVIEWS).status_code == 403
        assert (
            client.post(LOGIN, json={"email": curator["email"], "password": password}).status_code
            == 200
        )
        record = client.get(detail).json()
        assert record["schema"]["columns"] == list(renamed)
        assert record["mapping"]["cui"] == "Cod fiscal"
        assert record["changes"]["renamed"] == [{"from": "CUI", "to": "Cod fiscal"}]
        assert any(item["version_id"] == version for item in client.get(REVIEWS).json()["items"])
        assert client.post(f"{REVIEW}/{version}/publish").status_code == 409
        body = {"revision": record["revision"], "mapping": record["mapping"]}
        saved = client.put(edit, json=body)
        assert saved.status_code == 200, saved.text
        assert client.post(confirm, json={"revision": record["revision"]}).status_code == 409
        revision = saved.json()["revision"]
        assert (
            client.post(
                confirm, json={"revision": revision}, headers={"Origin": "https://other.example"}
            ).status_code
            == 403
        )
        assert client.post(confirm, json={"revision": revision}).status_code == 202
        assert client.post(f"{REVIEW}/{version}/publish").status_code == 409
        assert pipeline.revalidate(version, path) == version
        report = pipeline.report(version)
        assert report["report"]["full_file_validated"] is True
        assert report["report"]["accepted_records"] == 1
        assert client.post(f"{REVIEW}/{version}/publish").status_code == 409
        assert (
            client.post(
                f"{REVIEW}/{version}/approve", json={"report_hash": report["report_hash"]}
            ).status_code
            == 204
        )
        assert client.post(f"{REVIEW}/{version}/publish").status_code == 204
        old_schema = client.get(f"{REVIEW}/{old}/schema").json()
        assert old_schema["mapping"]["cui"] == "CUI"
        assert old_schema["schema"]["columns"] == list(HEADER)

    assert pipeline.report(old) == old_report
    assert pipeline.diff(old, version)["unchanged"] == 1
    same_schema = pipeline.stage(path, source("2026-11-30"))
    assert pipeline.report(same_schema)["state"] == "review"
    assert pipeline.schema_review(same_schema)["mapping"]["cui"] == "Cod fiscal"
    with engine.connect() as connection:
        assert (
            connection.scalar(
                select(publications.c.current_version_id).where(publications.c.dataset == DATASET)
            )
            == version
        )
        assert (
            connection.scalar(select(companies.c.cui).where(companies.c.version_id == old))
            == row(9051)["CUI"]
        )


def test_added_and_removed_columns_are_reported(pipeline, tmp_path):
    header = (*[name for name in HEADER if name != "WEB"], "NEW_COLUMN")
    version = pipeline.stage(artifact(tmp_path / "columns.csv", header), source("2026-12-01"))
    changes = pipeline.schema_review(version)["changes"]
    assert changes["added"] == ["NEW_COLUMN"]
    assert changes["removed"] == ["WEB"]
    assert pipeline.schema_review(version)["schema_state"] == "pending"


@pytest.mark.parametrize(
    ("file_options", "header", "change", "after"),
    [
        ({"separator": ";"}, HEADER, "separator", ";"),
        ({"encoding": "utf-16"}, HEADER, "encoding", "utf-16-le"),
        ({}, tuple(reversed(HEADER)), "reordered", True),
    ],
)
def test_format_changes_are_detected(pipeline, tmp_path, file_options, header, change, after):
    path = artifact(tmp_path / f"{change}.csv", header, **file_options)
    version = pipeline.stage(path, source("2026-12-02"))
    result = pipeline.schema_review(version)
    assert result["schema_state"] == "pending"
    assert result["changes"][change] == (
        after
        if change == "reordered"
        else {"from": {"separator": "^", "encoding": "utf-8-sig"}[change], "to": after}
    )


def test_ambiguous_required_mapping_cannot_be_approved(engine, pipeline, auth, tmp_path):
    _, _, curator, password = auth
    header = tuple(name for name in HEADER if name != "CUI") + ("Cod fiscal", "CIF")
    path = artifact(tmp_path / "ambiguous.csv", header)
    version = pipeline.stage(path, source("2026-12-03"))
    result = pipeline.schema_review(version)
    assert result["mapping"]["cui"] is None
    assert set(result["candidates"]["cui"]) == {"Cod fiscal", "CIF"}

    with TestClient(create_app(engine), base_url=BASE_URL) as client:
        assert (
            client.post(LOGIN, json={"email": curator["email"], "password": password}).status_code
            == 200
        )
        approve = f"{REVIEWS}/{version}/approve"
        assert client.post(approve, json={"revision": result["revision"]}).status_code == 409
        edit = client.put(
            f"{REVIEWS}/{version}/mapping",
            json={"revision": result["revision"], "mapping": {**result["mapping"], "cui": "CIF"}},
        )
        assert edit.status_code == 200, edit.text
        assert client.post(approve, json={"revision": edit.json()["revision"]}).status_code == 202

    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ETLError, match="hash_mismatch"):
        pipeline.revalidate(version, path)
    assert pipeline.schema_review(version)["schema_state"] == "queued"


def test_unsupported_encoding_stays_blocked(pipeline, tmp_path):
    path = artifact(tmp_path / "unknown.csv", HEADER)
    path.write_bytes(b"\x80\x81" + path.read_bytes())
    with pytest.raises(ETLError, match="encoding_invalid"):
        pipeline.stage(path, source("2026-12-04"))


def test_real_staging_keeps_older_published_version_queryable(
    engine, pipeline, tmp_path, monkeypatch
):
    monkeypatch.setattr(service, "SUBSET_MINIMUM", 1)
    old = str(uuid4())
    original = SOURCES["2026-11-04"]
    report = {"full_file_validated": True, "minimum_records": 1, "accepted_records": 1}
    calibration = {
        "target": subset.CALIBRATION_TARGET,
        "threshold": f"{(1 << 256) - 1:064x}",
        "rule": subset.HASH_RULE,
        "editions": {
            edition: {
                "resource_id": known.resource_id,
                "sha256": "7" * 64,
                **{
                    key: 0 if key.startswith("duplicate") else subset.CALIBRATION_TARGET
                    for key in subset.STATS
                },
            }
            for edition, known in SOURCES.items()
        },
    }
    historical = {
        "id": old,
        "edition": original.edition,
        "source_url": original.url,
        "source_kind": "real",
        "resource_id": original.resource_id,
        "license": "CC-BY-4.0",
        "sha256": calibration["editions"][original.edition]["sha256"],
        "profile": subset.SUBSET_PROFILE,
        "schema_hash": "1" * 64,
        "state": "published",
        "created_at": datetime.now(UTC).replace(tzinfo=None),
        "manifest": {"subset": calibration},
        "report": report,
        "report_hash": service.digest_json(report),
        "prepared_hash": "2" * 64,
    }
    historical["approval"] = pipeline._validate_seal(historical, verify_data=False)
    retained = {field: row(9051)[name] for name, field in RETAINED.items()}
    with engine.begin() as connection:
        connection.execute(versions.insert().values(**historical))
        connection.execute(companies.insert().values(version_id=old, **retained))
        connection.execute(publications.update().values(current_version_id=old))

    # A second seed with earlier edition can exist in the shared isolated suite.
    # The later-edition import must use the sealed, published seed.
    assert pipeline._published_calibration() == calibration
    later = later_source("2026-12-05", str(uuid4()), str(uuid4()))
    path = artifact(tmp_path / "real.csv", HEADER, separator=";")
    version = pipeline.stage(path, later)
    pipeline.approve_schema_mapping(version, pipeline.schema_review(version)["revision"])
    pipeline.revalidate(version, path)
    result = pipeline.report(version)
    assert result["manifest"]["subset"] == calibration
    assert result["report"]["minimum_records"] == 1
    seal = pipeline.approve(version, result["report_hash"])
    pipeline.publish(version, seal)
    with TestClient(create_app(engine), base_url=BASE_URL, client=PEER) as client:
        pinned = client.get("/api/web/v1/companies", params={"version": old})
        assert pinned.status_code == 200
        assert pinned.json()["items"][0]["cui"] == retained["cui"]
        listing = client.get(WEB).json()["items"]
        assert any(entry["version_id"] == old for entry in listing)
        assert pipeline.diff(old, version)["unchanged"] == 1
