"""Validate and transactionally import a completed saved video run; no OCR imports."""

import argparse
import json
import sys
from datetime import datetime, timezone

import mysql.connector

from video_database import add_database_arguments, connect_database, database_error
from video_run_validation import validate_run

FIND_RUN = "SELECT id, results_sha256 FROM video_processing_runs WHERE run_identity = %s"
INSERT_SOURCE = """
INSERT INTO video_sources (source_sha256, source_filename, source_project_path, first_imported_at_utc)
VALUES (%s, %s, %s, %s)
ON DUPLICATE KEY UPDATE id = LAST_INSERT_ID(id)
"""
INSERT_RUN = """
INSERT INTO video_processing_runs
 (source_video_id, run_identity, results_sha256, results_project_path, schema_version,
  run_status, processing_started_at_utc, processing_finished_at_utc, imported_at_utc,
  configuration_json, models_json, provenance_json)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""
INSERT_FRAME = """
INSERT INTO video_frame_observations
 (processing_run_id, frame_identity, frame_index, video_relative_seconds,
  interval_start_seconds, interval_end_seconds, timestamp_source, image_project_path,
  width, height, sharpness, brightness, dhash_hex, dhash_distance_from_previous,
  ocr_status, raw_ocr_text, regions_json, model_scores_json, inference_seconds, ocr_error_json)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""


class ImportConflict(ValueError):
    """A stored run identity already belongs to a different results-file hash."""


def encoded(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def existing_outcome(existing, run):
    if existing["results_sha256"] != run.results_sha256:
        raise ImportConflict(
            f"Conflict: run {run.identity} already exists with different results-file contents. "
            "Nothing was overwritten. Use the original file or a genuinely new processing run.")
    return {"status": "no-op", "run_id": existing["id"], "frame_count": len(run.frames)}


def rollback(connection):
    try:
        connection.rollback()
    except Exception as error:
        raise RuntimeError(
            "Import outcome could not be confirmed because rollback failed. "
            "Check the server, then retry the identical results file; do not change its run identity.") from error


def import_run(connection, run):
    """One atomic write transaction; uniqueness also protects concurrent imports.

    On duplicate-key races, roll back our writes and inspect the committed winner
    in a fresh read transaction. No writes are retried automatically.
    """
    cursor = connection.cursor(dictionary=True)
    try:
        connection.start_transaction(isolation_level="READ COMMITTED")
        cursor.execute(FIND_RUN, (run.identity,))
        existing = cursor.fetchone()
        if existing is not None:
            outcome = existing_outcome(existing, run)
            rollback(connection)
            return outcome
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        source = run.document["source_video"]
        cursor.execute(INSERT_SOURCE, (source["sha256"], source["filename"], run.source_project_path, now))
        source_id = cursor.lastrowid
        cursor.execute(INSERT_RUN, (
            source_id, run.identity, run.results_sha256, run.results_project_path,
            run.document["schema_version"], "complete", run.started_utc, run.finished_utc, now,
            encoded(run.document["parameters"]), encoded(run.document["ocr_engine"]), encoded(run.document),
        ))
        run_id = cursor.lastrowid
        rows = []
        for frame in run.frames:
            ocr = frame["ocr"]
            rows.append((
                run_id, frame["id"], frame["frame_index"], frame["video_relative_time_seconds"],
                frame["interval_start_video_seconds"], frame["interval_end_video_seconds"],
                frame["timestamp_source"], frame["image_project_path"], frame["width"], frame["height"],
                frame["sharpness"], frame["brightness"], frame["dhash_hex"],
                frame["dhash_distance_from_previous_selected"], ocr["status"], ocr["raw_text"],
                encoded(ocr["regions"]), encoded(ocr["model_scores"]), ocr["inference_seconds"],
                encoded(ocr["error"]) if ocr["error"] is not None else None,
            ))
        cursor.executemany(INSERT_FRAME, rows)
        connection.commit()
        return {"status": "imported", "run_id": run_id, "frame_count": len(rows)}
    except mysql.connector.IntegrityError as error:
        rollback(connection)
        if error.errno == 1062:
            # A concurrent importer may have won the unique run identity.
            try:
                cursor.execute(FIND_RUN, (run.identity,))
                existing = cursor.fetchone()
            finally:
                rollback(connection)
            if existing is not None:
                return existing_outcome(existing, run)
        raise
    except BaseException:
        rollback(connection)
        raise
    finally:
        cursor.close()


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", required=True, help="Project-relative or absolute project-contained results JSON")
    parser.add_argument("--dry-run", action="store_true", help="Validate all saved data and image references; no connection or password prompt")
    add_database_arguments(parser)
    args = parser.parse_args(argv)
    connection = None
    try:
        run = validate_run(args.results)
        print(f"Validated run: {run.identity}\nResults SHA-256: {run.results_sha256}\nSelected observations: {len(run.frames)}")
        if args.dry_run:
            print("DRY RUN: input valid; no MySQL connection, password prompt, or writes performed.")
            return 0
        connection = connect_database(args)
        outcome = import_run(connection, run)
        if outcome["status"] == "no-op":
            print(f"NO-OP: identical run already imported (database run ID {outcome['run_id']}); no records added.")
        else:
            print(f"Imported run ID {outcome['run_id']} with {outcome['frame_count']} frame observations in one transaction.")
        return 0
    except mysql.connector.Error as error:
        print(database_error(error))
        print("If the connection failed during commit, its outcome may be uncertain. Check counts and retry the identical file safely.")
        return 1
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Error: {error}")
        return 1
    finally:
        if connection is not None:
            connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
