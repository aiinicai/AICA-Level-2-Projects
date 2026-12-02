#!/usr/bin/env python3
"""
weekly_workflow.py - the unattended weekly run (called by Windows Task Scheduler).

Sequence
  1. Wait for Tally: poll the HTTP port until it answers (retries, so a slow start-up does not fail the run).
  2. Sync: run tally_cashflow_sync.py logic on the master workbook (backup first, stops safely on any read failure).
     If the workbook is open in Excel (locked) it retries later instead of failing.
  3. Snapshot: save a dated copy of the updated cashflow (audit trail: what did the cashflow say in week N?).
  4. Report: write a one-page weekly report (new payables, overdue, exceptions, open payables by unit and due month).
  5. Notify: optionally e-mail the report (SMTP settings in config.json; password from an environment variable).
Exit codes: 0 ok | 1 unexpected error | 2 Tally unreachable / a company unreadable | 3 workbook locked | 4 notify failed (sync itself OK)
"""
import argparse
import contextlib
import datetime as dt
import json
import os
import shutil
import smtplib
import sys
import time
import traceback
import urllib.request
from collections import defaultdict
from email.message import EmailMessage
from pathlib import Path

import openpyxl

import tally_cashflow_sync as sync

HERE = Path(__file__).parent


class Tee:
    def __init__(self, *streams):
        self.streams = streams

    def write(self, s):
        for st in self.streams:
            st.write(s)
        return len(s)

    def flush(self):
        for st in self.streams:
            st.flush()


def resolve(base: Path, p: str) -> Path:
    q = Path(p)
    return q if q.is_absolute() else (base / q).resolve()


