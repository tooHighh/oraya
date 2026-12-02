"""Local proxy-mode tests; no public listener, MySQL, or Gemini requests."""
import http.client
import json
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from gemini_visual import Settings
from server import make_server


class ProxyModeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.token = "deployment-test-room-token-0123456789"
        cls.server = make_server("127.0.0.1", 0, None, None, None, cls.token,
                                 proxy_mode=True, allowed_hosts="oraya.test")
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def request(self, method, path, host="oraya.test", headers=None, body=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        values = {"Host": host, **(headers or {})}
        connection.request(method, path, body=body, headers=values)
        response = connection.getresponse()
        data = response.read()
        connection.close()
        return response.status, data

    def test_health_is_available_to_container_healthcheck(self):
        status, body = self.request("GET", "/health", host="localhost:8080")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["status"], "ok")

    def test_phone_shell_requires_reverse_proxy_https_marker(self):
        status, _ = self.request("GET", "/phone")
        self.assertEqual(status, 400)
        status, body = self.request("GET", "/phone", headers={"X-Forwarded-Proto": "https"})
        self.assertEqual(status, 200)
        self.assertIn(b"Oraya", body)

    def test_host_allowlist_is_enforced(self):
        status, _ = self.request("GET", "/health", host="attacker.test")
        self.assertEqual(status, 421)

    def test_mutation_requires_https_origin_and_room_token(self):
        body = json.dumps({"role": "phone"})
        headers = {"Content-Type": "application/json", "Content-Length": str(len(body)),
                   "Origin": "https://oraya.test", "X-Forwarded-Proto": "https",
                   "Authorization": "Bearer " + self.token}
        status, result = self.request("POST", "/api/join", headers=headers, body=body)
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(result)["clientId"])
        headers["Origin"] = "http://oraya.test"
        self.assertEqual(self.request("POST", "/api/join", headers=headers, body=body)[0], 403)
        headers["Origin"] = "https://oraya.test"
        headers["Authorization"] = "Bearer wrong"
        self.assertEqual(self.request("POST", "/api/join", headers=headers, body=body)[0], 403)

    def test_sensitive_pairing_route_is_not_available_in_proxy_mode(self):
        status, _ = self.request("GET", "/pair", headers={"X-Forwarded-Proto": "https"})
        self.assertEqual(status, 404)


class GeminiSecretFileTests(unittest.TestCase):
    def test_key_can_be_read_from_secret_file_without_environment_value(self):
        import os
        previous = {key: os.environ.get(key) for key in ("ORAYA_GEMINI_ENABLED", "ORAYA_GEMINI_API_KEY_FILE", "GEMINI_API_KEY")}
        try:
            with TemporaryDirectory() as directory:
                key_file = Path(directory) / "gemini"
                key_file.write_text("test-key-not-real\n", encoding="ascii")
                os.environ["ORAYA_GEMINI_ENABLED"] = "1"
                os.environ["ORAYA_GEMINI_API_KEY_FILE"] = str(key_file)
                os.environ.pop("GEMINI_API_KEY", None)
                self.assertEqual(Settings.from_environment().api_key, "test-key-not-real")
        finally:
            for key, value in previous.items():
                if value is None: os.environ.pop(key, None)
                else: os.environ[key] = value


if __name__ == "__main__":
    unittest.main()
