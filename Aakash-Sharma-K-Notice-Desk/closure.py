"""Notice to Closure: what happens after a notice arrives.

Documents to ask the client, what has been received, hearings, the order, the
appeal date and pre-deposit, the appeal draft and the office diary. Nothing is
sent or filed from here.

Self test:  python closure.py --selftest
"""
import json
import math
import os
import re
import sys
from datetime import date, datetime
from pathlib import Path

import gst_notice_desk as core
import replies

STAGES = ("Notice", "Ask client", "Collect documents", "Reply", "Hearing", "Order", "Appeal or close")


# ------------------------------------------------------------ storage
def _db(root):
    db = core.sqlite3.connect(Path(root) / "closure.db")
    db.execute("CREATE TABLE IF NOT EXISTS track(key TEXT PRIMARY KEY, data TEXT)")
    return db


def load(root, key):
    db = _db(root)
    row = db.execute("SELECT data FROM track WHERE key=?", (key,)).fetchone()
    db.close()
    data = {"asked": "", "received": {}, "extra": [], "hearings": [], "order": {}, "replied": "",
            "appeal_filed": "", "closed": ""}
    data.update(json.loads(row[0]) if row else {})
    return data


def save(root, key, data):
    db = _db(root)
    db.execute("INSERT OR REPLACE INTO track VALUES(?,?)", (key, json.dumps(data)))
    db.commit()
    db.close()


# ------------------------------------------------------------ one shape for both taxes
def _fy(text):
    found = re.search(r"(20\d\d)\s*-\s*(\d\d)", text or "")
    return f"{found.group(1)}-{found.group(2)}" if found else ""


def from_gst(root, case):
    return {"key": f"GST|{case['gstin']}|{case['case_id']}", "tax": "GST", "client": case["client"],
            "gstin": case["gstin"], "pan": case["gstin"][2:12], "email": case["email"],
            "reference": f"Case ID {case['case_id']}", "section": case["section"] or "",
            "year": _fy(case["period"]), "period": case["period"] or "", "issued": case["notice_date"],
            "due": case["due_date"], "source": case, "queries": core.case_queries(Path(root), case),
            "folder": (Path(root) / case["docs"][0]["path"]).parent,
            "replied": case["position"] == "Reply filed - order awaited",
            "order_date": case["order_date"], "demand": case["total"] if case["order_date"] else None,
            "closed": case["position"] in core.CLOSED[:2]}


def from_it(root, item):
    import income_tax
    source = income_tax.base(root) / item["path"]
    text = "\n".join(core.read_pdf(source)) if source.exists() and not item["locked"] else ""
    year = re.match(r"(20\d\d)", item.get("year") or "")
    fy = f"{int(year.group(1)) - 1}-{year.group(1)[2:]}" if year else ""  # assessment year -> financial year
    return {"key": f"IT|{item['pan']}|{item['hash']}", "tax": "Income tax", "client": item["client"],
            "gstin": "", "pan": item["pan"], "email": item["email"], "reference": f"DIN {item['din'] or '-'}",
            "section": item["section"] or "", "year": fy, "period": f"AY {item['year']}" if item["year"] else "",
            "issued": item["issued"], "due": item["due"], "source": item,
            "queries": replies.read_queries(text), "folder": source.parent,
            "replied": item["position"] == "Reply filed", "order_date": "", "demand": item["demand"],
            "closed": item["position"] == "Closed"}


def needed(case):
    """Documents the client has to give, from the questions in the notice."""
    if case["tax"] == "GST":
        year = int(case["year"][:4]) if case["year"] else 0
        blocks = [replies.GST[k][1](year) for k in replies.auto_gst(case["source"], case["queries"])]
    else:
        blocks = [replies.IT[replies.it_key(case["section"])]]
        blocks += [block for block, _ in replies.it_topics(case["queries"])]
    return list(dict.fromkeys(d for block in blocks for d in block["documents"]))


