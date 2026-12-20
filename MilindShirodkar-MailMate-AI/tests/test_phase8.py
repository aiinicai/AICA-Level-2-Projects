"""Phase 8 automated tests: dashboard metrics, backup/restore, reliability, security, and packaging."""

from __future__ import annotations

import os
import py_compile
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from api import reminder_api
from database import analysis_repository as analysis_repo
from database import db, reminder_repository as rem_repo, task_repository as task_repo
from database.models import ValidationError
from services import ai_service, gmail_service

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Phase8ProductionReadinessTests(unittest.TestCase):
    """Verify Phase 8 dashboard, backup/restore, reliability, security, and packaging."""

    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmpdir.name) / "phase8_test.db"
        self._orig_db_env = os.environ.get("DATABASE_PATH")
        self._orig_token_env = os.environ.get("REMINDER_API_TOKEN")
        os.environ["DATABASE_PATH"] = str(self.db_path)
        os.environ.pop("REMINDER_API_TOKEN", None)
        db._READY_PATHS.clear()
        db.init_db(self.db_path)

    def tearDown(self) -> None:
        if self._orig_db_env is None:
            os.environ.pop("DATABASE_PATH", None)
        else:
            os.environ["DATABASE_PATH"] = self._orig_db_env
        if self._orig_token_env is None:
            os.environ.pop("REMINDER_API_TOKEN", None)
        else:
            os.environ["REMINDER_API_TOKEN"] = self._orig_token_env
        db._READY_PATHS.clear()
        self._tmpdir.cleanup()

    def test_dashboard_email_metrics_and_ui_render(self) -> None:
        urgent_email = {
            "id": "msg-urgent-1",
            "sender": "client@example.com",
            "subject": "Urgent GST Filing Due",
            "snippet": "Please confirm today.",
            "body": "Please file GST return today.",
            "is_unread": True,
        }
        phish_email = {
            "id": "msg-phish-1",
            "sender": "bad@phish.test",
            "subject": "Verify password",
            "snippet": "Click here",
            "body": "Click here now.",
            "is_unread": False,
        }
        analysis_repo.save_analysis(
            urgent_email,
            "classification",
            {"classification": "Urgent", "priority": "High", "response_required": True, "summary": "Urgent GST"},
            model_name="gemma-4",
            db_path=self.db_path,
        )
        analysis_repo.save_analysis(
            phish_email,
            "classification",
            {"classification": "Spam", "priority": "Low", "response_required": True, "is_suspicious": True},
            model_name="gemma-4",
            db_path=self.db_path,
        )
        task_repo.create_task("Follow up GST client", priority="High", db_path=self.db_path)
        rem_repo.create_reminder("Call GST client", datetime.now() + timedelta(minutes=30), db_path=self.db_path)

        metrics = db.get_dashboard_email_metrics(db_path=self.db_path)
        self.assertEqual(metrics["total_emails"], 2)
        self.assertEqual(metrics["unread_emails"], 1)
        self.assertEqual(metrics["urgent_emails"], 1)
        self.assertEqual(metrics["awaiting_response"], 1)
        self.assertEqual(len(metrics["recently_processed"]), 2)

        py_compile.compile(str(PROJECT_ROOT / "pages" / "dashboard.py"), doraise=True)

    def test_backup_validate_and_restore_roundtrip(self) -> None:
        task_repo.create_task("Original persistent task", priority="High", db_path=self.db_path)
        backup_dir = Path(self._tmpdir.name) / "backups"
        bk_path = db.backup_database(backup_dir=backup_dir, db_path=self.db_path)
        self.assertTrue(bk_path.exists())

        info = db.validate_sqlite_backup(bk_path)
        self.assertTrue(info["ok"])
        self.assertEqual(info["counts"]["tasks"], 1)

        # Reject invalid/corrupt backup file
        bad_file = Path(self._tmpdir.name) / "not_a_db.db"
        bad_file.write_text("corrupted data" * 20, encoding="utf-8")
        with self.assertRaises(ValueError):
            db.validate_sqlite_backup(bad_file)

        # Mutate DB, then restore and verify original state returns + safety backup created
        task_repo.create_task("Extra task after backup", priority="Low", db_path=self.db_path)
        self.assertEqual(len(task_repo.list_tasks(db_path=self.db_path)), 2)

        db.restore_database(bk_path, db_path=self.db_path)
        restored_tasks = task_repo.list_tasks(db_path=self.db_path)
        self.assertEqual(len(restored_tasks), 1)
        self.assertEqual(restored_tasks[0].description, "Original persistent task")
        safety_backups = list((self.db_path.parent / "backups").glob("pre_restore_safety_*.db"))
        self.assertEqual(len(safety_backups), 1)

    def test_reliability_failure_modes_and_persistence(self) -> None:
        # 1. Persistence across simulated restart
        created = task_repo.create_task("Restart persistence check", priority="Medium", db_path=self.db_path)
        db._READY_PATHS.clear()
        loaded = task_repo.get_task(created.id, db_path=self.db_path)
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.description, "Restart persistence check")

        # 2. Missing Gmail credentials / disconnected state handled gracefully
        missing_creds = Path(self._tmpdir.name) / "missing_creds.json"
        missing_tok = Path(self._tmpdir.name) / "missing_tok.json"
        with patch("services.gmail_service.get_credentials_path", return_value=missing_creds), patch(
            "services.gmail_service.get_token_path", return_value=missing_tok
        ):
            auth = gmail_service.get_auth_status(check_profile=False)
        self.assertFalse(auth.authorized)
        self.assertFalse(auth.credentials_present)

        # 3. LM Studio unavailable & cloud URL blocked
        health = ai_service.check_health(base_url="http://127.0.0.1:59999/v1", timeout=0.5)
        self.assertFalse(health.connected)
        with self.assertRaises(ai_service.AIServiceError):
            ai_service.validate_local_base_url("https://api.openai.com/v1")

        # 4. Invalid user input rejected cleanly
        with self.assertRaises(ValidationError):
            task_repo.create_task("   ", db_path=self.db_path)
        with self.assertRaises(ValueError):
            db.set_setting("   ", "val", db_path=self.db_path)

    def test_reminder_api_auth_validation_and_dedup(self) -> None:
        token = reminder_api.get_or_create_api_token(db_path=self.db_path)
        rem_repo.create_reminder(
            "Due now test",
            datetime.now() - timedelta(minutes=1),
            db_path=self.db_path,
        )

        health = reminder_api.health_check()
        self.assertEqual(health.status, "ok")

        with self.assertRaises(HTTPException) as ctx1:
            reminder_api.require_token(authorization=None, x_api_key=None)
        self.assertEqual(ctx1.exception.status_code, 401)

        with self.assertRaises(HTTPException) as ctx2:
            reminder_api.require_token(authorization="Bearer wrong", x_api_key=None)
        self.assertEqual(ctx2.exception.status_code, 401)

        verified_tok = reminder_api.require_token(authorization=f"Bearer {token}", x_api_key=None)
        r1 = reminder_api.get_due_reminders(verified_tok)
        self.assertEqual(r1.count, 1)

        # Duplicate prevention on second poll
        r2 = reminder_api.get_due_reminders(verified_tok)
        self.assertEqual(r2.count, 0)

        with self.assertRaises(HTTPException) as ctx3:
            reminder_api.acknowledge_reminder(999999, verified_tok)
        self.assertEqual(ctx3.exception.status_code, 404)

    def test_settings_ui_and_packaging_files_exist(self) -> None:
        for rel_py in ("app.py", "config.py", "pages/dashboard.py", "pages/inbox.py", "pages/tasks.py", "pages/reminders.py", "pages/settings.py"):
            py_compile.compile(str(PROJECT_ROOT / rel_py), doraise=True)

        required_files = (
            "launch_mailmate.bat",
            "start_reminder_api.bat",
            "requirements.txt",
            "README.md",
            "TROUBLESHOOTING.md",
            "BACKUP_AND_RESTORE.md",
            "TASKER_SETUP.md",
            "setup_private_firewall.ps1",
        )
        for rel in required_files:
            path = PROJECT_ROOT / rel
            self.assertTrue(path.exists(), f"Missing packaging file: {rel}")
            self.assertGreater(path.stat().st_size, 0, f"Empty packaging file: {rel}")


if __name__ == "__main__":
    unittest.main()
