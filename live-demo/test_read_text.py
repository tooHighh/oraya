"""Local/offline Read text checks. Engines in this file are explicit doubles."""

import io
import json
import ssl
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4
from unittest.mock import Mock

from PIL import Image

from live_ocr import OCRService, LiveOCRError, MAX_UPLOAD
from ocr_worker import process_snapshot, SnapshotError
from server import ROOT, make_server


def png(width=32, height=24):
    output = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(output, "PNG")
    return output.getvalue()


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="oraya_snapshot_test_")
        self.folder = Path(self.directory.name)
        self.path = self.folder / ("snapshot-" + uuid4().hex + ".png")
        self.engine = Mock()
        self.engine.read_image.return_value = {"status": "empty", "raw_text": ""}

    def tearDown(self):
        self.directory.cleanup()

    def test_successful_empty_and_file_removed(self):
        self.path.write_bytes(png())
        self.assertEqual(process_snapshot(self.engine, self.folder, self.path.name)["status"], "empty")
        self.assertFalse(self.path.exists())
        self.engine.read_image.assert_called_once()

    def test_decoded_dimensions_reported_without_altering_engine_input(self):
        self.path.write_bytes(png(48, 80))
        result = process_snapshot(self.engine, self.folder, self.path.name)
        self.assertEqual(result["decoded_image"], {"width": 48, "height": 80})
        self.engine.read_image.assert_called_once_with(self.path)

    def test_invalid_image_removed_without_inference(self):
        self.path.write_bytes(b"not an image")
        with self.assertRaises(SnapshotError) as error:
            process_snapshot(self.engine, self.folder, self.path.name)
        self.assertEqual(error.exception.code, "invalid_image")
        self.engine.read_image.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_decoded_side_and_pixel_limits(self):
        for size in ((4097, 1), (3000, 1400)):
            with self.subTest(size=size):
                self.path.write_bytes(png(*size))
                with self.assertRaises(SnapshotError) as error:
                    process_snapshot(self.engine, self.folder, self.path.name)
                self.assertEqual(error.exception.code, "dimensions")
                self.assertFalse(self.path.exists())
        self.engine.read_image.assert_not_called()

    def test_engine_failure_distinct_from_empty_and_file_removed(self):
        self.path.write_bytes(png())
        self.engine.read_image.return_value = {"status": "error", "raw_text": None}
        with self.assertRaises(SnapshotError) as error:
            process_snapshot(self.engine, self.folder, self.path.name)
        self.assertEqual(error.exception.code, "inference_failed")
        self.assertEqual(error.exception.details["decoded_image"], {"width": 32, "height": 24})
        self.assertFalse(self.path.exists())

    def test_unexpected_inference_exception_still_removes_file(self):
        self.path.write_bytes(png())
        self.engine.read_image.side_effect = RuntimeError("offline test double")
        with self.assertRaises(RuntimeError):
            process_snapshot(self.engine, self.folder, self.path.name)
        self.assertFalse(self.path.exists())

    def test_bad_filename_cannot_read_or_remove_unrelated_file(self):
        sentinel = self.folder / "keep.png"
        sentinel.write_bytes(b"keep")
        with self.assertRaises(SnapshotError):
            process_snapshot(self.engine, self.folder, "../keep.png")
        self.assertEqual(sentinel.read_bytes(), b"keep")


