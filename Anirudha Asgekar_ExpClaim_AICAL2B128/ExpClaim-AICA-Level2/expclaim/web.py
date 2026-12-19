"""Flask web interface. Served on 127.0.0.1 only."""
import re
import secrets
from datetime import date
from pathlib import Path

from flask import (Flask, abort, flash, g, redirect, render_template, request, send_file, session, url_for)

from . import claims, db, months, storage, tagging
from .config import paths
from .importers import parse, service, upi
from .reports import service as reports
from .util import (gstin_valid, hash_password, inr, mask_account, month_bounds, now_iso, parse_date, parse_ym,
                   to_paise, verify_password, ym)

IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")

# kind -> (table, title, fields). Field: (column, label, type, required)
MASTERS = {
    "banks": ("bank_accounts", "Bank accounts", [
        ("bank", "Bank", "text", True), ("branch", "Branch", "text", False), ("holder", "Holder", "text", True),
        ("account_no", "Account number", "text", True), ("ifsc", "IFSC", "text", False),
        ("acct_type", "Type", "select:Savings,Current,OD/CC,NRO,NRE", False)]),
    "cards": ("cards", "Credit cards", [
        ("issuer", "Issuer", "text", True), ("last4", "Last four digits only", "text", True),
        ("statement_day", "Statement day (1-31)", "number", True),
        ("pay_bank_account_id", "Bill paid from", "fk:bank_accounts", False)]),
    "upi": ("upi_ids", "UPI IDs", [
        ("vpa", "UPI ID", "text", True), ("bank_account_id", "Debits bank account", "fk:bank_accounts", True)]),
    "fastags": ("fastags", "FASTag", [
        ("issuer", "Issuer", "text", True), ("vehicle_no", "Vehicle number", "text", True)]),
    "clients": ("clients", "Clients", [
        ("name", "Name", "text", True), ("gstin", "GSTIN", "text", False), ("location", "Location", "text", False)]),
    "categories": ("categories", "Categories", [
        ("name", "Name", "text", True), ("scope", "Scope", "select:Firm,Personal,Both", True),
        ("gst_treatment", "GST treatment", "select:normal,blocked_17_5,non_gst", True),
        ("block_note", "GST note (e.g. S.17(5)(b)(i) food)", "text", False),
        ("line_limit", "Per-line limit (Rs)", "money", False),
        ("is_fuel", "Fuel category", "check", False), ("is_toll", "Toll category", "check", False)]),
}


