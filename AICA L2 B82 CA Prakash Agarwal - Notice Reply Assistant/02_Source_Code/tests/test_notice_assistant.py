"""Automated tests for the Notice Reply Assistant.  Run:  python -m pytest -v"""

import io
import json
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from notice_assistant import drafter, llm  # noqa: E402
from notice_assistant.deadlines import add_months, add_working_days, compute_deadline  # noqa: E402
from notice_assistant.drafter import EngineSettings, Position  # noqa: E402
from notice_assistant.exporter import markdown_to_docx  # noqa: E402
from notice_assistant.extractor import extract_facts, format_inr, read_notice  # noqa: E402
from notice_assistant.redactor import MaskBook, redact  # noqa: E402
from notice_assistant.rules import identify_notice, load_rules  # noqa: E402

SAMPLES = ROOT / "sample_data"
TODAY = date(2026, 12, 19)


def load(name):
    text = (SAMPLES / name).read_text(encoding="utf-8")
    facts = extract_facts(text)
    rule = identify_notice(text, facts.law)
    return text, facts, rule


ASMT = "01_GST_ASMT10_Scrutiny_DUMMY.txt"
DRC = "02_GST_DRC01C_ITC_Mismatch_DUMMY.txt"
ITN = "03_IT_143_1a_Adjustment_DUMMY.txt"


# ---------------------------------------------------------------- TC-01 to TC-03: extraction


def test_tc01_asmt10_extraction():
    _, f, rule = load(ASMT)
    assert f.law == "GST"
    assert rule["id"] == "GST_ASMT10"
    assert f.gstins[0] == "19ABCPD1234E1Z5"
    assert f.din == "20261210WB000000457A"
    assert f.reference_no == "ASMT10/EXM/2026-27/0457"
    assert f.notice_date == date(2026, 12, 10)
    assert f.stated_due_date == date(2027, 1, 9)
    assert f.financial_years == ["2023-24"]
    assert "61" in f.sections and "16(2)(aa)" in f.sections
    assert len(f.candidate_issues) == 4


def test_tc02_drc01c_extraction():
    _, f, rule = load(DRC)
    assert rule["id"] == "GST_DRC01C"  # must not be confused with DRC-01
    assert f.notice_date == date(2026, 12, 15)
    assert f.stated_days == 7
    assert f.largest_amount == 248600.0


def test_tc03_income_tax_extraction():
    _, f, rule = load(ITN)
    assert f.law == "Income Tax"
    assert rule["id"] == "IT_143_1_A"
    assert f.pans == ["ABCPS1234K"]
    assert f.assessment_years == ["2025-26"]
    assert f.din == "CPC/2526/G22/1234567890"
    assert f.notice_date == date(2026, 12, 5)


# ---------------------------------------------------------------- TC-04 to TC-07: deadlines


def test_tc04_deadline_from_stated_date():
    _, f, rule = load(ASMT)
    d = compute_deadline(f, rule, today=TODAY)
    assert d.due_date == date(2027, 1, 9)
    assert d.basis == "Date stated in the notice"
    assert d.days_left == 21 and d.status == "OK"


def test_tc05_deadline_from_stated_days_is_critical():
    _, f, rule = load(DRC)
    d = compute_deadline(f, rule, today=TODAY)
    assert d.due_date == date(2026, 12, 22)
    assert d.status == "CRITICAL"


def test_tc06_statutory_period_used_when_notice_silent():
    text = "FORM GST ASMT-10\nDate: 01.12.2026\nGSTIN 19ABCPD1234E1Z5\nDiscrepancies under section 61."
    f = extract_facts(text)
    rule = identify_notice(text, f.law)
    d = compute_deadline(f, rule, today=TODAY)
    assert d.due_date == date(2026, 12, 31)  # 30 days under Rule 99
    assert "Statutory period" in d.basis


def test_tc07_working_days_months_and_overdue():
    assert add_working_days(date(2026, 12, 19), 7) == date(2026, 12, 28)  # skips 20th and 27th (Sundays)
    assert add_months(date(2026, 11, 30), 3) == date(2027, 2, 28)
    text = "Form GST DRC-07\nDate: 01.08.2026\nGSTIN 19ABCPD1234E1Z5"
    f = extract_facts(text)
    d = compute_deadline(f, identify_notice(text, f.law), today=TODAY)
    assert d.due_date == date(2026, 11, 1) and d.status == "OVERDUE"