def tally_is_up(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            r.read(200)
        return True
    except Exception:  # noqa: BLE001 - any failure means "not up yet"
        return False


def wait_for_tally(url, attempts, interval_min, log):
    for i in range(1, attempts + 1):
        if tally_is_up(url):
            log(f"Tally answered on {url} (attempt {i}).")
            return True
        log(f"Tally not reachable (attempt {i}/{attempts}).")
        if i < attempts:
            time.sleep(interval_min * 60)
    return False


def post_webhook(url, payload):
    """POST the weekly result as JSON (a Power Automate, Make or n8n webhook, ...)."""
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.status


# ------------------------------------------------------------------------------------------------
# Weekly report built from the updated workbook
# ------------------------------------------------------------------------------------------------
def build_report(wb_path: Path, run_time: dt.datetime, status: str):
    wb = openpyxl.load_workbook(wb_path)
    feed, exc, log = wb["Tally_Feed"], wb["Tally_Exceptions"], wb["Tally_Sync_Log"]
    hdr = {feed.cell(1, c).value: c for c in range(1, feed.max_column + 1)}
    rows = []
    for r in range(2, feed.max_row + 1):
        if feed.cell(r, hdr["Key"]).value:
            rows.append({k: feed.cell(r, c).value for k, c in hdr.items()})
    open_rows = [r for r in rows if r["Status"] == "Open"]
    total_open = sum(r["Outstanding (OMR)"] for r in open_rows)
    new_week = [r for r in open_rows if r["Sync Change"] == "New"]        # first seen in this run (weekly cadence = new this week)
    settled_now = [r for r in rows if r["Status"] == "Settled" and r["Sync Change"] == "Changed"]
    overdue = [r for r in open_rows if r["Overdue"] == "Yes"]
    log_rows = [[c.value for c in row] for row in log.iter_rows(min_row=2)]
    prev_total = log_rows[-2][13] if len(log_rows) >= 2 else None   # 'Open payables OMR' column
    exc_rows = [[c.value for c in row] for row in exc.iter_rows(min_row=2)]
    high = [e for e in exc_rows if e[0] == "High"]
    medium = [e for e in exc_rows if e[0] == "Medium"]

    by = defaultdict(float)
    for r in open_rows:
        by[(r["Unit"], r["Cashflow Month"].date().replace(day=1))] += r["Outstanding (OMR)"]
    months = sorted({m for (_, m) in by})
    units = sorted({u for (u, _) in by})
    L = []
    L.append(f"# Weekly cashflow update - {run_time:%G-W%V}  ({run_time:%d-%b-%Y %H:%M})")
    L.append("")
    L.append(f"**Status: {status}**")
    L.append("")
    delta = "" if prev_total is None else f"  ({total_open - prev_total:+,.3f} vs previous sync)"
    L.append(f"- Open payables from Tally feeding the cashflow: **OMR {total_open:,.3f}**{delta}, {len(open_rows)} items")
    L.append(f"- New since the previous sync: {len(new_week)} items, OMR {sum(r['Outstanding (OMR)'] for r in new_week):,.3f}")
    L.append(f"- Settled since previous sync: {len(settled_now)} items")
    L.append(f"- Overdue and pulled into the current month: {len(overdue)} items, OMR {sum(r['Outstanding (OMR)'] for r in overdue):,.3f}")
    L.append(f"- Exceptions: **{len(high)} High**, {len(medium)} Medium")
    L.append("")
    L.append("## Open payables by unit and due month (OMR)")
    L.append("")
    L.append("| Unit | " + " | ".join(m.strftime("%b-%y") for m in months) + " | Total |")
    L.append("|---|" + "---:|" * (len(months) + 1))
    for u in units:
        vals = [by.get((u, m), 0.0) for m in months]
        L.append(f"| {u} | " + " | ".join(f"{v:,.3f}" for v in vals) + f" | {sum(vals):,.3f} |")
    L.append("")
    if high:
        L.append("## High exceptions - action needed")
        L.append("")
        for e in high:
            L.append(f"- {e[1]} {e[2]} ({e[3]}): {e[4]}")
        L.append("")
    if medium:
        L.append("## Medium exceptions (first 8)")
        L.append("")
        for e in medium[:8]:
            L.append(f"- {e[1]} {e[2]} ({e[3]}): {e[4]}")
        if len(medium) > 8:
            L.append(f"- ... and {len(medium) - 8} more in the Tally_Exceptions tab")
        L.append("")
    L.append("_Source: Tally_Feed, Tally_Exceptions and Tally_Sync_Log tabs of the cashflow workbook. "
             "Figures are open payables only; the full cashflow is in the workbook._")
    return "\n".join(L), {"total_open": total_open, "open": len(open_rows), "high": len(high), "medium": len(medium)}


def send_mail(cfg_n, subject, body, attachment: Path = None):
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, cfg_n["from"], ", ".join(cfg_n["to"])
    msg.set_content(body)
    if attachment and attachment.exists():
        msg.add_attachment(attachment.read_bytes(), maintype="text", subtype="markdown", filename=attachment.name)
    with smtplib.SMTP(cfg_n["smtp_host"], cfg_n["smtp_port"], timeout=60) as s:
        s.starttls()
        s.login(cfg_n["smtp_user"], os.environ[cfg_n["password_env"]])
        s.send_message(msg)


# ------------------------------------------------------------------------------------------------
def main(argv=None):
    ap = argparse.ArgumentParser(description="Weekly unattended Tally -> cashflow update")
    ap.add_argument("--config", default=str(HERE / "config.json"))
    ap.add_argument("--workbook", help="Override the master workbook path")
    ap.add_argument("--tally-url", help="Override the Tally URL")
    ap.add_argument("--as-of", help="YYYY-MM-DD (default today)")
    ap.add_argument("--source", choices=["tally", "csv"], default="tally")
    ap.add_argument("--csv")
    ap.add_argument("--no-notify", action="store_true")
    ap.add_argument("--n8n", action="store_true",
                    help="Orchestrator mode (n8n etc.): print RESULT_CODE and the report to stdout, never send e-mail, always exit 0")
    ap.add_argument("--webhook", help="POST the result as JSON to this URL (e.g. a webhook of an automation tool). "
                    "Also read from env CASHFLOW_WEBHOOK_URL or config weekly_workflow.webhook_url")
    ap.add_argument("--webhook-summary-only", action="store_true",
                    help="webhook carries only status and totals, not the report text (keeps payables detail inside the company)")
    ap.add_argument("--fast", action="store_true", help="Zero waiting between retries (for testing)")
    args = ap.parse_args(argv)

    cfg_path = Path(args.config).resolve()
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    wf = cfg["weekly_workflow"]
    base = cfg_path.parent
    wb_path = resolve(base, args.workbook or wf["workbook"])
    dirs = {k: resolve(base, wf[k]) for k in ("snapshot_dir", "report_dir", "log_dir", "backup_dir")}
    for d in dirs.values():
        d.mkdir(parents=True, exist_ok=True)
    run_time = dt.datetime.now().replace(microsecond=0)
    as_of = dt.date.fromisoformat(args.as_of) if args.as_of else run_time.date()
    week = f"{run_time:%G-W%V}"
    log_path = dirs["log_dir"] / f"weekly_{run_time:%Y%m%d_%H%M%S}.log"
    url = args.tally_url or cfg["tally"]["url"]
    mult = 0 if args.fast else 1

    with open(log_path, "w", encoding="utf-8") as lf:
        out = Tee(sys.stdout, lf)
        log = lambda m: print(f"[{dt.datetime.now():%H:%M:%S}] {m}", file=out)  # noqa: E731
        notify_cfg = wf.get("notify", {})
        status, rc, report_path, summary = "FAILED", 1, None, {}
        try:
            log(f"Weekly run {week}; workbook {wb_path}")
            if not wb_path.exists():
                raise FileNotFoundError(f"Master workbook not found: {wb_path}")
            if args.source == "tally":
                tw = wf["tally_wait"]
                if not wait_for_tally(url, tw["attempts"], tw["interval_minutes"] * mult, log):
                    status, rc = "FAILED - Tally not reachable (is TallyPrime open with the companies loaded?)", 2
                    raise RuntimeError(status)
            sync_args = ["--workbook", str(wb_path), "--source", args.source, "--as-of", as_of.isoformat(),
                         "--backup-dir", str(dirs["backup_dir"]), "--tally-url", url, "--config", str(cfg_path)]
            if args.source == "csv":
                sync_args += ["--csv", args.csv]
            lr = wf["file_lock_retry"]
            sync_rc = 1
            for attempt in range(1, lr["attempts"] + 1):
                with contextlib.redirect_stdout(out):
                    sync_rc = sync.main(sync_args)
                if sync_rc != 3:
                    break
                log(f"Workbook is open in Excel (attempt {attempt}/{lr['attempts']}); will retry.")
                if attempt < lr["attempts"]:
                    time.sleep(lr["interval_minutes"] * 60 * mult)
            if sync_rc == 3:
                status, rc = "FAILED - cashflow workbook was locked (open in Excel) for the whole retry window", 3
                raise RuntimeError(status)
            if sync_rc != 0:
                status, rc = "FAILED - sync stopped; workbook NOT changed (see log: a Tally company could not be read)", 2
                raise RuntimeError(status)
            snap = dirs["snapshot_dir"] / f"Cashflow_{week}_{run_time:%Y%m%d_%H%M%S}.xlsx"
            shutil.copy2(wb_path, snap)
            log(f"Snapshot saved: {snap}")
            status = "OK - cashflow updated"
            rc = 0
        except Exception as ex:  # noqa: BLE001
            if rc == 1:
                status = f"FAILED - unexpected error: {ex}"
                log(traceback.format_exc())
            log(status)

        # report (on success from the workbook; on failure a short alert)
        if rc == 0:
            body, summary = build_report(wb_path, run_time, status)
        else:
            body = (f"# Weekly cashflow update - {week}  ({run_time:%d-%b-%Y %H:%M})\n\n**Status: {status}**\n\n"
                    f"The cashflow was NOT updated this week. Log: {log_path}\n\nNothing in the workbook was changed by this run "
                    f"unless the log says otherwise.")
        report_path = dirs["report_dir"] / f"weekly_report_{week}_{run_time:%Y%m%d_%H%M%S}.md"
        report_path.write_text(body, encoding="utf-8")
        log(f"Report: {report_path}")

        want = notify_cfg.get("enabled") and not args.no_notify and not args.n8n and (
            notify_cfg.get("on_success", True) if rc == 0 else notify_cfg.get("on_failure", True))
        if want:
            try:
                subj = (f"Cashflow weekly update {week}: " + ("OK" if rc == 0 else "FAILED")
                        + (f" - open Tally payables OMR {summary['total_open']:,.3f}, {summary['high']} High exceptions" if rc == 0 else ""))
                send_mail(notify_cfg, subj, body, report_path)
                log("Notification e-mail sent.")
            except Exception as ex:  # noqa: BLE001
                log(f"Notification failed: {ex}")
                rc = rc or 4
        hook = args.webhook or os.environ.get("CASHFLOW_WEBHOOK_URL") or wf.get("webhook_url")
        if hook:
            payload = {"ok": rc == 0, "code": rc, "status": status, "week": week,
                       "subject": f"Cashflow weekly update {week}: " + ("OK" if rc == 0 else "FAILED"),
                       "report": body, "open_total_omr": round(summary.get("total_open", 0), 3) if rc == 0 else None,
                       "high_exceptions": summary.get("high") if rc == 0 else None}
            if args.webhook_summary_only:
                payload["report"] = f"{status}. Open Tally payables OMR {payload['open_total_omr']:,.3f}; " \
                                    f"{payload['high_exceptions']} High exceptions. Full report is on the Tally PC." \
                    if rc == 0 else f"{status}. See the log on the Tally PC."
            try:
                log(f"Webhook posted (HTTP {post_webhook(hook, payload)}).")
            except Exception as ex:  # noqa: BLE001
                log(f"Webhook failed: {ex}")
                rc = rc or 4
    if args.n8n:
        print(f"RESULT_CODE={rc}")
        print(f"RESULT_STATUS={status}")
        print("=====REPORT_BEGIN=====")
        print(body)
        print("=====REPORT_END=====")
        return 0
    return rc


if __name__ == "__main__":
    sys.exit(main())
