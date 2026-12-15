"""Masking, the AI note (with the network mocked) and the exported files."""
import io
import json
from decimal import Decimal as D
from unittest.mock import Mock, patch

import openpyxl
import pytest
import requests
from docx import Document

from pfwage import note as notes
from pfwage.exports import _safe, docx_bytes, excel_bytes
from pfwage.privacy import Pseudonymiser


class TestMasking:
    def setup_method(self):
        self.p = Pseudonymiser()
        self.p.add_terms(["Raka Joshi", "Punam JJkai"], "PERSON")

    def test_users_own_example_names_become_person_1_and_2(self):
        out = self.p.mask("Paid to Raka Joshi and Ms. Punam JJkai")
        assert out == "Paid to PERSON_1 and Ms. PERSON_2"

    def test_same_person_always_gets_the_same_token_in_any_case_or_spacing(self):
        out = self.p.mask("RAKA  JOSHI, raka joshi, Raka Joshi")
        assert out.count("PERSON_1") == 3 and "PERSON_2" not in out

    def test_whole_words_only(self):
        assert self.p.mask("Rakajoshi traders") == "Rakajoshi traders"

    @pytest.mark.parametrize(
        "text,token",
        [
            ("PAN AAAPZ0020A", "PAN_1"),
            ("call 9000000020", "PHONE_1"),
            ("call +91 9876543210", "PHONE_1"),
            ("mail ayesha.khan@example.com", "EMAIL_1"),
            ("UPI raka@okaxis", "UPI_1"),
            ("Aadhaar 2345 6789 0123", "AADHAAR_1"),
            ("UAN 100999000001", "UAN_1"),
            ("IFSC SBIN0001234", "IFSC_1"),
            ("GSTIN 27AAAPZ0020A1Z5", "GSTIN_1"),
        ],
    )
    def test_indian_identifiers(self, text, token):
        assert token in self.p.mask(text)

    def test_gstin_is_masked_whole_so_the_pan_inside_cannot_leak(self):
        out = self.p.mask("GSTIN 27AAAPZ0020A1Z5")
        assert "AAAPZ0020A" not in out and "PAN_" not in out

    def test_account_number_after_a_c_only(self):
        out = self.p.mask("A/c No. 123456789012 and invoice 123456789")
        assert "ACCOUNT_1" in out and "123456789012" not in out and "invoice 123456789" in out

    def test_round_trip_restores_real_values(self):
        masked = self.p.mask("Raka Joshi (PAN AAAPZ0001A) reports to Punam JJkai")
        restored, problems = self.p.restore(f"Ask {masked.split()[0]} to confirm. PERSON_2 approves.")
        assert restored == "Ask Raka Joshi to confirm. Punam JJkai approves." and not problems

    def test_invented_and_reworded_placeholders_are_flagged(self):
        self.p.mask("Raka Joshi")
        restored, problems = self.p.restore("PERSON_1 and PERSON_7 met Person 1")
        assert "Raka Joshi" in restored and "PERSON_7" in restored
        assert any("PERSON_7" in p for p in problems) and any("reworded" in p for p in problems)

    def test_leak_check_catches_unmasked_names_and_ids(self):
        assert self.p.leaks("note about Raka Joshi")
        assert self.p.leaks("pan AAAPZ0001A")
        assert self.p.leaks("All figures are aggregate") == []

    def test_user_tags_apply_everywhere_and_ignore_short_or_duplicate_text(self):
        self.p.add_terms(["Andheri East", "ab", ""], "ADDRESS")
        self.p.add_terms(["Andheri East"], "ADDRESS")
        out = self.p.mask("Office at Andheri East; ANDHERI EAST branch")
        assert out.count("ADDRESS_1") == 2
        assert len([t for t in self.p._terms if t[1] == "ADDRESS"]) == 1

    def test_placeholder_table_is_local_view(self):
        self.p.mask("Raka Joshi")
        assert self.p.table == [{"Placeholder": "PERSON_1", "Real value": "Raka Joshi"}]

    def test_empty_text(self):
        assert self.p.mask("") == ""


