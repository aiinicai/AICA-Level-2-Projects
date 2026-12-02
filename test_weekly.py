"""Tests for weekly_workflow.py.  Run:  python -m unittest test_weekly -v"""
import json
import shutil
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import mock_data
import mock_tally_server as mts
import tally_cashflow_sync as sync
import weekly_workflow as wk

HERE = Path(__file__).parent
SRC = HERE.parent / "5_Supporting_Data" / "Anonymised_Consolidated_Cashflow.xlsx"
PORT = 9097


class TestWeekly(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._orig_vouchers = list(mock_data.VOUCHERS)
        cls.srv = mts.start_mock_server(PORT)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        mock_data.VOUCHERS[:] = self._orig_vouchers
        self.tmp = Path(tempfile.mkdtemp())
        cfg = json.loads((HERE / "config.json").read_text())
        w = cfg["weekly_workflow"]
        w["workbook"] = str(self.tmp / "master.xlsx")
        for k in ("snapshot_dir", "report_dir", "log_dir", "backup_dir"):
            w[k] = str(self.tmp / k)
        w["tally_wait"] = {"attempts": 2, "interval_minutes": 0}
        w["file_lock_retry"] = {"attempts": 2, "interval_minutes": 0}
        cfg["tally"]["url"] = f"http://127.0.0.1:{PORT}"
        self.cfg_path = self.tmp / "config.json"
        self.cfg_path.write_text(json.dumps(cfg))
        shutil.copy2(SRC, self.tmp / "master.xlsx")
        self.args = ["--config", str(self.cfg_path), "--as-of", "2026-11-30", "--fast"]

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        mock_data.VOUCHERS[:] = self._orig_vouchers

    def _capture_server(self):
        got = []

        class H(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                got.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"status":"success"}')

            def log_message(self, *a):
                pass

        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        return f"http://127.0.0.1:{srv.server_address[1]}/hooks/catch/1/abc/", got

    def test_webhook_success_payload(self):
        url, got = self._capture_server()
        self.assertEqual(wk.main(self.args + ["--no-notify", "--webhook", url]), 0)
        self.assertEqual(len(got), 1)
        p = got[0]
        self.assertTrue(p["ok"])
        self.assertEqual((p["code"], p["status"]), (0, "OK - cashflow updated"))
        self.assertEqual(p["open_total_omr"], 84797.5)
        self.assertIn("OK", p["subject"])
        self.assertIn("OMR 84,797.500", p["report"])

    def test_webhook_summary_only_hides_report_detail(self):
        url, got = self._capture_server()
        self.assertEqual(wk.main(self.args + ["--no-notify", "--webhook", url, "--webhook-summary-only"]), 0)
        r = got[0]["report"]
        self.assertIn("84,797.500", r)
        self.assertNotIn("Vendor", r)
        self.assertNotIn("| Unit", r)

    def test_webhook_failure_payload_when_tally_down(self):
        url, got = self._capture_server()
        rc = wk.main(self.args + ["--no-notify", "--webhook", url, "--tally-url", "http://127.0.0.1:9"])
        self.assertEqual(rc, 2)
        self.assertFalse(got[0]["ok"])
        self.assertEqual(got[0]["code"], 2)
        self.assertIn("FAILED", got[0]["subject"])

    def test_unreachable_webhook_gives_exit_4_but_sync_still_done(self):
        rc = wk.main(self.args + ["--no-notify", "--webhook", "http://127.0.0.1:9/nothing"])
        self.assertEqual(rc, 4)
        self.assertEqual(len(self.files("snapshot_dir")), 1)

    def files(self, d):
        return sorted((self.tmp / d).glob("*"))

    def test_week1_ok_creates_snapshot_report_log(self):
        self.assertEqual(wk.main(self.args), 0)
        self.assertEqual(len(self.files("snapshot_dir")), 1)
        rep = self.files("report_dir")[0].read_text()
        self.assertIn("OK - cashflow updated", rep)
        self.assertIn("OMR 84,797.500", rep)
        self.assertIn("1 High", rep)
        self.assertEqual(len(self.files("log_dir")), 1)

    def test_week2_picks_up_new_vouchers_and_shows_change(self):
        self.assertEqual(wk.main(self.args), 0)
        mock_data.VOUCHERS.extend(mock_data.SECOND_WAVE)
        self.assertEqual(wk.main(["--config", str(self.cfg_path), "--as-of", "2026-12-07", "--fast"]), 0)
        rep = sorted(self.files("report_dir"))[-1].read_text()
        self.assertIn("OMR 92,822.500", rep)                       # open payables after wave 2
        self.assertIn("+8,025.000", rep)                            # vs previous sync (84,797.500 -> 92,822.500)
        self.assertIn("New since the previous sync: 2 items", rep)

    def test_tally_down_stops_and_leaves_workbook_untouched(self):
        before = (self.tmp / "master.xlsx").read_bytes()
        rc = wk.main(["--config", str(self.cfg_path), "--as-of", "2026-11-30", "--fast", "--tally-url", "http://127.0.0.1:1"])
        self.assertEqual(rc, 2)
        self.assertEqual((self.tmp / "master.xlsx").read_bytes(), before)
        self.assertEqual(self.files("snapshot_dir"), [])
        self.assertIn("Tally not reachable", self.files("report_dir")[0].read_text())

    def test_locked_workbook_retries_then_reports(self):
        with mock.patch.object(sync, "main", return_value=3) as m:
            rc = wk.main(self.args)
        self.assertEqual(rc, 3)
        self.assertEqual(m.call_count, 2)                           # retried
        self.assertEqual(self.files("snapshot_dir"), [])

    def test_locked_then_free_succeeds(self):
        real = sync.main
        calls = {"n": 0}

        def flaky(a):
            calls["n"] += 1
            return 3 if calls["n"] == 1 else real(a)
        with mock.patch.object(sync, "main", side_effect=flaky):
            self.assertEqual(wk.main(self.args), 0)
        self.assertEqual(calls["n"], 2)

    def test_notification_sent_and_failure_does_not_hide_sync_success(self):
        cfg = json.loads(self.cfg_path.read_text())
        cfg["weekly_workflow"]["notify"]["enabled"] = True
        self.cfg_path.write_text(json.dumps(cfg))
        with mock.patch.object(wk, "send_mail") as sm:
            self.assertEqual(wk.main(self.args), 0)
        subject = sm.call_args[0][1]
        self.assertIn("OK", subject)
        self.assertIn("84,797.500", subject)
        with mock.patch.object(wk, "send_mail", side_effect=OSError("smtp down")):
            self.assertEqual(wk.main(self.args), 4)                  # sync fine, notify failed

    def test_n8n_mode_prints_result_and_report_and_exits_zero(self):
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = wk.main(self.args + ["--n8n"])
        out = buf.getvalue()
        self.assertEqual(rc, 0)
        self.assertIn("RESULT_CODE=0", out)
        self.assertIn("=====REPORT_BEGIN=====", out)
        self.assertIn("OMR 84,797.500", out.split("=====REPORT_BEGIN=====")[1])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = wk.main(["--config", str(self.cfg_path), "--fast", "--n8n", "--tally-url", "http://127.0.0.1:1"])
        self.assertEqual(rc, 0)                                   # orchestrator always gets exit 0 ...
        self.assertIn("RESULT_CODE=2", buf.getvalue())            # ... and the real result in stdout

    def test_failure_notification(self):
        cfg = json.loads(self.cfg_path.read_text())
        cfg["weekly_workflow"]["notify"]["enabled"] = True
        self.cfg_path.write_text(json.dumps(cfg))
        with mock.patch.object(wk, "send_mail") as sm:
            rc = wk.main(["--config", str(self.cfg_path), "--fast", "--tally-url", "http://127.0.0.1:1"])
        self.assertEqual(rc, 2)
        self.assertIn("FAILED", sm.call_args[0][1])


if __name__ == "__main__":
    unittest.main()
