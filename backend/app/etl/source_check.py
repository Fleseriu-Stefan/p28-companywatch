import logging
import re
from datetime import UTC, datetime, timedelta
from time import sleep
from urllib.parse import urljoin

import httpx
from sqlalchemy import select
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.config import Settings
from app.db import create_database_engine
from app.etl.download import check_url
from app.etl.errors import ETLError
from app.etl.models import source_checks, versions
from app.etl.source import SOURCES

CATALOG = "https://data.gov.ro/api/3/action/package_show"
DAILY = timedelta(days=1)
logger = logging.getLogger(__name__)


def positive_size(value):
    if isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) < 20:
        value = int(value)
    return value if type(value) is int and 0 < value < 2**63 else None


def catalog_validators(client, source):
    response = client.get(CATALOG, params={"id": source.package_id})
    response.raise_for_status()
    catalog = response.json()
    package = catalog["result"]
    if catalog["success"] is not True or package["id"] != source.package_id:
        raise ValueError("Invalid catalog package")
    resource = next(item for item in package["resources"] if item["id"] == source.resource_id)
    checksum = resource.get("hash")
    checksum = (
        checksum.lower()
        if isinstance(checksum, str) and re.fullmatch(r"[0-9a-fA-F]{32,128}", checksum)
        else None
    )

    url = source.url
    for _ in range(4):
        check_url(url)
        headers = client.head(url, headers={"Accept-Encoding": "identity"})
        if not headers.is_redirect:
            break
        url = urljoin(url, headers.headers["location"])
    if headers.status_code not in (405, 501):
        headers.raise_for_status()
    return {
        "etag": headers.headers.get("etag") if headers.is_success else None,
        "size": positive_size(resource.get("size"))
        or (positive_size(headers.headers.get("content-length")) if headers.is_success else None),
        "hash": checksum,
    }


def check_source(client, source, baseline):
    try:
        current = catalog_validators(client, source)
    except httpx.ConnectTimeout:
        return "error", baseline, "connect_timeout"
    except httpx.HTTPStatusError as error:
        return "error", baseline, f"http_{error.response.status_code}"
    except httpx.HTTPError:
        return "error", baseline, "request_error"
    except (ETLError, ValueError, TypeError, KeyError, StopIteration):
        return "error", baseline, "invalid_source_response"
    observed = {key: value for key, value in current.items() if value is not None}
    comparable = {
        key: value
        for key, value in observed.items()
        if key in baseline and (key != "hash" or len(value) == len(baseline[key]))
    }
    if not comparable:
        return "error", baseline | observed, "missing_validators"
    changed = any(value != baseline[key] for key, value in comparable.items())
    return ("changed" if changed else "unchanged"), baseline | observed, None


def published_baseline(connection, source):
    snapshot = connection.execute(
        select(versions.c.manifest, versions.c.sha256)
        .where(
            versions.c.edition == source.edition,
            versions.c.resource_id == source.resource_id,
            versions.c.source_kind == "real",
            versions.c.state == "published",
        )
        .order_by(versions.c.created_at.desc(), versions.c.id.desc())
        .limit(1)
    ).one_or_none()
    if snapshot is None:
        return {"size": source.size} if source.size else {}
    manifest, checksum = snapshot
    baseline = {"size": manifest["observed_bytes"], "hash": checksum}
    etag = manifest.get("transfer", {}).get("etag")
    if etag:
        baseline["etag"] = etag
    return baseline


def check_due_sources(engine, client, now):
    for source in SOURCES.values():
        with engine.connect() as connection:
            previous = (
                connection.execute(
                    select(source_checks).where(source_checks.c.edition == source.edition)
                )
                .mappings()
                .one_or_none()
            )
            if previous is not None and now - previous["checked_at"] < DAILY:
                continue
            baseline = (
                previous["validators"]
                if previous is not None
                else published_baseline(connection, source)
            )
        result, validators, reason = check_source(client, source, baseline)
        if reason is not None:
            logger.warning("ONRC source check failed for edition %s (%s).", source.edition, reason)
        with engine.begin() as connection:
            statement = insert(source_checks).values(
                edition=source.edition,
                checked_at=now,
                result=result,
                validators=validators,
                reason=reason,
            )
            connection.execute(
                statement.on_duplicate_key_update(
                    checked_at=now,
                    result=result,
                    validators=validators,
                    reason=reason,
                )
            )


def main():
    engine = create_database_engine(Settings.from_env())
    with httpx.Client(timeout=15, follow_redirects=False, trust_env=False) as client:
        while True:
            try:
                check_due_sources(engine, client, datetime.now(UTC).replace(tzinfo=None))
            except SQLAlchemyError:
                logger.warning("ONRC source check could not access its database.")
            sleep(60)


if __name__ == "__main__":
    main()
