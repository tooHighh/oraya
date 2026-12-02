"""Isolated pipeline checks; fixtures live only in temporary directories."""

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
from rapidocr.utils.output import RapidOCROutput

import ocr_engine
import process_video as pipeline

ROOT = Path(__file__).resolve().parents[1]


class FakeCapture:
    def __init__(self, times, scores, fps=2.0, reported_count=None, opened=True):
        self.times, self.scores, self.fps = times, scores, fps
        self.count = len(times) if reported_count is None else reported_count
        self.position = -1
        self.opened, self.released = opened, False

    def isOpened(self):
        return self.opened

    def get(self, property_id):
        return {
            cv2.CAP_PROP_FPS: self.fps,
            cv2.CAP_PROP_FRAME_COUNT: self.count,
            cv2.CAP_PROP_FRAME_WIDTH: 9,
            cv2.CAP_PROP_FRAME_HEIGHT: 8,
            cv2.CAP_PROP_POS_MSEC: self.times[max(0, self.position)] * 1000 if self.times else 0,
        }.get(property_id, 0)

    def read(self):
        self.position += 1
        if self.position >= len(self.times):
            return False, None
        return True, np.full((8, 9, 3), self.scores[self.position], dtype=np.uint8)

    def release(self):
        self.released = True


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="oraya_pipeline_test_")
        self.folder = Path(self.temp.name)
        self.run_dir = self.folder / "run"
        (self.run_dir / "frames").mkdir(parents=True)
        self.data = pipeline.initial_results(self.folder / "fixture.mp4", 2, 2)

    def tearDown(self):
        self.temp.cleanup()

    def select(self, capture):
        with patch.object(pipeline.cv2, "VideoCapture", return_value=capture), \
                patch.object(pipeline, "measure_quality", side_effect=lambda frame: (float(frame[0, 0, 0]), 100.0)):
            pipeline.select_frames(self.folder / "fixture.mp4", self.run_dir, self.data)

    def test_interval_winners_ties_and_final_partial(self):
        capture = FakeCapture([0, .5, 1, 1.5, 2, 2.5, 4], [10, 20, 20, 12, 5, 8, 3])
        self.select(capture)
        self.assertTrue(capture.released)
        self.assertEqual(self.data["counts"]["sampled"], 7)
        self.assertEqual([row["frame_index"] for row in self.data["frames"]], [1, 5, 6])
        self.assertEqual(self.data["frames"][-1]["interval_end_video_seconds"], 6)
        self.assertIsNone(self.data["frames"][0]["dhash_distance_from_previous_selected"])
        self.assertTrue(all((self.run_dir / row["image_path"]).is_file() for row in self.data["frames"]))

    def test_timestamp_fallback(self):
        capture = FakeCapture([0, 0, 0, 0, 0], [1, 2, 3, 4, 5])
        self.select(capture)
        self.assertTrue(capture.released)
        self.assertEqual(self.data["counts"]["sampled"], 5)
        self.assertEqual(self.data["timestamps"]["fallback_events"][0]["frame_index"], 1)
        self.assertEqual(self.data["frames"][-1]["video_relative_time_seconds"], 2)

    def test_invalid_fps_can_use_valid_timestamps(self):
        self.select(FakeCapture([0, .5, 1], [1, 3, 2], fps=float("nan")))
        self.assertEqual(self.data["counts"]["sampled"], 3)
        self.assertIsNone(self.data["video_metadata"]["reported_fps"])

    def test_bad_timestamps_and_fps_release_capture(self):
        capture = FakeCapture([0, 0], [1, 2], fps=0)
        with self.assertRaisesRegex(ValueError, "FPS invalid"):
            self.select(capture)
        self.assertTrue(capture.released)

    def test_no_decoded_frames(self):
        capture = FakeCapture([], [])
        with self.assertRaisesRegex(ValueError, "No video frames"):
            self.select(capture)
        self.assertTrue(capture.released)

    def test_early_decode_is_marked_incomplete(self):
        self.select(FakeCapture([0, .5], [1, 2], reported_count=20))
        self.assertTrue(self.data["decode_incomplete"])

    def test_image_write_failure_releases_capture(self):
        capture = FakeCapture([0, .5], [1, 2])
        with patch.object(cv2, "imwrite", return_value=False):
            with self.assertRaisesRegex(OSError, "Image write failed"):
                self.select(capture)
        self.assertTrue(capture.released)

    def test_atomic_write_failure_preserves_previous_json(self):
        target = self.run_dir / "results.json"
        target.write_text('{"status":"running"}', encoding="utf-8")
        with patch.object(pipeline.os, "replace", side_effect=OSError("test output failure")):
            with self.assertRaises(OSError):
                pipeline.atomic_text(target, '{"status":"complete"}')
        self.assertEqual(json.loads(target.read_text())["status"], "running")
        self.assertEqual(list(self.run_dir.glob("*.tmp")), [])

    def test_cli_bad_inputs_and_numeric_validation(self):
        video = self.folder / "fixture.mp4"
        video.write_bytes(b"not a video")
        for flag in ("--interval-seconds", "--sample-fps"):
            for value in ("0", "-1", "nan", "inf", "-inf"):
                with self.subTest(flag=flag, value=value):
                    output = self.folder / "invalid_arguments"
                    with contextlib.redirect_stderr(io.StringIO()):
                        with self.assertRaises(SystemExit) as caught:
                            pipeline.main(["--video", str(video), "--output-dir", str(output), f"{flag}={value}"])
                    self.assertNotEqual(caught.exception.code, 0)
                    self.assertFalse(output.exists())
        for name, content in (("missing.mp4", None), ("empty.mp4", b""), ("invalid.mp4", b"not a video")):
            with self.subTest(name=name):
                path = self.folder / name
                if content is not None:
                    path.write_bytes(content)
                output = self.folder / (name + "_outputs")
                with patch.object(pipeline, "OCREngine") as engine, contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(pipeline.main(["--video", str(path), "--output-dir", str(output)]), 1)
                    engine.assert_not_called()
                if output.exists():
                    results = list(output.glob("*/results.json"))
                    self.assertEqual(len(results), 1)
                    self.assertEqual(json.loads(results[0].read_text(encoding="utf-8"))["status"], "failed")

    def test_empty_and_failed_ocr_are_distinct(self):
        image = self.folder / "image.png"
        image.write_bytes(b"placeholder")
        engine = ocr_engine.OCREngine.__new__(ocr_engine.OCREngine)
        with patch.object(ocr_engine.cv2, "imread", return_value=np.zeros((8, 9, 3), dtype=np.uint8)):
            engine._engine = lambda frame: RapidOCROutput()
            empty = engine.read_image(image)
            self.assertEqual(empty["status"], "empty")
            self.assertEqual(empty["raw_text"], "")
            self.assertIsNone(empty["error"])
            def fail(frame):
                raise RuntimeError("test inference failure")
            engine._engine = fail
            failed = engine.read_image(image)
            self.assertEqual(failed["status"], "error")
            self.assertIsNone(failed["raw_text"])
            self.assertIn("test inference failure", failed["error"]["message"])
            self.assertIsNotNone(failed["inference_seconds"])

    def test_raw_order_boxes_scores_are_preserved(self):
        image = self.folder / "image.png"
        image.write_bytes(b"placeholder")
        engine = ocr_engine.OCREngine.__new__(ocr_engine.OCREngine)
        boxes = np.array([[[1, 2], [3, 2], [3, 4], [1, 4]], [[5, 6], [7, 6], [7, 8], [5, 8]]])
        engine._engine = lambda frame: RapidOCROutput(txts=(" second ", "first"), boxes=boxes, scores=(.9, .8))
        with patch.object(ocr_engine.cv2, "imread", return_value=np.zeros((8, 9, 3), dtype=np.uint8)):
            result = engine.read_image(image)
        self.assertEqual(result["raw_text"], " second \nfirst")
        self.assertEqual(result["regions"][0]["bounding_box"], boxes[0].tolist())
        self.assertEqual(result["model_scores"], [.9, .8])
        json.dumps(result, allow_nan=False)

    def test_one_engine_and_continue_after_frame_failure(self):
        self.select(FakeCapture([0, 2, 4], [1, 2, 3]))
        responses = [
            {"status": "empty", "raw_text": "", "regions": [], "model_scores": [], "inference_seconds": .1, "error": None},
            {"status": "error", "raw_text": None, "regions": [], "model_scores": [], "inference_seconds": .2, "error": {"message": "test failure"}},
            {"status": "ok", "raw_text": "text", "regions": [], "model_scores": [], "inference_seconds": .3, "error": None},
        ]
        with patch.object(pipeline, "OCREngine") as constructor:
            constructor.return_value.details = {"models": []}
            constructor.return_value.read_image.side_effect = responses
            with contextlib.redirect_stdout(io.StringIO()):
                pipeline.run_ocr(self.run_dir, self.data)
            constructor.assert_called_once()
            self.assertEqual(constructor.return_value.read_image.call_count, 3)
        self.assertEqual(self.data["counts"]["successful_ocr"], 2)
        self.assertEqual(self.data["counts"]["empty_ocr"], 1)
        self.assertEqual(self.data["counts"]["failed_ocr"], 1)
        self.assertEqual(self.data["counts"]["not_processed_ocr"], 0)

    def test_html_escaping(self):
        self.select(FakeCapture([0], [1]))
        hostile = '<tag attr="value"> & \'quotes\''
        self.data["source_video"]["filename"] = hostile
        self.data["warnings"] = [hostile]
        frame = self.data["frames"][0]
        frame["ocr"].update(status="ok", raw_text=hostile,
                            regions=[{"text": hostile, "model_score": .9, "bounding_box": []}])
        report = pipeline.render_report(self.data)
        self.assertNotIn(hostile, report)
        self.assertIn('&lt;tag attr=&quot;value&quot;&gt; &amp; &#x27;quotes&#x27;', report)
        self.assertNotIn("<script", report)

    def test_project_relative_paths(self):
        self.assertEqual(pipeline.project_path("data/walkthrough.mp4"), ROOT / "data" / "walkthrough.mp4")
        self.assertEqual(pipeline.initial_results(ROOT/'data/walkthrough.mp4',2,2)['source_video']['path'],'data/walkthrough.mp4')
        external=self.folder/'fixture.mp4'
        self.assertEqual(pipeline.initial_results(external,2,2)['source_video']['path'],str(external))

    def test_complete_command_records_partial_ocr_failure(self):
        video = self.folder / "fixture.mp4"
        video.write_bytes(b"isolated mock-video fixture")
        output = self.folder / "command_outputs"
        capture = FakeCapture([0, 2], [1, 2])
        with patch.object(pipeline.cv2, "VideoCapture", return_value=capture), \
                patch.object(pipeline, "OCREngine") as constructor, contextlib.redirect_stdout(io.StringIO()):
            constructor.return_value.details = {"models": []}
            constructor.return_value.read_image.side_effect = [
                {"status": "error", "raw_text": None, "regions": [], "model_scores": [], "inference_seconds": .1, "error": {"message": "test failure"}},
                {"status": "empty", "raw_text": "", "regions": [], "model_scores": [], "inference_seconds": .1, "error": None},
            ]
            code = pipeline.main(["--video", str(video), "--output-dir", str(output)])
        self.assertEqual(code, 1)
        result_path = next(output.glob("*/results.json"))
        result = json.loads(result_path.read_text(encoding="utf-8"))
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["counts"]["failed_ocr"], 1)
        self.assertEqual(result["counts"]["successful_ocr"], 1)
        self.assertEqual(result["counts"]["empty_ocr"], 1)
        self.assertTrue(result_path.with_name("report.html").is_file())
        self.assertTrue(capture.released)

    def test_initialization_failure_preserves_selected_frames_and_cause(self):
        video = self.folder / "fixture.mp4"
        video.write_bytes(b"isolated mock-video fixture")
        output = self.folder / "initialization_failure_outputs"
        capture = FakeCapture([0], [1])
        cause = OSError("test model download socket denied")
        failure = RuntimeError("test model unavailable")
        failure.__cause__ = cause
        with patch.object(pipeline.cv2, "VideoCapture", return_value=capture), \
                patch.object(pipeline, "OCREngine", side_effect=failure), \
                contextlib.redirect_stdout(io.StringIO()):
            code = pipeline.main(["--video", str(video), "--output-dir", str(output)])
        self.assertEqual(code, 1)
        path = next(output.glob("*/results.json"))
        result = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["counts"]["not_processed_ocr"], 1)
        self.assertIn("test model download socket denied", result["errors"][0])
        self.assertTrue((path.parent / result["frames"][0]["image_path"]).is_file())

    def test_imports_have_no_processing_side_effects(self):
        code = '''
from unittest.mock import patch
import cv2, rapidocr
with patch.object(rapidocr.RapidOCR, '__init__', side_effect=AssertionError('models initialized')) as model, patch.object(cv2, 'VideoCapture', side_effect=AssertionError('video opened')) as capture:
    import ocr_engine, process_video
    assert model.call_count == 0 and capture.call_count == 0
'''
        result = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