def documents(root, case):
    """[(name, received on)]"""
    data = load(root, case["key"])
    return [(n, data["received"].get(n, "")) for n in dict.fromkeys(needed(case) + data["extra"])]


def progress(root, case):
    """(stages done, current stage, next action)"""
    data, docs = load(root, case["key"]), documents(root, case)
    pending = [n for n, on in docs if not on]
    order = data["order"].get("served") or case["order_date"]
    replied = data["replied"] or case["replied"]
    closed = data["closed"] or data["appeal_filed"] or case["closed"]
    done = {"Notice"}
    if data["asked"] or replied or order:
        done.add("Ask client")
    if (docs and not pending) or replied or order:
        done.add("Collect documents")
    if replied or order:
        done.add("Reply")
    if data["hearings"] or order:
        done.add("Hearing")
    if order:
        done.add("Order")
    if closed:
        done = set(STAGES)
    by = f" by {core.dmy(case['due'])}" if case["due"] else ""
    if closed:
        current, action = "Appeal or close", "Nothing pending on this case."
    elif order:
        last = appeal(case["tax"], data["order"]).get("by") if data["order"].get("served") else ""
        current = "Appeal or close"
        action = (f"Decide on appeal. File by {core.dmy(last)}." if last
                  else "Enter the date the order was served to get the appeal date.")
    elif replied:
        upcoming = sorted(d for d, _ in data["hearings"] if d >= date.today().isoformat())
        current = "Hearing"
        action = f"Attend the hearing on {core.dmy(upcoming[0])}." if upcoming else "Watch for a hearing notice or order."
    elif not data["asked"]:
        current, action = "Ask client", f"Ask the client for {len(pending)} document(s). Reply is due{by}."
    elif pending:
        current, action = "Collect documents", f"{len(pending)} document(s) awaited. Reply is due{by}."
    else:
        current, action = "Reply", f"Draft the reply and file it on the portal{by}."
    return done, current, action


# ------------------------------------------------------------ appeal
def appeal(tax_type, order):
    """Last date and pre-deposit from the date of service of the order."""
    served = order.get("served")
    if not served:
        return {}
    tax, penalty = order.get("tax") or 0, order.get("penalty") or 0
    if tax_type == "GST":
        by = core.add_months(served, 3)
        base, on = (tax, "disputed tax") if tax else (penalty, "disputed penalty")
        return {"by": by, "condone": core.add_months(served, 4), "form": "FORM GST APL-01", "section": "107",
                "deposit": math.ceil(base * 0.10),
                "note": f"10% of {on} under section 107(6), subject to the statutory ceiling. Admitted amounts are "
                        "payable in full. A further month may be condoned."}
    return {"by": core.days_after(served, 30), "condone": "", "form": "Form 35", "section": "246A", "deposit": 0,
            "note": "No pre-deposit, but tax on the returned income must have been paid. Stay of demand is applied "
                    "for separately, generally on payment of 20%. Delay needs sufficient cause."}


