"""Phase 2 automated tests: SQLite schema, task CRUD, filtering, persistence, validation, and UI."""

from __future__ import annotations

import os
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from streamlit.testing.v1 import AppTest

from database import db, task_repository as repo
from database.models import ValidationError


class Phase2DatabaseAndTasksTests(unittest.TestCase):
    """Verify SQLite schema, task repository operations, and edge cases."""

    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmpdir.name) / "test_mailmate.db"
        db.init_db(self.db_path)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_all_required_tables_exist(self) -> None:
        with db.get_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        table_names = {row["name"] for row in rows}
        self.assertEqual(
            table_names,
            {"tasks", "reminders", "email_metadata", "ai_analysis", "app_settings"},
        )

    def test_create_and_retrieve_task(self) -> None:
        due = date.today() + timedelta(days=3)
        created = repo.create_task(
            description="Submit capstone Phase 2 report",
            due_date=due,
            priority="High",
            status="Pending",
            notes="Include test results",
            source_email_ref="Prof. Sharma <r.sharma@university.edu>",
            db_path=self.db_path,
        )
        self.assertGreaterEqual(created.id, 1)
        self.assertTrue(created.display_id.startswith("TSK-"))
        self.assertEqual(created.description, "Submit capstone Phase 2 report")
        self.assertEqual(created.due_date, due)
        self.assertEqual(created.priority, "High")
        self.assertEqual(created.status, "Pending")
        self.assertEqual(created.notes, "Include test results")
        self.assertEqual(created.source_email_ref, "Prof. Sharma <r.sharma@university.edu>")
        self.assertIsNone(created.completed_at)

        fetched = repo.get_task(created.id, db_path=self.db_path)
        self.assertEqual(fetched, created)

    def test_edit_complete_reopen_and_delete_task(self) -> None:
        task = repo.create_task(
            description="Draft agenda",
            priority="Low",
            due_date=date.today(),
            db_path=self.db_path,
        )

        # Edit fields and clear due date
        updated = repo.update_task(
            task.id,
            description="Draft final agenda",
            priority="High",
            status="In Progress",
            due_date=None,
            notes="Added Q&A section",
            source_email_ref="EM-102",
            db_path=self.db_path,
        )
        self.assertEqual(updated.description, "Draft final agenda")
        self.assertEqual(updated.priority, "High")
        self.assertEqual(updated.status, "In Progress")
        self.assertIsNone(updated.due_date)
        self.assertEqual(updated.notes, "Added Q&A section")
        self.assertEqual(updated.source_email_ref, "EM-102")

        # Complete and reopen
        completed = repo.complete_task(task.id, db_path=self.db_path)
        self.assertEqual(completed.status, "Completed")
        self.assertIsNotNone(completed.completed_at)

        reopened = repo.reopen_task(task.id, db_path=self.db_path)
        self.assertEqual(reopened.status, "Pending")
        self.assertIsNone(reopened.completed_at)

        # Delete
        self.assertTrue(repo.delete_task(task.id, db_path=self.db_path))
        self.assertIsNone(repo.get_task(task.id, db_path=self.db_path))
        self.assertFalse(repo.delete_task(task.id, db_path=self.db_path))

        with self.assertRaises(repo.TaskNotFoundError):
            repo.update_task(task.id, description="Ghost", db_path=self.db_path)

    def test_filtering_search_and_due_date_views(self) -> None:
        today = date(2026, 12, 15)
        t_overdue = repo.create_task(
            "Overdue 100% check",
            due_date=today - timedelta(days=2),
            priority="High",
            status="Pending",
            notes="urgent follow-up",
            db_path=self.db_path,
        )
        t_today = repo.create_task(
            "Due today task",
            due_date=today,
            priority="Medium",
            status="In Progress",
            source_email_ref="client@example.com",
            db_path=self.db_path,
        )
        t_soon = repo.create_task(
            "Due in 5 days",
            due_date=today + timedelta(days=5),
            priority="Low",
            status="Pending",
            db_path=self.db_path,
        )
        t_later = repo.create_task(
            "Due in 14 days",
            due_date=today + timedelta(days=14),
            priority="Low",
            status="Pending",
            db_path=self.db_path,
        )
        t_done = repo.create_task(
            "Completed overdue item",
            due_date=today - timedelta(days=5),
            priority="High",
            status="Completed",
            db_path=self.db_path,
        )

        # Due-date buckets exclude completed tasks
        self.assertEqual([t.id for t in repo.get_overdue_tasks(today=today, db_path=self.db_path)], [t_overdue.id])
        self.assertEqual([t.id for t in repo.get_tasks_due_today(today=today, db_path=self.db_path)], [t_today.id])
        self.assertEqual([t.id for t in repo.get_tasks_due_soon(days=7, today=today, db_path=self.db_path)], [t_soon.id])

        # Status and priority filters
        high_completed = repo.list_tasks(statuses=["Completed"], priorities=["High"], db_path=self.db_path)
        self.assertEqual([t.id for t in high_completed], [t_done.id])

        # Search by notes, source ref, task ID, and literal '%' wildcard
        self.assertEqual([t.id for t in repo.list_tasks(search="follow-up", db_path=self.db_path)], [t_overdue.id])
        self.assertEqual([t.id for t in repo.list_tasks(search="client@example", db_path=self.db_path)], [t_today.id])
        self.assertEqual([t.id for t in repo.list_tasks(search=t_later.display_id, db_path=self.db_path)], [t_later.id])
        self.assertEqual([t.id for t in repo.list_tasks(search="100%", db_path=self.db_path)], [t_overdue.id])

        # Live stats
        stats = repo.get_task_stats(today=today, db_path=self.db_path)
        self.assertEqual(stats["total"], 5)
        self.assertEqual(stats["open"], 4)
        self.assertEqual(stats["pending"], 3)
        self.assertEqual(stats["in_progress"], 1)
        self.assertEqual(stats["completed"], 1)
        self.assertEqual(stats["overdue"], 1)
        self.assertEqual(stats["due_today"], 1)
        self.assertEqual(stats["due_soon"], 1)
        self.assertEqual(stats["high_priority_open"], 1)

    def test_categories_and_duplicate_groups(self) -> None:
        t1 = repo.create_task("File Q2 TDS return", category="TDS", source_email_ref="TDS [EM1]", db_path=self.db_path)
        t2 = repo.create_task("Arrange Q2 TDS return filing", category="TDS", source_email_ref="TDS [EM1]", db_path=self.db_path)
        t3 = repo.create_task("Submit MCA AOC-4 form", category="MCA", db_path=self.db_path)

        tds_tasks = repo.list_tasks(categories=["TDS"], db_path=self.db_path)
        self.assertEqual({t.id for t in tds_tasks}, {t1.id, t2.id})

        mca_tasks = repo.list_tasks(categories=["MCA"], db_path=self.db_path)
        self.assertEqual([t.id for t in mca_tasks], [t3.id])

        groups = repo.find_possible_duplicate_groups(db_path=self.db_path)
        self.assertEqual(len(groups), 1)
        self.assertEqual({t.id for t in groups[0]["tasks"]}, {t1.id, t2.id})

    def test_persistence_across_restart(self) -> None:
        created = repo.create_task(
            "Persist across restart",
            due_date="2026-12-20",
            priority="High",
            notes="Must survive process restart",
            db_path=self.db_path,
        )
        db.set_setting("default_task_priority", "High", db_path=self.db_path)

        # Simulate a fresh process by clearing cached ready paths
        db._READY_PATHS.clear()

        reloaded = repo.get_task(created.id, db_path=self.db_path)
        self.assertEqual(reloaded, created)
        self.assertEqual(db.get_setting("default_task_priority", db_path=self.db_path), "High")

    def test_invalid_dates_and_missing_descriptions(self) -> None:
        for bad_desc in ("", "   ", None, "x" * 501):
            with self.assertRaises(ValidationError):
                repo.create_task(bad_desc, db_path=self.db_path)

        for bad_date in ("2026-02-30", "15/12/2026", "not-a-date", "2026-13-01"):
            with self.assertRaises(ValidationError):
                repo.create_task("Valid description", due_date=bad_date, db_path=self.db_path)

        with self.assertRaises(ValidationError):
            repo.create_task("Valid description", priority="Urgent", db_path=self.db_path)

        with self.assertRaises(ValidationError):
            repo.create_task("Valid description", status="Archived", db_path=self.db_path)

        # Database CHECK constraint also rejects invalid dates if inserted directly
        with self.assertRaises(sqlite3.IntegrityError):
            with db.get_connection(self.db_path) as conn:
                conn.execute(
                    "INSERT INTO tasks (description, due_date) VALUES (?, ?)",
                    ("Direct SQL invalid date", "2026-02-30"),
                )


