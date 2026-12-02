#!/usr/bin/env python3
"""
load_demo_companies.py - fills three EMPTY demo companies in TallyPrime with the dummy ledgers and
vouchers used by this project, so the whole chain can be shown against a real Tally.

What it does NOT do: create the companies. Tally's XML interface imports masters and vouchers into a
company that is already created and loaded; creating a company is done once by hand in the Tally
screen (Alt+K > Create). See DEMO_COMPANY_SETUP.md.

Usage
  python load_demo_companies.py --dry-run                 # writes the XML to demo_import_xml/, posts nothing
  python load_demo_companies.py                           # posts week-1 data to http://localhost:9000
  python load_demo_companies.py --second-wave             # posts only the 3 'posted during the week' vouchers
  python load_demo_companies.py --educational-dates       # for Tally Educational Mode (see below)
  python load_demo_companies.py --tally-url http://127.0.0.1:9201   # test against the mock

Run the first command once per company: running it twice would post every voucher twice.
Educational Mode only accepts entries dated the 1st, 2nd and last day of a month, so with
--educational-dates each voucher date is moved to the nearest of those days. Due dates (and so the
report figures) then differ from the ones shown in the project summary.
"""
import argparse
import calendar
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

import mock_data

HERE = Path(__file__).parent
BANK = "Bank Muscat - Current A/c"
VAT_LEDGER = "Input VAT 5%"
TRADE_EXP = {"Trade Purchases"}


def ledger_parent(name, is_party, expense_names):
    if name == BANK:
        return "Bank Accounts"
    if name == VAT_LEDGER:
        return "Duties & Taxes"
    if is_party:
        return "Sundry Creditors"
    if name in TRADE_EXP:
        return "Purchase Accounts"
    return "Indirect Expenses"


def collect_ledgers(vouchers):
    """{ledger: parent} for one company, from the vouchers it will receive."""
    parties = {e["ledger"] for v in vouchers for e in v["entries"] if e["bills"]}
    names = {e["ledger"] for v in vouchers for e in v["entries"]}
    return {n: ledger_parent(n, n in parties, names) for n in sorted(names)}


MANUAL = False  # True while writing files for Tally's own Import screen (Alt+O)


def envelope(report, company, messages):
    # A file imported through Alt+O goes into whichever company is open, so no company is named in it.
    target = "" if MANUAL else (f"<STATICVARIABLES><SVCURRENTCOMPANY>{escape(company)}"
                                "</SVCURRENTCOMPANY></STATICVARIABLES>")
    head = '<?xml version="1.0" encoding="UTF-8"?>\n' if MANUAL else ""
    return (head + "<ENVELOPE><HEADER><TALLYREQUEST>Import Data</TALLYREQUEST></HEADER><BODY><IMPORTDATA>"
            f"<REQUESTDESC><REPORTNAME>{report}</REPORTNAME>{target}</REQUESTDESC>"
            f"<REQUESTDATA>{messages}</REQUESTDATA></IMPORTDATA></BODY></ENVELOPE>")


def masters_xml(company, ledgers):
    msgs = []
    for name, parent in ledgers.items():
        bill = "<ISBILLWISEON>Yes</ISBILLWISEON>" if parent == "Sundry Creditors" else ""
        msgs.append(f'<TALLYMESSAGE xmlns:UDF="TallyUDF"><LEDGER NAME="{escape(name, {chr(34): "&quot;"})}" ACTION="Create">'
                    f"<NAME>{escape(name)}</NAME><PARENT>{escape(parent)}</PARENT>{bill}</LEDGER></TALLYMESSAGE>")
    return envelope("All Masters", company, "".join(msgs))


def entry_xml(e, party):
    out = ["<ALLLEDGERENTRIES.LIST>", f"<LEDGERNAME>{escape(e['ledger'])}</LEDGERNAME>",
           f"<ISDEEMEDPOSITIVE>{'Yes' if e['debit'] else 'No'}</ISDEEMEDPOSITIVE>"]
    if e["ledger"] == party:
        out.append("<ISPARTYLEDGER>Yes</ISPARTYLEDGER>")
    out.append(f"<AMOUNT>{e['amount']:.3f}</AMOUNT>")
    for b in e["bills"]:
        out.append("<BILLALLOCATIONS.LIST>"
                   f"<NAME>{escape(b['name'])}</NAME><BILLTYPE>{b['type']}</BILLTYPE>"
                   + (f"<BILLCREDITPERIOD>{escape(b['credit'])}</BILLCREDITPERIOD>" if b["credit"] else "")
                   + f"<AMOUNT>{b['amount']:.3f}</AMOUNT></BILLALLOCATIONS.LIST>")
    out.append("</ALLLEDGERENTRIES.LIST>")
    return "".join(out)