def appeal_draft(root, case):
    data = load(root, case["key"])
    order, plan = data["order"], appeal(case["tax"], data["order"])
    if not plan:
        raise ValueError("First enter and save the date the order was served.")
    gst = case["tax"] == "GST"
    if gst:
        year = int(case["year"][:4]) if case["year"] else 0
        blocks = [replies.GST[k][1](year) for k in replies.auto_gst(case["source"], case["queries"])]
    else:
        blocks = [b for b, _ in replies.it_topics(case["queries"])] or [replies.IT[replies.it_key(case["section"])]]
    money = lambda v: core.rupees(v) if v else "[amount]"
    add, doc = replies.add, replies.new_document()
    add(doc, "DRAFT FOR CA REVIEW. Not filed.", bold=True, align=2)
    add(doc, "Before the " + ("Appellate Authority" if gst else "Commissioner of Income-tax (Appeals)")
        + f"\n[designation / jurisdiction]\n\nAppeal under section {plan['section']} in {plan['form']}", bold=True)
    replies.grid(doc, [["Appellant", case["client"]], ["GSTIN" if gst else "PAN", case["gstin"] if gst else case["pan"]],
                       ["Period", case["period"] or "[period]"], ["Order no. and date", "[order no.] / [date]"],
                       ["Date of service", core.dmy(order["served"])], ["Last date to appeal", core.dmy(plan["by"])],
                       ["Tax in dispute", money(order.get("tax"))], ["Interest", money(order.get("interest"))],
                       ["Penalty", money(order.get("penalty"))]] +
                 ([["Pre-deposit", money(plan["deposit"])]] if gst else []), header=False)
    doc.add_heading("Statement of facts", 1)
    replies.numbered(doc, [
        "The appellant is engaged in [nature of business / source of income].",
        f"A notice dated {core.dmy(case['issued']) or '[date]'} ({case['reference']}) was issued"
        + (f" under section {case['section']}." if case["section"] else "."),
        "The appellant filed its reply on [date] with supporting documents.",
        f"The order was served on {core.dmy(order['served'])}. The appellant is aggrieved and files this appeal."])
    doc.add_heading("Grounds of appeal", 1)
    grounds = ["The order is bad in law and on facts, and is liable to be set aside.",
               "The order was passed without properly considering the reply and documents, and against natural justice."]
    grounds += [f"The authority erred on the issue of: {b['title']}." for b in blocks]
    grounds += ["Interest and penalty are not leviable.",
                "The appellant craves leave to add, alter or withdraw any ground."]
    replies.numbered(doc, grounds)
    doc.add_heading("Submissions on the grounds", 1)
    for index, block in enumerate(blocks, 1):
        replies.ground_section(doc, index, block, "[finding in the order on this issue]")
    doc.add_heading("Prayer", 1)
    replies.numbered(doc, ["The order be set aside and the demand, interest and penalty be deleted.",
                           "A personal hearing be granted.", "Recovery be stayed as the law permits."])
    add(doc, f"For {case['client']}\n\n\nAuthorised Signatory\n\nThrough: {core.FIRM}")
    add(doc, f"Check before filing: {plan['note']} Confirm the date of service, every figure and each provision.")
    path = core.next_free(case["folder"], f"DRAFT_appeal_{core.safe(case['reference'])[:40]}")
    doc.save(path)
    return path


def mark_awaited(root, key, doc):
    """In a reply draft, flag enclosures the client has not yet given (once tracking has begun)."""
    data = load(root, key)
    if not (data["asked"] or data["received"]):
        return
    for table in doc.tables:
        if len(table.columns) == 3 and table.cell(0, 1).text == "Document":
            for row in table.rows[1:]:
                name = row.cells[1].text
                if name not in data["received"] and name not in ("Copy of the notice", "Letter of authority"):
                    run = row.cells[1].paragraphs[0].add_run(" [awaited from client]")
                    run.font.highlight_color = replies.WD_COLOR_INDEX.YELLOW


def request_email(root, case):
    pending = [n for n, on in documents(root, case) if not on]
    if not pending:
        raise ValueError("Nothing is pending from the client.")
    subject = f"Documents needed: {case['tax']} notice {case['reference']} - {case['client']}"
    body = (f"Dear Sir / Madam,\n\nA {case['tax']} notice has been received for {case['period'] or 'your account'}. "
            f"The reply is due on {core.dmy(case['due']) or '[date]'}.\n\nPlease send us the following:\n\n"
            + "\n".join(f"{i}. {n}" for i, n in enumerate(pending, 1))
            + f"\n\nPlease send them at least three days before the due date.\n\nRegards,\n{core.FIRM}")
    return subject, body


