"""Real local TLS tests, trusting only this demo's CA within each test client."""
import json
import socket
import ssl
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from server import ROOT, make_server


class HttpsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = make_server("127.0.0.1", 0, "127.0.0.1", ROOT / "certs/server.pem", ROOT / "certs/server-key.pem", "oraya-isolated-https-test")
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"https://127.0.0.1:{cls.server.server_port}"
        cls.context = ssl.create_default_context(cadata=(ROOT / "certs/oraya-local-ca.crt").read_bytes())

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def request(self, path, data=None, **headers):
        return urlopen(Request(self.base + path, data=None if data is None else json.dumps(data).encode(), headers=headers), context=self.context, timeout=5)

    def test_real_ca_chain_and_ip_hostname_verification(self):
        with self.request("/health") as response:
            self.assertEqual(json.load(response)["status"], "ok")

    def test_phone_loads_speech_controller_from_allowed_static_route(self):
        with self.request("/phone") as response:
            html = response.read().decode("utf-8")
            self.assertLess(html.index('src="/speech.js"'), html.index('src="/app.js"'))
            self.assertIn('id="speech-status" role="status"', html)
        with self.request("/speech.js") as response:
            self.assertEqual(response.status, 200)
            self.assertIn("text/javascript", response.headers["Content-Type"])
            self.assertIn("class OrayaSpeech", response.read().decode("utf-8"))

    def test_optional_microphone_policy_is_phone_only(self):
        with self.request("/phone") as response:
            self.assertIn("microphone=(self)", response.headers["Permissions-Policy"])
            html = response.read().decode("utf-8")
            self.assertIn('label for="question"', html)
            self.assertIn('id="question-status" role="status"', html)
        with self.request("/viewer") as response:
            self.assertIn("microphone=()", response.headers["Permissions-Policy"])

    def test_wrong_hostname_rejected(self):
        with socket.create_connection(("127.0.0.1", self.server.server_port), timeout=5) as connection:
            with self.assertRaises(ssl.SSLCertVerificationError):
                self.context.wrap_socket(connection, server_hostname="192.168.254.254")

    def test_private_keys_and_project_files_not_served(self):
        for path in ("/certs/server-key.pem", "/server.py", "/../save_frame.py"):
            with self.subTest(path=path):
                with self.assertRaises(HTTPError) as error:
                    self.request(path)
                self.assertEqual(error.exception.code, 404)
                error.exception.close()

    def test_no_pairing_token_rejected(self):
        with self.assertRaises(HTTPError) as error:
            self.request("/api/join", {"role": "phone"}, Origin=self.base)
        self.assertEqual(error.exception.code, 403)
        error.exception.close()

    def test_cross_origin_rejected(self):
        with self.assertRaises(HTTPError) as error:
            self.request("/api/join", {"role": "phone"}, Origin="https://example.invalid", Authorization="Bearer oraya-isolated-https-test")
        self.assertEqual(error.exception.code, 403)
        error.exception.close()

    def test_host_check_and_no_external_content(self):
        with self.assertRaises(HTTPError) as error:
            self.request("/phone", Host="example.invalid")
        self.assertEqual(error.exception.code, 421)
        error.exception.close()
        with self.request("/phone") as response:
            self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])
            self.assertEqual(response.headers["Referrer-Policy"], "no-referrer")
            self.assertNotIn("Access-Control-Allow-Origin", response.headers)


if __name__ == "__main__":
    unittest.main()
