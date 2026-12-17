"""
Action pack – turns the remediation plan into things people actually use, with no
cloud account, API key or credits:

  * owner assignment  – each action goes to the right partner (QC partner, independence
                        partner, or the engagement partner for file-level gaps)
  * calendar (.ics)   – one all-day event per action on its target date, reminder 3 days before;
                        opens in Outlook, Google Calendar or Apple Calendar
  * draft e-mails     – one .eml per owner (opens in Outlook/Thunderbird as an unsent draft)
                        with that owner's actions and their own calendar file attached
  * tracker plan      – JSON file imported by the PeerReady Tracker PWA (offline, on-device)
  * progress import   – the Tracker's exported progress file is read back into the app
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import zipfile
from email.message import EmailMessage
from email.utils import formatdate

import pandas as pd

PLAN_SCHEMA = "peerready.plan.v1"
PROGRESS_SCHEMA = "peerready.progress.v1"
DAYS = {"High": 30, "Medium": 60, "Low": 90}
STATUSES = ("Open", "In progress", "Done")


# ------------------------------------------------------------------ plan
def build_plan(findings, ds, start: dt.date) -> pd.DataFrame:
    """Actions for every Gap/Partial, with owner, e-mail and target date from `start`."""
    prof = ds.profile
    partners = prof.get("partners", {})
    emails = prof.get("partner_emails", {})
    qc, indep = prof.get("qc_partner"), prof.get("independence_partner") or prof.get("qc_partner")
    reg = ds.register.set_index("eng_id")
    rows = []
    for f in findings:
        if f.status not in ("Gap", "Partial"):
            continue
        if f.scope == "FIRM":
            code = indep if f.check_id.startswith("B2") else qc
            role = "Independence partner" if f.check_id.startswith("B2") else "QC partner"
        else:
            code = reg.loc[f.scope, "partner"] if f.scope in reg.index else qc
            role = "Engagement partner"
        pr = f.severity.title()
        rows.append(dict(
            id=f"{f.scope}-{f.check_id}", priority=pr, scope=f.scope, check_id=f.check_id,
            gap=f.evidence, action=f.recommendation, owner=partners.get(code, role), owner_role=role,
            owner_email=emails.get(code, ""), target_date=start + dt.timedelta(days=DAYS[pr]), status="Open",
        ))
    order = {"High": 0, "Medium": 1, "Low": 2}
    df = pd.DataFrame(rows)
    return df.sort_values(["priority", "scope"], key=lambda s: s.map(order) if s.name == "priority" else s,
                          ignore_index=True) if not df.empty else df


def plan_id(ds, result, start) -> str:
    raw = f"{ds.profile.get('firm_name')}|{result['as_of']}|{start}|{result['scores']['overall']}"
    return "PR-" + hashlib.sha1(raw.encode()).hexdigest()[:10].upper()


# ------------------------------------------------------------------ calendar
def _esc(s: str) -> str:
    return str(s).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> str:
    """RFC 5545: lines longer than 75 octets are folded with CRLF + space."""
    b = line.encode("utf-8")
    if len(b) <= 75:
        return line
    out, cur = [], b""
    for ch in line:
        e = ch.encode("utf-8")
        if len(cur) + len(e) > (75 if not out else 74):
            out.append(cur.decode("utf-8"))
            cur = b""
        cur += e
    out.append(cur.decode("utf-8"))
    return "\r\n ".join(out)


def build_ics(plan: pd.DataFrame, firm: str, pid: str) -> bytes:
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    L = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//PeerReady//Action Pack//EN", "CALSCALE:GREGORIAN",
         "METHOD:PUBLISH", f"X-WR-CALNAME:{_esc('PeerReady actions – ' + firm)}"]
    for r in plan.itertuples():
        d = pd.to_datetime(r.target_date).date()
        L += ["BEGIN:VEVENT", f"UID:{pid}-{r.id}@peerready.local", f"DTSTAMP:{stamp}",
              f"DTSTART;VALUE=DATE:{d:%Y%m%d}", f"DTEND;VALUE=DATE:{d + dt.timedelta(days=1):%Y%m%d}",
              f"SUMMARY:{_esc(f'[{r.priority}] {r.check_id} {r.scope} – {r.action}')}",
              f"DESCRIPTION:{_esc(f'Gap: {r.gap}' + chr(10) + f'Action: {r.action}' + chr(10) + f'Owner: {r.owner}' + chr(10) + f'Plan: {pid}')}",
              f"CATEGORIES:PeerReady,{r.priority}", "TRANSP:TRANSPARENT",
              "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_esc('Due in 3 days: ' + r.check_id)}",
              "TRIGGER:-P3D", "END:VALARM", "END:VEVENT"]
    L.append("END:VCALENDAR")
    return ("\r\n".join(_fold(x) for x in L) + "\r\n").encode("utf-8")


# ------------------------------------------------------------------ e-mails
def build_emails(plan: pd.DataFrame, firm: str, pid: str, sender: str = "") -> dict[str, bytes]:
    out = {}
    for owner, grp in plan.groupby("owner", sort=False):
        to = grp.owner_email.iloc[0]
        high = int((grp.priority == "High").sum())
        m = EmailMessage()
        m["To"] = to
        if sender:
            m["From"] = sender
        m["Subject"] = f"PeerReady – {len(grp)} peer-review action(s) assigned to you ({high} high priority)"
        m["Date"] = formatdate(localtime=True)
        m["X-Unsent"] = "1"                                  # Outlook opens it as an editable draft
        first = owner.replace("CA ", "").split(" (")[0].split()[0]
        lines = [f"Dear {first},", "",
                 f"As part of our pre-peer-review readiness assessment ({firm}), the following actions are assigned to you:", ""]
        for r in grp.itertuples():
            lines.append(f"- [{r.priority}] {r.check_id} ({r.scope}) – {r.action}  | due {pd.to_datetime(r.target_date):%d %b %Y}")
        lines += ["", "Calendar reminders are attached. Please update progress in the PeerReady Tracker.", "",
                  "Regards,", "Quality Control Partner", "", f"Plan ref: {pid} · self-assessment aid, not a peer review opinion."]
        m.set_content("\n".join(lines))
        rows = "".join(
            f"<tr><td>{r.priority}</td><td>{r.check_id}</td><td>{r.scope}</td><td>{_h(r.action)}</td>"
            f"<td>{pd.to_datetime(r.target_date):%d %b %Y}</td></tr>" for r in grp.itertuples())
        html = (f"<p>Dear {_h(first)},</p><p>As part of our pre-peer-review readiness assessment ({_h(firm)}), the following "
                f"<b>{len(grp)}</b> action(s) are assigned to you ({high} high priority):</p>"
                '<table border="1" cellpadding="6" cellspacing="0" style="border-collapse:collapse;font-family:Calibri,Arial;font-size:13px">'
                '<tr style="background:#0f766e;color:#fff"><th>Priority</th><th>Check</th><th>Scope</th><th>Action</th><th>Due</th></tr>'
                f"{rows}</table><p>Calendar reminders are attached. Please update progress in the PeerReady Tracker.</p>"
                f"<p>Regards,<br>Quality Control Partner</p><p style='color:#777;font-size:11px'>Plan ref: {pid} · "
                "self-assessment aid, not a peer review opinion.</p>")
        m.add_alternative(html, subtype="html")
        m.add_attachment(build_ics(grp, firm, pid), maintype="text", subtype="calendar", filename="PeerReady_actions.ics")
        safe = "".join(ch for ch in owner if ch.isalnum() or ch in " -_").strip().replace(" ", "_")
        out[f"Draft_to_{safe}.eml"] = bytes(m)
    return out


def _h(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ------------------------------------------------------------------ tracker plan / progress
def tracker_plan(plan: pd.DataFrame, ds, result, pid: str) -> bytes:
    sc = result["scores"]
    doc = {
        "schema": PLAN_SCHEMA, "plan_id": pid, "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "firm_name": ds.profile.get("firm_name"), "frn": ds.profile.get("frn"),
        "assessment": {"as_of": str(result["as_of"]), "overall": sc["overall"], "band": sc["band"],
                       "elements": {f"{k} {sc['names'][k]}": v for k, v in sc["elements"].items()}},
        "actions": [{**{k: (str(v) if k == "target_date" else v) for k, v in r.items()}, "comment": ""}
                    for r in plan.to_dict("records")],
    }
    return json.dumps(doc, indent=1, ensure_ascii=False).encode("utf-8")


def read_progress(raw: bytes, expected_plan: str | None = None) -> tuple[dict, pd.DataFrame]:
    """Validate a progress file exported by the Tracker and return (meta, actions frame)."""
    doc = json.loads(raw)
    if doc.get("schema") != PROGRESS_SCHEMA:
        raise ValueError("Not a PeerReady Tracker progress file.")
    if expected_plan and doc.get("plan_id") != expected_plan:
        raise ValueError(f"Progress file is for plan {doc.get('plan_id')}, not the current plan {expected_plan}.")
    df = pd.DataFrame(doc.get("actions", []))
    if df.empty or not {"id", "status"} <= set(df.columns):
        raise ValueError("Progress file has no actions.")
    bad = set(df.status) - set(STATUSES)
    if bad:
        raise ValueError(f"Unknown status values: {bad}")
    df["target_date"] = pd.to_datetime(df["target_date"]).dt.date
    return doc, df


def progress_summary(df: pd.DataFrame, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    late = (df.status != "Done") & (df.target_date < today)
    return {"total": len(df), "done": int((df.status == "Done").sum()),
            "in_progress": int((df.status == "In progress").sum()), "open": int((df.status == "Open").sum()),
            "overdue": int(late.sum()), "pct_done": round(100 * (df.status == "Done").mean(), 1) if len(df) else 0.0,
            "high_open": int(((df.priority == "High") & (df.status != "Done")).sum())}


def pack_zip(plan, ds, result, pid, sender="") -> bytes:
    firm = ds.profile.get("firm_name", "")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("PeerReady_actions_all.ics", build_ics(plan, firm, pid))
        for n, b in build_emails(plan, firm, pid, sender).items():
            z.writestr(f"draft_emails/{n}", b)
        z.writestr("PeerReady_tracker_plan.json", tracker_plan(plan, ds, result, pid))
        z.writestr("README.txt",
                   f"PeerReady action pack – plan {pid}\r\n\r\n"
                   "1. PeerReady_actions_all.ics  – double-click to add every action to your calendar (3-day reminders).\r\n"
                   "2. draft_emails/*.eml          – double-click; opens in Outlook as a draft to each owner, calendar attached.\r\n"
                   "3. PeerReady_tracker_plan.json – open the PeerReady Tracker app → Import plan.\r\n"
                   "   Later: Tracker → Export progress → PeerReady app tab 7 → Import progress.\r\n")
    return buf.getvalue()