def diary(root):
    """Dates coming up across all cases: [(date, client, tax, what)]"""
    import income_tax
    out = []
    items = [from_gst(root, c) for c in core.cases(Path(root))]
    items += [from_it(root, i) for i in income_tax.records(root)]
    for case in items:
        data = load(root, case["key"])
        if data["closed"] or data["appeal_filed"] or case["closed"]:
            continue
        order = data["order"]
        if order.get("served"):
            out.append((appeal(case["tax"], order)["by"], case["client"], case["tax"], "Appeal last date"))
        elif case["order_date"]:
            out.append((appeal(case["tax"], {"served": case["order_date"]})["by"], case["client"], case["tax"],
                        "Appeal (from order date; confirm service)"))
        elif not (data["replied"] or case["replied"]) and case["due"]:
            out.append((case["due"], case["client"], case["tax"], "Reply due"))
        out += [(d, case["client"], case["tax"], "Hearing" + (f": {n}" if n else ""))
                for d, n in data["hearings"] if d >= date.today().isoformat()]
    return sorted(out)


# ------------------------------------------------------------ screens
def parse_date(text):
    try:
        return datetime.strptime(text.strip().replace("/", "-"), "%d-%m-%Y").date().isoformat()
    except ValueError:
        raise ValueError("Type the date as DD-MM-YYYY.")


def amount(text):
    text = text.replace(",", "").strip()
    return float(text) if text else 0


def open_file(path):
    if os.name == "nt":
        os.startfile(path)


def diary_window(win, root):
    import tkinter as tk
    import ui
    box = tk.Toplevel(win)
    box.title("Office diary")
    box.geometry("900x480")
    box.configure(bg=ui.BG)
    holder, tree = ui.table(box, (("date", "DATE", 110, "w"), ("left", "DAYS", 80, "w"), ("client", "CLIENT", 260, "w"),
                                  ("tax", "TAX", 100, "w"), ("what", "WHAT", 220, "w")))
    holder.pack(fill="both", expand=True, padx=18, pady=18)
    tree.tag_configure("late", foreground=ui.RED)
    for when, client, tax, what in diary(root):
        left = (date.fromisoformat(when) - date.today()).days
        tree.insert("", "end", tags=("late",) if left < 0 else (), values=(
            core.dmy(when), "overdue" if left < 0 else left, client, tax, what))
    return box


