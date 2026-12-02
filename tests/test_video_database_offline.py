"""OFFLINE tests using files and MySQL test doubles, never a live server.

The doubles verify application behavior, not MySQL SQL syntax, engine locking,
collations, privileges, or real transaction/constraint implementation.
"""

import argparse
import contextlib
import copy
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import mysql.connector

import import_video_run as importer
import search_video_frames as search
import video_database
from video_run_validation import validate_run

ROOT = Path(__file__).resolve().parents[1]
IDENTITY = "20261104T141631_624524Z_14da05a1"
REAL_RESULTS = ROOT / "tests" / "fixtures" / "video_run.json"


class OfflineConnection:
    """Small transaction double: pending rows become visible only on commit."""

    def __init__(self):
        self.state = {"sources": {}, "runs": {}, "frames": []}
        self.pending = None
        self.commits = self.rollbacks = 0
        self.calls = []
        self.fail_frames = False
        self.race_winner = None
        self.cursor_closed = False

    def start_transaction(self, **options):
        self.calls.append(("start_transaction", options))
        self.pending = copy.deepcopy(self.state)

    def cursor(self, **options):
        return OfflineCursor(self)

    def commit(self):
        self.state = self.pending
        self.pending = None
        self.commits += 1

    def rollback(self):
        self.pending = None
        self.rollbacks += 1


class OfflineCursor:
    def __init__(self, connection):
        self.connection = connection
        self.row = None
        self.lastrowid = None

    def execute(self, query, params):
        connection = self.connection
        connection.calls.append((query, params))
        state = connection.pending if connection.pending is not None else connection.state
        if query == importer.FIND_RUN:
            self.row = state["runs"].get(params[0])
        elif query == importer.INSERT_SOURCE:
            if params[0] not in state["sources"]:
                state["sources"][params[0]] = {"id": len(state["sources"]) + 1, "params": params}
            self.lastrowid = state["sources"][params[0]]["id"]
        elif query == importer.INSERT_RUN:
            if connection.race_winner is not None:
                # Another transaction committed after our first SELECT.
                connection.state["runs"][params[1]] = connection.race_winner
                connection.race_winner = None
                raise mysql.connector.IntegrityError("offline duplicate-key race", errno=1062)
            if params[1] in state["runs"]:
                raise mysql.connector.IntegrityError("offline duplicate run", errno=1062)
            self.lastrowid = len(state["runs"]) + 1
            state["runs"][params[1]] = {"id": self.lastrowid, "results_sha256": params[2], "params": params}
        else:
            raise AssertionError(f"Unexpected offline SQL: {query}")

    def executemany(self, query, rows):
        assert query == importer.INSERT_FRAME
        self.connection.calls.append((query, rows))
        for position, row in enumerate(rows):
            if self.connection.fail_frames and position == 1:
                raise mysql.connector.IntegrityError("offline simulated frame failure", errno=1452)
            self.connection.pending["frames"].append(row)

    def fetchone(self):
        return self.row

    def close(self):
        self.connection.cursor_closed = True


class VideoDatabaseOfflineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Read saved JSON only. No models, images, or video decoding is involved.
        cls.template = json.loads(REAL_RESULTS.read_text(encoding="utf-8"))

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="oraya_video_database_offline_")
        self.root = Path(self.temporary.name).resolve()
        self.folder = self.root / "data" / "video_runs" / IDENTITY
        (self.folder / "frames").mkdir(parents=True)
        self.path = self.folder / "results.json"
        self.data = copy.deepcopy(self.template)
        self.data["source_video"]["path"] = str(self.root / "data" / "walkthrough.mp4")
        for frame in self.data["frames"]:
            (self.folder / frame["image_path"]).write_bytes(b"offline nonempty image placeholder")
        self.write()

    def tearDown(self):
        self.temporary.cleanup()

    def write(self):
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")

    def valid(self):
        return validate_run(self.path, self.root)

    def test_valid_input_hash_and_project_paths(self):
        run = self.valid()
        self.assertEqual(run.identity, IDENTITY)
        self.assertEqual(len(run.frames), 6)
        self.assertEqual(run.results_sha256, hashlib.sha256(self.path.read_bytes()).hexdigest())
        self.assertEqual(run.frames[0]["ocr"]["raw_text"], "Sample text 1.1")
        self.assertEqual(run.frames[0]["image_project_path"], f"data/video_runs/{IDENTITY}/frames/interval_000000.png")
        self.assertIsNone(run.started_utc.tzinfo)

    def test_dry_run_never_connects_or_prompts(self):
        with patch.object(importer, "validate_run", return_value=self.valid()), \
                patch.object(importer, "connect_database", side_effect=AssertionError("live connection forbidden")) as connect, \
                patch.object(video_database, "getpass", side_effect=AssertionError("credential access forbidden")) as prompt, \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(importer.main(["--results", str(self.path), "--dry-run"]), 0)
        connect.assert_not_called()
        prompt.assert_not_called()
        self.assertIn("DRY RUN", output.getvalue())

    def test_missing_and_empty_images(self):
        image = self.folder / self.data["frames"][0]["image_path"]
        image.unlink()
        with self.assertRaisesRegex(ValueError, "Missing or empty"):
            self.valid()
        image.write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "Missing or empty"):
            self.valid()

    def test_invalid_image_paths(self):
        for path in ("../outside.png", "../../../../outside.png", str(self.root / "outside.png")):
            with self.subTest(path=path):
                self.data["frames"][0]["image_path"] = path
                self.write()
                with self.assertRaisesRegex(ValueError, "path"):
                    self.valid()

    def test_outside_results_and_source_paths(self):
        with self.assertRaisesRegex(ValueError, "escapes the project"):
            validate_run(self.path, self.root / "other_project")
        self.data["source_video"]["path"] = str(self.root.parent / "walkthrough.mp4")
        self.write()
        with self.assertRaisesRegex(ValueError, "Source-video path escapes"):
            self.valid()

    def test_invalid_timestamps(self):
        for timestamp in (-1, float("nan"), float("inf"), True, "8.5", 2.0):
            with self.subTest(timestamp=timestamp):
                self.data["frames"][0]["video_relative_time_seconds"] = timestamp
                self.write()
                with self.assertRaises(ValueError):
                    self.valid()

    def test_utc_is_distinct_from_video_seconds(self):
        self.data["run_started_at_utc"] = "2026-11-04T14:16:31"
        self.write()
        with self.assertRaisesRegex(ValueError, "explicit UTC"):
            self.valid()

    def test_duplicate_frame_identity_and_index(self):
        self.data["frames"][1]["id"] = self.data["frames"][0]["id"]
        self.write()
        with self.assertRaisesRegex(ValueError, "Duplicate frame identity"):
            self.valid()
        self.data["frames"][1]["id"] = "interval_000001"
        self.data["frames"][1]["frame_index"] = self.data["frames"][0]["frame_index"]
        self.write()
        with self.assertRaisesRegex(ValueError, "Duplicate frame index"):
            self.valid()

    def test_invalid_schema_required_fields_counts_and_nested_numbers(self):
        for mutate in (
            lambda d: d.update(schema_version=2),
            lambda d: d.update(status="partial"),
            lambda d: d.pop("environment"),
            lambda d: d["counts"].update(selected=9),
            lambda d: d["ocr_engine"]["configuration"].update(offline_bad=float("inf")),
            lambda d: d["frames"][0]["ocr"]["regions"][0].update(bounding_box=[[0, 1]]),
        ):
            self.data = copy.deepcopy(self.template)
            self.data["source_video"]["path"] = str(self.root / "data" / "walkthrough.mp4")
            mutate(self.data)
            self.write()
            with self.assertRaises(ValueError):
                self.valid()

    def test_duplicate_json_key_is_rejected(self):
        self.path.write_text('{"schema_version":1,"schema_version":1}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
            self.valid()

    def test_successful_transaction_and_identical_noop(self):
        connection = OfflineConnection()
        run = self.valid()
        self.assertEqual(importer.import_run(connection, run)["status"], "imported")
        self.assertEqual(connection.commits, 1)
        self.assertEqual(len(connection.state["sources"]), 1)
        self.assertEqual(len(connection.state["runs"]), 1)
        self.assertEqual(len(connection.state["frames"]), 6)
        before = copy.deepcopy(connection.state)
        connection.calls.clear()
        self.assertEqual(importer.import_run(connection, run)["status"], "no-op")
        self.assertEqual(connection.state, before)
        self.assertEqual(connection.commits, 1)
        self.assertEqual(connection.rollbacks, 1)
        self.assertFalse(any(call[0].lstrip().startswith("INSERT") for call in connection.calls))
        self.assertTrue(connection.cursor_closed)

    def test_conflicting_contents_roll_back(self):
        connection = OfflineConnection()
        importer.import_run(connection, self.valid())
        before = copy.deepcopy(connection.state)
        self.data["warnings"].append("offline changed provenance")
        self.write()
        with self.assertRaisesRegex(importer.ImportConflict, "different results-file contents"):
            importer.import_run(connection, self.valid())
        self.assertEqual(connection.state, before)
        self.assertEqual(connection.rollbacks, 1)

    def test_whitespace_change_also_conflicts(self):
        connection = OfflineConnection()
        importer.import_run(connection, self.valid())
        with self.path.open("a", encoding="utf-8") as output:
            output.write("\n")
        with self.assertRaises(importer.ImportConflict):
            importer.import_run(connection, self.valid())

    def test_mid_import_error_rolls_back_all_rows(self):
        connection = OfflineConnection()
        connection.fail_frames = True
        with self.assertRaises(mysql.connector.IntegrityError):
            importer.import_run(connection, self.valid())
        self.assertEqual(connection.state, {"sources": {}, "runs": {}, "frames": []})
        self.assertEqual(connection.commits, 0)
        self.assertEqual(connection.rollbacks, 1)

    def test_duplicate_key_race_noop_and_conflict(self):
        run = self.valid()
        for expected_hash, expected in ((run.results_sha256, "no-op"), ("0" * 64, "conflict")):
            with self.subTest(expected=expected):
                connection = OfflineConnection()
                connection.race_winner = {"id": 42, "results_sha256": expected_hash}
                if expected == "no-op":
                    self.assertEqual(importer.import_run(connection, run)["status"], "no-op")
                else:
                    with self.assertRaises(importer.ImportConflict):
                        importer.import_run(connection, run)
                self.assertEqual(connection.commits, 0)
                self.assertEqual(len(connection.state["sources"]), 0)

    def test_other_runs_and_identical_imagery_remain_separate(self):
        # Same dHash in every interval must not deduplicate the observations.
        for index, frame in enumerate(self.data["frames"]):
            frame["dhash_hex"] = "0" * 16
            frame["dhash_distance_from_previous_selected"] = None if index == 0 else 0
        self.write()
        connection = OfflineConnection()
        importer.import_run(connection, self.valid())
        second_folder = self.folder.with_name("20261104T141631_624524Z_aaaaaaaa")
        self.folder.rename(second_folder)
        second = validate_run(second_folder / "results.json", self.root)
        importer.import_run(connection, second)
        self.assertEqual(len(connection.state["sources"]), 1)
        self.assertEqual(len(connection.state["runs"]), 2)
        self.assertEqual(len(connection.state["frames"]), 12)

    def test_import_values_are_bound_and_text_unchanged(self):
        raw = "wrong 'word' %_\n<recognized> & 品"
        self.data["frames"][0]["ocr"].update(raw_text=raw)
        self.data["frames"][0]["ocr"]["regions"][0]["text"] = raw
        self.write()
        connection = OfflineConnection()
        importer.import_run(connection, self.valid())
        self.assertEqual(connection.state["frames"][0][15], raw)
        for sql, values in connection.calls:
            if sql == "start_transaction":
                continue
            self.assertNotIn(raw, sql)
            self.assertIn("%s", sql)

    def test_parameterized_search_and_inclusive_boundaries(self):
        keyword = "Perla%' OR 1=1 --"
        run = "run' OR '1'='1"
        sql, params = search.build_query(keyword, run, 8, 9, 30)
        self.assertNotIn(keyword, sql)
        self.assertNotIn(run, sql)
        self.assertEqual(params, (keyword, run, 8.0, 9.0, 30))
        self.assertIn("o.video_relative_seconds >= %s", sql)
        self.assertIn("o.video_relative_seconds <= %s", sql)
        self.assertIn("LIMIT %s", sql)
        self.assertIn("o.id ASC", sql)
        # The query includes both exact boundaries; this checks construction,
        # not real MySQL numeric/collation behavior.
        _, equal_params = search.build_query("Perla", from_seconds=8.5, to_seconds=8.5)
        self.assertEqual(equal_params, ("Perla", 8.5, 8.5, 20))
        _, zero = search.build_query("ThinkBook", from_seconds=0)
        self.assertEqual(zero, ("ThinkBook", 0.0, 20))

    def test_invalid_search_arguments_rejected_before_connection(self):
        for options in ({"from_seconds": -1}, {"from_seconds": float("nan")},
                        {"to_seconds": float("inf")}, {"from_seconds": 9, "to_seconds": 8},
                        {"limit": 0}, {"limit": 201}):
            with self.subTest(options=options):
                with self.assertRaises((ValueError, argparse.ArgumentTypeError)):
                    search.build_query("Perla", **options)
        with patch.object(search, "connect_database", side_effect=AssertionError("live connection forbidden")) as connect, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(search.main(["--keyword", " "]), 1)
            self.assertEqual(search.main(["--keyword", "Perla", "--from-seconds", "9", "--to-seconds", "8"]), 1)
        connect.assert_not_called()

    def test_commit_error_attempts_rollback(self):
        connection = OfflineConnection()
        with patch.object(connection, "commit", side_effect=mysql.connector.OperationalError("offline commit failure", errno=2013)):
            with self.assertRaises(mysql.connector.OperationalError):
                importer.import_run(connection, self.valid())
        self.assertEqual(connection.rollbacks, 1)
        self.assertEqual(connection.state, {"sources": {}, "runs": {}, "frames": []})

    def test_rollback_failure_is_reported_as_uncertain(self):
        connection = OfflineConnection()
        connection.fail_frames = True
        with patch.object(connection, "rollback", side_effect=OSError("offline connection lost")):
            with self.assertRaisesRegex(RuntimeError, "outcome could not be confirmed"):
                importer.import_run(connection, self.valid())

    def test_empty_ocr_and_non_ascii_timestamp_source(self):
        frame = self.data["frames"][0]
        frame["ocr"].update(status="empty", raw_text="", regions=[], model_scores=[])
        self.data["counts"]["empty_ocr"] = 1
        self.write()
        self.assertEqual(self.valid().frames[0]["ocr"]["status"], "empty")
        frame["timestamp_source"] = "video_源"
        self.write()
        with self.assertRaisesRegex(ValueError, "ASCII"):
            self.valid()

    def test_no_ocr_imports_and_no_live_connection_in_cli_dry_run(self):
        code = '''
import sys
from unittest.mock import patch
import mysql.connector
from pathlib import Path
from video_run_validation import validate_run
with patch.object(mysql.connector, 'connect', side_effect=AssertionError('live MySQL forbidden')):
    import import_video_run
    with patch.object(import_video_run, 'validate_run', side_effect=lambda path: validate_run(path, Path(sys.argv[2]))):
        result = import_video_run.main(['--results', sys.argv[1], '--dry-run'])
    assert result == 0
    assert not {'rapidocr', 'onnxruntime', 'ocr_engine', 'process_video', 'pytesseract', 'cv2'} & sys.modules.keys()
'''
        result = subprocess.run([sys.executable, "-B", "-c", code, str(self.path), str(self.root)], cwd=ROOT,
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Selected observations: 6", result.stdout)


if __name__ == "__main__":
    unittest.main()
