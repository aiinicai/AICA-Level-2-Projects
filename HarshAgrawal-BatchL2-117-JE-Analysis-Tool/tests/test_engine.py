"""Run:  python -m pytest tests -q"""
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jvtool.analysis import run_analysis  # noqa: E402
from jvtool.loader import InputError, load_gl, load_tb  # noqa: E402
from jvtool.report import build_workbook  # noqa: E402

TB_O = b"Account_Code,Account_Name,Debit,Credit\n1002,Bank,1000,0\n3001,Capital,0,1000\n5001,Exp,0,0\n"
TB_C = b"Account_Code,Account_Name,Debit,Credit\n1002,Bank,400,0\n3001,Capital,0,1000\n5001,Exp,600,0\n"


def gl_bytes(rows):
    head = "Journal_No,Posting_Date,Entry_Time,Account_Code,Debit,Credit,Narration,Source,User\n"
    return (head + "\n".join(rows)).encode()


BASE = [
    "JV001,01-04-2024,10:00,5001,100,0,Rent,Journal,u1", "JV001,01-04-2024,10:00,1002,0,100,Rent,Journal,u1",
    "JV002,06-04-2024,23:30,5001,500,0,adjusted per CFO,Journal,u2",  # Saturday, after hours, keyword
    "JV002,06-04-2024,23:30,1002,0,500,adjusted per CFO,Journal,u2",
]


def run(rows=BASE, tb_c=TB_C, **params):
    o, io_ = load_tb(TB_O, "o.csv", "Opening TB")
    c, ic = load_tb(tb_c, "c.csv", "Closing TB")
    gl, gi, val = load_gl(gl_bytes(rows), "gl.csv")
    return run_analysis(o, c, gl, gi, params, {"Opening TB": io_, "GL Dump": gi, "Closing TB": ic}, val)


def crit(res, cid):
    return next(r for r in res["results"] if r.id == cid)


def test_reconciles():
    res = run()
    assert res["recon_summary"]["status"] == "RECONCILED"
    assert res["recon_summary"]["net_difference"] == 0


def test_recon_difference_detected():
    bad = TB_C.replace(b"5001,Exp,600,0", b"5001,Exp,650,0")
    res = run(tb_c=bad)
    rc = res["recon"].set_index("Account_Code")
    assert rc.loc["5001", "Difference"] == -50
    assert res["recon_summary"]["status"] == "NOT RECONCILED"


def test_gl_account_missing_from_tb():
    res = run(BASE + ["JV003,02-04-2024,11:00,9999,10,0,x,Journal,u1", "JV003,02-04-2024,11:00,1002,0,10,x,Journal,u1"])
    assert "9999" in set(res["recon"]["Account_Code"])
    assert res["recon_summary"]["accounts_gl_not_in_tb"] == 1


def test_weekend_time_comment():
    res = run()
    assert crit(res, "C04").journals == {"JV002"}
    assert crit(res, "C01").journals == {"JV002"}
    assert crit(res, "C07").journals == {"JV002"}


def test_out_of_balance_and_999_and_round():
    rows = BASE + ["JV004,03-04-2024,11:00,5001,49999,0,a,Journal,u1", "JV004,03-04-2024,11:00,1002,0,49000,a,Journal,u1",
                   "JV005,03-04-2024,11:00,5001,100000,0,b,Journal,u1", "JV005,03-04-2024,11:00,1002,0,100000,b,Journal,u1"]
    res = run(rows)
    assert crit(res, "C09").journals == {"JV004"}
    assert "JV004" in crit(res, "C10").journals
    assert "JV005" in crit(res, "C02").journals


def test_duplicates_and_missing_sequence():
    rows = [f"JV{i:03d},02-04-2024,11:00,5001,10,0,x,Journal,u1" for i in range(1, 15) if i != 7] + \
           [f"JV{i:03d},02-04-2024,11:00,1002,0,10,x,Journal,u1" for i in range(1, 15) if i != 7]
    res = run(rows)
    gaps = crit(res, "C06").df
    assert list(gaps["Missing_From"]) == ["JV007"]
    assert len(crit(res, "C12").journals) == 13


def test_specific_dates_and_out_of_period():
    rows = BASE + ["JV009,15-08-2024,11:00,5001,10,0,x,Journal,u1", "JV009,15-08-2024,11:00,1002,0,10,x,Journal,u1",
                   "JV010,05-04-2025,11:00,5001,10,0,x,Journal,u1", "JV010,05-04-2025,11:00,1002,0,10,x,Journal,u1"]
    res = run(rows, period_start="01-04-2024", period_end="31-03-2025")
    assert "JV009" in crit(res, "C05").journals
    assert crit(res, "X01").journals == {"JV010"}


def test_aliases_and_signed_amount():
    raw = b"Voucher No,Date,Ledger,Amount\nV1,2024-04-01,5001,100\nV1,2024-04-01,1002,-100\n"
    gl, gi, _ = load_gl(raw, "tally.csv")
    assert gl["Debit"].sum() == 100 and gl["Credit"].sum() == 100
    assert gi["date_min"] == "2024-04-01"


def test_missing_column_message():
    with pytest.raises(InputError, match="Journal_No"):
        load_gl(b"Date,Account_Code,Debit,Credit\n01-04-2024,1,1,0\n", "x.csv")


def test_workbook_builds():
    data = build_workbook(run())
    sheets = pd.ExcelFile(__import__("io").BytesIO(data)).sheet_names
    assert "TB Reconciliation" in sheets and "Exceptions Master" in sheets


def test_sample_data_end_to_end():
    s = ROOT / "sample_data"
    o, io_ = load_tb((s / "TB_Opening.csv").read_bytes(), "o", "Opening TB")
    c, ic = load_tb((s / "TB_Closing.csv").read_bytes(), "c", "Closing TB")
    gl, gi, val = load_gl((s / "GL_Dump.csv").read_bytes(), "gl")
    res = run_analysis(o, c, gl, gi, {}, {}, val)
    assert len(crit(res, "C09").journals) == 3
    assert len(crit(res, "X01").journals) == 2
    assert crit(res, "C06").df["Missing_Count"].sum() == 5
    assert res["recon_summary"]["accounts_with_difference"] == 7
