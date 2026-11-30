"""Orchestration: run_payroll (maker) and approve_run (checker)."""
import json
import re
from datetime import date, datetime, timezone
from decimal import Decimal

from . import __version__
from .engine import DEFAULT_CONFIG, compute_employee, esic_period, fy_start_year
from .excel_io import FileError, read_table
from .money import D, ZERO, fmt2
from .outputs import build_files, totals, write_table
from .payslip import build_payslip_data
from .rates import RateTable
from .store import Store, sha256_file
from .validation import E, W, parse_input_rows, parse_master


class ApprovalError(Exception):
    pass


def parse_month(s):
    m = re.fullmatch(r"(\d{4})-(\d{2})", s or "")
    if not m or not 1 <= int(m.group(2)) <= 12:
        raise ValueError("month must look like 2026-11")
    return int(m.group(1)), int(m.group(2))


def _fy_months(y, mo):
    """YYYY-MM keys of the FY months before (y, mo)."""
    start = fy_start_year(y, mo)
    keys, cy, cm = [], start, 4
    while (cy, cm) < (y, mo):
        keys.append(f"{cy}-{cm:02d}")
        cm += 1
        if cm == 13:
            cy, cm = cy + 1, 1
    return keys


def _write_blocked(store, month, client, msgs, ext="csv"):
    d = store.month_dir(month) / "_blocked"
    d.mkdir(parents=True, exist_ok=True)
    h, rows = build_files([], {}, month, [], msgs)["exception_report"]
    p = d / f"{client}_{month.replace('-', '')}_exception_report_blocked.{ext}"
    write_table(p, h, rows, "Exceptions")
    return d


def run_payroll(root, client, month, input_path, master_path, user, mapping_path=None,
                confirm_mapping=False, config=None, today=None, rates_path=None, out_format="csv", extra_messages=None):
    today = today or date.today()
    y, mo = parse_month(month)
    cfg = {**DEFAULT_CONFIG, **(config or {})}
    store = Store(root, client)
    rates = RateTable.load(rates_path, store.rates_confirm_path)
    msgs = []
    ext = "xlsx" if out_format == "xlsx" else "csv"

    def blocked():
        d = _write_blocked(store, month, client, msgs, ext)
        store.audit("RUN_BLOCKED", user, month=month, errors=sum(m.sev == "ERROR" for m in msgs))
        return {"status": "BLOCKED", "folder": str(d), "messages": msgs}

    try:
        headers, rows = read_table(input_path)
        _, mrows = read_table(master_path)
    except FileError as e:
        msgs.append(E("E-09", "", "file", str(e)))
        return blocked()

    # mapping must be confirmed by a person
    mp = None
    if mapping_path:
        with open(mapping_path, encoding="utf-8") as fh:
            data = json.load(fh)
        if data.get("confirmed") or confirm_mapping:
            mp = data["mapping"]
            store.save_mapping({"confirmed": True, "mapping": mp, "confirmed_by": user, "headers": headers})
            store.audit("MAPPING_CONFIRMED", user, mapping=mp)
    else:
        saved = store.load_mapping()
        if saved and saved.get("confirmed"):
            mp = saved["mapping"]
    if mp is None:
        msgs.append(E("E-11", "", "mapping", "column mapping missing or not confirmed; run suggest-mapping, "
                                             "review the file, set confirmed=true"))
        return blocked()

    msgs += list(extra_messages or [])
    masters, mm = parse_master(mrows)
    msgs += mm
    emps, em = parse_input_rows(rows, mp, headers)
    msgs += em
    if any(m.sev == "ERROR" for m in msgs):
        return blocked()

    ledger, cover = store.ledger(), store.esic_cover()
    fy_keys = _fy_months(y, mo)
    per = esic_period(y, mo)
    prev_key = f"{y - 1}-12" if mo == 1 else f"{y}-{mo - 1:02d}"
    thr = D(str(cfg["variance_threshold"]))
    results = []
    for e in emps:
        m = masters.get(e["code"])
        if m is None:
            msgs.append(E("E-03", e["code"], "employee_code", "employee not found in master file"))
            continue
        led = ledger.get(e["code"], {})
        ctx = {"year": y, "month": mo, "rates": rates, "config": cfg,
               "ytd_gross": m["ytd_gross"] + sum((D(led[k]["gross"]) for k in fy_keys if k in led), ZERO),
               "ytd_tds": m["ytd_tds"] + sum((D(led[k]["tds"]) for k in fy_keys if k in led), ZERO),
               "esic_locked": per in cover.get(e["code"], [])}
        res, rm = compute_employee(e, m, ctx)
        msgs += rm
        if res:
            pg = D(led[prev_key]["gross"]) if prev_key in led else None
            if pg and pg > 0 and abs(res["gross"] - pg) / pg > thr:
                msgs.append(W("W-04", e["code"], "gross", f"gross {fmt2(res['gross'])} differs from last month "
                                                          f"{fmt2(pg)} by more than {thr * 100:.0f}%"))
            results.append(res)
    pend = rates.pending_verify()
    if pend:
        msgs.append(W("W-11", "", "rate_table", f"rate items still marked VERIFY: {', '.join(pend)}"))
    if any(m.sev == "ERROR" for m in msgs):
        return blocked()

    version = store.next_version(month)
    rd = store.run_dir(month, version)
    rd.mkdir(parents=True)
    tot = totals(results)
    run_id = f"{client}-{month.replace('-', '')}-v{version}"
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    meta = [("run_id", run_id), ("client", client), ("pay_month", month), ("version", version),
            ("status", "DRAFT"), ("prepared_by", user), ("prepared_at", now),
            ("input_sha256", sha256_file(input_path)), ("master_sha256", sha256_file(master_path)),
            ("rate_table_version", rates.version), ("tool_version", __version__),
            ("proration", cfg["proration"]), ("pf_wage_mode", cfg["pf_wage_mode"])] + \
           [(k, fmt2(v) if isinstance(v, Decimal) else v) for k, v in tot.items()] + \
           [("warnings", sum(m.sev == "WARNING" for m in msgs))]
    files = build_files(results, masters, month, meta, msgs)
    tag = month.replace("-", "")
    names = []
    for ftype, (h, rws) in files.items():
        name = f"{client}_{tag}_{ftype}_v{version}.{ext}"
        write_table(rd / name, h, rws, ftype.replace("_", " ").title())
        names.append(name)
    # cross-check: bank file total must equal sum of net pay
    bank_total = sum((D(r[4]) for r in files["bank_transfer"][1]), ZERO)
    assert bank_total == sum((r["net"] for r in results if r["net"] > 0), ZERO), "bank total mismatch"

    calc = {r["code"]: {"gross": str(r["gross"]), "tds": str(r["tds"]),
                        "esic_covered": r["esic"]["covered"], "esic_period": r["esic"]["period"]} for r in results}
    (rd / "calc.json").write_text(json.dumps(calc, indent=2), encoding="utf-8")
    (rd / "payslips.json").write_text(json.dumps(build_payslip_data(results, masters, mp, month), indent=1),
                                      encoding="utf-8")
    run = {"run_id": run_id, "client": client, "month": month, "version": version, "status": "DRAFT",
           "maker": user, "created": now, "input_sha256": meta[7][1], "rate_table": rates.version,
           "warning_count": sum(m.sev == "WARNING" for m in msgs), "files": names,
           "totals": {k: str(v) for k, v in tot.items()}}
    store.write_run(month, version, run)
    store.audit("RUN_CREATED", user, run_id=run_id, input_sha256=run["input_sha256"], totals=run["totals"])
    return {"status": "DRAFT", "run_id": run_id, "folder": str(rd), "messages": msgs, "totals": tot, "version": version}