def voucher_xml(v):
    party = v["party"] or next((e["ledger"] for e in v["entries"] if e["bills"]), "")
    return ('<TALLYMESSAGE xmlns:UDF="TallyUDF">'
            f'<VOUCHER VCHTYPE="{escape(v["vtype"])}" ACTION="Create" OBJVIEW="Accounting Voucher View">'
            f"<DATE>{v['date']}</DATE><VOUCHERTYPENAME>{escape(v['vtype'])}</VOUCHERTYPENAME>"
            f"<VOUCHERNUMBER>{escape(v['vno'])}</VOUCHERNUMBER>"
            f"<PARTYLEDGERNAME>{escape(party)}</PARTYLEDGERNAME>"
            f"<NARRATION>{escape(v['narration'])}</NARRATION>"
            + "".join(entry_xml(e, party) for e in v["entries"])
            + "</VOUCHER></TALLYMESSAGE>")


def vouchers_xml(company, vouchers):
    return envelope("Vouchers", company, "".join(voucher_xml(v) for v in vouchers))


def snap_educational(yyyymmdd, first_days_only=False):
    """Nearest of the 1st, 2nd or last day of that month (the dates Educational Mode accepts).
    first_days_only keeps to the 1st and 2nd, in case a Tally release rejects the last day."""
    y, m, d = int(yyyymmdd[:4]), int(yyyymmdd[4:6]), int(yyyymmdd[6:])
    last = calendar.monthrange(y, m)[1]
    days = (1, 2) if first_days_only else (1, 2, last)
    day = min(days, key=lambda c: (abs(c - d), c))
    return f"{y:04d}{m:02d}{day:02d}"


def select_vouchers(second_wave, include_cancelled, educational, first_days_only=False):
    src = mock_data.SECOND_WAVE if second_wave else mock_data.VOUCHERS
    out = []
    for v in src:
        if v["cancelled"] and not include_cancelled:
            continue
        v = dict(v)
        if educational:
            v["date"] = snap_educational(v["date"], first_days_only)
        out.append(v)
    return out


def check_balanced(v):
    total = round(sum(e["amount"] for e in v["entries"]), 3)
    if total != 0:
        raise ValueError(f"{v['vno']}: entries do not balance (net {total})")