STUB_WORKER = '''import argparse,json,os,sys,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--snapshot-dir');a=p.parse_args()
print(json.dumps({'kind':'ready','details':{'id':os.getpid(),'initialization_seconds':0,'models':[]}}),flush=True)
for line in sys.stdin:
    name=json.loads(line)['filename'];path=Path(a.snapshot_dir)/name;data=path.read_bytes()
    if data==b'CRASH': sys.exit(3)
    if data==b'HANG': time.sleep(10)
    path.unlink()
    print(json.dumps({'kind':'result','result':{'status':'empty','raw_text':'','regions':[],'model_scores':[],'inference_seconds':0}}),flush=True)
'''


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.fixture = tempfile.TemporaryDirectory(prefix="oraya_worker_double_")
        path = Path(self.fixture.name) / "worker_double.py"
        path.write_text(STUB_WORKER, encoding="utf-8")
        self.service = OCRService(python=sys.executable, script=path)

    def tearDown(self):
        self.service.close()
        self.fixture.cleanup()

    def execute(self, image=b"fixture", seconds=5):
        return self.service.execute(lambda: image, "image/png", time.monotonic() + seconds)

    def test_lazy_start_reuse_one_worker_and_no_remaining_snapshots(self):
        self.assertIsNone(self.service.process)
        first = self.execute()
        second = self.execute()
        self.assertEqual(first["worker"]["id"], second["worker"]["id"])
        folder = Path(self.service.temporary.name)
        self.assertEqual(list(folder.iterdir()), [])
        process = self.service.process
        self.service.close()
        self.assertIsNotNone(process.poll())
        self.assertFalse(folder.exists())

    def test_busy_rejects_without_reading_another_body(self):
        entered, release = threading.Event(), threading.Event()
        results = []
        def first_body():
            entered.set(); release.wait(timeout=3); return b"fixture"
        thread = threading.Thread(target=lambda: results.append(self.service.execute(first_body, "image/png", time.monotonic()+5)))
        thread.start()
        self.assertTrue(entered.wait(timeout=2))
        other_body = Mock(return_value=b"should not be read")
        try:
            with self.assertRaises(LiveOCRError) as error:
                self.service.execute(other_body, "image/png", time.monotonic()+5)
            self.assertEqual(error.exception.code, "busy")
            other_body.assert_not_called()
        finally:
            release.set(); thread.join(timeout=5)
        self.assertEqual(len(results), 1)

    def test_worker_crash_is_error_not_empty_and_next_request_recovers(self):
        with self.assertRaises(LiveOCRError) as error:
            self.execute(b"CRASH")
        self.assertEqual(error.exception.code, "worker_unavailable")
        self.assertIsNone(self.service.process)
        self.assertEqual(self.execute()["status"], "empty")

    def test_timeout_terminates_worker_and_removes_snapshot_directory(self):
        self.execute()
        process = self.service.process
        folder = Path(self.service.temporary.name)
        with self.assertRaises(LiveOCRError) as error:
            self.execute(b"HANG", seconds=.3)
        self.assertEqual(error.exception.code, "timeout")
        self.assertIsNotNone(process.poll())
        self.assertFalse(folder.exists())

    def test_upload_limit_no_worker_started(self):
        with self.assertRaises(LiveOCRError) as error:
            self.execute(b"x" * (MAX_UPLOAD + 1))
        self.assertEqual(error.exception.status, 413)
        self.assertIsNone(self.service.process)

    def test_upload_timeout_keeps_idle_engine_and_has_clear_error(self):
        first = self.execute()
        with self.assertRaises(LiveOCRError) as error:
            self.service.execute(Mock(side_effect=TimeoutError()), "image/png", time.monotonic()+5)
        self.assertEqual(error.exception.code, "upload_timeout")
        self.assertEqual(error.exception.status, 408)
        self.assertEqual(self.execute()["worker"]["id"], first["worker"]["id"])

    def test_shutdown_during_work_terminates_worker_and_unblocks_request(self):
        self.execute()
        process = self.service.process
        folder = Path(self.service.temporary.name)
        errors = []
        def request():
            try:
                self.execute(b"HANG", seconds=10)
            except LiveOCRError as error:
                errors.append(error.code)
        thread = threading.Thread(target=request)
        thread.start()
        for _ in range(100):
            if list(folder.glob("snapshot-*")):
                break
            time.sleep(.01)
        self.service.close()
        thread.join(timeout=3)
        self.assertFalse(thread.is_alive())
        self.assertTrue(errors)
        self.assertIsNotNone(process.poll())
        self.assertFalse(folder.exists())


