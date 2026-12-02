"""Tests for engine_server.py (the local HTTP bridge n8n calls instead of the Execute Command node)."""
import json
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import engine_server
import mock_tally_server

HERE = Path(__file__).resolve().parent


class BridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.demo = HERE / "weekly_demo"
        cls.had_demo = cls.demo.exists()
        cls.tally = mock_tally_server.start_mock_server(9193)
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), engine_server.Handler)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.tally.shutdown()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def get(self, path):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=120) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_health(self):
        self.assertEqual(self.get("/health"), (200, {"ok": True}))

    def test_rejects_bad_date_and_remote_url(self):
        code, body = self.get("/run?as_of=30-11-2026")
        self.assertEqual(code, 400)
        self.assertIn("YYYY-MM-DD", body["stderr"])
        code, body = self.get("/run?" + urllib.parse.urlencode({"tally_url": "http://example.com:9000"}))
        self.assertEqual(code, 400)
        self.assertIn("127.0.0.1", body["stderr"])

    def test_unknown_path(self):
        self.assertEqual(self.get("/nope")[0], 404)

    def test_run_returns_result_markers_when_tally_is_down(self):
        # nothing listens on port 9 -> the engine reports FAILED but the bridge still answers with the markers
        q = urllib.parse.urlencode({"as_of": "2026-11-30", "tally_url": "http://127.0.0.1:9", "fast": "1"})
        code, body = self.get("/run?" + q)
        self.assertEqual(code, 200)
        self.assertEqual(body["exitCode"], 0)  # --n8n mode always exits 0
        self.assertRegex(body["stdout"], r"RESULT_CODE=[12]")  # 2 = Tally unreachable; 1 = workbook not set up yet
        self.assertIn("=====REPORT_END=====", body["stdout"])


if __name__ == "__main__":
    unittest.main()