def case_window(win, root, case, actions, say):
    """actions: {"reply": fn, "adjourn": fn} using the case already chosen in the list."""
    import tkinter as tk
    from tkinter import messagebox, ttk
    import customtkinter as ctk
    import ui

    box = tk.Toplevel(win)
    box.title(f"{case['client']} - {case['reference']}")
    scale = max(1.0, box.winfo_fpixels("1i") / 96)
    box.geometry(f"{int(940 * scale)}x{int(min(700 * scale, box.winfo_screenheight() - 90))}")
    box.configure(bg=ui.BG)
    page = ctk.CTkScrollableFrame(box, fg_color=ui.BG)
    page.pack(fill="both", expand=True, padx=10, pady=10)

    def guard(action):
        def run(*_):
            try:
                action()
            except Exception as exc:
                messagebox.showerror("Case", str(exc), parent=box)
        return run

    def label(parent, text, size=13, colour=ui.TEXT, bold=False, **pack):
        widget = ctk.CTkLabel(parent, text=text, text_color=colour, anchor="w", justify="left",
                              font=ui.head(size) if bold else ui.font(size), wraplength=820)
        widget.pack(**{"anchor": "w", "padx": 18, **pack})
        return widget

    def section(title):
        card = ui.card(page)
        card.pack(fill="x", padx=8, pady=6)
        label(card, title, 15, bold=True, pady=(12, 4))
        return card

    def row(parent):
        line = ctk.CTkFrame(parent, fg_color="transparent")
        line.pack(fill="x", padx=18, pady=(4, 12))
        return line

    def button(parent, text, action, kind="soft"):
        ui.button(parent, text, guard(action), kind).pack(side="left", padx=(0, 8))

    def field(parent, hint, value="", width=150):
        entry = ctk.CTkEntry(parent, width=width, height=36, placeholder_text=hint, font=ui.font(13),
                             border_width=1, border_color=ui.LINE)
        if value:
            entry.insert(0, value)
        entry.pack(side="left", padx=(0, 8))
        return entry

    def change(**values):
        data = load(root, case["key"])
        data.update(values)
        save(root, case["key"], data)
        draw()

    def draw():
        for child in page.winfo_children():
            child.destroy()
        data = load(root, case["key"])
        done, current, action = progress(root, case)
        top = section(f"{case['client']}   |   {case['tax']} {case['section']}   |   {case['period'] or 'period not read'}")
        strip = row(top)
        for name in STAGES:
            here = name == current and len(done) < len(STAGES)
            ctk.CTkLabel(strip, text=("\u2713 " if name in done else "") + name, corner_radius=8, height=28,
                         fg_color=ui.SOFT if here else ui.CARD, font=ui.head(12) if here else ui.font(12),
                         text_color=ui.BLUE if here else ui.TEXT if name in done else ui.MUTED
                         ).pack(side="left", padx=(0, 4))
        label(top, "Next: " + action, 13, ui.BLUE, True, pady=(0, 12))

        card = section("1.  Documents from the client")
        for name, on in documents(root, case):
            var = tk.BooleanVar(value=bool(on))

            def tick(name=name, var=var):
                fresh = load(root, case["key"])
                if var.get():
                    fresh["received"][name] = date.today().isoformat()
                else:
                    fresh["received"].pop(name, None)
                change(received=fresh["received"])

            ctk.CTkCheckBox(card, text=name + (f"   (received {core.dmy(on)})" if on else ""), variable=var,
                            command=guard(tick), font=ui.font(13), text_color=ui.TEXT, checkbox_width=18,
                            checkbox_height=18, border_width=2).pack(anchor="w", padx=20, pady=3)
        line = row(card)
        extra = field(line, "Add another document", width=260)
        button(line, "Add", lambda: extra.get().strip() and change(extra=data["extra"] + [extra.get().strip()]))
        button(line, "Draft request email", ask, "primary")
        button(line, "Get from portal", portal)

        card = section("2.  Reply")
        line = row(card)
        button(line, "Draft reply", actions["reply"], "primary")
        button(line, "Adjournment", actions["adjourn"])
        if data["replied"] or case["replied"]:
            label(card, "Reply marked as filed.", 12, ui.MUTED, pady=(0, 10))
        else:
            button(line, "Mark reply filed", lambda: change(replied=date.today().isoformat()))

        card = section("3.  Hearings")
        for when, note in sorted(data["hearings"]):
            label(card, f"{core.dmy(when)}   {note}", pady=1)
        line = row(card)
        when = field(line, "DD-MM-YYYY", width=130)
        note = field(line, "Note (officer, mode, adjourned to...)", width=360)
        button(line, "Add hearing", lambda: change(hearings=data["hearings"] + [[parse_date(when.get()), note.get().strip()]]))

        card = section("4.  Order and appeal")
        order = data["order"]
        label(card, "Date the order was served, and the amounts in dispute (Rs.)", 12, ui.MUTED)
        line = row(card)
        served = field(line, "Served DD-MM-YYYY", core.dmy(order.get("served") or case["order_date"]), 150)
        fields = [field(line, hint, f"{order[key]:.0f}" if order.get(key) else "", 130)
                  for hint, key in (("Tax", "tax"), ("Interest", "interest"), ("Penalty", "penalty"))]

        def keep():
            tax, interest, penalty = [amount(f.get()) for f in fields]
            change(order={"served": parse_date(served.get()), "tax": tax, "interest": interest, "penalty": penalty})

        button(line, "Save order", keep, "primary")
        plan = appeal(case["tax"], order)
        if plan:
            label(card, f"Appeal by {core.dmy(plan['by'])} in {plan['form']}"
                  + (f"   |   Pre-deposit {core.rupees(plan['deposit'])}" if case["tax"] == "GST" else ""), 14, bold=True)
            label(card, plan["note"] + " Check the date and amount before acting.", 12, ui.MUTED)
        line = row(card)
        button(line, "Draft appeal", draft, "primary")
        button(line, "Mark appeal filed", lambda: change(appeal_filed=date.today().isoformat()))
        button(line, "Close case", lambda: change(closed=date.today().isoformat()))
        button(line, "Reopen", lambda: change(closed="", appeal_filed=""))

    def draft():
        path = appeal_draft(root, case)
        say(f"Appeal draft saved: {path.name}")
        open_file(path)

    def portal():
        import fetch
        fetch.window(box, root, case, say)

    def ask():
        subject_text, body_text = request_email(root, case)
        form = tk.Toplevel(box)
        form.title("Review the request (nothing is sent)")
        to, subject = ttk.Entry(form, width=90), ttk.Entry(form, width=90)
        for text, widget, value in (("To", to, case["email"]), ("Subject", subject, subject_text)):
            tk.Label(form, text=text).pack(anchor="w", padx=8)
            widget.insert(0, value)
            widget.pack(padx=8, fill="x")
        body = tk.Text(form, width=90, height=18, wrap="word")
        body.insert("1.0", body_text)
        body.pack(padx=8, pady=6)

        def create():
            from email.message import EmailMessage
            message = EmailMessage()
            message["To"], message["Subject"], message["X-Unsent"] = to.get().strip(), subject.get().strip(), "1"
            message.set_content(body.get("1.0", "end-1c"))
            path = case["folder"] / f"REQUEST_documents_{datetime.now():%d%m%Y_%H%M%S}.eml"
            path.write_bytes(message.as_bytes())
            form.destroy()
            change(asked=date.today().isoformat())
            say(f"Request draft saved (not sent): {path.name}")
            open_file(path)

        ui.button(form, "Save email draft", guard(create)).pack(pady=(0, 8))

    draw()
    box.redraw = draw
    return box