class TestNote:
    def test_ai_payload_has_only_aggregates_and_no_names(self, oct_analysis, oct_register):
        p = Pseudonymiser()
        p.add_terms([r.name for r in oct_register.records])
        messages = notes.build_messages(oct_analysis.summary, p.mask("Raka Joshi in HR is the contact"))
        body = messages[1]["content"]
        payload = json.loads(body)
        assert set(payload) == {"figures", "reviewer_context"}
        assert "PERSON_1" in payload["reviewer_context"]
        for r in oct_register.records:
            assert r.name not in body and r.emp_id not in body
        assert p.leaks(body) == []
        assert "Keep every placeholder" in messages[0]["content"]

    def test_template_note_mentions_split_month_and_key_numbers(self, sep_analysis):
        text = json.dumps(notes.template_note(sep_analysis.summary))
        assert "1-16 Sep 2026" in text and "past service cost" in text

    @pytest.mark.parametrize("value,expected", [
        (D("1234567.8"), "Rs 12,34,567.80"), (D("999"), "Rs 999.00"), (D("-1500"), "-Rs 1,500.00"),
        (D("100000"), "Rs 1,00,000.00"),
    ])
    def test_indian_number_format(self, value, expected):
        assert notes.inr(value) == expected

    @pytest.mark.parametrize("url,local", [
        ("http://localhost:1234/v1", True), ("http://127.0.0.1:11434/v1", True),
        ("https://api.openai.com/v1", False), ("https://notanip/v1", False),
    ])
    def test_local_endpoint_detection(self, url, local):
        assert notes.is_local_endpoint(url) is local

    @pytest.mark.parametrize("url", ["http://api.example.com/v1", "ftp://x", "localhost:1234"])
    def test_insecure_or_bad_endpoints_refused(self, url):
        with pytest.raises(notes.AIError):
            notes.check_endpoint(url)

    def test_cloud_needs_key_and_model(self):
        with pytest.raises(notes.AIError, match="API key"):
            notes.call_chat("https://api.openai.com/v1", "", "m", [])
        with pytest.raises(notes.AIError, match="model"):
            notes.call_chat("https://api.openai.com/v1", "k", "", [])

    @patch("pfwage.note.requests.post")
    def test_successful_call_sends_bearer_key_and_returns_text(self, post):
        post.return_value = Mock(status_code=200, json=lambda: {"choices": [{"message": {"content": " ## Summary\nok "}}]})
        out = notes.call_chat("https://api.openai.com/v1", "secret-key", "gpt-x", [{"role": "user", "content": "hi"}])
        assert out == "## Summary\nok"
        args, kwargs = post.call_args
        assert args[0] == "https://api.openai.com/v1/chat/completions"
        assert kwargs["headers"]["Authorization"] == "Bearer secret-key"
        assert kwargs["timeout"] == 90

    @patch("pfwage.note.requests.get")
    def test_partly_starred_key_echoed_by_provider_is_hidden(self, get):
        get.return_value = Mock(status_code=401, json=lambda: {"error": {
            "message": "Incorrect API key provided: AQ.Ab8RN****************E-1w. You can find your API key at x."}})
        with pytest.raises(notes.AIError) as exc:
            notes.list_models("https://api.openai.com/v1", "AQ.Ab8RNsomethingE-1w")
        assert "Ab8RN" not in str(exc.value) and "E-1w" not in str(exc.value) and "[key hidden]" in str(exc.value)

    @pytest.mark.parametrize("url,key,warn", [
        ("https://api.openai.com/v1", "AQ.Ab8RNxyz", "Google Gemini"),
        ("https://api.openai.com/v1", "AIzaSyXYZ", "Google Gemini"),
        ("https://api.openai.com/v1", "sk-proj-abc", None),
        ("https://generativelanguage.googleapis.com/v1beta/openai", "sk-abc", "OpenAI"),
        ("https://generativelanguage.googleapis.com/v1beta/openai", "AQ.Ab8RNxyz", None),
        ("http://localhost:1234/v1", "anything", None),
        ("https://api.openai.com/v1", "", None),
    ])
    def test_key_under_the_wrong_provider_is_flagged(self, url, key, warn):
        message = notes.key_mismatch_warning(url, key)
        assert (message is None) if warn is None else (warn in message)

    @patch("pfwage.note.requests.post")
    def test_key_pasted_with_spaces_is_trimmed(self, post):
        post.return_value = Mock(status_code=200, json=lambda: {"choices": [{"message": {"content": "x"}}]})
        notes.call_chat("https://api.openai.com/v1", "  secret-key\n", "m", [])
        assert post.call_args.kwargs["headers"]["Authorization"] == "Bearer secret-key"
        with pytest.raises(notes.AIError, match="API key"):
            notes.call_chat("https://api.openai.com/v1", "   ", "m", [])

    @patch("pfwage.note.requests.post")
    def test_local_model_needs_no_key(self, post):
        post.return_value = Mock(status_code=200, json=lambda: {"choices": [{"message": {"content": "x"}}]})
        notes.call_chat("http://localhost:1234/v1", "", "local-model", [])
        assert "Authorization" not in post.call_args.kwargs["headers"]

    @patch("pfwage.note.requests.post")
    def test_errors_never_echo_the_key(self, post):
        post.return_value = Mock(status_code=401)
        with pytest.raises(notes.AIError) as exc:
            notes.call_chat("https://api.openai.com/v1", "secret-key", "m", [])
        assert "401" in str(exc.value) and "secret-key" not in str(exc.value)
        post.side_effect = requests.ConnectionError("boom secret-key")
        with pytest.raises(notes.AIError) as exc:
            notes.call_chat("https://api.openai.com/v1", "secret-key", "m", [])
        assert "secret-key" not in str(exc.value)
        post.side_effect = None
        post.return_value = Mock(status_code=200, json=lambda: {"unexpected": True})
        with pytest.raises(notes.AIError, match="unexpected format"):
            notes.call_chat("https://api.openai.com/v1", "k", "m", [])

    @patch("pfwage.note.requests.get")
    def test_list_models_returns_chat_models_only(self, get):
        get.return_value = Mock(status_code=200, json=lambda: {"data": [
            {"id": "models/gemini-3.8-flash"}, {"id": "models/gemini-embedding-001"},
            {"id": "models/gemini-2.5-pro"}, {"id": "models/imagen-4"}]})
        models = notes.list_models("https://generativelanguage.googleapis.com/v1beta/openai", "k")
        assert models == ["gemini-2.5-pro", "gemini-3.8-flash"]
        assert get.call_args.args[0].endswith("/openai/models")
        assert get.call_args.kwargs["headers"]["Authorization"] == "Bearer k"

    @patch("pfwage.note.requests.get")
    def test_list_models_errors(self, get):
        with pytest.raises(notes.AIError, match="API key first"):
            notes.list_models("https://api.openai.com/v1", "")
        get.return_value = Mock(status_code=403, json=lambda: {"error": {"message": "API not enabled"}})
        with pytest.raises(notes.AIError, match="API not enabled"):
            notes.list_models("https://api.openai.com/v1", "k")
        get.return_value = Mock(status_code=200, json=lambda: {"data": [{"id": "text-embedding-3"}]})
        with pytest.raises(notes.AIError, match="No chat models"):
            notes.list_models("https://api.openai.com/v1", "k")
        get.return_value = Mock(status_code=200, json=lambda: {"unexpected": 1})
        with pytest.raises(notes.AIError, match="unexpected format"):
            notes.list_models("https://api.openai.com/v1", "k")
        get.side_effect = requests.ConnectionError("down")
        with pytest.raises(notes.AIError, match="Could not reach"):
            notes.list_models("http://localhost:1234/v1", "")

    @patch("pfwage.note.requests.post")
    def test_400_shows_the_providers_reason_and_a_hint_but_never_the_key(self, post):
        post.return_value = Mock(status_code=400, json=lambda: [{"error": {
            "message": "models/Flash is not found for API version v1beta. key=secret-key"}}])
        with pytest.raises(notes.AIError) as exc:
            notes.call_chat("https://generativelanguage.googleapis.com/v1beta/openai", "secret-key", "Flash", [])
        text = str(exc.value)
        assert "status 400" in text and "models/Flash is not found" in text and "Find available models" in text
        assert "secret-key" not in text and "[key hidden]" in text

    @pytest.mark.parametrize("message,hint", [
        ("You exceeded your current quota. * Quota exceeded for metric: generativelanguage.googleapis.com/"
         "generate_content_free_tier_requests, limit: 0, model: gemini-3.8-flash Please retry in 37.2s.",
         "no free allowance for the model 'gemini-3.8-flash'. Waiting will not help"),
        ("You exceeded your current quota. * Quota exceeded for metric: free_tier_requests, limit: 10, "
         "model: gemini-2.5-flash Please retry in 37.2s.", "Try again in about 37 seconds"),
        ("You exceeded your current quota.", "Wait a minute"),
    ])
    @patch("pfwage.note.requests.post")
    def test_quota_messages_say_whether_waiting_helps(self, post, message, hint):
        post.return_value = Mock(status_code=429, json=lambda: {"error": {"message": message}})
        with pytest.raises(notes.AIError, match=hint):
            notes.call_chat("https://generativelanguage.googleapis.com/v1beta/openai", "k", "m", [])

    @pytest.mark.parametrize("status,hint", [(429, "quota"), (503, "try again"), (401, "not accepted")])
    @patch("pfwage.note.requests.post")
    def test_status_hints(self, post, status, hint):
        def bad_json():
            raise ValueError("not json")
        post.return_value = Mock(status_code=status, json=bad_json, text="<html>oops</html>")
        with pytest.raises(notes.AIError, match=hint) as exc:
            notes.call_chat("https://api.openai.com/v1", "k", "m", [])
        assert "oops" in str(exc.value)

    def test_parse_sections(self):
        sections = notes.parse_sections("intro line\n## Summary\nText\n* point\n## Next\n- do it")
        assert sections == [("Draft", ["intro line"]), ("Summary", ["Text", "- point"]), ("Next", ["- do it"])]