def test_tc08_manual_override_and_unknown():
    f = extract_facts("Some letter without any dates or forms")
    assert compute_deadline(f, None, today=TODAY).status == "UNKNOWN"
    d = compute_deadline(f, None, today=TODAY, manual_due=date(2026, 12, 21))
    assert d.status == "CRITICAL" and d.basis == "Entered manually by the user"


# ---------------------------------------------------------------- TC-09: privacy masking


def test_tc09_redaction_and_restore():
    text, _, _ = load(ASMT)
    red = redact(text, ["Sunrise Hardware Traders"])
    masked = red.masked_text
    for secret in ["19ABCPD1234E1Z5", "sunrise.dummy@example.com", "9800012345", "Sunrise Hardware Traders"]:
        assert secret not in masked
    assert "[GSTIN_1]" in masked and "[NAME_1]" in masked
    assert "1,84,62,300" in masked  # amounts must NOT be masked
    assert red.restore(masked) == text


# ---------------------------------------------------------------- TC-10 to TC-11: offline mode


def test_tc10_offline_analysis_and_draft():
    text, f, rule = load(ASMT)
    d = compute_deadline(f, rule, today=TODAY)
    settings = EngineSettings()
    analysis, entry = drafter.analyse(text, f, rule, d, settings)
    assert len(analysis["issues"]) == 4
    assert entry.characters_sent == 0  # nothing leaves the computer offline
    positions = [Position(issue=i["issue"]) for i in analysis["issues"]]
    positions[0].stance = "Dispute"
    positions[0].explanation = "The difference is due to credit notes."
    positions[0].documents = "Reconciliation statement; Credit notes"
    positions[3].stance = "Accept"
    out, _ = drafter.draft(text, f, rule, d, positions, "Polite and formal", "", settings)
    assert "Form GST ASMT-11" in out
    assert "20261210WB000000457A" in out
    assert "The difference is due to credit notes." in out
    assert "1. Reconciliation statement" in out and "2. Credit notes" in out
    assert "personal hearing" in out
    assert "accepts the observation" in out
    assert "we respectfully submit as under" in out  # 'Not decided' issues stay neutral
    assert "### Issue 1: Outward supply mismatch" in out


def test_tc11_review_checklist_flags_placeholders():
    text, f, rule = load(ASMT)
    d = compute_deadline(f, rule, today=TODAY)
    out = drafter.offline_draft(f, rule, d, [Position(issue="Test")], "Polite and formal")
    checks = dict(drafter.review_checklist(out, f, d))
    assert checks["All [PLACEHOLDERS] filled in"] is False
    assert checks["Reference / DIN quoted"] is True
    assert "[TAXPAYER NAME]" in drafter.placeholders_in(out)


# ---------------------------------------------------------------- TC-12 to TC-13: AI path (mocked)


def test_tc12_ai_path_never_sends_identifiers(monkeypatch):
    text, f, rule = load(ASMT)
    d = compute_deadline(f, rule, today=TODAY)
    sent = {}

    def fake_call(provider, key, model, system, prompt, **kw):
        sent["prompt"] = prompt
        return json.dumps({"summary": "Scrutiny notice for [GSTIN_1].",
                           "issues": [{"no": 1, "issue": "Mismatch for [GSTIN_1]"}]})

    monkeypatch.setattr(drafter, "call_llm", fake_call)
    book = MaskBook()
    book.scan(text)
    book.add("NAME", "Sunrise Hardware Traders", source="manual")
    settings = EngineSettings(provider="Google Gemini", api_key="test", model="m", book=book)
    analysis, entry = drafter.analyse(text, f, rule, d, settings)
    assert "19ABCPD1234E1Z5" not in sent["prompt"]
    assert "Sunrise Hardware Traders" not in sent["prompt"]
    assert analysis["issues"][0]["issue"] == "Mismatch for 19ABCPD1234E1Z5"  # restored locally
    assert entry.identifiers_masked >= 4


def test_tc13_json_parsing_tolerates_fences():
    assert llm.parse_json_reply('```json\n{"a": 1}\n```') == {"a": 1}
    with pytest.raises(llm.LLMError):
        llm.parse_json_reply("Sorry, I cannot help with that.")
    with pytest.raises(llm.LLMError):
        llm.call_llm("Google Gemini", "", "m", "s", "p")  # no key


# ---------------------------------------------------------------- TC-14 to TC-15: files


def test_tc14_word_export():
    import docx

    data = markdown_to_docx("**Subject:** Test\n\n## Prayer\n\n1. Point one [DATE]")
    document = docx.Document(io.BytesIO(data))
    full = "\n".join(p.text for p in document.paragraphs)
    assert "Subject: Test" in full and "Prayer" in full and "[DATE]" in full


