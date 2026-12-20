"""Phase 6 automated tests: reminders CRUD, recurrence, live Uvicorn FastAPI auth, dedup, and API restart."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import requests

from api import reminder_api
from database import db, reminder_repository as rem_repo, task_repository as task_repo
from database.models import ValidationError
from services.export_service import sync_daily_reminder_exports

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _start_api(port: int, db_path: Path) -> subprocess.Popen:
    env = os.environ.copy()
    env["DATABASE_PATH"] = str(db_path)
    env.pop("REMINDER_API_TOKEN", None)
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "api.reminder_api:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(PROJECT_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    deadline = time.time() + 15
    while time.time() < deadline:
        try:
            r = requests.get(f"http://127.0.0.1:{port}/health", timeout=1)
            if r.status_code == 200:
                return proc
        except Exception:
            pass
        time.sleep(0.3)
    proc.kill()
    raise RuntimeError("Reminder API failed to start in time.")


class Phase6ReminderAndAPITests(unittest.TestCase):
    """Verify SQLite reminder lifecycle, live FastAPI auth, duplicate prevention, and API restart."""

    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmpdir.name) / "phase6_test.db"
        self._old_db = os.environ.get("DATABASE_PATH")
        self._old_tok = os.environ.get("REMINDER_API_TOKEN")
        os.environ["DATABASE_PATH"] = str(self.db_path)
        os.environ.pop("REMINDER_API_TOKEN", None)
        db.init_db(self.db_path)

    def tearDown(self) -> None:
        if self._old_db is None:
            os.environ.pop("DATABASE_PATH", None)
        else:
            os.environ["DATABASE_PATH"] = self._old_db
        if self._old_tok is None:
            os.environ.pop("REMINDER_API_TOKEN", None)
        else:
            os.environ["REMINDER_API_TOKEN"] = self._old_tok
        self._tmpdir.cleanup()

    def test_create_edit_cancel_complete_and_recurring(self) -> None:
        due = datetime.now() + timedelta(hours=1)
        r1 = rem_repo.create_reminder(
            title="Submit GST Challan",
            remind_at=due,
            message="Approve payment before 5 PM",
            recurrence="weekly",
            db_path=self.db_path,
        )
        self.assertEqual(r1.status, "Scheduled")
        self.assertEqual(r1.recurrence, "weekly")

        # Edit
        new_due = due + timedelta(hours=2)
        edited = rem_repo.edit_reminder(
            r1.id,
            title="Submit GSTR-3B Challan",
            remind_at=new_due,
            message="Updated message",
            db_path=self.db_path,
        )
        self.assertEqual(edited.title, "Submit GSTR-3B Challan")
        self.assertEqual(edited.message, "Updated message")

        # Complete recurring reminder -> marks Acknowledged & schedules next week
        done = rem_repo.complete_reminder(r1.id, db_path=self.db_path)
        self.assertEqual(done.status, "Acknowledged")
        pending = rem_repo.get_pending_reminders(db_path=self.db_path)
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0].remind_at, new_due.replace(microsecond=0) + timedelta(weeks=1))

        # Cancel the newly scheduled occurrence
        cancelled = rem_repo.cancel_reminder(pending[0].id, db_path=self.db_path)
        self.assertEqual(cancelled.status, "Cancelled")

        # Duplicate active reminder for the same task is blocked
        task = task_repo.create_task("Tax Audit", db_path=self.db_path)
        rem_repo.create_reminder("Tax Audit", due, task_id=task.id, db_path=self.db_path)
        with self.assertRaises(ValidationError):
            rem_repo.create_reminder("Tax Audit Duplicate", due, task_id=task.id, db_path=self.db_path)

        # Invalid inputs
        with self.assertRaises(ValidationError):
            rem_repo.create_reminder("   ", due, db_path=self.db_path)
        with self.assertRaises(ValidationError):
            rem_repo.create_reminder("Valid", "not-a-datetime", db_path=self.db_path)
        with self.assertRaises(ValidationError):
            rem_repo.create_reminder("Valid", due, recurrence="hourly", db_path=self.db_path)

    def test_live_api_auth_due_retrieval_dedup_and_restart(self) -> None:
        token = reminder_api.get_or_create_api_token(db_path=self.db_path)
        port = _free_port()
        base = f"http://127.0.0.1:{port}"
        proc = _start_api(port, self.db_path)
        try:
            # Missing & invalid auth -> 401
            self.assertEqual(requests.get(f"{base}/api/reminders/due", timeout=3).status_code, 401)
            self.assertEqual(
                requests.get(
                    f"{base}/api/reminders/due",
                    headers={"Authorization": "Bearer wrong-token"},
                    timeout=3,
                ).status_code,
                401,
            )

            # Create 1 due reminder and 1 future reminder
            r_due = rem_repo.create_reminder(
                "Pay TDS",
                datetime.now() - timedelta(minutes=1),
                message="Due now",
                db_path=self.db_path,
            )
            r_fut = rem_repo.create_reminder(
                "Future Call",
                datetime.now() + timedelta(hours=1),
                db_path=self.db_path,
            )
        finally:
            proc.kill()
            proc.wait(timeout=5)

        # Restart API on a fresh process and verify persistence + due retrieval + dedup
        db._READY_PATHS.clear()
        proc2 = _start_api(port, self.db_path)
        try:
            resp1 = requests.get(
                f"{base}/api/reminders/due",
                headers={"Authorization": f"Bearer {token}"},
                timeout=3,
            )
            self.assertEqual(resp1.status_code, 200)
            body1 = resp1.json()
            self.assertEqual(body1["count"], 1)
            self.assertEqual(body1["reminders"][0]["id"], r_due.id)
            self.assertEqual(body1["reminders"][0]["title"], "Pay TDS")

            # Second poll returns 0 -> duplicate notification prevented
            resp2 = requests.get(
                f"{base}/api/reminders/due",
                headers={"Authorization": f"Bearer {token}"},
                timeout=3,
            )
            self.assertEqual(resp2.status_code, 200)
            self.assertEqual(resp2.json()["count"], 0)

            # Acknowledge via X-API-Key
            ack = requests.post(
                f"{base}/api/reminders/{r_due.id}/ack",
                headers={"X-API-Key": token},
                timeout=3,
            )
            self.assertEqual(ack.status_code, 200)
            self.assertEqual(ack.json()["status"], "Acknowledged")
            self.assertEqual(rem_repo.get_reminder(r_fut.id, db_path=self.db_path).status, "Scheduled")
        finally:
            proc2.kill()
            proc2.wait(timeout=5)

    def test_daily_export_updates_same_file_throughout_day(self) -> None:
        task = task_repo.create_task(
            "File TDS 26Q",
            due_date="2026-12-17",
            category="TDS",
            assigned_to="Rahul",
            notes="From: CA Mehta <tax@mehtaca.in>",
            db_path=self.db_path,
        )
        rem = rem_repo.create_reminder("File TDS 26Q", datetime.now() + timedelta(hours=2), task_id=task.id, db_path=self.db_path)
        exp_dir = Path(self._tmpdir.name) / "exports"

        csv_1, docx_1 = sync_daily_reminder_exports(db_path=self.db_path, exports_dir=exp_dir)
        self.assertEqual(csv_1.suffix, ".csv")
        text_1 = csv_1.read_text(encoding="utf-8-sig")
        self.assertIn("File TDS 26Q", text_1)
        self.assertIn("CA Mehta", text_1)
        self.assertIn("tax@mehtaca.in", text_1)
        self.assertIn("Rahul", text_1)
        self.assertTrue(docx_1 is not None and docx_1.exists())

        # Edit and complete the reminder -> same file path updates in-place (moves to History)
        rem_repo.edit_reminder(rem.id, title="File TDS 26Q (Revised)", db_path=self.db_path)
        rem_repo.complete_reminder(rem.id, db_path=self.db_path)
        csv_2, docx_2 = sync_daily_reminder_exports(db_path=self.db_path, exports_dir=exp_dir)
        self.assertEqual(csv_1, csv_2)
        self.assertEqual(docx_1, docx_2)
        text_2 = csv_2.read_text(encoding="utf-8-sig")
        self.assertIn("Completed", text_2)

        # Next day rollover: yesterday's completed item is excluded, but yesterday's overdue item carries forward
        overdue_rem = rem_repo.create_reminder(
            "Overdue Audit Followup",
            datetime.now() - timedelta(hours=1),
            db_path=self.db_path,
        )
        tomorrow = datetime.now() + timedelta(days=1)
        csv_next, _ = sync_daily_reminder_exports(now=tomorrow, db_path=self.db_path, exports_dir=exp_dir)
        text_next = csv_next.read_text(encoding="utf-8-sig")
        self.assertNotIn("File TDS 26Q", text_next)
        self.assertIn(overdue_rem.title, text_next)

        # Clear history removes completed/cancelled reminders but keeps Scheduled overdue ones
        deleted = rem_repo.clear_reminder_history(db_path=self.db_path)
        self.assertEqual(deleted, 1)
        self.assertEqual(len(rem_repo.get_reminder_history(db_path=self.db_path)), 0)
        self.assertEqual(len(rem_repo.get_overdue_reminders(db_path=self.db_path)), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