def post(url, xml):
    req = urllib.request.Request(url, data=xml.encode("utf-8"),
                                 headers={"Content-Type": "text/xml; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", errors="replace")


def parse_result(text):
    """-> (created, altered, errors, [error lines]) from Tally's import response."""
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return 0, 0, 1, [f"Unreadable response: {text[:200]}"]

    def num(tag):
        el = root.find(f".//{tag}")
        return int(el.text) if el is not None and (el.text or "").strip().isdigit() else 0

    lines = [el.text for el in root.iter("LINEERROR") if el.text]
    return num("CREATED"), num("ALTERED"), num("ERRORS") + (1 if lines and not num("ERRORS") else 0), lines


def write_manual_files(root):
    """Writes ready-to-import XML files (one masters + one vouchers file per company) for Alt+O > Import.
    Returns {relative_path: item_count}."""
    global MANUAL
    MANUAL = True
    written = {}
    try:
        sets = [("Standard_dates", False, False), ("Educational_Mode_dates", True, False),
                ("Educational_Mode_dates_1st_2nd_only", True, True)]
        for folder, edu, first_only in sets:
            for wave, label in ((False, "Week1"), (True, "Week2_extra_vouchers")):
                vouchers = select_vouchers(wave, False, edu, first_only)
                for company in mock_data.COMPANIES:
                    cv = [v for v in vouchers if v["company"] == company]
                    if not cv:
                        continue
                    ledgers = collect_ledgers(cv)
                    if wave:
                        done = set(collect_ledgers([v for v in mock_data.VOUCHERS if v["company"] == company]))
                        ledgers = {k: p for k, p in ledgers.items() if k not in done}
                    d = Path(root) / folder / label
                    d.mkdir(parents=True, exist_ok=True)
                    short = company.replace(" SAOC", "").replace(" ", "")
                    for tag, xml, n in (("1_Masters", masters_xml(company, ledgers) if ledgers else None, len(ledgers)),
                                        ("2_Vouchers", vouchers_xml(company, cv), len(cv))):
                        if xml is None:
                            continue
                        ET.fromstring(xml.split("?>", 1)[-1])
                        f = d / f"{short}_{tag}.xml"
                        f.write_text(xml, encoding="utf-8")
                        written[str(f.relative_to(root))] = n
    finally:
        MANUAL = False
    return written


FLAT_NAMES = {"Standard_dates": "Licensed_Tally", "Educational_Mode_dates": "Educational_Mode",
              "Educational_Mode_dates_1st_2nd_only": "Educational_Mode_1st_2nd_only"}


def write_flat_copies(root):
    """Alt+O lists only the files in the one folder you type in, so also write each set into a single
    flat folder with short numbered names (01..10): import in numeric order."""
    import shutil
    order = [("Week1", "UnitA"), ("Week1", "UnitB"), ("Week1", "UnitC"),
             ("Week2_extra_vouchers", "UnitA"), ("Week2_extra_vouchers", "UnitC")]
    made = []
    for src, flat in FLAT_NAMES.items():
        out = Path(root) / "FLAT_FILES_start_here" / flat
        out.mkdir(parents=True, exist_ok=True)
        n = 1
        for wave, unit in order:
            for tag in ("1_Masters", "2_Vouchers"):
                f = Path(root) / src / wave / f"{unit}_{tag}.xml"
                if f.exists():
                    prefix = "W1" if wave == "Week1" else "W2"
                    name = f"{n:02d}_{prefix}_{unit}_{tag[2:]}.xml"
                    shutil.copyfile(f, out / name)
                    made.append(f"{flat}/{name}")
                    n += 1
    return made


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tally-url", default="http://localhost:9000")
    ap.add_argument("--dry-run", action="store_true", help="write the XML files, post nothing")
    ap.add_argument("--second-wave", action="store_true", help="post only the 3 'posted during the week' vouchers")
    ap.add_argument("--educational-dates", action="store_true", help="snap dates to 1st/2nd/last day of month")
    ap.add_argument("--educational-first-days-only", action="store_true",
                    help="with --educational-dates: use only the 1st and 2nd of the month")
    ap.add_argument("--include-cancelled", action="store_true",
                    help="also import the cancelled test voucher (not verified on real Tally; default is skip)")
    ap.add_argument("--out", default=str(HERE / "demo_import_xml"))
    ap.add_argument("--manual-files", metavar="DIR",
                    help="write XML files for Tally's own Alt+O Import screen into DIR and stop (nothing is posted)")
    a = ap.parse_args(argv)
    if a.manual_files:
        for name, n in sorted(write_manual_files(a.manual_files).items()):
            print(f"{name}: {n} items")
        print(f"{len(write_flat_copies(a.manual_files))} flat copies written to FLAT_FILES_start_here/")
        return 0

    vouchers = select_vouchers(a.second_wave, a.include_cancelled, a.educational_dates or a.educational_first_days_only, a.educational_first_days_only)
    for v in vouchers:
        check_balanced(v)
    out = Path(a.out)
    out.mkdir(exist_ok=True)
    failed = False
    for company in mock_data.COMPANIES:
        cv = [v for v in vouchers if v["company"] == company]
        if not cv:
            continue
        ledgers = collect_ledgers(cv)
        if a.second_wave:  # week 1 already created the existing masters; only add the new ones
            existing = set(collect_ledgers([v for v in mock_data.VOUCHERS if v["company"] == company]))
            ledgers = {k: p for k, p in ledgers.items() if k not in existing}
        slug = company.replace(" ", "_")
        steps = [("vouchers", vouchers_xml(company, cv), len(cv))]
        if ledgers:
            steps.insert(0, ("masters", masters_xml(company, ledgers), len(ledgers)))
        for kind, xml, n in steps:
            ET.fromstring(xml)  # well-formedness check before anything is sent
            (out / f"{slug}_{kind}.xml").write_text(xml, encoding="utf-8")
            if a.dry_run:
                print(f"{company}: {kind} XML written ({n} items), not posted")
                continue
            created, altered, errors, lines = parse_result(post(a.tally_url, xml))
            print(f"{company}: {kind}: sent {n}, created {created}, altered {altered}, errors {errors}")
            for ln in lines:
                print(f"    Tally says: {ln}")
            if errors or created + altered < n:
                failed = True
                print(f"    CHECK: expected {n} in {company}; is the company loaded and named exactly this? "
                      "See Tally.imp in the Tally folder for the import log.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
