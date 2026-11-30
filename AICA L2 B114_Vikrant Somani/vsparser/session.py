"""Session = one client's workspace. All app logic lives here so the GUI stays thin (and testable)."""
import os
import re

from . import bank_parsers, config, extract_text, invoice_rules, qr, tally, validate
from .db import DB
from .export_excel import export_excel
from .ledger_map import Mapper
from .llm import LLM, LLMError
from .recon_2b import load_2b, reconcile
from .redact import Redactor
from .utils import parse_amount, parse_date, r2, sha256_file

SUPPORTED = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".csv", ".xlsx", ".xlsm"}
INV_FIELDS = ["supplier_name", "supplier_gstin", "buyer_name", "buyer_gstin", "invoice_no", "invoice_date",
              "place_of_supply", "taxable_value", "cgst", "sgst", "igst", "cess", "round_off", "total"]
NUM_FIELDS = {"taxable_value", "cgst", "sgst", "igst", "cess", "round_off", "total"}


def classify(text):
    t = text.lower()
    bank = sum(1 for k in ("statement of account", "opening balance", "closing balance", "narration", "withdrawal",
                           "deposit", "chq", "ifsc", "account statement", "transaction date", "balance") if k in t)
    inv = sum(1 for k in ("invoice", "gstin", "hsn", "taxable", "cgst", "igst", "bill to", "place of supply",
                          "tax invoice", "sgst") if k in t)
    dated = len(re.findall(r"(?m)^\s*\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}.*\d\.\d{2}\s*$", text))
    if dated >= 5 and bank >= inv:
        return "bank"
    return "bank" if bank > inv + 1 else "invoice"


