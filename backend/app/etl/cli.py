"""Manual ETL commands. No real source is downloaded without an explicit flag."""

import argparse
import json
import os
import stat
import sys
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from app.config import Settings
from app.db import create_database_engine
from app.etl.download import downloaded
from app.etl.errors import ETLError
from app.etl.service import Pipeline
from app.etl.source import SOURCES, later_source
from app.etl.subset import CALIBRATION_TARGET, build_calibration, scan_edition, validate_calibration


def require_raw_tmpfs():
    path = Path("/etl-private")
    if not path.is_dir() or path.stat().st_uid != os.getuid():
        raise ETLError("raw_tmpfs_required")
    if stat.S_IMODE(path.stat().st_mode) != 0o700:
        raise ETLError("raw_tmpfs_required")
    mounts = Path("/proc/mounts").read_text().splitlines()
    if not any(line.split()[1:3] == ["/etl-private", "tmpfs"] for line in mounts):
        raise ETLError("raw_tmpfs_required")


def read_calibration(path):
    if path is None:
        raise ETLError("calibration_required")
    value = json.load(sys.stdin) if path == "-" else json.loads(Path(path).read_text())
    validate_calibration(value)
    return value


def calibrate():
    scans = {}
    for edition, source in SOURCES.items():
        with downloaded(source, Path("/etl-private")) as artifact:
            scans[edition] = {
                **scan_edition(artifact.path, target=CALIBRATION_TARGET),
                "resource_id": source.resource_id,
                "sha256": artifact.sha256,
            }
    return build_calibration(scans)


def main(argv=None):
    parser = argparse.ArgumentParser(description="CompanyWatch ETL (manual approval required)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("sources")
    calibration_command = commands.add_parser("calibrate")
    calibration_command.add_argument("--allow-real-download", action="store_true")
    ingest = commands.add_parser("ingest")
    ingest.add_argument("--edition", choices=SOURCES, required=True)
    ingest.add_argument("--allow-real-download", action="store_true")
    ingest.add_argument("--expected-sha256")
    ingest.add_argument("--calibration", help="calibration JSON file, or - for standard input")
    stage = commands.add_parser("stage", help="Stage a later official ONRC edition manually")
    stage.add_argument("--edition", required=True)
    stage.add_argument("--package-id", required=True)
    stage.add_argument("--resource-id", required=True)
    stage.add_argument("--allow-real-download", action="store_true")
    stage.add_argument("--expected-sha256")
    revalidate = commands.add_parser("revalidate", help="Revalidate a curator-approved mapping")
    revalidate.add_argument("version")
    revalidate.add_argument("--allow-real-download", action="store_true")
    report = commands.add_parser("report")
    report.add_argument("version")
    approve = commands.add_parser("approve")
    approve.add_argument("version")
    approve.add_argument("--report-hash", required=True)
    publish = commands.add_parser("publish")
    publish.add_argument("version")
    publish.add_argument("--approval", required=True)
    diff = commands.add_parser("diff")
    diff.add_argument("old_version")
    diff.add_argument("new_version")
    quality_compare = commands.add_parser("quality-compare")
    quality_compare.add_argument("old_version")
    quality_compare.add_argument("new_version")
    args = parser.parse_args(argv)
    if args.command == "sources":
        print(
            json.dumps(
                {
                    edition: {"url": source.url, "size": source.size, "license": "CC-BY-4.0"}
                    for edition, source in SOURCES.items()
                }
            )
        )
        return 0
    processing = {"ingest", "stage", "revalidate"}
    if args.command in {"calibrate", *processing}:
        if not args.allow_real_download:
            print("real_download_requires_explicit_consent", file=sys.stderr)
            return 2
        try:
            require_raw_tmpfs()
        except (ETLError, OSError):
            print("raw_tmpfs_required", file=sys.stderr)
            return 2
    engine = None
    try:
        if args.command == "calibrate":
            print(json.dumps(calibrate(), sort_keys=True))
            return 0
        if args.command == "ingest":
            calibration = read_calibration(args.calibration)
            expected = calibration["editions"][args.edition]["sha256"]
            if args.expected_sha256 is not None and args.expected_sha256 != expected:
                raise ETLError("calibration_source_changed")
        engine_kwargs = {"read_timeout": 120} if args.command in processing else {}
        engine = create_database_engine(Settings.from_env(), **engine_kwargs)
        pipeline = Pipeline(engine)
        if args.command in processing:
            if args.command == "ingest":
                source = SOURCES[args.edition]
            elif args.command == "stage":
                source = later_source(args.edition, args.package_id, args.resource_id)
                expected = args.expected_sha256
            else:
                source, expected = pipeline.revalidation_input(args.version)

            with downloaded(source, Path("/etl-private"), expected_sha256=expected) as artifact:
                transfer = {
                    "final_url": artifact.final_url,
                    "etag": artifact.etag,
                    "sha256": artifact.sha256,
                    "observed_bytes": artifact.size,
                }
                if args.command == "ingest":
                    version = pipeline.ingest(
                        artifact.path, source, calibration=calibration, transfer=transfer
                    )
                elif args.command == "stage":
                    version = pipeline.stage(artifact.path, source, transfer=transfer)
                else:
                    version = pipeline.revalidate(args.version, artifact.path)
                result = pipeline.report(version)
        elif args.command == "report":
            result = pipeline.report(args.version)
        elif args.command == "approve":
            result = {"approval": pipeline.approve(args.version, args.report_hash)}
        elif args.command == "publish":
            pipeline.publish(args.version, args.approval)
            result = {"version": args.version, "state": "published"}
        elif args.command == "quality-compare":
            result = pipeline.quality_compare(args.old_version, args.new_version)
        else:
            result = pipeline.diff(args.old_version, args.new_version)
        print(json.dumps(result, sort_keys=True, ensure_ascii=False))
        return 0
    except ETLError as error:
        print(str(error), file=sys.stderr)
        return 2
    except SQLAlchemyError:
        print("database_error", file=sys.stderr)
        return 2
    except (OSError, ValueError):
        print("configuration_or_artifact_error", file=sys.stderr)
        return 2
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
