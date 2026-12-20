"""Phase 4 automated tests: mocked Gmail OAuth, message parsing, search, pagination, and threads."""

from __future__ import annotations

import base64
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

from database import db
from services import gmail_service as gs


def _b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii")


def _make_raw_message(
    msg_id: str,
    thread_id: str,
    *,
    sender: str = "Prof. Sharma <r.sharma@university.edu>",
    recipients: str = "manasvi@gmail.com",
    subject: str = "Milestone Review",
    date_hdr: str = "Tue, 15 Dec 2026 10:30:00 +0530",
    body_text: str | None = "Please confirm attendance.",
    body_html: str | None = None,
    labels: list[str] | None = None,
) -> dict:
    parts = []
    if body_text is not None:
        parts.append({"mimeType": "text/plain", "body": {"data": _b64(body_text)}})
    if body_html is not None:
        parts.append({"mimeType": "text/html", "body": {"data": _b64(body_html)}})
    return {
        "id": msg_id,
        "threadId": thread_id,
        "labelIds": labels or ["INBOX", "UNREAD", "IMPORTANT"],
        "snippet": "Snippet fallback",
        "payload": {
            "headers": [
                {"name": "From", "value": sender},
                {"name": "To", "value": recipients},
                {"name": "Subject", "value": subject},
                {"name": "Date", "value": date_hdr},
            ],
            "mimeType": "multipart/alternative",
            "parts": parts,
        },
    }


class Phase4MockedGmailTests(unittest.TestCase):
    """Verify Gmail service behaviour using mocked Gmail API responses."""

    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmpdir.name)
        self.db_path = self.tmp / "gmail_test.db"
        db.init_db(self.db_path)

        self._old_cred = os.environ.get("GMAIL_CREDENTIALS_PATH")
        self._old_tok = os.environ.get("GMAIL_TOKEN_PATH")
        os.environ["GMAIL_CREDENTIALS_PATH"] = str(self.tmp / "missing_credentials.json")
        os.environ["GMAIL_TOKEN_PATH"] = str(self.tmp / "missing_token.json")

    def tearDown(self) -> None:
        if self._old_cred is None:
            os.environ.pop("GMAIL_CREDENTIALS_PATH", None)
        else:
            os.environ["GMAIL_CREDENTIALS_PATH"] = self._old_cred
        if self._old_tok is None:
            os.environ.pop("GMAIL_TOKEN_PATH", None)
        else:
            os.environ["GMAIL_TOKEN_PATH"] = self._old_tok
        self._tmpdir.cleanup()

    def test_readonly_scope_only(self) -> None:
        self.assertEqual(gs.GMAIL_SCOPES, ["https://www.googleapis.com/auth/gmail.readonly"])

    def test_missing_credentials_handling(self) -> None:
        status = gs.get_auth_status()
        self.assertFalse(status.credentials_present)
        self.assertFalse(status.authorized)
        with self.assertRaises(gs.GmailServiceError):
            gs.authorize_gmail()

    def test_parse_plain_and_html_messages(self) -> None:
        plain_msg = gs.parse_gmail_message(
            _make_raw_message("m1", "t1", labels=["INBOX", "UNREAD", "STARRED"])
        )
        self.assertEqual(plain_msg.id, "m1")
        self.assertEqual(plain_msg.sender, "Prof. Sharma <r.sharma@university.edu>")
        self.assertEqual(plain_msg.recipients, "manasvi@gmail.com")
        self.assertEqual(plain_msg.subject, "Milestone Review")
        self.assertEqual(plain_msg.body, "Please confirm attendance.")
        self.assertTrue(plain_msg.is_unread)
        self.assertTrue(plain_msg.is_starred)
        self.assertFalse(plain_msg.is_important)

        html_only = gs.parse_gmail_message(
            _make_raw_message(
                "m2",
                "t2",
                body_text=None,
                body_html="<html><body><p>Hello <b>World</b></p><script>bad()</script></body></html>",
                labels=["INBOX", "IMPORTANT"],
            )
        )
        self.assertEqual(html_only.body, "Hello World")
        self.assertFalse(html_only.is_unread)
        self.assertTrue(html_only.is_important)

    def test_build_search_query(self) -> None:
        q = gs.build_search_query(
            sender="alice@example.com",
            subject="Invoice",
            keyword="GST",
            after_date=date(2026, 12, 1),
            before_date=date(2026, 12, 15),
            unread_only=True,
            starred_only=True,
            important_only=True,
        )
        self.assertIn("from:(alice@example.com)", q)
        self.assertIn("subject:(Invoice)", q)
        self.assertIn("GST", q)
        self.assertIn("after:2026/12/01", q)
        self.assertIn("before:2026/12/16", q)
        self.assertIn("is:unread", q)
        self.assertIn("is:starred", q)
        self.assertIn("is:important", q)

    def test_list_messages_pagination_and_cache(self) -> None:
        raw_1 = _make_raw_message("msg_1", "thr_1", subject="First Email")
        raw_2 = _make_raw_message("msg_2", "thr_2", subject="Second Email")

        mock_svc = MagicMock()
        mock_svc.users().messages().list().execute.return_value = {
            "messages": [{"id": "msg_1"}, {"id": "msg_2"}],
            "nextPageToken": "TOKEN_PAGE_2",
            "resultSizeEstimate": 120,
        }
        mock_svc.users().messages().get.side_effect = [
            MagicMock(execute=MagicMock(return_value=raw_1)),
            MagicMock(execute=MagicMock(return_value=raw_2)),
        ]

        page = gs.list_messages(max_results=50, service=mock_svc, db_path=self.db_path)
        self.assertEqual(len(page.messages), 2)
        self.assertEqual(page.next_page_token, "TOKEN_PAGE_2")
        self.assertEqual(page.result_size_estimate, 120)

        # Verify metadata was cached in SQLite email_metadata table
        with db.get_connection(self.db_path) as conn:
            count = conn.execute("SELECT COUNT(*) FROM email_metadata").fetchone()[0]
        self.assertEqual(count, 2)

    def test_get_thread(self) -> None:
        raw_1 = _make_raw_message("m1", "thr_99", subject="Thread Start", body_text="First message")
        raw_2 = _make_raw_message("m2", "thr_99", subject="Re: Thread Start", body_text="Second reply")
        mock_svc = MagicMock()
        mock_svc.users().threads().get().execute.return_value = {"id": "thr_99", "messages": [raw_1, raw_2]}

        msgs = gs.get_thread("thr_99", service=mock_svc)
        self.assertEqual(len(msgs), 2)
        self.assertEqual([m.body for m in msgs], ["First message", "Second reply"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