def test_tc15_pdf_reading(tmp_path):
    from reportlab.pdfgen import canvas

    pdf = tmp_path / "notice.pdf"
    c = canvas.Canvas(str(pdf))
    y = 800
    for line in (SAMPLES / ASMT).read_text(encoding="utf-8").splitlines()[:30]:
        c.drawString(30, y, line[:110])
        y -= 14
    c.save()
    text = read_notice("notice.pdf", pdf.read_bytes())
    f = extract_facts(text)
    assert f.gstins[0] == "19ABCPD1234E1Z5"
    assert identify_notice(text, f.law)["id"] == "GST_ASMT10"


def test_tc16_rules_file_is_valid():
    rules = load_rules()
    ids = [r["id"] for r in rules]
    assert len(ids) == len(set(ids))
    for r in rules:
        assert r["law"] in ("GST", "Income Tax")
        assert r["patterns"] and r["reply_form"] and r["legal_basis"]


def test_tc17_indian_number_format():
    assert format_inr(18462300) == "Rs. 1,84,62,300.00"
    assert format_inr(999) == "Rs. 999.00"
    assert format_inr(None) == "-"


# ================================================================ v2 features


def test_tc18_maskbook_multi_file_manual_and_unmask():
    notice = (SAMPLES / ASMT).read_text(encoding="utf-8")
    attachment = "Annexure to notice\nSupplier GSTIN 19ZZZPX9999Q1Z2 and taxpayer 19ABCPD1234E1Z5.\nContact: 9800012345"
    book = MaskBook()
    book.scan(notice)          # file 1
    book.scan(attachment)      # file 2, scanned separately
    tok = book.find("19ABCPD1234E1Z5").token
    assert tok in book.mask(notice) and tok in book.mask(attachment)   # same token in both files
    # manual mask
    book.add("NAME", "Sunrise Hardware Traders", source="manual")
    assert "Sunrise Hardware Traders" not in book.mask(notice)
    assert "[NAME_1]" in book.mask(notice)
    # unmask the supplier GSTIN only
    book.set_enabled("19ZZZPX9999Q1Z2", False)
    m = book.mask(attachment)
    assert "19ZZZPX9999Q1Z2" in m and "19ABCPD1234E1Z5" not in m
    # restore is exact
    assert book.restore(book.mask(notice)) == notice
    # remove a manual item
    book.remove("Sunrise Hardware Traders")
    assert "Sunrise Hardware Traders" in book.mask(notice)
    # round trip for saving
    assert MaskBook.from_list(book.to_list()).mask(attachment) == m


def test_tc19_pan_inside_gstin_not_split():
    book = MaskBook()
    book.add("PAN", "ABCPD1234E")
    text = "GSTIN 19ABCPD1234E1Z5 and PAN ABCPD1234E"
    out = book.mask(text)
    assert "19ABCPD1234E1Z5" in out and out.endswith("[PAN_1]")


def test_tc20_skills_load_suggest_and_reach_the_ai(monkeypatch):
    from notice_assistant.skills import load_skills, parse_skill, suggest

    skills = load_skills()
    assert len(skills) >= 4
    assert suggest(skills, "GST_DRC01C").applies_to == ["GST_DRC01B", "GST_DRC01C"]
    assert "ALL" in suggest(skills, "IT_148A").applies_to
    up = parse_skill("---\nname: My style\napplies_to: ALL\n---\nAlways add a reconciliation table.", "mine.md")
    assert up.name == "My style" and up.body.startswith("Always")

    text, f, rule = load(ASMT)
    d = compute_deadline(f, rule, today=TODAY)
    seen = {}

    def fake_call(provider, key, model, system, prompt, **kw):
        seen["system"] = system
        return "Draft text"

    monkeypatch.setattr(drafter, "call_llm", fake_call)
    out, entry = drafter.draft(text, f, rule, d, [Position(issue="x")], "Firm", "",
                               EngineSettings(provider="Anthropic Claude", api_key="k", model="m", book=MaskBook()),
                               skill=up.body)
    assert "Always add a reconciliation table." in seen["system"]
    assert entry.step == "Draft (with skill)"


def test_tc21_openai_compatible_request(monkeypatch):
    calls = {}

    class R:
        status_code = 200

        def json(self):
            return {"choices": [{"message": {"content": "hello"}}]}

    def fake_post(url, headers, json, timeout):
        calls.update(url=url, headers=headers, body=json)
        return R()

    monkeypatch.setattr(llm.requests, "post", fake_post)
    out = llm.call_llm("OpenAI-compatible", "", "llama3", "sys", "hi", base_url="http://localhost:11434/v1/")
    assert out == "hello"
    assert calls["url"] == "http://localhost:11434/v1/chat/completions"
    assert calls["body"]["messages"][0] == {"role": "system", "content": "sys"}