class EndpointTests(unittest.TestCase):
    def setUp(self):
        self.service = Mock()
        self.service.execute.side_effect = lambda body, kind, deadline: (body() and {
            "status": "empty", "raw_text": "", "regions": [], "model_scores": [], "inference_seconds": 0})
        self.server = make_server("127.0.0.1", 0, "127.0.0.1", ROOT/"certs/server.pem", ROOT/"certs/server-key.pem", "oraya-endpoint-test-token", ocr_service=self.service)
        self.thread = threading.Thread(target=lambda: self.server.serve_forever(poll_interval=.02), daemon=True)
        self.thread.start()
        self.base = f"https://127.0.0.1:{self.server.server_port}"
        self.context = ssl.create_default_context(cadata=(ROOT/"certs/oraya-local-ca.crt").read_bytes())

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join(timeout=2)

    def request(self, client, data=b"fixture", mime="image/jpeg", **headers):
        request = Request(self.base+"/api/read-text", data=data, headers={
            "Origin": self.base, "Authorization": "Bearer oraya-endpoint-test-token",
            "X-Oraya-Client": client, "Content-Type": mime, **headers})
        return urlopen(request, context=self.context, timeout=5)

    def test_phone_without_viewer_can_read(self):
        phone = self.server.room.join("phone")["clientId"]
        with self.request(phone) as response:
            self.assertEqual(json.load(response)["status"], "empty")
            self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.service.execute.assert_called_once()

    def test_native_phone_can_read_without_browser_origin_or_viewer(self):
        phone = self.server.room.join("phone")["clientId"]
        request = Request(self.base+"/api/read-text", data=b"fixture", headers={
            "Authorization": "Bearer oraya-endpoint-test-token", "X-Oraya-Client": phone,
            "X-Oraya-Native": "react-native", "Content-Type": "image/jpeg",
        })
        with urlopen(request, context=self.context, timeout=5) as response:
            self.assertEqual(json.load(response)["status"], "empty")
        self.assertNotIn("viewer", self.server.room.clients)
        self.service.execute.assert_called_once()

    def test_phone_read_survives_viewer_disconnect_and_reconnect(self):
        phone = self.server.room.join("phone")["clientId"]
        first_viewer = self.server.room.join("viewer")["clientId"]
        self.server.room.remove("viewer")
        self.server.room.authorize_phone(phone)
        with self.request(phone) as response:
            self.assertEqual(json.load(response)["status"], "empty")
        second_viewer = self.server.room.join("viewer")["clientId"]
        self.assertNotEqual(first_viewer, second_viewer)
        with self.request(phone) as response:
            self.assertEqual(json.load(response)["status"], "empty")
        self.server.room.authorize_phone(phone)
        self.assertEqual(self.service.execute.call_count, 2)

    def test_request_identifier_echoed_on_success_and_failure(self):
        phone = self.server.room.join("phone")["clientId"]
        identifier = str(uuid4())
        with self.request(phone, **{"X-Oraya-Request": identifier}) as response:
            self.assertEqual(json.load(response)["request_id"], identifier)
        self.service.execute.side_effect = LiveOCRError(503, "worker_unavailable", "Worker unavailable.")
        with self.assertRaises(HTTPError) as error:
            self.request(phone, **{"X-Oraya-Request": identifier})
        with error.exception as response:
            self.assertEqual(json.load(response)["request_id"], identifier)

    def test_untrusted_request_identifier_not_reflected(self):
        phone = self.server.room.join("phone")["clientId"]
        with self.request(phone, **{"X-Oraya-Request": "not-a-safe-id"}) as response:
            self.assertNotEqual(json.load(response)["request_id"], "not-a-safe-id")

    def test_viewer_and_expired_clients_rejected(self):
        viewer = self.server.room.join("viewer")["clientId"]
        for client in (viewer, "expired"):
            with self.assertRaises(HTTPError) as error:
                self.request(client)
            self.assertIn(error.exception.code, (403, 410))
            error.exception.close()
        self.service.execute.assert_not_called()

    def test_room_and_origin_checks_preserved(self):
        phone = self.server.room.join("phone")["clientId"]
        for headers in ({"Authorization": "Bearer wrong"}, {"Origin": "https://example.invalid"}):
            with self.assertRaises(HTTPError) as error:
                self.request(phone, **headers)
            self.assertEqual(error.exception.code, 403)
            error.exception.close()
        self.service.execute.assert_not_called()

    def test_oversized_and_wrong_content_type_rejected_before_worker(self):
        phone = self.server.room.join("phone")["clientId"]
        for options, expected in (({"Content-Length": str(MAX_UPLOAD+1)}, 413), ({"mime": "text/plain"}, 415)):
            with self.assertRaises(HTTPError) as error:
                self.request(phone, **options)
            self.assertEqual(error.exception.code, expected)
            error.exception.close()
        self.service.execute.assert_not_called()

    def test_worker_failure_returns_distinct_clear_error(self):
        phone = self.server.room.join("phone")["clientId"]
        self.service.execute.side_effect = LiveOCRError(503, "worker_unavailable", "Worker is unavailable. Try again.")
        with self.assertRaises(HTTPError) as error:
            self.request(phone)
        with error.exception as response:
            self.assertEqual(json.load(response)["error"]["code"], "worker_unavailable")

    def test_server_close_cleans_worker(self):
        # Stop the serving loop before closing its socket (Windows select race).
        self.server.shutdown();self.thread.join(timeout=2)
        self.assertFalse(self.thread.is_alive())
        self.server.server_close()
        self.service.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
