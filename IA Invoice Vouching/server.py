"""Invoice Vouching Tool - starts the screens. Local only: the page is served from this computer
(127.0.0.1) to your own window; nothing is sent over the internet and no AI is used."""
import os, json, shutil, base64, secrets, tempfile, threading, webbrowser, traceback
from http.server import BaseHTTPRequestHandler, HTTPServer
import core, rules, manpower, reports, scan, mpdocs

BASE = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.join(BASE, "settings.json")
TOKEN = secrets.token_urlsafe(24)

class Api:
    def __init__(self):
        try: self.root = json.load(open(CFG)).get("root")
        except Exception: self.root = None
        # if the saved folder no longer exists (e.g. the application folder was moved), use the Companies folder beside the application
        if not self.root or not os.path.isdir(self.root): self.root = os.path.join(BASE, "Companies")
        self.co = None

    def _need(self):
        if not self.co or not self.co.user: raise PermissionError("Please log in.")
        return self.co

    def state(self):
        return {"root": self.root, "companies": [{"folder": n, **p} for n, p in core.list_companies(self.root)],
                "meta": {"natures": self.co.natures() if self.co else core.NATURES, "ticks": rules.TICKS, "tick_keys": rules.TICK_KEYS, "always": sorted(rules.ALWAYS_KEYS),
                         "nature_ticks": rules.NATURE_TICKS, "doc_req": rules.DOC_REQ, "checks": [{"key": k, "group": g, "label": l, "why": w} for k, g, l, w in core.CHECKS],
                         "status": core.STATUS, "roles": core.ROLES, "reports": reports.REPORTS,
                         "obs": {k: v for k, v in core.OBS.items()}},
                "company": self.co.profile["name"] if self.co else None, "user": ({"username": self.co.user["username"], "role": self.co.user["role"]} if self.co and self.co.user else None)}

    def set_root(self, path):
        os.makedirs(path, exist_ok=True); self.root = path; json.dump({"root": path}, open(CFG, "w")); return self.state()
    def create_company(self, name, gstin="", pan="", fy="2026-27"):
        os.makedirs(self.root, exist_ok=True); core.create_company(self.root, name, gstin, pan, fy); return self.state()
    def open_company(self, folder):
        if self.co: self.co.close()
        self.co = core.Company(os.path.join(self.root, folder)); return self.state()
    def delete_company(self, folder, username, password, confirm_name):
        """Permanently deletes a company folder. Needs that company's Super Admin id + password and the typed company name."""
        if os.path.basename(folder) != folder or folder in ("", ".", ".."): raise ValueError("Invalid company.")
        path = os.path.join(self.root, folder)
        if not os.path.isfile(os.path.join(path, "company.json")): raise ValueError("Company not found.")
        name = json.load(open(os.path.join(path, "company.json"), encoding="utf-8")).get("name", folder)
        if (confirm_name or "").strip() != name: raise ValueError("The company name typed does not match. Nothing was deleted.")
        if self.co and os.path.abspath(self.co.folder) == os.path.abspath(path): self.co.close(); self.co = None
        co = core.Company(path)
        try:
            u, err = co.login(username, password)
            if not u: raise ValueError(err)
            if u["role"] != "Super Admin": raise PermissionError("Only a Super Admin of this company can delete it.")
            co.log("company deleted", name)
        finally: co.close()
        shutil.rmtree(path)
        return self.state()

    def login(self, username, password):
        u, err = self.co.login(username, password)
        return {"ok": bool(u), "err": err, "must_change": bool(u and u["must_change"])}
    def change_password(self, new):
        self.co.change_password(self.co.user["username"], new); return {"ok": True}
    def logout(self):
        if self.co: self.co.user = None
        return self.state()

    def search(self, text="", pending=False, vendor=""): return self._need().search(text, pending, 200, vendor)
    def lists(self):
        co = self._need(); tr = set()
        for r in co.db.execute("SELECT data FROM vouching"):
            t = (json.loads(r["data"] or "{}").get("eway") or {}).get("transporter")
            if t: tr.add(t.strip())
        return {"vendors": co.vendor_names(), "departments": co.departments(), "tds": co.tds_table(), "transporters": sorted(tr), "doa_levels": co.doa_levels(), "eway_inter": co.setting("eway_inter"), "glcodes": co.glcount()}
    def vendor_profile(self, name, txn=None): return self._need().vendor_profile(name, txn)
    def analyze(self, txn, data, nature):
        co = self._need(); return rules.analyze(co, txn, data, nature)
    def prepaid(self, amount, start, end): return rules.prepaid_schedule(float(amount), start, end)
    def rcm_list(self): return self._need().rcm_list()
    def rcm_update(self, txn, fields): self._need().rcm_update(txn, fields); return True
    def advances(self): return self._need().advances()
    def coverage_month(self): return self._need().coverage_month()
    def tds_default(self): return core.DEFAULT_SETTINGS["tds_table"]
    def eway_default(self): return core.DEFAULT_SETTINGS["eway_states"]
    def gst_parse(self, text, zoho_name="", gstin=""):
        return scan.parse_gst_result(text, zoho_name, gstin)
    def scan_file(self, txn, fn):
        co = self._need(); d = co.doc(txn); prof = co.vendor_profile(d["vendor"], txn) if d["vendor"] else {}
        return scan.scan_file(co.ev_path(txn, fn), d, prof, co.profile.get("gstin", ""), co.setting("tesseract_path") or "")
    # evidence
    def ev_save(self, txn, tag, name, b64): return self._need().ev_save(txn, tag, name, base64.b64decode(b64))
    def ev_list(self, txn): return self._need().ev_list(txn)
    def ev_delete(self, txn, fn): self._need().ev_delete(txn, fn); return True
    # manpower
    def mp_get(self, txn): return self._need().get_mp(txn)
    def mp_save(self, txn, data): self._need().save_mp(txn, data); return True
    def mp_import(self, txn, kind, name, b64):
        co = self._need(); p = self._tmp(name, b64); mp = co.get_mp(txn) or {}
        if kind == "att": mp["att"] = manpower.parse_attendance(p); n = len(mp["att"])
        elif kind == "pay": mp["pay"] = manpower.parse_payroll(p); n = len(mp["pay"])
        elif kind == "pf": mp["pf_ids"] = manpower.parse_idlist(p); mp["pf_amt"] = manpower.parse_pf_amounts(p); n = len(mp["pf_ids"])
        elif kind == "emp": mp["emp_master"] = manpower.parse_empmaster(p); n = len(mp["emp_master"])
        elif kind == "esic": mp["esic_ids"] = manpower.parse_idlist(p); n = len(mp["esic_ids"])
        else: raise ValueError("Unknown file type.")
        co.save_mp(txn, mp); return {"n": n}
    def mp_doc(self, txn, kind, name, b64):
        """Add one document to the manpower voucher: saves it with the voucher, recognises what it is (if kind is 'auto' / 'other'), reads it and fills the screen values."""
        co = self._need(); raw = base64.b64decode(b64); p = self._tmp(name, b64); mp = co.get_mp(txn) or {}
        mp.setdefault("hdr", {}); mp.setdefault("cats", []); mp.setdefault("manual", {}); mp.setdefault("docs", [])
        ext = os.path.splitext(name)[1].lower(); d = co.doc(txn)
        XL = {"att": "Attendance register", "pay": "Payroll", "pf": "PF ECR return", "esic": "ESIC return", "emp": "Employee master (agreed wages)", "bank": "Wage payment bank advice", "gate": "Gate / biometric log", "other": "Excel file"}
        rec = {"file": name, "info": [], "filled": [], "warn": [], "ok": True}
        if ext in (".xlsx", ".xlsm"):
            k = mpdocs.classify_xlsx(p); rec.update(slot="xl", kind=k, label=XL.get(k, "Excel file"))
            try:
                if k == "att": mp["att"] = manpower.parse_attendance(p); rec["info"] = ["%d workers" % len(mp["att"])]
                elif k == "pay": mp["pay"] = manpower.parse_payroll(p); rec["info"] = ["%d workers, wages paid on %s" % (len(mp["pay"]), ", ".join(sorted({core.pdate(x["paid_on"]).strftime("%d-%m-%Y") for x in mp["pay"] if x["paid_on"]})))]
                elif k == "pf": mp["pf_ids"] = manpower.parse_idlist(p); mp["pf_amt"] = manpower.parse_pf_amounts(p); rec["info"] = ["%d members%s" % (len(mp["pf_ids"]), ", amounts read" if mp["pf_amt"] else "")]
                elif k == "esic": mp["esic_ids"] = manpower.parse_idlist(p); rec["info"] = ["%d insured persons" % len(mp["esic_ids"])]
                elif k == "emp": mp["emp_master"] = manpower.parse_empmaster(p); rec["info"] = ["%d workers with agreed wages" % len(mp["emp_master"])]
                else: rec["info"] = ["kept with the voucher (not read)"]
            except Exception as e: rec["ok"] = False; rec["warn"].append(str(e))
        else:
            names = {(c.get("category") or "").strip() for c in (mp.get("att") or [])} | {(c.get("category") or "").strip() for c in (mp.get("pay") or [])}
            r = mpdocs.read_document(p, name, co.setting("tesseract_path") or "", [n for n in names if n], None if kind in ("auto", "", None) else kind, d, mp)
            rec.update(slot=r["kind"] if r["kind"] in mpdocs.KINDS else "other", kind=r["kind"], label=mpdocs.KINDS.get(r["kind"], "Other document"), ok=r["ok"], info=r["info"], filled=r["filled"], warn=r["warn"])
        try: co.ev_save(txn, "Manpower " + rec["label"], name, raw)
        except Exception as e: rec["warn"].append(str(e))
        mp["docs"] = [x for x in mp["docs"] if x.get("file") != name] + [rec]
        co.save_mp(txn, mp); return rec
    def mp_reconcile(self, txn, mp):
        co = self._need(); co.save_mp(txn, mp); d = co.doc(txn)
        st = {k: co.setting(k) for k in ("wage_due_day", "pf_due_day", "esic_due_day", "pt_due_day")}
        rec = manpower.reconcile(mp, d, st, d.get("last_pay")); rec["heads"] = manpower.SHEET_HEADS; return rec
    @staticmethod
    def _v2025(v):
        try:
            d = v.get("data") if isinstance(v, dict) else None
            if isinstance(d, dict) and isinstance(d.get("tds"), dict) and d["tds"].get("section"): d["tds"]["section"] = core.tds_code(d["tds"]["section"])
        except Exception: pass
        return v
    def voucher(self, txn):
        co = self._need(); d = co.doc(txn)
        return {"doc": d, "v": self._v2025(co.get_vouching(txn)), "dups": co.possible_duplicates(d), "vendor": co.vendor(d["vendor"]),
                "follow": [f for f in co.followups(False) if f["txn_id"] == txn],
                "lists": self.lists(), "profile": co.vendor_profile(d["vendor"], txn) if d["vendor"] else {}, "ev": co.ev_list(txn), "mp": co.get_mp(txn),
                "analysis": rules.analyze(co, txn), "doa_loaded": bool(co.db.execute("SELECT 1 FROM doa").fetchone())}
    def save(self, txn, nature, doc_status, data, mode):
        co = self._need(); st = co.save_vouching(txn, nature, doc_status, data, mode in ("complete", "next") and doc_status != "Not received")
        nxt = co.next_pending(txn) if mode == "next" else None
        return {"status": st, "next": nxt}
    def register(self, flt="All"):
        co = self._need(); rows = [r for r in co.search("", False, 5000) if flt == "All" or r["vstatus"] == flt]
        return {"rows": rows[:1000], "coverage": co.coverage(), "open_follow": len(co.followups(True))}
    def followups(self, only_open=True): return self._need().followups(only_open)
    def add_followup(self, txn, kind, detail, due, data=None): self._need().add_followup(txn, kind, detail, due, data); return True
    def close_followup(self, fid, outcome): self._need().close_followup(int(fid), outcome); return True
    SET_KEYS = ["split_days", "split_threshold", "itc_days", "msme_days", "irn_threshold", "rate_dev_pct", "eway_inter", "eway_states", "tesseract_path", "advance_days", "wage_due_day", "pf_due_day", "esic_due_day", "pt_due_day", "departments", "natures", "tds_table"]
    def settings(self, new=None):
        co = self._need()
        if new:
            if co.user["role"] != "Super Admin" and any(k in new for k in ("natures", "tds_table", "departments", "eway_states", "eway_inter", "tesseract_path")): raise PermissionError("Only a Super Admin can change these lists.")
            for k, v in new.items():
                if k in self.SET_KEYS: co.set_setting(k, str(v))
        return {k: co.setting(k) for k in self.SET_KEYS}
    def make_report(self, keys, extra=None, filt=None, protect=False, password=""):
        co = self._need(); keys = list(keys)
        password = (password or "").strip() if protect else None
        if protect and len(password) < 4: raise ValueError("Enter a password of at least 4 characters, or choose not to protect the report.")
        if extra: keys.append("missing"); extra = {"pattern": extra["pattern"], "lo": int(extra["lo"]), "hi": int(extra["hi"])}
        fn = reports.build(co, keys, os.path.join(co.folder, "Reports"), extra, filt, password or None); return {"path": fn, "protected": bool(password)}
    def import_glcodes(self, name, b64): return {"n": self._need().import_glcodes(self._tmp(name, b64))}
    def import_doa(self, name, b64): return {"n": self._need().import_doa(self._tmp(name, b64))}
    def data_status(self):
        co = self._need(); out = {}
        for k, tbl, act in (("fgl", "docs", "GL imported"), ("fven", "vendors", "vendors imported"), ("fglc", "glcodes", "GL list imported"), ("fdoa", "doa", "DoA imported")):
            n = co.db.execute("SELECT COUNT(*) FROM " + tbl).fetchone()[0]
            r = co.db.execute("SELECT ts FROM audit WHERE action=? ORDER BY id DESC LIMIT 1", (act,)).fetchone()
            out[k] = {"n": n, "ts": r[0] if r else ""}
        return out
    def users(self): return self._need().users()
    def add_user(self, u, role, pw): self._need().add_user(u, role, pw); return True
    def reset_user(self, u, pw): self._need().reset_user(u, pw); return True
    def audit(self): return [dict(r) for r in self._need().db.execute("SELECT * FROM audit ORDER BY id DESC LIMIT 200")]

    def _tmp(self, name, b64):
        if len(b64) > 40_000_000: raise ValueError('File too large.')
        d = tempfile.mkdtemp(); p = os.path.join(d, os.path.basename(name)); open(p, "wb").write(base64.b64decode(b64)); return p
    def import_gl(self, name, b64): p = self._tmp(name, b64); return {"n": self._need().import_gl(p, name)}
    def import_vendors(self, name, b64): return {"n": self._need().import_vendors(self._tmp(name, b64))}
    def export_vouching(self):
        co = self._need(); p = os.path.join(co.folder, "Exports", "vouching_%s_%s.json" % (co.user["username"], core.now()[:10]))
        return {"n": co.export_vouching(p), "path": p}
    def import_vouching(self, name, b64): return {"n": self._need().import_vouching(self._tmp(name, b64))}

