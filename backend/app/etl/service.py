import hashlib
import hmac
import json
import logging
import secrets
from collections import Counter
from contextlib import contextmanager
from datetime import UTC, datetime
from time import monotonic
from uuid import uuid4

from pymysql.err import MySQLError
from sqlalchemy import case, delete, func, insert, select, text, update
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.exc import DBAPIError, SQLAlchemyError

from app.etl.errors import ETLError
from app.etl.models import attempts, companies, publications, staging, version_schemas, versions
from app.etl.parser import classify, project, records
from app.etl.schema import (
    BASE_SCHEMA,
    SOURCE_FIELDS,
    inspect_schema,
    schema_changes,
    suggest_mapping,
    validate_mapping,
)
from app.etl.source import (
    HEADER,
    LEGAL_FORMS,
    PROFILE_VERSION,
    RETAINED,
    SOURCES,
    Source,
    later_source,
)
from app.etl.subset import SUBSET_MINIMUM, SUBSET_PROFILE, selected, validate_calibration

DATASET = "onrc-firme-pj"
SCHEMA_REVIEW_PROFILE = "onrc-pj-schema-v1"
FIELDS = tuple(RETAINED.values())
QUALITY_FORMAT = 1
SUBSET_QUALITY_FORMAT = 2
RETRY_BATCH_SIZE = 1000
logger = logging.getLogger(__name__)
INGEST_DATABASE_ERRORS = (SQLAlchemyError, MySQLError)


