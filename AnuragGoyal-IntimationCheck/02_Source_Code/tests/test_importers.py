import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from intimationcheck.core import ADJUSTED, Case, status  # noqa: E402
from intimationcheck.importers import (PdfPasswordError, _amounts, mask_pan, merge,  # noqa: E402
                                       parse_intimation_text, password_candidates,
                                       read_filed, read_intimation, valid_pan)

SAMPLES = ROOT / "sample_data"
PAN, DOB = "AAAPZ9999Z", date(1980, 1, 1)   # fictional


def pws():
    return password_candidates(PAN, DOB)


def test_password_format():
    assert password_candidates(PAN, DOB)[0] == "aaapz9999z01011980"


def test_pan_helpers():
    assert valid_pan("AAAPZ9999Z") and not valid_pan("AAAP9999Z")
    assert mask_pan("AAAPZ9999Z") == "AAXXXXXX9Z"


def test_wrong_password_rejected():
    with pytest.raises(PdfPasswordError):
        read_intimation((SAMPLES / "sample_intimation_143_1.pdf").read_bytes(),
                        password_candidates(PAN, date(1980, 1, 2)))


def test_read_intimation_pdf():
    r = read_intimation((SAMPLES / "sample_intimation_143_1.pdf").read_bytes(), pws())
    assert r.assessment_year == "2025-26" and r.itr_form == "ITR-1" and r.date_filed == "2025-07-28"
    assert r.filed["deductions_via"] == 150000 and r.processed["deductions_via"] == 100000
    assert r.filed["total_income"] == 1050000 and r.processed["total_income"] == 1100000
    assert r.filed["refund"] == 7400 and r.processed["refund"] == -8200
    assert r.filed["tds"] == 140000 and r.processed["rebate"] == 0
    assert r.pan_masked == "AAXXXXXX9Z"


def test_read_itrv_pdf():
    r = read_filed("ack.pdf", (SAMPLES / "sample_ITR-V.pdf").read_bytes(), pws())
    assert r.filed["total_income"] == 1050000
    assert r.filed["total_tax"] == 132600
    assert r.filed["refund"] == 7400          # "(-) 7,400 refundable" becomes +7,400 refund


def test_read_itr_json():
    r = read_filed("return.json", (SAMPLES / "sample_ITR-1.json").read_bytes(), [])
    assert r.itr_form == "ITR-1" and r.assessment_year == "2025-26"
    assert r.filed["gross_total_income"] == 1200000
    assert r.filed["deductions_via"] == 150000
    assert r.filed["tds"] == 140000            # summary figure, not the schedule row
    assert r.filed["refund"] == 7400


def test_end_to_end_status():
    f = read_filed("return.json", (SAMPLES / "sample_ITR-1.json").read_bytes(), [])
    i = read_intimation((SAMPLES / "sample_intimation_143_1.pdf").read_bytes(), pws())
    m = merge(f, i)
    c = Case("AAXXXXXX9Z", m["assessment_year"], m["itr_form"], m["date_filed"], m["filed"], m["processed"])
    assert status(c) == ADJUSTED
    assert not m["notes"]                      # JSON and intimation agree on the filed figures


def test_amount_parsing():
    assert _amounts("12 Interest u/s 234A 1,200 3,450") == [12, 1200, 3450]
    assert _amounts("5 Deductions under Chapter-VIA 1,50,000 1,00,000")[-2:] == [150000, 100000]
    assert _amounts("(+) Tax Payable /(-) Refundable (6-7) 8 (-) 7,400")[-1] == -7400


def test_split_rows_tolerated():
    text = "Gross Total Income 5,00,000 5,00,000\nTDS 20,000 15,000\nRefund 5,000 0\nTax Payable 0 0"
    r = parse_intimation_text(text)
    assert r.processed["tds"] == 15000 and r.filed["refund"] == 5000


def test_portal_helper_sorts_downloads():
    import io
    import zipfile
    from intimationcheck.portal_helper import PortalSession, classify
    s = PortalSession()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("return.json", (SAMPLES / "sample_ITR-1.json").read_bytes())
    s._add("return.zip", buf.getvalue())                       # zipped JSON is unpacked
    s._add("intimation.pdf", (SAMPLES / "sample_intimation_143_1.pdf").read_bytes())
    files = s.take_files()
    assert [n for n, _ in files] == ["return.json", "intimation.pdf"] and s.take_files() == []
    filed, intimation = classify(files, pws())
    assert filed[0] == "return.json" and intimation[0] == "intimation.pdf"
    filed, _ = classify([("ack.pdf", (SAMPLES / "sample_ITR-V.pdf").read_bytes())], pws())
    assert filed[0] == "ack.pdf"


def test_portal_helper_watches_downloads(tmp_path):
    import time
    from intimationcheck.portal_helper import PortalSession
    import os
    old = tmp_path / "old.json"
    old.write_text("{}")                                     # downloaded earlier: ignored
    os.utime(old, (time.time() - 3600, time.time() - 3600))
    s = PortalSession()
    s.start(str(tmp_path), open_browser=False, poll_s=0.1)
    time.sleep(0.5)
    (tmp_path / "ITR.json.crdownload").write_text("partial")   # in-progress download: ignored
    (tmp_path / "intimation.pdf").write_bytes((SAMPLES / "sample_intimation_143_1.pdf").read_bytes())
    time.sleep(1)
    s.stop()
    time.sleep(0.3)
    names = [n for n, _ in s.take_files()]
    assert names == ["intimation.pdf"] and not s.running
    assert (tmp_path / "intimation.pdf").exists()            # user's file is left in place


def test_json_gives_password_for_intimation():
    from intimationcheck.importers import json_passwords
    js = ("ITR.json", (SAMPLES / "sample_ITR-1.json").read_bytes())
    pw = json_passwords([js])
    assert pw[0] == "aaapz9999z01011980"
    r = read_intimation((SAMPLES / "sample_intimation_143_1.pdf").read_bytes(), pw)   # no PAN typed
    assert r.processed["deductions_via"] == 100000