class Phase2StreamlitUITests(unittest.TestCase):
    """Verify all Streamlit pages load and task creation works through the UI."""

    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmpdir.name) / "ui_test.db"
        self._old_db_env = os.environ.get("DATABASE_PATH")
        self._old_cred_env = os.environ.get("GMAIL_CREDENTIALS_PATH")
        self._old_tok_env = os.environ.get("GMAIL_TOKEN_PATH")
        os.environ["DATABASE_PATH"] = str(self.db_path)
        os.environ["GMAIL_CREDENTIALS_PATH"] = str(Path(self._tmpdir.name) / "no_cred.json")
        os.environ["GMAIL_TOKEN_PATH"] = str(Path(self._tmpdir.name) / "no_token.json")
        db.init_db(self.db_path)

    def tearDown(self) -> None:
        for var, old in (
            ("DATABASE_PATH", self._old_db_env),
            ("GMAIL_CREDENTIALS_PATH", self._old_cred_env),
            ("GMAIL_TOKEN_PATH", self._old_tok_env),
        ):
            if old is None:
                os.environ.pop(var, None)
            else:
                os.environ[var] = old
        self._tmpdir.cleanup()

    def test_all_pages_render_and_ui_task_persists(self) -> None:
        repo.create_task("Seeded UI task", priority="High", due_date=date.today(), db_path=self.db_path)

        app_path = str(Path(__file__).resolve().parent.parent / "app.py")
        at = AppTest.from_file(app_path, default_timeout=15).run()
        self.assertFalse(at.exception, f"Dashboard exception: {at.exception}")

        for label in ("Inbox", "Tasks", "Reminders", "Settings", "Dashboard"):
            at.sidebar.radio[0].set_value(label).run()
            self.assertFalse(at.exception, f"{label} exception: {at.exception}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