def digest_json(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def count_delta(old, new):
    return {"old": old, "new": new, "delta": new - old}


def rate_delta(old, new, old_total, new_total):
    return {
        "old_denominator": old_total,
        "new_denominator": new_total,
        "delta_pp": 100 * (new / new_total - old / old_total) if old_total and new_total else None,
    }


def quality_deltas(old, new):
    metrics = (
        "accepted_records",
        "excluded_records",
        "quarantined_records",
        "duplicate_key_records",
    )
    if "out_of_subset_records" in old and "out_of_subset_records" in new:
        metrics += ("out_of_subset_records",)
    counts = {
        metric: count_delta(old[metric], new[metric]) for metric in ("source_records", *metrics)
    }
    rates = {
        metric: rate_delta(old[metric], new[metric], old["source_records"], new["source_records"])
        for metric in metrics
    }
    distributions = {}
    for key, total in (
        ("source_legal_forms", "source_records"),
        ("accepted_legal_forms", "accepted_records"),
    ):
        distributions[key] = {
            form: {
                "count": count_delta(old[key][form], new[key][form]),
                "rate": rate_delta(old[key][form], new[key][form], old[total], new[total]),
            }
            for form in sorted(old[key])
        }
    advisories = []
    if old["duplicate_key_records"] == 0 < new["duplicate_key_records"]:
        advisories.append("duplicate_records_appeared")
    previous, current = old["accepted_records"], new["accepted_records"]
    if previous > 0 and current == 0:
        advisories.append("accepted_records_dropped_to_zero")
    elif previous > 0 and current * 5 <= previous * 3:
        advisories.append("accepted_records_decreased_at_least_40_percent")
    return {
        "counts": counts,
        "rates": rates,
        "distributions": distributions,
        "advisories": advisories,
    }


SCHEMA_HASH = digest_json(
    {
        "header": HEADER,
        "encoding": "utf-8-sig",
        "separator": "^",
        "quotes": "literal",
        "legal_forms": sorted(LEGAL_FORMS),
        "retained": RETAINED,
        "profile": PROFILE_VERSION,
    }
)


def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def log_ingest_operation(level, operation, outcome, started_at, driver_code=None):
    elapsed_ms = (monotonic() - started_at) * 1000
    message = "operation=%s outcome=%s elapsed_ms=%.1f"
    if driver_code is None:
        logger.log(level, message, operation, outcome, elapsed_ms)
    else:
        logger.log(level, message + " driver_code=%d", operation, outcome, elapsed_ms, driver_code)


def log_ingest_sql_failure(connection, operation, started_at, error):
    disconnected = connection.invalidated
    driver_code = None
    driver_error = error
    if isinstance(error, DBAPIError):
        disconnected = disconnected or error.connection_invalidated
        driver_error = error.orig
    if isinstance(error, DBAPIError) or isinstance(driver_error, MySQLError):
        args = getattr(driver_error, "args", ())
        if args and type(args[0]) is int:
            driver_code = args[0]
    outcome = "connection_invalidated" if disconnected else "sql_operation_failed"
    log_ingest_operation(logging.WARNING, operation, outcome, started_at, driver_code)


@contextmanager
def ingest_operation(connection, operation):
    started_at = monotonic()
    try:
        yield
    except INGEST_DATABASE_ERRORS as error:
        log_ingest_sql_failure(connection, operation, started_at, error)
        raise
    else:
        if logger.isEnabledFor(logging.DEBUG):
            log_ingest_operation(logging.DEBUG, operation, "completed", started_at)


@contextmanager
def ingest_transaction(connection, lock_name, *, terminal=False):
    started_at = monotonic()
    if connection.invalidated:
        log_ingest_operation(logging.WARNING, "check_lock", "connection_invalidated", started_at)
        raise ETLError("ingest_lock_lost")
    phase = "begin_transaction"
    body_error = None
    try:
        with connection.begin():
            try:
                started_at = monotonic()
                with ingest_operation(connection, "check_lock"):
                    owns_lock = connection.scalar(
                        text("SELECT IS_USED_LOCK(:name) = CONNECTION_ID()"), {"name": lock_name}
                    )
                if owns_lock != 1:
                    log_ingest_operation(
                        logging.WARNING, "check_lock", "lock_ownership_lost", started_at
                    )
                    raise ETLError("ingest_lock_lost")
                yield
            except BaseException as error:
                body_error = error
                phase = "rollback_transaction"
                started_at = monotonic()
                raise
            phase = "commit_transaction"
            started_at = monotonic()
    except INGEST_DATABASE_ERRORS as error:
        # The body already logs SQL failures. Log a second error only if transaction exit fails.
        if error is not body_error:
            log_ingest_sql_failure(connection, phase, started_at, error)
        if connection.invalidated:
            raise ETLError("ingest_lock_lost") from None
        if terminal and phase == "commit_transaction":
            # The server may already have committed. End this session without further writes.
            connection.invalidate()
        raise
    else:
        if logger.isEnabledFor(logging.DEBUG):
            log_ingest_operation(logging.DEBUG, phase, "completed", started_at)


def lock_publication_pointer(connection, *, exclusive=False):
    # Match publish's lock order: pointer before version. Readers can share this lock.
    # Resolve the stored pointer using the foreign key's database collation.
    canonical_id = (
        select(versions.c.id)
        .where(versions.c.id == publications.c.current_version_id)
        .correlate(publications)
        .scalar_subquery()
    )
    with ingest_operation(connection, "check_retry_publication"):
        current_version = connection.scalar(
            select(case((publications.c.current_version_id.is_(None), ""), else_=canonical_id))
            .where(publications.c.dataset == DATASET)
            .with_for_update(read=not exclusive)
        )
    if current_version is None:
        raise ETLError("retry_cleanup_not_allowed")
    return current_version


def check_loading_version(connection, version_id, attempt_id):
    current_version = lock_publication_pointer(connection)
    with ingest_operation(connection, "check_retry_version"):
        state = connection.scalar(
            select(versions.c.state).where(versions.c.id == version_id).with_for_update()
        )
    if state != "loading" or current_version == version_id:
        raise ETLError("retry_cleanup_not_allowed")
    if attempt_id is not None:
        with ingest_operation(connection, "check_loading_attempt"):
            attempt_state = connection.scalar(
                select(attempts.c.state)
                .where(attempts.c.id == attempt_id, attempts.c.version_id == version_id)
                .with_for_update()
            )
        if attempt_state != "loading":
            raise ETLError("ingest_attempt_not_loading")


def clear_retry_rows(connection, lock_name, version_id, *, attempt_id=None, phase="retry"):
    for table, key, label in (
        (staging, staging.c.id, "staging"),
        (companies, companies.c.euid, "prepared"),
    ):
        if table is companies and phase == "final":
            break
        scope = table.c.version_id == version_id
        batch = select(key).where(scope).limit(RETRY_BATCH_SIZE)
        if table is staging:
            # Read only this version's index range, even when row IDs are interleaved.
            batch = batch.with_hint(staging, "FORCE INDEX (ix_etl_staging_version_key)", "mysql")
        while True:
            with ingest_transaction(connection, lock_name):
                check_loading_version(connection, version_id, attempt_id)
                with ingest_operation(connection, f"select_{phase}_{label}_batch"):
                    keys = connection.scalars(batch).all()
                if not keys:
                    break
                with ingest_operation(connection, f"delete_{phase}_{label}_batch"):
                    connection.execute(delete(table).where(scope, key.in_(keys)))


def record_ingest_outcome(
    connection,
    lock_name,
    version_id,
    attempt_id,
    report,
    *,
    prepared_hash=None,
    failure_code=None,
    source_schema=None,
    mapping=None,
):
    failed = failure_code is not None
    with ingest_transaction(connection, lock_name, terminal=True):
        check_loading_version(connection, version_id, attempt_id)
        with ingest_operation(connection, "check_ingest_outcome_rows"):
            for table, expected_rows in (
                (staging, 0),
                (companies, report.get("accepted_records", 0)),
            ):
                any_rows = connection.scalar(
                    select(table.c.version_id)
                    .where(table.c.version_id == version_id)
                    .limit(1)
                    .with_for_update(read=True)
                )
                if (any_rows is not None) != bool(expected_rows):
                    raise ETLError("ingest_outcome_rows_mismatch")
        operation = "record_failed_attempt" if failed else "record_review"
        with ingest_operation(connection, operation):
            connection.execute(
                update(versions)
                .where(versions.c.id == version_id)
                .values(
                    state="failed" if failed else "review",
                    report=report,
                    report_hash=digest_json(report),
                    prepared_hash=prepared_hash,
                )
            )
            connection.execute(
                update(attempts)
                .where(attempts.c.id == attempt_id)
                .values(state="failed" if failed else "ready", failure_code=failure_code)
            )

            # A failed revalidation can be corrected and approved again.
            connection.execute(
                update(version_schemas)
                .where(
                    version_schemas.c.version_id == version_id,
                    version_schemas.c.schema_state == "queued",
                )
                .values(
                    schema_state="pending" if failed else "validated",
                    **(
                        {"approved_at": None, "revision": version_schemas.c.revision + 1}
                        if failed
                        else {}
                    ),
                )
            )
            if not failed:
                baseline = mysql_insert(version_schemas).values(
                    version_id=version_id,
                    schema=source_schema if source_schema is not None else BASE_SCHEMA,
                    mapping=mapping if mapping is not None else SOURCE_FIELDS,
                    changes={},
                    candidates={},
                    schema_state="validated",
                    revision=0,
                )
                connection.execute(baseline.on_duplicate_key_update(version_id=version_id))


class Pipeline:
    def __init__(self, engine, *, minimum_rows=100000, allow_synthetic=False):
        self.engine = engine
        self.minimum_rows = minimum_rows
        self.allow_synthetic = allow_synthetic

    def stage(self, path, source, *, transfer=None):
        return self._import(path, source, transfer=transfer, review_schema=True)

    def ingest(self, path, source, *, transfer=None, calibration=None):
        return self._import(path, source, transfer=transfer, calibration=calibration)

    def revalidation_input(self, version_id):
        with self.engine.connect() as connection:
            version = (
                connection.execute(
                    select(versions, version_schemas.c.schema_state)
                    .join(version_schemas)
                    .where(versions.c.id == version_id)
                )
                .mappings()
                .one_or_none()
            )
        if (
            version is None
            or version["profile"] != SCHEMA_REVIEW_PROFILE
            or version["schema_state"] != "queued"
            or (version["source_kind"] == "synthetic" and not self.allow_synthetic)
        ):
            raise ETLError("schema_revalidation_not_queued")
        source = Source(
            version["edition"],
            version["manifest"]["package_id"],
            version["resource_id"],
            version["manifest"]["declared_bytes"],
            version["source_kind"],
        )
        return source, version["sha256"]

    def revalidate(self, version_id, path):
        source, sha256 = self.revalidation_input(version_id)
        return self._import(path, source, review_schema=True, revalidation=(version_id, sha256))

    def _published_calibration(self):
        with self.engine.connect() as connection:
            seed = (
                connection.execute(
                    select(versions)
                    .where(
                        versions.c.source_kind == "real",
                        versions.c.profile == SUBSET_PROFILE,
                        versions.c.state == "published",
                    )
                    .order_by(versions.c.edition.desc(), versions.c.id.desc())
                    .limit(1)
                )
                .mappings()
                .one_or_none()
            )
        if seed is None or self._validate_seal(seed, verify_data=False) != seed["approval"]:
            raise ETLError("published_calibration_required")
        return seed["manifest"]["subset"]

    def _import(
        self,
        path,
        source,
        *,
        transfer=None,
        calibration=None,
        review_schema=False,
        revalidation=None,
    ):
        threshold = None
        profile = PROFILE_VERSION
        if review_schema:
            profile = SCHEMA_REVIEW_PROFILE
            if source.kind == "real":
                if later_source(source.edition, source.package_id, source.resource_id) != source:
                    raise ETLError("source_not_approved")
                calibration = self._published_calibration()
                threshold = validate_calibration(calibration)
        elif source.kind == "real":
            if SOURCES.get(source.edition) != source:
                raise ETLError("source_not_approved")
            if calibration is None:
                raise ETLError("calibration_required")
            threshold = validate_calibration(calibration)
            profile = SUBSET_PROFILE
        sha256 = file_hash(path)
        if revalidation is not None and sha256 != revalidation[1]:
            raise ETLError("hash_mismatch")
        if (
            profile == SUBSET_PROFILE
            and calibration["editions"][source.edition]["sha256"] != sha256
        ):
            raise ETLError("calibration_source_changed")
        lock_name = digest_json(
            [self.engine.url.database, source.kind, source.resource_id, profile, sha256]
        )
        # A server-side session lock is released even if the worker process dies.
        # Holding it proves any old loading attempt for this input is abandoned.
        try:
            with self.engine.connect() as connection:
                try:
                    with ingest_operation(connection, "acquire_lock"):
                        acquired = connection.scalar(
                            text("SELECT GET_LOCK(:name, 0)"), {"name": lock_name}
                        )
                    with ingest_operation(connection, "commit_lock_acquisition"):
                        connection.commit()
                except INGEST_DATABASE_ERRORS:
                    connection.invalidate()
                    raise
                if acquired != 1:
                    raise ETLError("version_busy")
                try:
                    return self._ingest(
                        connection,
                        lock_name,
                        path,
                        source,
                        sha256,
                        transfer=transfer,
                        calibration=calibration,
                        threshold=threshold,
                        profile=profile,
                        revalidation_id=revalidation[0] if revalidation is not None else None,
                    )
                finally:
                    if not connection.invalidated:
                        try:
                            with ingest_operation(connection, "release_lock"):
                                released = connection.scalar(
                                    text("SELECT RELEASE_LOCK(:name)"), {"name": lock_name}
                                )
                        except INGEST_DATABASE_ERRORS:
                            released = None
                        if released != 1:
                            connection.invalidate()
        except INGEST_DATABASE_ERRORS:
            # Preserve the CLI's safe error code for callers of the pipeline itself.
            raise ETLError("database_error") from None

    def _ingest(
        self,
        connection,
        lock_name,
        path,
        source,
        sha256,
        *,
        transfer,
        calibration,
        threshold,
        profile,
        revalidation_id,
    ):
        if source.kind not in {"real", "synthetic"}:
            raise ETLError("source_kind_invalid")
        if source.kind == "synthetic" and not self.allow_synthetic:
            raise ETLError("synthetic_not_allowed")
        if source.size is not None and path.stat().st_size != source.size:
            raise ETLError("source_size_changed")
        candidate, attempt_id = str(uuid4()), str(uuid4())
        manifest = {
            "package_id": source.package_id,
            "resource_id": source.resource_id,
            "edition": source.edition,
            "url": source.url,
            "declared_bytes": source.size,
            "observed_bytes": path.stat().st_size,
            "transfer": transfer or {},
        }
        schema_hash = SCHEMA_HASH
        if threshold is not None:
            manifest["subset"] = calibration
            schema_hash = digest_json([SCHEMA_HASH, profile, calibration["rule"], threshold])
        review_schema = profile == SCHEMA_REVIEW_PROFILE
        source_schema = mapping = None
        identity = (
            versions.c.source_kind == source.kind,
            versions.c.resource_id == source.resource_id,
            versions.c.sha256 == sha256,
            versions.c.profile == profile,
        )
        with ingest_transaction(connection, lock_name):
            # Serialize the first calibration binding across the two edition-specific locks.
            current_version = lock_publication_pointer(
                connection, exclusive=profile == SUBSET_PROFILE
            )
            if profile == SUBSET_PROFILE:
                frozen = connection.scalar(
                    select(versions.c.manifest)
                    .where(versions.c.source_kind == "real", versions.c.profile == profile)
                    .limit(1)
                )
                if frozen is not None and frozen.get("subset") != calibration:
                    raise ETLError("calibration_already_frozen")
            statement = mysql_insert(versions).values(
                id=candidate,
                edition=source.edition,
                resource_id=source.resource_id,
                source_url=source.url,
                license="CC-BY-4.0",
                source_kind=source.kind,
                sha256=sha256,
                profile=profile,
                schema_hash=schema_hash,
                state="loading",
                created_at=datetime.now(UTC).replace(tzinfo=None),
                manifest=manifest,
            )
            # Retain the existing operation name for the version upsert.
            with ingest_operation(connection, "prepare_attempt"):
                connection.execute(statement.on_duplicate_key_update(id=versions.c.id))
            with ingest_operation(connection, "select_retry_version"):
                version = (
                    connection.execute(select(versions).where(*identity).with_for_update())
                    .mappings()
                    .one()
                )
            version_id = version["id"]
            if review_schema:
                if (
                    version["edition"] != source.edition
                    or version["manifest"]["package_id"] != source.package_id
                ):
                    raise ETLError("source_identity_changed")
                schema_record = (
                    connection.execute(
                        select(version_schemas)
                        .where(version_schemas.c.version_id == version_id)
                        .with_for_update()
                    )
                    .mappings()
                    .one_or_none()
                )
                if (
                    revalidation_id is None
                    and schema_record is not None
                    and schema_record["schema_state"] in {"pending", "queued"}
                ):
                    return version_id
                if revalidation_id is not None:
                    if (
                        version_id != revalidation_id
                        or schema_record is None
                        or schema_record["schema_state"] != "queued"
                    ):
                        raise ETLError("schema_revalidation_not_queued")
                    if threshold is not None and version["manifest"].get("subset") != calibration:
                        raise ETLError("schema_revalidation_input_changed")
                    manifest = dict(version["manifest"])

                if version["state"] not in {"review", "approved", "published"}:
                    previous = (
                        connection.execute(
                            select(version_schemas.c.schema, version_schemas.c.mapping)
                            .join(versions)
                            .where(
                                versions.c.source_kind == source.kind,
                                version_schemas.c.schema_state == "validated",
                                version_schemas.c.approved_at.is_not(None),
                            )
                            .order_by(version_schemas.c.approved_at.desc(), versions.c.id.desc())
                            .limit(1)
                        )
                        .mappings()
                        .one_or_none()
                    )
                    old_schema, old_mapping = (
                        (previous["schema"], previous["mapping"])
                        if previous is not None
                        else (BASE_SCHEMA, SOURCE_FIELDS)
                    )
                    source_schema = inspect_schema(path, old_schema)
                    if revalidation_id is not None:
                        if source_schema != schema_record["schema"]:
                            raise ETLError("schema_revalidation_input_changed")
                        mapping = schema_record["mapping"]
                    elif source_schema != old_schema:
                        mapping, candidates = suggest_mapping(source_schema["columns"], old_mapping)
                        connection.execute(
                            insert(version_schemas).values(
                                version_id=version_id,
                                schema=source_schema,
                                mapping=mapping,
                                changes=schema_changes(
                                    old_schema, source_schema, old_mapping, mapping
                                ),
                                candidates=candidates,
                                schema_state="pending",
                                revision=0,
                            )
                        )
                        connection.execute(
                            update(versions)
                            .where(versions.c.id == version_id)
                            .values(state="schema_review", manifest=manifest)
                        )
                        return version_id
                    else:
                        mapping = old_mapping
                    validate_mapping(mapping, source_schema["columns"], complete=True)
                    manifest.update(source_schema=source_schema, canonical_mapping=mapping)
                    schema_hash = digest_json([schema_hash, source_schema, mapping])
                    connection.execute(
                        update(versions)
                        .where(versions.c.id == version_id)
                        .values(schema_hash=schema_hash, manifest=manifest)
                    )

            reused = candidate != version_id and version["state"] in {
                "review",
                "approved",
                "published",
            }
            if not reused and (
                version["state"] not in {"loading", "failed", "schema_review"}
                or current_version == version_id
            ):
                raise ETLError("retry_cleanup_not_allowed")
            if candidate != version_id and not reused:
                with ingest_operation(connection, "abandon_retry_attempts"):
                    connection.execute(
                        update(attempts)
                        .where(attempts.c.version_id == version_id, attempts.c.state == "loading")
                        .values(state="abandoned", failure_code="worker_interrupted")
                    )
            with ingest_operation(connection, "insert_ingest_attempt"):
                connection.execute(
                    insert(attempts).values(
                        id=attempt_id,
                        version_id=version_id,
                        state="reused" if reused else "loading",
                        created_at=datetime.now(UTC).replace(tzinfo=None),
                    )
                )
            if candidate != version_id and not reused:
                with ingest_operation(connection, "reset_retry_version"):
                    connection.execute(
                        update(versions)
                        .where(versions.c.id == version_id)
                        .values(
                            state="loading",
                            report=None,
                            report_hash=None,
                            prepared_hash=None,
                            approval=None,
                        )
                    )
        if reused:
            return version_id
        if candidate != version_id:
            # Keep recovery outside the parser's failure handler. A successor can
            # resume committed cleanup; never fall back to an unbounded delete.
            clear_retry_rows(connection, lock_name, version_id, attempt_id=attempt_id)

        counters, reasons, nulls = Counter(), Counter(), Counter()
        source_forms = dict.fromkeys((*sorted(LEGAL_FORMS), "missing", "other"), 0)
        # Track every occurrence of each staged identity, including excluded rows.
        # The key lives in this worker and staging is deleted on completion.
        identity_secret = secrets.token_bytes(32)
        examples, batch = [], []
        clearing_staging = False
        try:
            stream = (
                records(path, schema=source_schema, mapping=mapping)
                if review_schema
                else records(path)
            )
            for ordinal, row in stream:
                counters["source_records"] += 1
                form = row["FORMA_JURIDICA"]
                bucket = form if form in LEGAL_FORMS else "other" if form.strip() else "missing"
                source_forms[bucket] += 1
                classification = classify(row)
                if classification == "natural_person_excluded":
                    counters["excluded_records"] += 1
                if classification == "legal_entity":
                    projected, errors = project(row)
                    counters["legal_entity_candidates"] += 1
                    counters["valid_legal_entity_records"] += not errors
                    counters["cui_zero"] += projected["cui"] == "0"
                    nulls.update(key for key, value in projected.items() if value is None)
                else:
                    projected = dict.fromkeys(FIELDS)
                    errors = [classification]
                reasons.update(errors)
                if errors and len(examples) < 20:
                    examples.append({"source_line": ordinal, "codes": errors})
                if threshold is not None:
                    if not selected(row["EUID"], threshold):
                        if not errors:
                            counters["out_of_subset_records"] += 1
                        elif classification != "natural_person_excluded":
                            counters["unstaged_quarantined_records"] += 1
                        continue
                    if errors:
                        projected = dict.fromkeys(FIELDS)
                batch.append(
                    dict(
                        version_id=version_id,
                        source_line=ordinal,
                        valid=not errors,
                        excluded=classification == "natural_person_excluded",
                        key_digest=hmac.new(
                            identity_secret, row["EUID"].encode(), hashlib.sha256
                        ).hexdigest()
                        if row["EUID"].strip()
                        else None,
                        errors=errors,
                        **projected,
                    )
                )
                if len(batch) >= 1000:
                    self._stage(connection, lock_name, batch)
                    batch = []
            if batch:
                self._stage(connection, lock_name, batch)
            if file_hash(path) != sha256:
                raise ETLError("source_changed_during_parse")
            with ingest_transaction(connection, lock_name):
                duplicate_keys = (
                    select(staging.c.key_digest)
                    .where(staging.c.version_id == version_id, staging.c.key_digest.is_not(None))
                    .group_by(staging.c.key_digest)
                    .having(func.count() > 1)
                    .subquery()
                )
                duplicate = staging.c.key_digest.in_(select(duplicate_keys.c.key_digest))
                scope = staging.c.version_id == version_id
                with ingest_operation(connection, "count_duplicate_groups"):
                    duplicate_groups = connection.scalar(
                        select(func.count()).select_from(duplicate_keys)
                    )
                with ingest_operation(connection, "count_duplicate_rows"):
                    duplicate_rows = connection.scalar(
                        select(func.count()).select_from(staging).where(scope, duplicate)
                    )
                with ingest_operation(connection, "sample_duplicate_rows"):
                    for ordinal in connection.scalars(
                        select(staging.c.source_line).where(scope, duplicate).limit(20)
                    ):
                        if len(examples) < 20:
                            examples.append({"source_line": ordinal, "codes": ["euid_duplicate"]})
                with ingest_operation(connection, "quarantine_duplicates"):
                    connection.execute(update(staging).where(scope, duplicate).values(valid=False))
                accepted_forms = dict.fromkeys(sorted(LEGAL_FORMS), 0)
                with ingest_operation(connection, "count_accepted_forms"):
                    accepted_rows = connection.execute(
                        select(staging.c.legal_form, func.count())
                        .where(scope, staging.c.valid.is_(True))
                        .group_by(staging.c.legal_form)
                    )
                    for form, count in accepted_rows:
                        if form not in accepted_forms:
                            raise ETLError("quality_totals_mismatch")
                        accepted_forms[form] = count
                accepted = sum(accepted_forms.values())
                with ingest_operation(connection, "count_quarantined_rows"):
                    quarantined = connection.scalar(
                        select(func.count())
                        .select_from(staging)
                        .where(scope, staging.c.valid.is_(False), staging.c.excluded.is_(False))
                    )
                    quarantined += counters["unstaged_quarantined_records"]
                with ingest_operation(connection, "copy_prepared_rows"):
                    connection.execute(
                        insert(companies).from_select(
                            ["version_id", *FIELDS],
                            select(staging.c.version_id, *(staging.c[key] for key in FIELDS)).where(
                                scope, staging.c.valid.is_(True)
                            ),
                        )
                    )
                reasons["euid_duplicate"] = duplicate_rows
                report = {
                    "source_records": counters["source_records"],
                    "excluded_records": counters["excluded_records"],
                    "accepted_records": accepted,
                    "quarantined_records": quarantined,
                    "legal_entity_candidates": counters["legal_entity_candidates"],
                    "duplicate_key_groups": duplicate_groups,
                    "duplicate_key_records": duplicate_rows,
                    "quality_format": QUALITY_FORMAT,
                    "source_legal_forms": source_forms,
                    "accepted_legal_forms": accepted_forms,
                    "cui_zero": counters["cui_zero"],
                    "null_fields": dict(nulls),
                    "reasons": dict(reasons),
                    "examples": examples,
                    "full_file_validated": True,
                    "source_kind": source.kind,
                    "minimum_records": self.minimum_rows,
                    "filter_policy": (
                        "J+SRL/SA/SNC; no branches; unknown classification quarantined"
                    ),
                    "schema_hash": schema_hash,
                    "profile": profile,
                }
                if profile == SUBSET_PROFILE:
                    evidence = calibration["editions"][source.edition]
                    if any(
                        counters[key] != evidence[key]
                        for key in (
                            "source_records",
                            "legal_entity_candidates",
                            "valid_legal_entity_records",
                        )
                    ):
                        raise ETLError("calibration_counts_changed")
                if threshold is not None:
                    report.update(
                        quality_format=SUBSET_QUALITY_FORMAT,
                        minimum_records=max(SUBSET_MINIMUM, self.minimum_rows),
                        duplicate_key_scope="selected_euids",
                        out_of_subset_records=counters["out_of_subset_records"],
                    )
                classified = accepted + quarantined + report["excluded_records"]
                if report["source_records"] != classified + counters["out_of_subset_records"]:
                    raise ETLError("quality_totals_mismatch")
            clearing_staging = True
            clear_retry_rows(
                connection, lock_name, version_id, attempt_id=attempt_id, phase="final"
            )
            clearing_staging = False
            with (
                ingest_transaction(connection, lock_name),
                ingest_operation(connection, "hash_prepared_rows"),
            ):
                # Only the advisory-lock owner can change prepared rows while they are loading.
                prepared_hash = self._prepared_hash(connection, version_id, expected_rows=accepted)
        except (ETLError, OSError, *INGEST_DATABASE_ERRORS) as error:
            if clearing_staging:
                # Committed cleanup batches are recoverable by a successor of this attempt.
                raise
            code = (
                str(error)
                if isinstance(error, ETLError)
                else "database_error"
                if isinstance(error, INGEST_DATABASE_ERRORS)
                else "artifact_error"
            )
            if connection.invalidated or code == "ingest_lock_lost":
                raise ETLError("ingest_lock_lost") from None
            failure_report = {
                "full_file_validated": False,
                "failure_code": code,
                "source_records": counters["source_records"],
                "source_kind": source.kind,
            }
            clear_retry_rows(
                connection, lock_name, version_id, attempt_id=attempt_id, phase="failure"
            )
            record_ingest_outcome(
                connection, lock_name, version_id, attempt_id, failure_report, failure_code=code
            )
            raise ETLError(code) from None
        # A missing commit acknowledgment must never route back through failure cleanup.
        record_ingest_outcome(
            connection,
            lock_name,
            version_id,
            attempt_id,
            report,
            prepared_hash=prepared_hash,
            **({"source_schema": source_schema, "mapping": mapping} if review_schema else {}),
        )
        return version_id

    def _stage(self, connection, lock_name, batch):
        with ingest_transaction(connection, lock_name), ingest_operation(connection, "stage_batch"):
            connection.execute(insert(staging), batch)

    def _prepared_hash(self, connection, version_id, *, expected_rows=None):
        digest = hashlib.sha256()
        row_count = 0
        with connection.execute(
            select(*(companies.c[key] for key in FIELDS))
            .where(companies.c.version_id == version_id)
            .order_by(companies.c.euid)
            .execution_options(stream_results=True)
        ) as result:
            for row in result:
                row_count += 1
                digest.update(
                    json.dumps(list(row), ensure_ascii=False, separators=(",", ":")).encode()
                )
                digest.update(b"\n")
        if expected_rows is not None and row_count != expected_rows:
            raise ETLError("quality_totals_mismatch")
        return digest.hexdigest()

    def schema_review(self, version_id):
        with self.engine.connect() as connection:
            result = (
                connection.execute(
                    select(version_schemas, versions.c.edition)
                    .join(versions)
                    .where(version_schemas.c.version_id == version_id, self._schema_source_kind())
                )
                .mappings()
                .one_or_none()
            )
        if result is None:
            raise ETLError("schema_review_not_found")
        return dict(result)

    def pending_schema_reviews(self):
        with self.engine.connect() as connection:
            rows = (
                connection.execute(
                    select(version_schemas, versions.c.edition)
                    .join(versions)
                    .where(
                        version_schemas.c.schema_state.in_(("pending", "queued")),
                        self._schema_source_kind(),
                    )
                    .order_by(versions.c.edition, version_schemas.c.version_id)
                )
                .mappings()
                .all()
            )
        return [dict(row) for row in rows]

    def _schema_source_kind(self):
        kinds = ("real", "synthetic") if self.allow_synthetic else ("real",)
        return versions.c.source_kind.in_(kinds)

    def edit_schema_mapping(self, version_id, revision, mapping):
        return self._update_schema_mapping(version_id, revision, mapping)

    def approve_schema_mapping(self, version_id, revision):
        self._update_schema_mapping(version_id, revision, None)

    def _update_schema_mapping(self, version_id, revision, mapping):
        with self.engine.begin() as connection:
            # Keep the same version-before-schema lock order as ingestion.
            version = connection.execute(
                select(versions.c.id, versions.c.edition)
                .where(versions.c.id == version_id, self._schema_source_kind())
                .with_for_update()
            ).one_or_none()
            if version is None:
                raise ETLError("schema_review_not_pending")
            record = (
                connection.execute(
                    select(version_schemas)
                    .where(version_schemas.c.version_id == version.id)
                    .with_for_update()
                )
                .mappings()
                .one_or_none()
            )
            if record is None or record["schema_state"] != "pending":
                raise ETLError("schema_review_not_pending")
            if revision != record["revision"]:
                raise ETLError("schema_revision_changed")
            columns = record["schema"]["columns"]
            if mapping is None:
                validate_mapping(record["mapping"], columns, complete=True)
                values = {
                    "schema_state": "queued",
                    "approved_at": datetime.now(UTC).replace(tzinfo=None),
                }
            else:
                validate_mapping(mapping, columns)
                values = {"mapping": mapping, "revision": revision + 1}
            connection.execute(
                update(version_schemas)
                .where(version_schemas.c.version_id == version_id)
                .values(**values)
            )
        return {**record, "edition": version.edition, **values}

    def report(self, version_id):
        with self.engine.connect() as connection:
            value = (
                connection.execute(select(versions).where(versions.c.id == version_id))
                .mappings()
                .first()
            )
        if value is None:
            raise ETLError("version_not_found")
        return {
            key: value[key]
            for key in (
                "id",
                "edition",
                "source_kind",
                "state",
                "sha256",
                "profile",
                "schema_hash",
                "report",
                "report_hash",
                "manifest",
            )
        }

    def quality_compare(self, old_id, new_id):
        old, new = self.report(old_id), self.report(new_id)
        if any(v["source_kind"] == "synthetic" for v in (old, new)) and not self.allow_synthetic:
            raise ETLError("synthetic_not_allowed")
        for version in (old, new):
            report = version["report"]
            if version["state"] not in {"review", "approved", "published"} or not (
                report and report.get("full_file_validated")
            ):
                raise ETLError("quality_reports_not_validated")
            if digest_json(report) != version["report_hash"]:
                raise ETLError("report_changed")
        if any(old[key] != new[key] for key in ("source_kind", "profile", "schema_hash")):
            raise ETLError("quality_reports_incompatible")
        result = {"old_version": old["id"], "new_version": new["id"]}
        formats = {old["report"].get("quality_format"), new["report"].get("quality_format")}
        if formats in ({QUALITY_FORMAT}, {SUBSET_QUALITY_FORMAT}):
            return {
                **result,
                "comparison_status": "comparable",
                **quality_deltas(old["report"], new["report"]),
            }
        if formats.issubset({None, QUALITY_FORMAT}):
            return {
                **result,
                "comparison_status": "unavailable",
                "reason": "legacy_report",
                "advisories": [],
            }
        raise ETLError("quality_reports_incompatible")

    def _validate_seal(self, version, *, verify_data=True):
        report = version["report"]
        if version["source_kind"] == "synthetic" and not self.allow_synthetic:
            raise ETLError("synthetic_not_allowed")
        if not report or digest_json(report) != version["report_hash"]:
            raise ETLError("report_changed")
        minimum = report["minimum_records"]
        if version["source_kind"] == "real":
            floor = (
                SUBSET_MINIMUM
                if version["profile"] in {SUBSET_PROFILE, SCHEMA_REVIEW_PROFILE}
                else 100_000
            )
            minimum = max(floor, minimum)
        if not report["full_file_validated"] or report["accepted_records"] < minimum:
            raise ETLError("insufficient_records")
        if verify_data:
            with self.engine.connect() as connection:
                if self._prepared_hash(connection, version["id"]) != version["prepared_hash"]:
                    raise ETLError("prepared_data_changed")
        return digest_json(
            {
                key: version[key]
                for key in (
                    "id",
                    "resource_id",
                    "source_kind",
                    "sha256",
                    "profile",
                    "schema_hash",
                    "report_hash",
                    "prepared_hash",
                    "manifest",
                )
            }
        )

    def approve(self, version_id, report_hash):
        with self.engine.begin() as connection:
            version = (
                connection.execute(
                    select(versions).where(versions.c.id == version_id).with_for_update()
                )
                .mappings()
                .first()
            )
            if version is None or version["state"] not in {"review", "approved"}:
                raise ETLError("version_not_reviewable")
            if report_hash != version["report_hash"]:
                raise ETLError("report_hash_mismatch")
            seal = self._validate_seal(version)
            connection.execute(
                update(versions)
                .where(versions.c.id == version_id)
                .values(state="approved", approval=seal)
            )
        return seal

    def publish(self, version_id, approval):
        # Perform the expensive integrity scan before taking the publication lock.
        # Prepared rows have no mutation path once review begins (C-002).
        with self.engine.connect() as connection:
            preview = (
                connection.execute(select(versions).where(versions.c.id == version_id))
                .mappings()
                .first()
            )
        if preview is None or preview["state"] not in {"approved", "published"}:
            raise ETLError("approval_required")
        if self._validate_seal(preview) != approval:
            raise ETLError("approval_invalidated")
        with self.engine.begin() as connection:
            connection.execute(
                select(publications).where(publications.c.dataset == DATASET).with_for_update()
            ).one()
            version = (
                connection.execute(
                    select(versions).where(versions.c.id == version_id).with_for_update()
                )
                .mappings()
                .first()
            )
            if (
                version is None
                or version["state"] not in {"approved", "published"}
                or version["approval"] != approval
            ):
                raise ETLError("approval_required")
            if self._validate_seal(version, verify_data=False) != approval:
                raise ETLError("approval_invalidated")
            if version["state"] == "published":
                return
            self._activate(connection, version_id)

    def _activate(self, connection, version_id):
        connection.execute(
            update(publications)
            .where(publications.c.dataset == DATASET)
            .values(current_version_id=version_id)
        )
        connection.execute(
            update(versions).where(versions.c.id == version_id).values(state="published")
        )

    def diff(self, old_id, new_id):
        from app.etl.diff import compare

        return compare(self.engine, old_id, new_id, allow_synthetic=self.allow_synthetic)

    def diff_details(self, old_id, new_id, *, after=None, change_type=None, limit=None, euid=None):
        from app.etl.diff import compare_details

        return compare_details(
            self.engine,
            old_id,
            new_id,
            allow_synthetic=self.allow_synthetic,
            after=after,
            change_type=change_type,
            limit=limit,
            euid=euid,
        )