def test_tc22_draft_versions_compare_and_save(tmp_path):
    from notice_assistant.drafts import DraftStore, diff_html, list_cases, load_case, save_case, similarity

    store = DraftStore()
    a = store.add("Offline (no AI - rule-based draft)", "", "", "The reply is filed today.")
    b = store.add("Google Gemini", "gemini-x", "GST ASMT-10 scrutiny reply (ASMT-11)", "The reply is filed on time today.")
    store.add("Anthropic Claude", "claude-x", "", "Another draft.")
    assert [v.vid for v in store.versions] == ["V1", "V2", "V3"]
    assert len(store.latest_by_engine()) == 3
    store.mark_final("V2")
    assert store.final.vid == "V2" and sum(v.final for v in store.versions) == 1
    h = diff_html(a.text, b.text)
    assert "<ins>on time</ins>" in h
    assert 0.5 < similarity(a.text, b.text) < 1
    path = save_case("Sunrise / ASMT-10?", {"case_name": "x", "drafts": store.to_list()}, folder=tmp_path)
    assert path.name == "Sunrise  ASMT-10"
    assert list_cases(tmp_path) == ["Sunrise  ASMT-10"]
    again = DraftStore.from_list(load_case("Sunrise  ASMT-10", folder=tmp_path)["drafts"])
    assert again.final.vid == "V2" and (path / "V2_Google_Gemini.md").exists()


def _pdf(pages: int) -> bytes:
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for i in range(pages):
        c.drawString(100, 700, f"page {i + 1}")
        c.showPage()
    c.save()
    return buf.getvalue()


def test_tc23_paper_book_index_and_page_numbers():
    from PIL import Image
    from pypdf import PdfReader
    from notice_assistant.paperbook import Annexure, CoverDetails, annexures_from_draft, build_paper_book

    text, f, rule = load(ASMT)
    d = compute_deadline(f, rule, today=TODAY)
    pos = [Position(issue="Outward supply mismatch: x", stance="Dispute", explanation="Credit notes.",
                    documents="Reconciliation statement; Copies of credit notes; Bank statement")]
    md = drafter.offline_draft(f, rule, d, pos, "Polite and formal")
    found = annexures_from_draft(md)
    assert found == [("A-1", "Reconciliation statement"), ("A-2", "Copies of credit notes"), ("A-3", "Bank statement")]
    img = io.BytesIO()
    Image.new("RGB", (800, 1100), "white").save(img, "PNG")
    anns = [Annexure("A-1", found[0][1], "recon.png", img.getvalue()),
            Annexure("A-2", found[1][1], "cn.pdf", _pdf(3)),
            Annexure("A-3", found[2][1])]  # not uploaded
    res = build_paper_book(CoverDetails(taxpayer="M/s Test Traders"), md, anns)
    reader = PdfReader(io.BytesIO(res.pdf))
    assert res.total_pages == len(reader.pages)
    # cover 1 + index 1 + reply (2) + A-1 divider+1 + A-2 divider+3 + A-3 divider
    reply_pages = int(res.index_rows[0][2].split(" - ")[-1]) - 2
    assert res.total_pages == 2 + reply_pages + 2 + 4 + 1
    assert res.index_rows[1][1].startswith("Annexure A-1") and res.index_rows[3][2] == str(res.total_pages)
    assert "INDEX" in reader.pages[1].extract_text()
    assert f"Page {res.total_pages}" in reader.pages[-1].extract_text()
    assert "Page 1" not in reader.pages[0].extract_text()   # cover is not numbered
    start_a2 = int(res.index_rows[2][2].split(" - ")[0])
    assert "ANNEXURE A-2" in reader.pages[start_a2 - 1].extract_text()
    assert any("A-3 has no file" in w for w in res.warnings)


def test_tc24_paper_book_rejects_locked_pdf():
    from pypdf import PdfWriter, PdfReader
    from notice_assistant.paperbook import Annexure, CoverDetails, build_paper_book

    w = PdfWriter()
    w.append(PdfReader(io.BytesIO(_pdf(1))))
    w.encrypt(user_password="secret")
    buf = io.BytesIO()
    w.write(buf)
    with pytest.raises(ValueError, match="password"):
        build_paper_book(CoverDetails(), "Reply", [Annexure("A-1", "Locked", "x.pdf", buf.getvalue())])