def approve_run(root, client, month, user, version=None, acknowledge_warnings=False, today=None, rates_path=None):
    today = today or date.today()
    store = Store(root, client)
    vs = store.versions(month)
    if not vs:
        raise ApprovalError(f"no runs found for {month}")
    version = version or vs[-1]
    run = store.read_run(month, version)
    if run["status"] != "DRAFT":
        raise ApprovalError(f"{run['run_id']} is {run['status']}, only DRAFT runs can be approved")
    if user == run["maker"]:
        raise ApprovalError("maker-checker: the approver must be a different user from the preparer")
    rates = RateTable.load(rates_path, store.rates_confirm_path)
    bad = rates.unchecked_verify(today)
    if bad:
        raise ApprovalError(f"W-11: rate items unchecked for more than 30 days ({', '.join(bad)}); "
                            "verify against official sources, then run rates-confirm")
    if run["warning_count"] > 0 and not acknowledge_warnings:
        raise ApprovalError(f"run has {run['warning_count']} warning(s); review the exception report and "
                            "re-run with --acknowledge-warnings")
    calc = json.loads((store.run_dir(month, version) / "calc.json").read_text(encoding="utf-8"))
    led, cover = store.ledger(), store.esic_cover()
    for code, c in calc.items():
        led.setdefault(code, {})[month] = {"gross": c["gross"], "tds": c["tds"]}
        if c["esic_covered"]:
            cover.setdefault(code, [])
            if c["esic_period"] not in cover[code]:
                cover[code].append(c["esic_period"])
    store.save_ledger(led)
    store.save_esic_cover(cover)
    for v in vs:  # supersede earlier approved versions of the same month
        if v != version:
            r = store.read_run(month, v)
            if r["status"] == "APPROVED":
                r["status"] = "SUPERSEDED"
                store.write_run(month, v, r)
    run.update(status="APPROVED", checker=user, approved=datetime.now(timezone.utc).isoformat(timespec="seconds"),
               warnings_acknowledged=bool(acknowledge_warnings))
    store.write_run(month, version, run)
    store.audit("RUN_APPROVED", user, run_id=run["run_id"], maker=run["maker"])
    return run