# ------------------------------------------------------------ self test
def selftest():
    import tempfile
    failures = []

    def check(name, ok):
        print(("PASS " if ok else "FAIL ") + name)
        ok or failures.append(name)

    order = {"served": "2026-11-30", "tax": 200000, "penalty": 20000}
    g = appeal("GST", order)
    check("GST appeal date and deposit", (g["by"], g["deposit"]) == ("2027-02-28", 20000))
    check("GST penalty-only deposit", appeal("GST", {"served": "2026-12-01", "penalty": 55555})["deposit"] == 5556)
    check("income tax appeal date", appeal("Income tax", order)["by"] == "2026-12-30")
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        core.import_clients(root, core.make_demo(root), "demo")
        core.process_inbox(root)
        case = from_gst(root, core.cases(root)[0])
        check("documents listed", len(documents(root, case)) >= 3)
        check("starts at ask client", progress(root, case)[1] == "Ask client")
        check("request lists documents", "1. " in request_email(root, case)[1])
        data = load(root, case["key"])
        data["asked"] = "2026-12-31"
        data["received"] = {documents(root, case)[0][0]: "2026-12-31"}
        data["hearings"] = [["2099-01-05", "PO"]]
        save(root, case["key"], data)
        check("collecting", progress(root, case)[1] == "Collect documents")
        import income_tax
        income_tax.make_demo(root)
        check("diary", any(w.startswith("Hearing") for *_, w in diary(root)) and len(diary(root)) >= 4)
        data["order"] = order
        save(root, case["key"], data)
        check("appeal stage", progress(root, case)[1] == "Appeal or close")
        check("appeal draft", appeal_draft(root, case).stat().st_size > 5000)
        for item in income_tax.records(root):
            it = from_it(root, item)
            d = load(root, it["key"])
            d["order"] = order
            save(root, it["key"], d)
            appeal_draft(root, it)
        check("income tax drafts", True)
    return 1 if failures else 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
