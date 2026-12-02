"""Search recognized text in imported video observations; never rerun OCR."""

import argparse
import math
import sys

import mysql.connector

from video_database import add_database_arguments, connect_database, database_error


def video_seconds(value):
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise argparse.ArgumentTypeError("video seconds must be finite and nonnegative")
    return number


def result_limit(value):
    number = int(value)
    if not 1 <= number <= 200:
        raise argparse.ArgumentTypeError("limit must be between 1 and 200")
    return number


def build_query(keyword, run_identity=None, from_seconds=None, to_seconds=None, limit=20):
    """Literal substring search; inclusive time boundaries, all values bound."""
    if not isinstance(keyword, str) or not keyword.strip():
        raise ValueError("A nonempty keyword is required")
    limit = result_limit(limit)
    from_seconds = video_seconds(from_seconds) if from_seconds is not None else None
    to_seconds = video_seconds(to_seconds) if to_seconds is not None else None
    if from_seconds is not None and to_seconds is not None and from_seconds > to_seconds:
        raise ValueError("--from-seconds cannot exceed --to-seconds")
    conditions = ["LOCATE(%s, o.raw_ocr_text) > 0"]
    params = [keyword]
    if run_identity is not None:
        if not run_identity or len(run_identity) > 64:
            raise ValueError("Processing-run filter must contain 1-64 characters")
        conditions.append("r.run_identity = %s")
        params.append(run_identity)
    if from_seconds is not None:
        conditions.append("o.video_relative_seconds >= %s")
        params.append(from_seconds)
    if to_seconds is not None:
        conditions.append("o.video_relative_seconds <= %s")
        params.append(to_seconds)
    params.append(limit)
    query = """
SELECT r.run_identity, s.source_filename, s.source_sha256,
       o.frame_identity, o.frame_index, o.video_relative_seconds,
       o.raw_ocr_text, o.image_project_path
FROM video_frame_observations AS o
JOIN video_processing_runs AS r ON r.id = o.processing_run_id
JOIN video_sources AS s ON s.id = r.source_video_id
WHERE """ + " AND ".join(conditions) + """
ORDER BY r.processing_started_at_utc DESC, r.run_identity ASC,
         o.video_relative_seconds ASC, o.frame_index ASC, o.id ASC
LIMIT %s
"""
    return query, tuple(params)


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keyword", required=True)
    parser.add_argument("--run", dest="run_identity", help="Exact processing-run folder identity")
    parser.add_argument("--from-seconds", type=video_seconds, help="Inclusive video-relative lower bound")
    parser.add_argument("--to-seconds", type=video_seconds, help="Inclusive video-relative upper bound")
    parser.add_argument("--limit", type=result_limit, default=20, help="1-200, default 20")
    add_database_arguments(parser)
    args = parser.parse_args(argv)
    connection = cursor = None
    try:
        query, params = build_query(args.keyword, args.run_identity, args.from_seconds, args.to_seconds, args.limit)
        connection = connect_database(args)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query, params)
        rows = cursor.fetchall()
        print(f"Matches: {len(rows)} (limit {args.limit}). Times are video-relative seconds.")
        for row in rows:
            print(f"\nRun: {row['run_identity']}\nSource video: {row['source_filename']} ({row['source_sha256']})")
            print(f"Frame: {row['frame_identity']} (index {row['frame_index']}) | video-relative {row['video_relative_seconds']:.6f}s")
            print(f"Recognized text (stored OCR, including mistakes):\n{row['raw_ocr_text']}")
            print(f"Image (project-relative): {row['image_project_path']}")
        return 0
    except mysql.connector.Error as error:
        print(database_error(error))
        return 1
    except (ValueError, argparse.ArgumentTypeError) as error:
        print(f"Error: {error}")
        return 1
    finally:
        if cursor is not None:
            cursor.close()
        if connection is not None:
            connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