class TestExports:
    def test_excel_has_all_sheets_and_numbers(self, sep_analysis):
        data = excel_bytes(sep_analysis, notes.template_note(sep_analysis.summary))
        book = openpyxl.load_workbook(io.BytesIO(data))
        assert {"Summary", "Employees", "ECR_Prep_NOT_UPLOAD", "Flags_Explained", "Component_Treatment",
                "Rules_and_Sources", "Management_Note", "Read_Me"} <= set(book.sheetnames)
        employees = book["Employees"]
        header = [c.value for c in employees[1]]
        assert {"Code_Wages_s2_88", "EPF_Wage_Period_1", "EPF_Wage_Period_2", "Flags"} <= set(header)
        assert employees.max_row == 21

    def test_formula_injection_is_neutralised(self):
        assert _safe("=HYPERLINK(\"http://x\")") == "'=HYPERLINK(\"http://x\")"
        assert _safe("@SUM(A1)") == "'@SUM(A1)"
        assert _safe("- bullet text") == "- bullet text"
        assert _safe(42) == 42

    def test_injected_name_is_stored_as_text(self, oct_register):
        from dataclasses import replace
        from datetime import date

        from conftest import DEFAULT_MAP
        from pfwage.engine import Settings, analyse

        evil = replace(oct_register.records[0], name="=cmd|' /C calc'!A0")
        a = analyse([evil], Settings(date(2026, 10, 1), date(2026, 12, 31), DEFAULT_MAP))
        sheet = openpyxl.load_workbook(io.BytesIO(excel_bytes(a)))["Employees"]
        name_col = [c.value for c in sheet[1]].index("Employee_Name")
        cell = sheet.cell(row=2, column=name_col + 1)
        assert cell.data_type == "s" and cell.value.startswith("'=")

    def test_word_note(self, oct_analysis):
        data = docx_bytes(notes.template_note(oct_analysis.summary), oct_analysis.summary, "Prepared from template")
        doc = Document(io.BytesIO(data))
        text = "\n".join(p.text for p in doc.paragraphs)
        assert "Key findings" in text and "not a legal opinion" in text
        assert doc.tables[0].rows[1].cells[0].text == "Employees reviewed"