API = Api()
PUBLIC = {n for n in dir(Api) if not n.startswith("_")}

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code); self.send_header("Content-Type", ctype + "; charset=utf-8"); self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store"); self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-src 'self'; connect-src 'self'"); self.end_headers(); self.wfile.write(b)
    def _host_ok(self): return self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")
    def do_GET(self):
        if not self._host_ok(): return self._send(403, "{}")
        if self.path.split("?")[0] == "/" and self.path.endswith("t=" + TOKEN):
            html = open(os.path.join(BASE, "ui.html"), encoding="utf-8").read().replace("__TOKEN__", TOKEN)
            return self._send(200, html, "text/html")
        if self.path.startswith("/ev/") and API.co and API.co.user:
            try:
                _, _, txn, rest = self.path.split("/", 3); fn, _, tk = rest.partition("?t=")
                from urllib.parse import unquote
                if tk != TOKEN: return self._send(403, "{}")
                p = API.co.ev_path(unquote(txn), unquote(fn)); ext = os.path.splitext(p)[1].lower()
                ct = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".gif": "image/gif", ".webp": "image/webp", ".pdf": "application/pdf"}.get(ext, "application/octet-stream")
                b = open(p, "rb").read(); self.send_response(200); self.send_header("Content-Type", ct); self.send_header("Content-Length", str(len(b)))
                self.send_header("X-Content-Type-Options", "nosniff"); self.send_header("Content-Disposition", "inline"); self.end_headers(); self.wfile.write(b); return
            except Exception: return self._send(404, "{}")
        self._send(404, "{}")
    def do_POST(self):
        if not self._host_ok() or self.headers.get("X-Token") != TOKEN: return self._send(403, "{}")
        name = self.path.replace("/api/", "", 1)
        if name not in PUBLIC: return self._send(404, "{}")
        try:
            n = int(self.headers.get("Content-Length", 0)); args = json.loads(self.rfile.read(n) or "[]")
            self._send(200, json.dumps({"ok": True, "data": getattr(API, name)(*args)}, default=str))
        except Exception as e:
            if os.environ.get("VT_DEBUG"): traceback.print_exc()
            self._send(200, json.dumps({"ok": False, "err": str(e) or e.__class__.__name__}))

def main():
    srv = HTTPServer(("127.0.0.1", int(os.environ.get("VT_PORT", 0))), H); port = srv.server_address[1]
    url = "http://127.0.0.1:%d/?t=%s" % (port, TOKEN)
    if os.environ.get("VT_NOBROWSER"): print(url, flush=True)
    else:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            import webview  # optional: shows the screens in a normal application window
            webview.create_window(core.APP_NAME, url, width=1440, height=900); webview.start()
            return
        except ImportError:
            print("Opening in your browser. Keep this black window open while you work; close it to exit.")
            webbrowser.open(url)
            try:
                while True: threading.Event().wait(3600)
            except KeyboardInterrupt: return
    srv.serve_forever()

if __name__ == "__main__": main()