class Session:
    def __init__(self, client):
        self.client = client
        self.s = config.load_client(client)
        self.g = config.load_global()
        self.folder = config.client_dir(client)
        self.db = DB(self.folder)
        self.mapper = Mapper(self.db, self.s)
        self.confirm_send = None      # GUI callback(masked_text, summary) -> bool

    # ------------------------------------------------------------ settings
    def save_settings(self):
        config.save_client(self.client, self.s)
        config.save_global(self.g)
        self.mapper = Mapper(self.db, self.s)

    # ------------------------------------------------------------ LLM
    def llm(self):
        mode = self.g.get("llm_mode", "off")
        if mode == "cloud" and self.s.get("never_cloud"):
            return LLM("off")
        return LLM(mode, self.g["cloud_model"], self.g["local_model"], self.g["local_url"], config.get_api_key())

    def _redactor(self):
        names = [l["name"] for l in self.db.ledgers()] + [self.s.get("name", "")]
        return Redactor(self.g.get("redact"), names)

    def _llm_call(self, kind, text, doc_name):
        """Mask -> (optional human preview) -> LLM -> restore. Returns dict or None."""
        llm = self.llm()
        if not llm.enabled:
            return None
        red = self._redactor()
        masked = red.mask(text)
        if llm.mode == "cloud" and self.g.get("preview_before_send") and self.confirm_send:
            if not self.confirm_send(masked, red.summary()):
                self.db.log("llm_declined", f"{doc_name}: user declined to send")
                return None
        self.db.log("llm_send", f"{doc_name}: mode={llm.mode} kind={kind} masked={red.summary()} chars={len(masked)}")
        res = llm.extract_invoice(masked) if kind == "invoice" else llm.extract_bank(masked)
        return red.restore(res)

    def preview_masked(self, doc_id):
        """Exactly what would be sent to an LLM for this document: (masked_text, summary)."""
        doc = self.db.get_doc(doc_id)
        ext = extract_text.extract_document(doc["path"], self.g.get("tesseract_cmd", ""), self.s.get("pdf_passwords", []))
        red = self._redactor()
        return red.mask(ext["text"]), red.summary()

    # ------------------------------------------------------------ ingest
    def add_files(self, paths):
        ids = []
        for p in paths:
            if os.path.isdir(p):
                for root, _, files in os.walk(p):
                    for f in files:
                        if os.path.splitext(f)[1].lower() in SUPPORTED:
                            ids += self.add_files([os.path.join(root, f)])
                continue
            if os.path.splitext(p)[1].lower() not in SUPPORTED:
                continue
            did, new = self.db.add_doc(p, os.path.basename(p), sha256_file(p), "unknown")
            if not new:
                self.db.log("duplicate_file", f"{os.path.basename(p)} already imported (same content)")
            ids.append(did)
        return ids

    # ------------------------------------------------------------ process
    def process(self, doc_id, use_llm_fallback=True, force_kind=None):
        doc = self.db.get_doc(doc_id)
        path, name = doc["path"], doc["name"]
        ext_ = os.path.splitext(path)[1].lower()
        try:
            if ext_ in (".csv", ".xlsx", ".xlsm"):
                return self._process_bank(doc, None, use_llm_fallback)
            ext = extract_text.extract_document(path, self.g.get("tesseract_cmd", ""), self.s.get("pdf_passwords", []))
            if not ext["text"].strip():
                self.db.save_doc(doc_id, status="error", data={}, kind=force_kind or doc["kind"], issues=[{
                    "field": "file", "level": "error", "code": "NO_TEXT",
                    "msg": "No text could be read. " + " ".join(ext["warnings"])}])
                return self.db.get_doc(doc_id)
            kind = force_kind or classify(ext["text"])
            if kind == "bank":
                return self._process_bank(doc, ext, use_llm_fallback)
            return self._process_invoice(doc, ext, use_llm_fallback)
        except Exception as e:
            self.db.save_doc(doc_id, status="error", kind=force_kind or doc["kind"], issues=[{"field": "file", "level": "error", "code": "EXC",
                                                              "msg": f"Could not process: {e}"}])
            return self.db.get_doc(doc_id)

    def _apply_mappings_invoice(self, inv):
        led, score, how = self.mapper.match_party(inv.get("supplier_name"), inv.get("supplier_gstin"))
        inv["party_ledger"], inv["party_how"] = led, how
        if not led:
            inv["party_suggestions"] = self.mapper.suggest(inv.get("supplier_name"))
        inv["purchase_ledger"] = self.mapper.purchase_ledger_for(inv)

    def _process_invoice(self, doc, ext, use_llm):
        path = doc["path"]
        inv = invoice_rules.extract_invoice(ext, self.s.get("gstin", ""))
        method = ext["method"]
        q = None
        for dpi in (300, 400):   # e-invoice QR codes are dense: they need a high-resolution render
            try:
                q = qr.decode_qr_from_images(extract_text.render_pages(path, 2, dpi, self.s.get("pdf_passwords", [])))
            except Exception:
                q = None
            if q:
                break
        if q:
            inv["qr"] = q
            for k in ("supplier_gstin", "invoice_no", "invoice_date", "irn"):
                if q.get(k) and not inv.get(k):
                    inv[k] = q[k]
            if q.get("total") and not inv.get("total"):
                inv["total"] = q["total"]
            inv["conf"].update({k: 1.0 for k in ("supplier_gstin", "invoice_no", "invoice_date") if q.get(k) == inv.get(k)})
            method += "+QR"
        inv["_text_sample"] = ext["text"][:3000]
        self._apply_mappings_invoice(inv)
        issues = validate.validate_invoice(inv, self.s, self.db, doc["id"])
        n_err = lambda i: sum(1 for x in i if x["level"] == "error")
        if use_llm and n_err(issues) and self.llm().enabled:
            try:
                res = self._llm_call("invoice", ext["text"], doc["name"])
                if res:
                    cand = self._merge_llm_invoice(inv, res, issues)
                    self._apply_mappings_invoice(cand)
                    ci = validate.validate_invoice(cand, self.s, self.db, doc["id"])
                    if n_err(ci) < n_err(issues):
                        inv, issues, method = cand, ci, method + "+LLM"
                    else:
                        issues.append({"field": "file", "level": "info", "code": "LLM_NO_BETTER",
                                       "msg": "LLM fallback was tried but did not improve the result"})
            except LLMError as e:
                issues.append({"field": "file", "level": "warn", "code": "LLM_FAIL", "msg": f"LLM fallback failed: {e}"})
        for w in ext.get("warnings", []):
            issues.append({"field": "file", "level": "info" if w.startswith("This file holds") else "warn",
                           "code": "COPIES" if w.startswith("This file holds") else "EXTRACT", "msg": w})
        if ext.get("method") in ("ocr", "mixed") and not any(i["code"] == "NO_TEXT" for i in issues):
            issues.append({"field": "file", "level": "info", "code": "SCAN",
                           "msg": "Scanned copy read with OCR - please check the amounts and invoice number against the image"})
        self.db.save_doc(doc["id"], kind="invoice", method=method, data=inv, issues=issues,
                         status=validate.status_of(issues), approved=0)
        return self.db.get_doc(doc["id"])

    _AMOUNT_ERR = {"TOTAL_MISMATCH", "CGST_SGST_DIFF", "WRONG_TAX_TYPE", "LINES_SUM", "NO_TOTAL", "NO_TAXABLE"}
    _AMOUNT_FIELDS = {"taxable_value", "cgst", "sgst", "igst", "cess", "round_off", "total", "place_of_supply"}

    @classmethod
    def _merge_llm_invoice(cls, inv, res, issues):
        """LLM may only fill empty fields or fields implicated in a validation error - it never overrides a
        value that passed validation. Every field it supplies is marked low-confidence so you verify it."""
        errs = [i for i in issues if i["level"] == "error"]
        allowed = {i["field"] for i in errs}
        if any(i["code"] in cls._AMOUNT_ERR for i in errs):
            allowed |= cls._AMOUNT_FIELDS
        c, touched = dict(inv), []
        for k in INV_FIELDS:
            v = res.get(k)
            if v in (None, "", []):
                continue
            if inv.get(k) not in (None, "", 0, 0.0) and k not in allowed:
                continue
            if k in NUM_FIELDS:
                v = parse_amount(v)
                if v is None:
                    continue
            elif k == "invoice_date":
                v = parse_date(v)
                if not v:
                    continue
            elif k in ("supplier_gstin", "buyer_gstin"):
                v = str(v).upper().strip()
            c[k] = v
            touched.append(k)
        if isinstance(res.get("lines"), list) and res["lines"] and not inv.get("lines"):
            c["lines"] = [{"desc": l.get("desc"), "hsn": str(l.get("hsn") or ""), "qty": parse_amount(l.get("qty")),
                           "rate": parse_amount(l.get("rate")), "taxable": parse_amount(l.get("taxable")),
                           "gst_rate": parse_amount(l.get("gst_rate"))} for l in res["lines"] if isinstance(l, dict)]
        c["supplier_pan"] = c["supplier_gstin"][2:12] if len(c.get("supplier_gstin") or "") == 15 else ""
        c["conf"] = {**inv.get("conf", {}), **{k: 0.55 for k in touched}}
        c["llm_fields"] = touched
        return c

    def _bank_apply(self, st):
        st["bank_ledger"] = self.mapper.bank_ledger(st.get("account_no", ""))
        for t in st["txns"]:
            if not t.get("ledger"):
                t["ledger"], t["ledger_how"] = self.mapper.suggest_bank_ledger(t)
                if not t["ledger"] and self.s.get("suspense_ledger"):
                    t["ledger_how"] = "none"

    def _process_bank(self, doc, ext, use_llm):
        st = bank_parsers.parse_bank_file(doc["path"], ext)
        method = st.pop("method")
        issues = validate.validate_bank(st, self.s)
        if use_llm and ext and any(i["level"] == "error" for i in issues) and self.llm().enabled:
            try:
                res = self._llm_call("bank", ext["text"], doc["name"])
                if res and res.get("txns"):
                    tx = []
                    for t in res["txns"]:
                        d = parse_date(t.get("date"))
                        tx.append(bank_parsers._txn(d, t.get("narration"), abs(parse_amount(t.get("debit")) or 0),
                                                    abs(parse_amount(t.get("credit")) or 0), parse_amount(t.get("balance"))))
                    cand = {**st, "txns": tx, "opening": parse_amount(res.get("opening")) if res.get("opening") is not None else st["opening"],
                            "closing": parse_amount(res.get("closing")) if res.get("closing") is not None else st["closing"]}
                    for t in tx:
                        a = bank_parsers.classify_narration(t["narration"])
                        t["kind"], t["party"], t["ref"] = a["kind"], a["party"], a["ref"]
                        t["vtype"] = "Contra" if a["kind"] == "CASH" else ("Payment" if t["debit"] else "Receipt")
                    ci = validate.validate_bank(cand, self.s)
                    if sum(i["level"] == "error" for i in ci) < sum(i["level"] == "error" for i in issues):
                        st, issues, method = cand, ci, method + "+LLM"
            except LLMError as e:
                issues.append({"field": "file", "level": "warn", "code": "LLM_FAIL", "msg": f"LLM fallback failed: {e}"})
        self._bank_apply(st)
        issues = validate.validate_bank(st, self.s) + [i for i in issues if i["code"] == "LLM_FAIL"]
        self.db.save_doc(doc["id"], kind="bank", method=method, data=st, issues=issues,
                         status=validate.status_of(issues), approved=0)
        return self.db.get_doc(doc["id"])

    # ------------------------------------------------------------ edits
    def update_invoice(self, doc_id, fields, lines=None):
        doc = self.db.get_doc(doc_id)
        inv = doc["data"]
        for k, v in fields.items():
            if k in NUM_FIELDS:
                v = parse_amount(v) if str(v).strip() != "" else None
            elif k == "invoice_date":
                v = parse_date(v) if str(v).strip() else None
            elif k in ("supplier_gstin", "buyer_gstin"):
                v = str(v).upper().strip()
            inv[k] = v
        for k in ("cgst", "sgst", "igst", "cess", "round_off"):
            inv[k] = inv.get(k) or 0.0
        inv["supplier_pan"] = inv["supplier_gstin"][2:12] if len(inv.get("supplier_gstin") or "") == 15 else ""
        if lines is not None:
            inv["lines"] = lines
        for k in fields:
            inv.setdefault("conf", {})[k] = 1.0
        issues = validate.validate_invoice(inv, self.s, self.db, doc_id)
        self.db.save_doc(doc_id, data=inv, issues=issues, status=validate.status_of(issues), approved=0)
        return self.db.get_doc(doc_id)

    def update_bank(self, doc_id, header=None, txns=None):
        doc = self.db.get_doc(doc_id)
        st = doc["data"]
        for k, v in (header or {}).items():
            st[k] = parse_amount(v) if k in ("opening", "closing") and str(v).strip() else (None if k in ("opening", "closing") else v)
        if txns is not None:
            st["txns"] = txns
        if st.get("account_no") and st.get("bank_ledger"):
            self.s.setdefault("bank_ledgers", {})[st["account_no"]] = st["bank_ledger"]
            config.save_client(self.client, self.s)
            self.mapper.s = self.s
        issues = validate.validate_bank(st, self.s)
        self.db.save_doc(doc_id, data=st, issues=issues, status=validate.status_of(issues), approved=0)
        return self.db.get_doc(doc_id)

    def set_txn_ledger(self, doc_id, idx_list, ledger, vtype=None, learn=True, apply_similar=False):
        doc = self.db.get_doc(doc_id)
        st = doc["data"]
        todo = set(idx_list)
        if apply_similar:
            keys = {self.mapper.bank_key(st["txns"][i]) for i in idx_list}
            todo |= {i for i, t in enumerate(st["txns"]) if self.mapper.bank_key(t) in keys and not t.get("ledger")}
        for i in todo:
            t = st["txns"][i]
            t["ledger"], t["ledger_how"] = ledger, "manual"
            if vtype:
                t["vtype"] = vtype
            if learn:
                self.mapper.learn_bank(t, ledger)
        issues = validate.validate_bank(st, self.s)
        self.db.save_doc(doc_id, data=st, issues=issues, status=validate.status_of(issues))
        return len(todo)

    def approve(self, doc_id, flag=True):
        doc = self.db.get_doc(doc_id)
        if flag:
            d = doc["data"]
            if doc["kind"] == "invoice":
                if d.get("party_ledger"):
                    self.mapper.learn_party(d.get("supplier_name"), d.get("supplier_gstin"), d["party_ledger"])
                if d.get("purchase_ledger"):
                    self.mapper.learn_purchase(d, d["purchase_ledger"])
            self.db.log("approve", f"{doc['name']}")
        self.db.save_doc(doc_id, approved=1 if flag else 0)

    # ------------------------------------------------------------ Tally
    def sync_tally(self):
        rows = tally.fetch_ledgers(self.s["tally_host"], self.s["tally_port"], self.s.get("tally_company", ""))
        self.db.replace_ledgers(rows)
        self.mapper.refresh()
        self.db.log("tally_sync", f"{len(rows)} ledgers")
        return len(rows)

    def import_ledger_file(self, path):
        rows = tally.load_ledger_file(path)
        self.db.replace_ledgers(rows)
        self.mapper.refresh()
        self.db.log("ledger_import", f"{len(rows)} ledgers from {os.path.basename(path)}")
        return len(rows)

    def remap_all(self):
        """After a Tally sync: re-run ledger matching for every unapproved document."""
        n = 0
        for d in self.db.list_docs():
            if d["approved"] or not d["data"]:
                continue
            if d["kind"] == "invoice":
                self._apply_mappings_invoice(d["data"])
            elif d["kind"] == "bank":
                for t in d["data"]["txns"]:
                    if t.get("ledger_how") != "manual":
                        t["ledger"], t["ledger_how"] = self.mapper.suggest_bank_ledger(t)
                self._bank_apply(d["data"])
            self.db.save_doc(d["id"], data=d["data"])
            n += 1
        return n

    def build_tally(self, only_approved=True):
        docs = self.db.list_docs(approved_only=only_approved)
        return tally.build_export(docs, self.s, self.mapper)

    def post_to_tally(self, out):
        res = {}
        if out["masters_xml"]:
            res["masters"] = tally.post_xml(out["masters_xml"], self.s["tally_host"], self.s["tally_port"])
        if out["vouchers_xml"]:
            res["vouchers"] = tally.post_xml(out["vouchers_xml"], self.s["tally_host"], self.s["tally_port"])
            if res["vouchers"]["created"] and not res["vouchers"]["errors"]:
                for d in self.db.list_docs(approved_only=True):
                    self.db.save_doc(d["id"], exported=1)
        self.db.log("tally_post", str({k: {x: v[x] for x in ("created", "altered", "errors")} for k, v in res.items()}))
        return res

    # ------------------------------------------------------------ outputs
    def export_excel(self, path, only_approved=True, include_recon=True, new_ledgers=(), split=None):
        docs = self.db.list_docs(approved_only=only_approved)
        rec = None
        if include_recon and self.db.rows_2b():
            rec = self.reconcile()
        return export_excel(path, docs, self.db.audit(200), rec, self.s.get("name", self.client), new_ledgers=new_ledgers, split=split)

    def load_2b(self, path):
        rows = load_2b(path)
        self.db.replace_2b(rows)
        self.db.log("gstr2b_load", f"{len(rows)} rows from {os.path.basename(path)}")
        return len(rows)

    def reconcile(self):
        books = [d["data"] for d in self.db.list_docs("invoice", approved_only=True)]
        return reconcile(books, self.db.rows_2b())