def create_app(data_dir=None, testing=False) -> Flask:
    app = Flask(__name__)
    p = paths(data_dir)
    p["root"].mkdir(parents=True, exist_ok=True)
    db.init_db(p["db"]).close()
    if not p["secret"].exists():
        p["secret"].write_text(secrets.token_hex(32))
    app.config.update(SECRET_KEY=p["secret"].read_text().strip(), PATHS=p, TESTING=testing,
                      SESSION_COOKIE_SAMESITE="Strict", SESSION_COOKIE_HTTPONLY=True,
                      MAX_CONTENT_LENGTH=50 * 1024 * 1024)

    # ---------------- request plumbing ----------------
    @app.before_request
    def before():
        g.con = db.connect(p["db"])
        if request.method == "POST" and request.endpoint not in ("static",):
            if request.form.get("_csrf") != session.get("_csrf"):
                abort(400, "Form expired or invalid (CSRF check). Reload the page and try again.")
        open_endpoints = {"login", "setup", "static"}
        if request.endpoint in open_endpoints:
            return None
        if not db.get_setting(g.con, "password_hash"):
            return redirect(url_for("setup"))
        if not session.get("auth"):
            return redirect(url_for("login"))
        if "ym" in request.args:
            try:
                parse_ym(request.args["ym"])
                session["ym"] = request.args["ym"]
            except ValueError:
                pass
        return None

    @app.teardown_request
    def teardown(exc):
        con = g.pop("con", None)
        if con:
            con.close()

    @app.context_processor
    def ctx():
        if "_csrf" not in session:
            session["_csrf"] = secrets.token_hex(16)
        y, m = current_ym()
        return {"csrf": session["_csrf"], "inr": inr, "mask": mask_account, "cur_ym": ym(y, m),
                "show_backlog": db.get_setting(g.con, "show_backlog", "1") == "1",
                "ym_options": [r["ym"] for r in months.backlog(g.con)][::-1] if session.get("auth") else []}

    def current_ym():
        """Selected month; on first view, the latest month that has lines (else the current month)."""
        if session.get("ym"):
            return parse_ym(session["ym"])
        latest = g.con.execute("SELECT MAX(substr(txn_date,1,7)) FROM transactions").fetchone()[0]
        if latest:
            session["ym"] = latest
            return parse_ym(latest)
        t = date.today()
        return t.year, t.month

    def sources():
        con = g.con
        out = [(f"bank:{r['id']}", f"Bank - {r['bank']} {mask_account(r['account_no'])}")
               for r in con.execute("SELECT * FROM bank_accounts WHERE active=1")]
        out += [(f"card:{r['id']}", f"Card - {r['issuer']} XX{r['last4']}")
                for r in con.execute("SELECT * FROM cards WHERE active=1")]
        out += [(f"fastag:{r['id']}", f"FASTag - {r['issuer']} {r['vehicle_no']}")
                for r in con.execute("SELECT * FROM fastags WHERE active=1")]
        return out

    # ---------------- auth ----------------
    @app.route("/setup", methods=["GET", "POST"])
    def setup():
        if db.get_setting(g.con, "password_hash"):
            return redirect(url_for("login"))
        if request.method == "POST":
            pw, pw2 = request.form.get("password", ""), request.form.get("password2", "")
            if len(pw) < 10 or pw != pw2:
                flash("Password must be at least 10 characters and both entries must match.", "error")
            else:
                db.set_setting(g.con, "password_hash", hash_password(pw))
                db.set_setting(g.con, "claimant_name", request.form.get("claimant", "").strip())
                session["auth"] = True
                flash("Password set. Complete the firm and master setup next.", "ok")
                return redirect(url_for("firm"))
        return render_template("setup.html")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            if verify_password(request.form.get("password", ""), db.get_setting(g.con, "password_hash", "")):
                session.clear()
                session["auth"] = True
                return redirect(url_for("dashboard"))
            flash("Wrong password.", "error")
        return render_template("login.html")

    @app.route("/logout", methods=["POST"])
    def logout():
        session.clear()
        return redirect(url_for("login"))

    # ---------------- dashboard ----------------
    @app.route("/")
    def dashboard():
        y, m = current_ym()
        lo, hi = month_bounds(y, m)
        con = g.con
        counts = con.execute(
            "SELECT COUNT(*) total, SUM(review_status='pending') pending, "
            "SUM(review_status='reviewed' AND firm_personal='Firm' AND kind='expense') firm, "
            "SUM(review_status='reviewed' AND firm_personal='Personal' AND kind='expense') personal, "
            "SUM(kind='transfer') transfers FROM transactions WHERE txn_date BETWEEN ? AND ?", (lo, hi)).fetchone()
        unmatched = con.execute("SELECT COUNT(*) FROM upi_captures WHERE matched_txn_id IS NULL").fetchone()[0]
        with_data = con.execute("SELECT substr(txn_date,1,7) ym, COUNT(*) n FROM transactions "
                                "GROUP BY ym ORDER BY ym DESC").fetchall()
        return render_template("dashboard.html", status=months.month_status(con, y, m), counts=counts,
                               cards=months.card_statement_check(con, y, m), unmatched=unmatched,
                               nxt=months.next_to_process(con),
                               claims_=con.execute("SELECT * FROM claims WHERE ym=? ORDER BY id", (ym(y, m),)).fetchall(),
                               retention=len(storage.retention_review(con)["transactions"]), with_data=with_data,
                               data_root=p["root"])

    # ---------------- masters ----------------
    @app.route("/firm", methods=["GET", "POST"])
    def firm():
        con = g.con
        if request.method == "POST":
            gstin = request.form.get("gstin", "").strip().upper()
            if gstin and not gstin_valid(gstin):
                flash("GSTIN fails format/check-digit validation.", "error")
            else:
                con.execute("UPDATE firm SET name=?, gstin=?, approver=? WHERE id=1",
                            (request.form.get("name", "").strip(), gstin or None, request.form.get("approver", "").strip()))
                db.set_setting(con, "claimant_name", request.form.get("claimant", "").strip())
                db.set_setting(con, "claimant_designation", request.form.get("designation", "").strip())
                db.set_setting(con, "payout_account_id", request.form.get("payout_account_id", ""))
                con.commit()
                flash("Saved.", "ok")
                return redirect(url_for("firm"))
        return render_template("firm.html", firm=con.execute("SELECT * FROM firm WHERE id=1").fetchone(),
                               banks=con.execute("SELECT * FROM bank_accounts WHERE active=1").fetchall(),
                               claimant=db.get_setting(con, "claimant_name", ""),
                               designation=db.get_setting(con, "claimant_designation", ""),
                               payout=db.get_setting(con, "payout_account_id", ""))

    @app.route("/masters/<kind>", methods=["GET", "POST"])
    def masters(kind):
        if kind not in MASTERS:
            abort(404)
        table, title, fields = MASTERS[kind]
        con = g.con
        edit_id = request.values.get("id", type=int)
        if request.method == "POST":
            values, errors = {}, []
            for col, label, ftype, req in fields:
                raw = request.form.get(col, "").strip()
                if ftype == "check":
                    values[col] = 1 if raw else 0
                    continue
                if req and not raw:
                    errors.append(f"{label} is required.")
                    continue
                if ftype == "money":
                    try:
                        values[col] = to_paise(raw) if raw else None
                    except ValueError:
                        errors.append(f"{label}: invalid amount.")
                elif ftype.startswith("fk:") or ftype == "number":
                    values[col] = int(raw) if raw else None
                else:
                    values[col] = raw or None
            values["active"] = 1 if request.form.get("active", "1") == "1" else 0
            errors += validate_master(kind, values)
            if not errors:
                cols = list(values)
                try:
                    if edit_id:
                        con.execute(f"UPDATE {table} SET {', '.join(c + '=?' for c in cols)} WHERE id=?",
                                    [values[c] for c in cols] + [edit_id])
                    else:
                        con.execute(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                                    [values[c] for c in cols])
                    con.commit()
                    flash("Saved.", "ok")
                    return redirect(url_for("masters", kind=kind))
                except Exception as exc:          # unique / check constraints
                    errors.append(f"Not saved: {exc}")
            for e in errors:
                flash(e, "error")
        rows = con.execute(f"SELECT * FROM {table} ORDER BY active DESC, id").fetchall()
        editing = con.execute(f"SELECT * FROM {table} WHERE id=?", (edit_id,)).fetchone() if edit_id else None
        fk = {"bank_accounts": [(r["id"], f"{r['bank']} {mask_account(r['account_no'])}")
                                for r in con.execute("SELECT * FROM bank_accounts")]}
        return render_template("master.html", kind=kind, title=title, fields=fields, rows=rows, editing=editing,
                               fk=fk, kinds=MASTERS)

    def validate_master(kind, v):
        errs = []
        if kind == "banks" and v.get("ifsc"):
            v["ifsc"] = v["ifsc"].upper()
            if not IFSC_RE.match(v["ifsc"]):
                errs.append("IFSC must be 11 characters: 4 letters, 0, then 6 letters/digits.")
        if kind == "banks" and v.get("account_no") and not re.fullmatch(r"\d{6,20}", v["account_no"]):
            errs.append("Account number must be 6 to 20 digits.")
        if kind == "cards":
            if not re.fullmatch(r"\d{4}", v.get("last4") or ""):
                errs.append("Enter only the last four digits of the card.")
            if not (1 <= (v.get("statement_day") or 0) <= 31):
                errs.append("Statement day must be 1 to 31.")
        if kind == "clients" and v.get("gstin"):
            v["gstin"] = v["gstin"].upper()
            if not gstin_valid(v["gstin"]):
                errs.append("Client GSTIN fails format/check-digit validation.")
        if kind == "fastags" and v.get("vehicle_no"):
            v["vehicle_no"] = re.sub(r"\s", "", v["vehicle_no"]).upper()
        return errs

    # ---------------- import ----------------
    @app.route("/import", methods=["GET", "POST"])
    def import_view():
        con = g.con
        result = None
        if request.method == "POST":
            f = request.files.get("file")
            src = request.form.get("source", "")
            password = request.form.get("pdf_password") or None      # used in memory only, never stored
            try:
                stype, sid = src.split(":")
                sid = int(sid)
                if not f or not f.filename:
                    raise ValueError("Choose a file.")
                data = f.read()
                rows = parse.read_statement(data, f.filename, password)
                pf = request.form.get("period_from") or None
                pt = request.form.get("period_to") or None
                if pf:
                    pf = parse_date(pf)
                if pt:
                    pt = parse_date(pt)
                att, dup = storage.store_file(con, p["files"], data, f.filename, "statement",
                                              (pt or max(r["date"] for r in rows)) if rows else None)
                result = service.import_rows(con, stype, sid, rows, att, f.filename, pf, pt)
                result["duplicate_file"] = dup
                flash(f"Read {result['read']} lines: {result['added']} added, {result['skipped']} already in the app "
                      f"(skipped). UPI screenshots matched: {result['upi_matched']}.", "ok")
            except ValueError as exc:
                flash(str(exc), "error")
            finally:
                password = None
        recent = con.execute("SELECT * FROM imports ORDER BY id DESC LIMIT 15").fetchall()
        return render_template("import.html", sources=sources(), result=result, recent=recent)

    @app.route("/upi", methods=["GET", "POST"])
    def upi_view():
        con = g.con
        if request.method == "POST":
            f = request.files.get("file")
            try:
                if not f or not f.filename:
                    raise ValueError("Choose a screenshot.")
                data = f.read()
                text = ""
                fields = {"upi_ref": None, "amount": None, "txn_date": None, "payee": None}
                if upi.ocr_available():
                    text = upi.ocr_image(data)
                    fields = upi.parse_upi_text(text)
                # typed values override OCR
                if request.form.get("upi_ref"):
                    fields["upi_ref"] = re.sub(r"\D", "", request.form["upi_ref"])
                if request.form.get("amount"):
                    fields["amount"] = to_paise(request.form["amount"])
                if request.form.get("txn_date"):
                    fields["txn_date"] = parse_date(request.form["txn_date"])
                if request.form.get("payee"):
                    fields["payee"] = request.form["payee"].strip()
                att, dup = storage.store_file(con, p["files"], data, f.filename, "upi_screenshot", fields["txn_date"])
                if dup and con.execute("SELECT 1 FROM upi_captures WHERE attachment_id=?", (att,)).fetchone():
                    raise ValueError("This screenshot was already uploaded.")
                cid = con.execute("INSERT INTO upi_captures (attachment_id, upi_ref, amount, txn_date, payee, ocr_text, "
                                  "created_at) VALUES (?,?,?,?,?,?,?)",
                                  (att, fields["upi_ref"], fields["amount"], fields["txn_date"], fields["payee"],
                                   text, now_iso())).lastrowid
                con.commit()
                tid = service.match_capture(con, cid)
                flash(f"Screenshot attached to bank line #{tid}." if tid else
                      "Saved. No bank line with the same UPI reference and amount yet; it will be matched "
                      "automatically when that statement is imported.", "ok")
            except ValueError as exc:
                flash(str(exc), "error")
            return redirect(url_for("upi_view"))
        caps = con.execute("SELECT c.*, a.original_name FROM upi_captures c JOIN attachments a ON a.id=c.attachment_id "
                           "ORDER BY c.id DESC").fetchall()
        return render_template("upi.html", caps=caps, ocr=upi.ocr_available())

    @app.route("/upi/<int:cid>", methods=["POST"])
    def upi_edit(cid):
        con = g.con
        try:
            con.execute("UPDATE upi_captures SET upi_ref=?, amount=?, txn_date=? WHERE id=? AND matched_txn_id IS NULL",
                        (re.sub(r"\D", "", request.form.get("upi_ref", "")) or None,
                         to_paise(request.form["amount"]) if request.form.get("amount") else None,
                         parse_date(request.form["txn_date"]) if request.form.get("txn_date") else None, cid))
            con.commit()
            tid = service.match_capture(con, cid)
            flash(f"Matched to line #{tid}." if tid else "Corrected; still unmatched.", "ok")
        except ValueError as exc:
            flash(str(exc), "error")
        return redirect(url_for("upi_view"))

    # ---------------- lines and review ----------------
    def month_lines(where="", params=()):
        y, m = current_ym()
        lo, hi = month_bounds(y, m)
        return g.con.execute(
            "SELECT t.*, c.name AS cat_name, cl.name AS client_name, "
            "(SELECT c2.claim_no FROM claim_lines x JOIN claims c2 ON c2.id=x.claim_id WHERE x.txn_id=t.id) AS claim_no, "
            "(SELECT COUNT(*) FROM txn_attachments ta WHERE ta.txn_id=t.id) AS n_att "
            "FROM transactions t LEFT JOIN categories c ON c.id=t.category_id LEFT JOIN clients cl ON cl.id=t.client_id "
            f"WHERE t.txn_date BETWEEN ? AND ? {where} ORDER BY t.txn_date, t.id", (lo, hi, *params)).fetchall()

    @app.route("/review", methods=["GET", "POST"])
    def review():
        con = g.con
        y, m = current_ym()
        if request.method == "POST":
            if months.is_locked(con, y, m):
                flash("Month is locked.", "error")
            else:
                ids = [int(i) for i in request.form.getlist("ids")]
                done = 0
                for i in ids:
                    t = con.execute("SELECT * FROM transactions WHERE id=?", (i,)).fetchone()
                    if t["kind"] == "expense" and not (t["firm_personal"] and t["category_id"]):
                        continue          # expense lines need Firm/Personal and category before confirmation
                    con.execute("UPDATE transactions SET review_status='reviewed' WHERE id=? AND review_status='pending'", (i,))
                    done += 1
                con.commit()
                flash(f"{done} line(s) confirmed. {len(ids) - done} skipped: expense lines need Firm/Personal and "
                      f"category first." if len(ids) - done else f"{done} line(s) confirmed.", "ok")
            return redirect(url_for("review"))
        return render_template("lines.html", lines=month_lines("AND t.review_status='pending'"), review=True,
                               locked=months.is_locked(con, y, m))

    @app.route("/lines")
    def lines():
        y, m = current_ym()
        return render_template("lines.html", lines=month_lines(), review=False, locked=months.is_locked(g.con, y, m))

    @app.route("/txn/<int:tid>", methods=["GET", "POST"])
    def txn(tid):
        con = g.con
        t = con.execute("SELECT * FROM transactions WHERE id=?", (tid,)).fetchone() or abort(404)
        ty, tm = int(t["txn_date"][:4]), int(t["txn_date"][5:7])
        locked = months.is_locked(con, ty, tm)
        claim_no = con.execute("SELECT c.claim_no FROM claim_lines x JOIN claims c ON c.id=x.claim_id WHERE x.txn_id=?",
                               (tid,)).fetchone()
        frozen = bool(claim_no) or locked
        if request.method == "POST":
            action = request.form.get("action", "save")
            if action == "late_decision" and locked and not claim_no:
                con.execute("UPDATE transactions SET late_decision=?, late_note=? WHERE id=?",
                            (request.form.get("late_decision") or None, request.form.get("late_note"), tid))
                con.commit()
                flash("Decision recorded.", "ok")
                return redirect(url_for("txn", tid=tid))
            if frozen:
                flash("This line is in a claim or a locked month and cannot be edited.", "error")
                return redirect(url_for("txn", tid=tid))
            f = request.form
            try:
                gstin = (f.get("invoice_gstin") or "").strip().upper() or None
                if gstin and not gstin_valid(gstin):
                    raise ValueError("Invoice GSTIN fails format/check-digit validation.")
                fp = f.get("firm_personal") or None
                cat = f.get("category_id", type=int)
                client = f.get("client_id", type=int)
                if fp and cat:
                    scope = con.execute("SELECT scope FROM categories WHERE id=?", (cat,)).fetchone()["scope"]
                    if scope != "Both" and scope != fp:
                        raise ValueError(f"Category is marked {scope}; it cannot be used for a {fp} line.")
                rech = 1 if f.get("rechargeable") and client and fp == "Firm" else 0
                con.execute(
                    "UPDATE transactions SET kind=?, firm_personal=?, category_id=?, client_id=?, rechargeable=?, "
                    "purpose=?, gst_amount=?, invoice_gstin=?, invoice_no=?, pure_agent=? WHERE id=?",
                    (f.get("kind", t["kind"]), fp, cat, client if fp == "Firm" else None, rech,
                     f.get("purpose", "").strip() or None, to_paise(f["gst_amount"]) if f.get("gst_amount") else 0,
                     gstin, f.get("invoice_no", "").strip() or None,
                     (f.get("pure_agent") or None) if rech else None, tid))
                for up in request.files.getlist("receipts"):
                    if up and up.filename:
                        att, dup = storage.store_file(con, p["files"], up.read(), up.filename, "receipt", t["txn_date"])
                        con.execute("INSERT OR IGNORE INTO txn_attachments (txn_id, attachment_id) VALUES (?,?)", (tid, att))
                        if dup:
                            flash(f"{up.filename} is already stored (same content); linked, and flagged if it "
                                  "supports another line.", "warn")
                if action == "confirm":
                    t2 = con.execute("SELECT * FROM transactions WHERE id=?", (tid,)).fetchone()
                    if t2["kind"] == "expense" and not (t2["firm_personal"] and t2["category_id"]):
                        raise ValueError("Set Firm/Personal and category before confirming.")
                    con.execute("UPDATE transactions SET review_status='reviewed' WHERE id=?", (tid,))
                con.commit()
                flash("Saved." + (" Line confirmed." if action == "confirm" else ""), "ok")
                nxt = con.execute("SELECT id FROM transactions WHERE review_status='pending' AND txn_date BETWEEN ? AND ? "
                                  "ORDER BY txn_date, id LIMIT 1", month_bounds(ty, tm)).fetchone()
                if action == "confirm" and nxt:
                    return redirect(url_for("txn", tid=nxt["id"]))
                return redirect(url_for("txn", tid=tid))
            except ValueError as exc:
                con.rollback()
                flash(str(exc), "error")
        firm_row = con.execute("SELECT gstin FROM firm WHERE id=1").fetchone()
        view = claims.line_view(con, t, None, firm_row["gstin"])
        sug = tagging.suggest(con, t["payee"])
        return render_template("txn.html", t=t, v=view, frozen=frozen, locked=locked, claim_no=claim_no, sug=sug,
                               cats=con.execute("SELECT * FROM categories WHERE active=1 ORDER BY name").fetchall(),
                               clients=con.execute("SELECT * FROM clients WHERE active=1 ORDER BY name").fetchall(),
                               source=claims._source_name(con, t))

    @app.route("/txn/<int:tid>/detach/<int:aid>", methods=["POST"])
    def detach(tid, aid):
        con = g.con
        t = con.execute("SELECT txn_date FROM transactions WHERE id=?", (tid,)).fetchone() or abort(404)
        claimed = con.execute("SELECT 1 FROM claim_lines WHERE txn_id=?", (tid,)).fetchone()
        if claimed or months.is_locked(con, int(t["txn_date"][:4]), int(t["txn_date"][5:7])):
            flash("Line is frozen.", "error")
        else:
            con.execute("DELETE FROM txn_attachments WHERE txn_id=? AND attachment_id=?", (tid, aid))
            con.execute("UPDATE upi_captures SET matched_txn_id=NULL WHERE attachment_id=? AND matched_txn_id=?", (aid, tid))
            con.commit()
            flash("Attachment unlinked (the file itself is kept).", "ok")
        return redirect(url_for("txn", tid=tid))

    # ---------------- claims, lock ----------------
    @app.route("/claims", methods=["GET", "POST"])
    def claims_view():
        con = g.con
        y, m = current_ym()
        if request.method == "POST":
            action = request.form.get("action")
            try:
                if action == "generate":
                    adv = to_paise(request.form.get("advance") or "0")
                    r = reports.generate_claim(con, y, m, adv, p["files"], p["reports"])
                    flash(f"{r['claim_no']} generated: PDF pack and Excel schedule. See the Report log.", "ok")
                elif action == "lock":
                    months.lock_month(con, y, m, request.form.get("confirm", ""))
                    flash(f"{ym(y, m)} locked permanently.", "ok")
            except (ValueError, claims.ClaimError) as exc:
                flash(str(exc), "error")
            return redirect(url_for("claims_view"))
        lo, hi = month_bounds(y, m)
        pending = con.execute("SELECT COUNT(*) FROM transactions WHERE review_status='pending' AND txn_date BETWEEN ? AND ?",
                              (lo, hi)).fetchone()[0]
        earlier = [r for r in months.backlog(con) if r["ym"] < ym(y, m) and r["status"] in ("under review", "addendum pending")]
        return render_template("claims.html", status=months.month_status(con, y, m), eligible=months.eligible_lines(con, y, m),
                               pending=pending, earlier=earlier, locked=months.is_locked(con, y, m),
                               claims_=con.execute("SELECT * FROM claims WHERE ym=? ORDER BY id", (ym(y, m),)).fetchall(),
                               late=months.late_unclaimed(con, y, m))

    # ---------------- other reports ----------------
    @app.route("/reports", methods=["GET", "POST"])
    def reports_view():
        con = g.con
        y, m = current_ym()
        if request.method == "POST":
            try:
                if request.form.get("action") == "client":
                    out = reports.generate_client_report(con, int(request.form["client_id"]),
                                                         parse_date(request.form["date_from"]),
                                                         parse_date(request.form["date_to"]), p["files"], p["reports"])
                elif request.form.get("action") == "firm":
                    out = reports.generate_firm_report(con, parse_date(request.form["date_from"]),
                                                       parse_date(request.form["date_to"]), p["files"], p["reports"])
                elif request.form.get("action") == "personal":
                    out = reports.generate_personal_report(con, y, m, p["files"], p["reports"])
                else:
                    raise ValueError("Unknown report.")
                flash(f"Generated {out.name} (PDF and Excel). See the Report log.", "ok")
            except (ValueError, KeyError) as exc:
                flash(str(exc), "error")
            return redirect(url_for("reports_view"))
        lo, hi = month_bounds(y, m)
        return render_template("reports.html", clients=con.execute("SELECT * FROM clients ORDER BY name").fetchall(),
                               lo=lo, hi=hi)

    @app.route("/log")
    def log():
        return render_template("log.html", rows=g.con.execute("SELECT * FROM report_log ORDER BY id DESC").fetchall())

    @app.route("/file/report/<int:rid>")
    def report_file(rid):
        r = g.con.execute("SELECT file_path FROM report_log WHERE id=?", (rid,)).fetchone() or abort(404)
        path = (p["reports"] / r["file_path"]).resolve()
        if not path.is_relative_to(p["reports"].resolve()) or not path.exists():
            abort(404)
        return send_file(path, as_attachment=request.args.get("dl") == "1")

    @app.route("/file/report/<int:rid>/xlsx")
    def report_file_xlsx(rid):
        r = g.con.execute("SELECT file_path FROM report_log WHERE id=?", (rid,)).fetchone() or abort(404)
        path = (p["reports"] / r["file_path"]).with_suffix(".xlsx").resolve()
        if not path.is_relative_to(p["reports"].resolve()) or not path.exists():
            abort(404)
        return send_file(path, as_attachment=True)

    @app.route("/file/att/<int:aid>")
    def att_file(aid):
        a = g.con.execute("SELECT * FROM attachments WHERE id=?", (aid,)).fetchone() or abort(404)
        path = (p["files"] / a["stored_path"]).resolve()
        if not path.is_relative_to(p["files"].resolve()):
            abort(404)
        return send_file(path, mimetype=a["mime"], download_name=a["original_name"])

    # ---------------- backlog, retention, settings ----------------
    @app.route("/backlog")
    def backlog():
        return render_template("backlog.html", rows=months.backlog(g.con), nxt=months.next_to_process(g.con))

    @app.route("/retention")
    def retention():
        return render_template("retention.html", r=storage.retention_review(g.con))

    @app.route("/settings", methods=["GET", "POST"])
    def settings():
        con = g.con
        if request.method == "POST":
            action = request.form.get("action")
            try:
                if action == "backup_folder":
                    folder = Path(request.form.get("folder", "")).expanduser()
                    if not folder.is_dir():
                        raise ValueError("Folder does not exist.")
                    db.set_setting(con, "backup_folder", str(folder.resolve()))
                    flash("Backup folder saved.", "ok")
                elif action == "backup":
                    folder = db.get_setting(con, "backup_folder")
                    if not folder:
                        raise ValueError("Set a backup folder first.")
                    dest = storage.backup(p["db"], p["root"], Path(folder))
                    db.set_setting(con, "last_backup", f"{now_iso()} -> {dest}")
                    flash(f"Backup written to {dest}", "ok")
                elif action == "display":
                    db.set_setting(con, "show_backlog", "1" if request.form.get("show_backlog") else "0")
                    flash("Display settings saved.", "ok")
                elif action == "password":
                    if not verify_password(request.form.get("old", ""), db.get_setting(con, "password_hash")):
                        raise ValueError("Current password is wrong.")
                    new = request.form.get("new", "")
                    if len(new) < 10 or new != request.form.get("new2"):
                        raise ValueError("New password: at least 10 characters, both entries matching.")
                    db.set_setting(con, "password_hash", hash_password(new))
                    flash("Password changed.", "ok")
            except ValueError as exc:
                flash(str(exc), "error")
            return redirect(url_for("settings"))
        return render_template("settings.html", folder=db.get_setting(con, "backup_folder", ""),
                               last=db.get_setting(con, "last_backup", "never"), data=p["root"])

    return app
