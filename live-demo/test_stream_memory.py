import json
import tempfile
import threading
import time
import unittest
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch

import numpy as np

from PIL import Image, ImageDraw

from automatic_live import InferencePriority
from live_memory import MemoryFailure, MemoryManager, MySQLMemoryStore, iso, now
from live_ocr import LiveOCRError
from stream_memory import StreamMemory
from test_live_memory import FakeConnection, image as manual_png, result


OBJECTS = [{"object": "door", "location": "left of image", "evidence": "Detected in one local frame."}]


def frame(variant=0):
    image = Image.new("RGB", (128, 96), "gray")
    if variant != -1:
        draw = ImageDraw.Draw(image)
        offset = variant * 12
        for y in range(12, 90, 12):
            draw.rectangle((10 + offset, y, 56 + offset, y + 4), fill="black")
            draw.line((6, y + 7, 123, y + 7), fill="white", width=2)
    stream = BytesIO()
    image.save(stream, "JPEG", quality=85)
    return stream.getvalue()


class DummyOCR:
    def __init__(self, text="ROOM 204"):
        self.calls = []
        self.text = text
        self.run = lambda: None

    def execute(self, source, mime, deadline):
        self.calls.append(source())
        self.run()
        return {**result(self.text), "decoded_image": {"width": 128, "height": 96}}


class StreamMemoryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "data/live_memory"
        self.db = FakeConnection()
        self.memory = MemoryManager(MySQLMemoryStore(self.db, self.root))
        self.addCleanup(self.memory.close)
        self.phone = "phone"
        _, self.credential, _ = self.memory.recover(self.phone)
        self.ocr = DummyOCR()
        self.saved = []
        self.priority = InferencePriority()
        self.archive = self.service(lambda data: OBJECTS)

    def service(self, detector=None):
        archive = StreamMemory(
            lambda: self.memory, self.ocr, self.priority, self.saved.append,
            detector=detector, sample_seconds=.01,
        )
        self.addCleanup(archive.close)
        return archive

    def wait_for(self, test):
        end = time.monotonic() + 2
        while not test() and time.monotonic() < end:
            time.sleep(.01)
        self.assertTrue(test())

    def consent(self):
        self.memory.control(self.phone, True)
        return self.archive.control(self.phone, True, self.credential)

    def status(self):
        return self.archive.status(self.phone)

    def offer(self, data, share="share", received=None, captured=None):
        self.archive.offer(self.phone, share, data, received or now(), captured)

    def test_opt_in_requires_session_saving_and_the_private_credential(self):
        self.offer(frame())
        self.assertEqual(self.status()["state"], "off")
        self.assertEqual(self.ocr.calls, [])
        with self.assertRaises(MemoryFailure) as denied:
            self.archive.control(self.phone, True, self.credential)
        self.assertEqual(denied.exception.code, "consent_required")
        self.memory.control(self.phone, True)
        with self.assertRaises(MemoryFailure) as denied:
            self.archive.control(self.phone, True, "invalid")
        self.assertEqual(denied.exception.code, "credential")
        self.assertTrue(self.archive.control(self.phone, True, self.credential)["enabled"])

    def test_selected_frame_atomically_persists_text_objects_time_and_preserves_manual_ticket(self):
        self.consent()
        state = self.memory.state(self.phone)
        capture = str(uuid4())
        context = self.memory.context(self.phone, state.generation, capture, iso(now()))
        self.memory.stage(context, manual_png(), "image/png", result("MANUAL"), now())
        received = now()
        captured = received - timedelta(seconds=2)
        jpeg = frame()
        self.offer(jpeg, received=received, captured=captured)
        self.wait_for(lambda: self.saved == [self.phone])
        self.assertEqual(len(self.db.rows), 1)
        row, = self.db.rows.values()
        self.assertEqual(row["raw_ocr_text"], "ROOM 204")
        self.assertEqual(json.loads(row["visual_objects"]), OBJECTS)
        self.assertEqual(row["browser_capture_at_utc"], captured)
        self.assertEqual(row["server_received_at_utc"], received)
        self.assertEqual(row["mime_type"], "image/jpeg")
        self.assertEqual((self.root.parent.parent / row["image_reference"]).read_bytes(), jpeg)
        metadata = json.loads(row["engine_json"])
        self.assertEqual(metadata["capture_source"], "automatic")
        self.assertEqual(metadata["transport"], "native_live_jpeg")
        self.assertEqual(self.memory.save(self.phone, capture, state.generation)["status"], "saved")

    def test_poor_duplicate_and_evidenceless_frames_are_discarded(self):
        self.consent()
        self.offer(frame(-1))
        self.wait_for(lambda: self.status()["skipped"] == 1)
        self.assertEqual(self.status()["last_skip"], "poor_quality")
        self.assertEqual(self.ocr.calls, [])
        self.offer(frame())
        self.wait_for(lambda: self.status()["saved"] == 1)
        self.offer(frame())
        self.wait_for(lambda: self.status()["skipped"] == 2)
        self.assertEqual(self.status()["last_skip"], "duplicate")
        self.assertEqual(len(self.ocr.calls), 1)
        self.archive.detector = lambda data: []
        self.ocr.text = ""
        self.offer(frame(2))
        self.wait_for(lambda: self.status()["skipped"] == 3)
        self.assertEqual(self.status()["last_skip"], "no_evidence")
        self.assertEqual(self.status()["received"], 4)
        self.assertEqual(len(self.db.rows), 1)

    def test_offer_does_not_block_when_commit_holds_its_archive_guard(self):
        self.consent()
        finished = threading.Event()
        jpeg = frame()

        def send():
            self.offer(jpeg)
            finished.set()

        with self.archive.condition:
            thread = threading.Thread(target=send)
            thread.start()
            self.assertTrue(finished.wait(.5))
            self.assertEqual(self.archive.status(self.phone)["retention_hours"], 24)
        thread.join()
        self.assertIsNone(self.archive.pending)

    def test_revoke_supersedes_in_flight_consent_request(self):
        self.memory.control(self.phone, True)
        get_context = self.memory.visual_context

        def supersede(client, credential):
            result = get_context(client, credential)
            self.archive.revoke(client)
            return result

        self.memory.visual_context = supersede
        with self.assertRaises(MemoryFailure) as overtaken:
            self.archive.control(self.phone, True, self.credential)
        self.assertEqual(overtaken.exception.code, "consent_required")
        self.assertFalse(self.status()["enabled"])

    def test_burst_selects_three_best_distinct_frames_and_rejects_blur(self):
        self.archive.sample_seconds = 0.15
        self.consent()
        # The sharpest is not last. Two observations are near-identical.
        photos = [frame(i) for i in range(6)]
        sharpness = [80, 300, 200, 170, 150, 20]
        details = [10, 10, 40, 80, 120, 160]
        qualities = {photo: (sharpness[i], 127.5, 0, np.full((32, 32), details[i]))
                     for i, photo in enumerate(photos)}
        with patch('stream_memory.frame_quality', side_effect=qualities.__getitem__):
            for photo in photos:
                self.offer(photo)
                time.sleep(.015)
            self.wait_for(lambda: self.status()["saved"] == 3)
        self.assertEqual(self.ocr.calls, photos[1:4])
        self.assertEqual(len(self.db.rows), 3)
        for row in self.db.rows.values():
            self.assertEqual(json.loads(row["engine_json"])["selection"]["window_candidates"], 6)

    def test_pending_burst_stays_bounded_while_ocr_is_busy(self):
        from stream_memory import WINDOW_CANDIDATES
        self.archive.sample_seconds = 0
        self.consent()
        started = threading.Event()
        released = threading.Event()
        self.addCleanup(released.set)

        def hold():
            started.set()
            released.wait(2)

        self.ocr.run = hold
        self.offer(frame(0))
        self.assertTrue(started.wait(2))
        for _ in range(WINDOW_CANDIDATES + 5):
            self.offer(frame(2))
        with self.archive.condition:
            self.assertEqual(len(self.archive.pending), WINDOW_CANDIDATES)
        released.set()
        self.wait_for(lambda: self.status()["saved"] == 2)
        self.assertEqual(self.ocr.calls, [frame(0), frame(2)])

    def test_stop_before_commit_removes_uncommitted_jpeg_and_new_share_can_save(self):
        self.consent()
        at_insert = threading.Event()

        def stop_during_insert():
            self.archive.stop(self.phone, "share")
            at_insert.set()

        self.db.insert_hook = stop_during_insert
        self.offer(frame())
        self.assertTrue(at_insert.wait(2))
        # Serialize with the transaction to inspect its rollback.
        with self.memory.store.lock:
            self.assertEqual(self.db.rows, {})
            self.assertEqual(list(self.root.glob("*/*.jpg")), [])
        self.assertEqual(self.status()["state"], "waiting")
        self.assertEqual(self.saved, [])
        self.db.insert_hook = None
        self.offer(frame(), "new share")
        self.wait_for(lambda: len(self.saved) == 1)

    def test_revoking_during_ocr_clears_pending_and_blocks_storage(self):
        self.consent()
        entered = threading.Event()
        proceed = threading.Event()
        self.addCleanup(proceed.set)

        def hold():
            entered.set()
            proceed.wait(2)

        self.ocr.run = hold
        self.offer(frame())
        self.assertTrue(entered.wait(2))
        self.offer(frame(2))
        self.archive.revoke(self.phone)
        self.assertIsNone(self.archive.pending)
        proceed.set()
        self.archive.close()
        self.assertEqual(len(self.ocr.calls), 1)
        self.assertEqual(self.db.rows, {})
        self.assertEqual(list(self.root.glob("*/*.jpg")), [])

    def test_missing_or_failed_detector_is_reported_and_never_stores_ocr_only(self):
        unavailable = self.service()
        self.memory.control(self.phone, True)
        self.assertEqual(unavailable.status(self.phone)["state"], "unavailable")
        with self.assertRaises(MemoryFailure) as denied:
            unavailable.control(self.phone, True, self.credential)
        self.assertEqual(denied.exception.code, "stream_memory_unavailable")
        self.consent()

        def fail(data):
            raise LiveOCRError(503, "object_unavailable", "Detector failed.")

        self.archive.detector = fail
        self.offer(frame())
        self.wait_for(lambda: self.status()["state"] == "paused")
        self.assertEqual(self.status()["last_error"], "object_unavailable")
        self.offer(frame(2))
        self.assertIsNone(self.archive.pending)
        self.assertEqual(self.db.rows, {})


if __name__ == "__main__":
    unittest.main()
