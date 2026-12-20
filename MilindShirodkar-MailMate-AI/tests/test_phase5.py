"""Phase 5 automated tests: caching, duplicate detection, no invented dates, and 6 email scenarios."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from database import analysis_repository as analysis_repo
from database import db, task_repository as task_repo
from services import ai_service as ai


SAMPLE_SCENARIO_EMAILS = {
    "client_query": {
        "id": "S5-CLIENT",
        "sender": "Ananya Verma <ananya@designstudio.in>",
        "subject": "Client portal navigation feedback",
        "received": "2026-12-16 09:00",
        "body": "Hi, can you confirm whether we can keep the sidebar collapsed on mobile and send your sign-off by 2026-12-19?",
    },
    "tax_email": {
        "id": "S5-TAX",
        "sender": "CA Mehta <tax@mehtaca.in>",
        "subject": "Q3 GSTR-3B Challan Approval",
        "received": "2026-12-16 09:10",
        "body": "Taxable value is INR 48,500 and net GST payable is INR 6,600. Please approve the challan before 2026-12-20.",
    },
    "bank_email": {
        "id": "S5-BANK",
        "sender": "HDFC Alerts <alerts@hdfcbank.example>",
        "subject": "NEFT Credit Alert: INR 25,000",
        "received": "2026-12-16 09:20",
        "body": "Your account ending 4821 was credited with INR 25,000.00 via NEFT Ref 998123. This is an automated alert; no reply needed.",
    },
    "meeting_request": {
        "id": "S5-MEET",
        "sender": "Prof. R. Sharma <r.sharma@university.edu>",
        "subject": "Capstone Review Meeting",
        "received": "2026-12-16 09:30",
        "body": "Let's meet on 2026-12-18 at 4:00 PM in Lab 204 to review Phase 5. Please confirm your availability.",
    },
    "ambiguous_deadline": {
        "id": "S5-AMBIG",
        "sender": "Operations <ops@vendor.example>",
        "subject": "Updated onboarding documents",
        "received": "2026-12-16 09:40",
        "body": "Please share your updated KYC documents sometime next week or as soon as possible. No exact date is fixed yet.",
    },
}

LONG_THREAD = [
    {
        "id": "TH-1",
        "sender": "Vendor <billing@vendor.example>",
        "subject": "Annual Maintenance Contract",
        "received": "2026-12-10 10:00",
        "body": "Quote is INR 15,000. Please submit signed PO by 2026-12-18. Will you need on-site support?",
    },
    {
        "id": "TH-2",
        "sender": "Manasvi <camilind.audit@gmail.com>",
        "subject": "Re: Annual Maintenance Contract",
        "received": "2026-12-12 14:00",
        "body": "We only need remote support. Can you revise the quote accordingly?",
    },
    {
        "id": "TH-3",
        "sender": "Vendor <billing@vendor.example>",
        "subject": "Re: Annual Maintenance Contract",
        "received": "2026-12-15 16:30",
        "body": "Agreed — revised quote for remote support is INR 12,000, and the new PO deadline is extended to 2026-12-24. Please confirm GSTIN before we issue the invoice.",
    },
]


class Phase5CachingAndDedupTests(unittest.TestCase):
    """Verify SQLite analysis caching, duplicate detection, and strict due-date rules."""

    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmpdir.name) / "phase5.db"
        db.init_db(self.db_path)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_analysis_cache_hit_and_invalidation(self) -> None:
        email = dict(SAMPLE_SCENARIO_EMAILS["client_query"])
        fake_json = json.dumps(
            {
                "classification": "Response required",
                "secondary_categories": ["Business / Professional"],
                "classification_reason": "Client asks for sign-off.",
                "summary": "Client requests mobile sidebar confirmation and sign-off.",
                "priority": "High",
                "response_requirement": "Yes, confirm mobile layout.",
                "important_dates": ["2026-12-19"],
                "action_items": ["Send sign-off to Ananya"],
                "suggested_next_step": "Review wireframes and reply.",
            }
        )

        with patch("services.ai_service._chat_completion", return_value=(fake_json, "mock-gemma", 0.5)) as mock_llm:
            first = ai.analyze_email(email, db_path=self.db_path)
            self.assertFalse(first.from_cache)
            self.assertEqual(mock_llm.call_count, 1)

            # Repeat call with unchanged email hits SQLite cache without calling LLM
            second = ai.analyze_email(email, db_path=self.db_path)
            self.assertTrue(second.from_cache)
            self.assertEqual(second.classification, "Response required")
            self.assertEqual(mock_llm.call_count, 1)

            # Changing email content invalidates cache
            email["body"] += " Updated note."
            third = ai.analyze_email(email, db_path=self.db_path)
            self.assertFalse(third.from_cache)
            self.assertEqual(mock_llm.call_count, 2)

            # force_refresh=True bypasses cache
            fourth = ai.analyze_email(email, force_refresh=True, db_path=self.db_path)
            self.assertFalse(fourth.from_cache)
            self.assertEqual(mock_llm.call_count, 3)

    def test_task_extraction_never_invents_dates_and_detects_duplicates(self) -> None:
        email_copy_1 = dict(SAMPLE_SCENARIO_EMAILS["ambiguous_deadline"])
        fake_tasks = json.dumps(
            {
                "tasks": [
                    {
                        "description": "Share updated KYC documents",
                        "due_date": "next week",  # ambiguous string MUST become None
                        "due_date_note": "Ambiguous: sometime next week",
                        "priority": "Medium",
                        "notes": "Requested by Operations",
                    }
                ]
            }
        )

        with patch("services.ai_service._chat_completion", return_value=(fake_tasks, "mock-gemma", 0.4)):
            res = ai.extract_tasks_from_email(email_copy_1, db_path=self.db_path)

        # Must not auto-save into tasks table
        self.assertEqual(task_repo.get_task_stats(db_path=self.db_path)["total"], 0)
        self.assertEqual(len(res.tasks), 1)
        self.assertIsNone(res.tasks[0].due_date)
        self.assertIn("next week", res.tasks[0].due_date_note)

        # User confirms and saves task
        cand = res.tasks[0]
        saved = task_repo.create_task(
            description=cand.description,
            due_date=cand.due_date,
            priority=cand.priority,
            notes=cand.notes,
            source_email_ref=cand.source_email_ref,
            db_path=self.db_path,
        )
        self.assertEqual(saved.id, 1)

        # Same email arrives a second time with a NEW Gmail message ID -> duplicate detected even if reworded
        email_copy_2 = dict(email_copy_1)
        email_copy_2["id"] = "S5-AMBIG-COPY-2"
        dupes = analysis_repo.find_duplicate_tasks("Reworded KYC task", email_copy_2, db_path=self.db_path)
        self.assertEqual(len(dupes), 1)
        self.assertEqual(dupes[0].id, saved.id)

        # Re-extracting the same email ID also detects the existing task
        dupes_same_id = analysis_repo.find_duplicate_tasks("Different wording", email_copy_1, db_path=self.db_path)
        self.assertEqual(len(dupes_same_id), 1)
        self.assertEqual(dupes_same_id[0].id, saved.id)

    def test_parses_explicit_natural_language_dates(self) -> None:
        self.assertEqual(ai._strict_parse_date("17 December 2026"), date(2026, 12, 17))
        self.assertEqual(ai._strict_parse_date("17th Dec 2026"), date(2026, 12, 17))
        self.assertEqual(ai._strict_parse_date("Explicit: by 17 December 2026"), date(2026, 12, 17))
        self.assertIsNone(ai._strict_parse_date("next week"))
        self.assertIsNone(ai._strict_parse_date("30 February 2026"))


class Phase5LiveGemmaScenariosTests(unittest.TestCase):
    """Live LM Studio verification across all 6 required Phase 5 email scenarios."""

    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmpdir.name) / "phase5_live.db"
        db.init_db(self.db_path)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_six_live_scenarios(self) -> None:
        health = ai.check_health("http://127.0.0.1:1234/v1")
        if not health.connected:
            self.skipTest(f"LM Studio not running: {health.error}")

        # 1-4: Client query, Tax, Bank, Meeting request
        for key in ("client_query", "tax_email", "bank_email", "meeting_request"):
            email = SAMPLE_SCENARIO_EMAILS[key]
            res = ai.analyze_email(email, base_url="http://127.0.0.1:1234/v1", timeout=150.0, db_path=self.db_path)
            self.assertIn(res.classification, ai.CLASSIFICATION_CATEGORIES)
            self.assertTrue(res.summary)
            self.assertTrue(res.suggested_next_step)
            print(f"\n[{key}] {res.classification} | {res.priority} | {res.elapsed_seconds}s | next={res.suggested_next_step}")

        # 5: Long email thread with changed amount (15,000 -> 12,000) and deadline (18 Dec -> 24 Dec)
        conv = ai.analyze_conversation(
            LONG_THREAD[-1],
            thread_messages=LONG_THREAD,
            user_email="camilind.audit@gmail.com",
            base_url="http://127.0.0.1:1234/v1",
            timeout=150.0,
            db_path=self.db_path,
        )
        self.assertTrue(conv.complete_discussion)
        self.assertGreater(len(conv.changes_in_deadlines_or_amounts), 0)
        print(f"\n[long_thread] changes={conv.changes_in_deadlines_or_amounts} | pending={conv.pending_commitments}")

        # 6: Ambiguous deadline -> due_date MUST remain None
        ambig = ai.extract_tasks_from_email(
            SAMPLE_SCENARIO_EMAILS["ambiguous_deadline"],
            base_url="http://127.0.0.1:1234/v1",
            timeout=150.0,
            db_path=self.db_path,
        )
        for task in ambig.tasks:
            self.assertIsNone(task.due_date, f"Invented due date {task.due_date} for ambiguous email!")
        print(f"\n[ambiguous_deadline] extracted={len(ambig.tasks)} task(s), all due_date=None")


if __name__ == "__main__":
    unittest.main(verbosity=2)
