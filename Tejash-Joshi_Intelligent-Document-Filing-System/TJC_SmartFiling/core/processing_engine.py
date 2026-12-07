"""Batch pipeline: reconcile -> scan -> read -> classify -> extract -> identify -> map -> name -> move -> report."""
from __future__ import annotations

import json
import os
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Callable

from core import errors as E
from core.client_index import ClientIndex
from core.client_master import ClientMaster
from core.client_recognition import ClientRecognizer, RecognitionIndex, decide_single
from core.document_classifier import DocumentClassifier
from core.document_reader import DocumentReader, SUPPORTED
from core.duplicate_detector import DuplicateDetector
from core.file_mover import FileMover
from core.filename_generator import FilenameGenerator, NameContext
from core.folder_mapper import FolderMapper, MapContext
from core.information_extractor import InformationExtractor
from core.invoice_classifier import decide_invoice, extract_parties
from core.ocr_engine import OCREngine
from core.recovery_engine import RecoveryEngine
from database.database_manager import Database, load_settings, now_iso
from utils.date_utils import fy_label, month_label
from utils.logging_utils import get_logger
from utils.security_utils import is_reparse_point, is_within, sha256_file

log = get_logger("engine")

MODE_PREVIEW, MODE_AUTO, MODE_MONITOR, MODE_MANUAL = "Preview", "Automatic", "Monitor", "Manual"
PARTIAL_EXT = {".crdownload", ".part", ".partial", ".tmp", ".download", ".opdownload"}
IGNORED_NAMES = {"desktop.ini", "thumbs.db", ".ds_store"}
LOCK_NAME = ".tjc_smartfiling.lock"

STATUS_FOR_CODE = {
    "E011": E.ST_SKIPPED, "E014": E.ST_SKIPPED, "E008": E.ST_DUPLICATE,
    "E005": E.ST_ERROR, "E006": E.ST_ERROR, "E010": E.ST_ERROR, "E012": E.ST_ERROR, "E019": E.ST_ERROR, "E009": E.ST_ERROR,
}
INVOICE_LIKE = {"invoice", "purchase_invoice", "sales_invoice", "credit_note", "debit_note"}


@dataclass
class Overrides:
    """Manual corrections from the Exception Centre (user-verified)."""
    client_id: int | None = None
    category: str | None = None
    doc_date: date | None = None
    fy_start: int | None = None
    filename: str | None = None
    dest_dir: str | None = None


@dataclass
class FileResult:
    serial: int
    path: str
    original_name: str
    status: str = ""
    client_id: int | None = None
    client_name: str = ""
    category: str | None = None
    category_label: str = ""
    group: str = ""
    doc_date: str = ""
    period: str = ""
    fy: str = ""
    month: str = ""
    reference_no: str = ""
    counterparty: str = ""
    counterparty_gstin: str = ""
    amount: str = ""
    new_name: str = ""
    dest_dir: str = ""
    dest_path: str = ""
    score: float = 0.0
    method: str = ""
    evidence: list[str] = field(default_factory=list)
    file_hash: str = ""
    error_code: str = ""
    error_desc: str = ""
    remarks: str = ""
    warnings: list[str] = field(default_factory=list)
    suggestions: list[dict] = field(default_factory=list)
    duplicate_of: str = ""
    period_key: str = ""
    record_id: int | None = None
    journal_id: int | None = None
    processed_at: str = ""
    ready: bool = False            # everything resolved; can be filed
    folder_missing: bool = False
    read_method: str = ""
    current_path: str = ""         # where the file is now, when it was renamed or parked (original stays in .path)
    check_name: str = ""           # ordinary name for a file going to MANUAL CHECK, from reliably read values only
    parked: str = ""               # "duplicate" | "manual" when it was put into the DUPLICATE / MANUAL CHECK folder

    def fail(self, code: str, detail: str = "") -> "FileResult":
        if not self.error_code:
            self.error_code = code
            self.error_desc = detail or E.ERRORS[code][1]
        self.ready = False
        return self


@dataclass
class BatchSummary:
    batch_id: str
    mode: str
    started_at: str
    finished_at: str = ""
    source_dir: str = ""
    total_clients: int = 0
    new_clients: int = 0
    discrepancies: int = 0
    total_files: int = 0
    moved: int = 0
    preview_ready: int = 0
    review: int = 0
    duplicates: int = 0
    errors: int = 0
    skipped: int = 0
    cancelled: bool = False
    duration_s: float = 0.0
    report_path: str = ""

    @property
    def success_pct(self) -> float:
        base = self.total_files or 1
        done = self.moved if self.mode != MODE_PREVIEW else self.preview_ready
        return round(100.0 * done / base, 1) if self.total_files else 0.0


class ProcessingLock:
    """Exclusive lock (byte-range lock on a file in the download folder, so it also works across
    office computers that share the folder). Released automatically by the OS if the app crashes."""

    def __init__(self, folder: Path, fallback: Path):
        self.paths = [Path(folder) / LOCK_NAME, Path(fallback) / LOCK_NAME]
        self.fh = None

    def acquire(self) -> bool:
        for p in self.paths:
            try:
                fh = open(p, "a+b")
            except OSError:
                continue
            try:
                if os.name == "nt":
                    import msvcrt
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                if os.name == "nt":
                    try:
                        import ctypes
                        ctypes.windll.kernel32.SetFileAttributesW(str(p), 0x02)  # hidden
                    except Exception:
                        pass
                self.fh = fh
                self.path = p
                return True
            except OSError:
                fh.close()
                return False
        return True  # neither location writable: nothing to lock against

    def release(self) -> None:
        if self.fh:
            try:
                if os.name == "nt":
                    import msvcrt
                    self.fh.seek(0)
                    msvcrt.locking(self.fh.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
            self.fh.close()
            self.fh = None
            # the (hidden) lock file is left in place and reused next time: nothing is ever deleted


class ProcessingEngine:
    def __init__(self, db: Database, settings: dict | None = None, ocr: OCREngine | None = None):
        self.db = db
        self.settings = settings or load_settings(db)
        self.master = ClientMaster(db)
        self.index = ClientIndex(db, self.master)
        self.ocr = ocr if ocr is not None else OCREngine(self.settings.get("ocr_languages"))
        self.passwords: dict[str, str] = {}   # in memory only, never persisted or logged
        self.reader = DocumentReader(self.ocr, self.settings.get("ocr_enabled", True), self._password_for)
        self.classifier = DocumentClassifier()
        self.extractor = InformationExtractor()
        self.mapper = FolderMapper(db, settings=self.settings)
        self.namer = FilenameGenerator()
        self.mover = FileMover(db)
        self.dups = DuplicateDetector(db)
        self.recovery = RecoveryEngine(db)
        self.cancel_event = threading.Event()

    def _password_for(self, path: Path):
        return self.passwords.get(str(path))

    # ---- helpers -----------------------------------------------------------
    def learned_phrases(self) -> list[tuple[str, str]]:
        return [(r["pattern"], r["value"]) for r in
                self.db.query("SELECT pattern, value FROM learned_rules WHERE kind='category_phrase' AND active=1")]

    def scan_source(self, folder: Path) -> list[Path]:
        folder = Path(folder)
        if not folder.is_dir():
            return []
        it = folder.rglob("*") if self.settings.get("scan_subfolders") else folder.iterdir()
        parked = {(self.settings.get("duplicate_folder_name") or "DUPLICATE").lower(),
                  (self.settings.get("manual_check_folder_name") or "MANUAL CHECK").lower(), "tjc kept files"}
        out = []
        for p in it:
            try:
                if not p.is_file() or is_reparse_point(p):
                    continue
            except OSError:
                continue
            if any(part.lower() in parked for part in p.relative_to(folder).parts[:-1]):
                continue    # files already put aside in DUPLICATE / MANUAL CHECK are not picked up again
            n = p.name.lower()
            if n in IGNORED_NAMES or n.startswith((".tjc_", "~$")) or n == LOCK_NAME:
                continue
            out.append(p)
        return sorted(out, key=lambda p: p.name.lower())

    def _file_is_settled(self, p: Path) -> tuple[bool, str]:
        if p.suffix.lower() in PARTIAL_EXT:
            return False, "Partial download extension"
        try:
            st1 = p.stat()
        except OSError:
            return False, "File vanished"
        age = time.time() - st1.st_mtime
        if age < float(self.settings.get("min_file_age_seconds", 10)):
            return False, f"Modified {age:.0f}s ago"
        try:
            with open(p, "rb+"):
                pass
        except PermissionError:
            return False, "Locked by another program"
        except OSError as e:
            return False, str(e)[:80]
        return True, ""

    def resolve_period(self, rule: dict, info, overrides: Overrides | None = None):
        """Return (period_date | None, fy_start | None, error_code, reason, period_key)."""
        ov = overrides or Overrides()
        kind = rule.get("period", "doc_date")
        if ov.doc_date:
            d = ov.doc_date
            return d, ov.fy_start or (d.year if d.month >= 4 else d.year - 1), "", "", f"{d.year}-{d.month:02d}"
        if ov.fy_start and kind in ("fy", "ay", "none"):
            return None, ov.fy_start, "", "", str(ov.fy_start)
        if kind == "doc_date":
            d = info.doc_date
            if not d:
                return None, None, "E003", "Document date not found", ""
            return d, None, "", "", f"{d.year}-{d.month:02d}"
        if kind == "statement_period":
            s, e = info.period_start, info.period_end
            if s and e:
                if (s.year, s.month) == (e.year, e.month):
                    return e, None, "", "", f"{e.year}-{e.month:02d}"
                policy = self.settings.get("bank_statement_multi_month", "majority")
                if policy == "majority":
                    # the month that holds most of the transactions; unclear -> manual check
                    counts = getattr(info, "txn_months", None) or {}
                    total = sum(counts.values())
                    if total:
                        (y, mth), top = max(counts.items(), key=lambda kv: kv[1])
                        share = float(self.settings.get("bank_statement_majority_share", 0.6))
                        if top / total >= share and sum(1 for v in counts.values() if v == top) == 1:
                            return date(y, mth, 1), None, "", "", f"{s.isoformat()}..{e.isoformat()}"
                        return None, None, "E016", (f"Statement covers {s:%d-%m-%Y} to {e:%d-%m-%Y} and no month has "
                                                    f"clearly most of the entries ({top} of {total})"), \
                            f"{s.isoformat()}..{e.isoformat()}"
                if policy == "end":
                    return e, None, "", "", f"{s.isoformat()}..{e.isoformat()}"
                if policy == "start":
                    return s, None, "", "", f"{s.isoformat()}..{e.isoformat()}"
                return None, None, "E016", f"Statement covers {s:%d-%m-%Y} to {e:%d-%m-%Y}", f"{s.isoformat()}..{e.isoformat()}"
            if info.doc_date:
                d = info.doc_date
                return d, None, "", "", f"{d.year}-{d.month:02d}"
            return None, None, "E003", "Statement period not found", ""
        if kind == "tax_period":
            d = info.tax_period
            if not d:
                return None, None, "E003", "Return period not found", ""
            return d, None, "", "", f"{d.year}-{d.month:02d}"
        if kind == "fy":
            fy = info.fy_start or (info.ay_start - 1 if info.ay_start else None)
            if fy is None:
                d = info.period_end or info.doc_date
                if d:
                    fy = d.year if d.month >= 4 else d.year - 1
            return None, fy, "", "", str(fy or "")
        if kind == "ay":
            fy = (info.ay_start - 1) if info.ay_start else info.fy_start
            return None, fy, "", "", str(fy or "")
        return None, None, "", "", ""

    # ---- analysis (no side effects) -------------------------------------------
    def analyse(self, path: Path, serial: int = 1, rindex: RecognitionIndex | None = None,
                overrides: Overrides | None = None, check_settled: bool = True) -> FileResult:
        path = Path(path)
        ov = overrides or Overrides()
        self._last_doc = None
        r = FileResult(serial, str(path), path.name, processed_at=now_iso())
        thr = float(self.settings.get("recognition_threshold", 80))
        req_ver = bool(self.settings.get("require_verified_clients_for_auto", True))
        if path.suffix.lower() in PARTIAL_EXT:
            return self._finish(r.fail("E014", "Partial download extension"))
        if path.suffix.lower() not in SUPPORTED:
            return self._finish(r.fail("E011", f"Unsupported extension '{path.suffix}'"))
        if check_settled:
            ok, why = self._file_is_settled(path)
            if not ok:
                return self._finish(r.fail("E014", why))
        try:
            r.file_hash = sha256_file(path)
        except OSError as e:
            return self._finish(r.fail("E010", str(e)[:100]))
        # an identical copy (same content, any name) is a duplicate before anything else is looked at
        d = self.dups.check_exact(r.file_hash, r.path)
        if d.kind:
            r.duplicate_of = d.other_path
            return self._finish(r.fail("E008", d.detail + (f": {Path(d.other_path).name}" if d.other_path else "")))
        doc = self.reader.read(path)
        self._last_doc = doc
        r.read_method = doc.method + (" (OCR)" if doc.used_ocr else "")
        r.warnings += doc.warnings
        if not doc.ok:
            return self._finish(r.fail(doc.error_code, doc.error_detail))
        text = doc.text
        rindex = rindex or RecognitionIndex(self.db)
        recog = ClientRecognizer(rindex, int(self.settings.get("header_chars", 2500)))

        # ---- classification ----
        cls = self.classifier.classify(text, path.name, self.learned_phrases())
        cat = ov.category or cls.category
        if ov.category:
            r.evidence.append(f"Document type set manually: {ov.category}")
        else:
            r.evidence.append(f"Type {cls.label} score {cls.score:.1f}: " + ", ".join(cls.evidence[:6]))
        if cat is None:
            if ov.client_id and ov.dest_dir and ov.filename:
                return self._manual_unclassified(r, path, ov)
            return self._unrecognised(r, path, text, doc, recog, ov, thr)
        if cls.ambiguous and not ov.category:
            r.warnings.append(f"Type close to {cls.runner_up} ({cls.runner_up_score:.1f})")
        rule_cat = "invoice" if cat in ("purchase_invoice", "sales_invoice") else cat
        rule = self.classifier.by_id(rule_cat) or {"id": cat, "label": cat, "group": "", "period": "doc_date", "identity": "subject"}
        r.category, r.category_label, r.group = cat, rule["label"], rule.get("group", "")

        # ---- extraction ----
        info = self.extractor.extract(text, rule_cat, doc.pages)
        r.warnings += info.warnings
        r.reference_no = info.invoice_no or info.notice_ref or ""
        r.amount = info.amount or ""
        if info.doc_date:
            r.doc_date = info.doc_date.isoformat()
        if rule_cat in INVOICE_LIKE and len(info.invoice_nos) > 1 and doc.page_count > 1:
            r.fail("E015", f"Different invoice numbers on different pages: {', '.join(info.invoice_nos[:5])}")

        # ---- client identification ----
        direction = ""
        if ov.client_id:
            c = self.master.get(ov.client_id)
            r.client_id, r.client_name, r.score, r.method = ov.client_id, c["folder_name"], 100, "MANUAL"
            r.evidence.append("Client set manually")
            if rule.get("identity") == "party":
                parties = extract_parties(text)
                for p in parties:
                    ms = recog.match_party(p)
                    if not any(m.client_id == ov.client_id for m in ms) and (p.name or p.gstins) and p.role in ("buyer", "supplier"):
                        r.counterparty = r.counterparty or p.name
                        r.counterparty_gstin = r.counterparty_gstin or (p.gstins[0] if p.gstins else "")
                    elif any(m.client_id == ov.client_id for m in ms):
                        direction = "Sales" if p.role == "supplier" else ("Purchase" if p.role == "buyer" else direction)
                if cat == "invoice":
                    if direction:
                        cat = "purchase_invoice" if direction == "Purchase" else "sales_invoice"
                    else:
                        r.fail("E004", "The chosen client is neither the supplier nor the buyer on this invoice")
        elif rule.get("identity") == "party":
            parties = extract_parties(text)
            pm_all = {i: recog.match_party(p) for i, p in enumerate(parties)}
            pm = {i: [m for m in ms if m.strong and m.score >= thr] for i, ms in pm_all.items()}
            dec = decide_invoice(parties, pm, self.settings.get("dual_filing_policy", "review"))
            r.evidence += dec.evidence[:6]
            for ms in pm_all.values():
                for m in ms:
                    r.suggestions.append({"client_id": m.client_id, "client": m.client_name, "score": m.score, "method": m.method})
            if dec.error_code:
                if dec.client_id:
                    r.client_id, r.client_name = dec.client_id, rindex.name_of(dec.client_id)
                r.fail(dec.error_code, dec.reason)
            else:
                best = max((m for i, ms in pm.items() for m in ms if m.client_id == dec.client_id), key=lambda m: m.score)
                r.client_id, r.client_name, r.score, r.method = dec.client_id, best.client_name, best.score, best.method
                r.evidence += best.evidence
                r.counterparty, r.counterparty_gstin = dec.counterparty_name, dec.counterparty_gstin
                direction = dec.direction
                if dec.layout_based:
                    r.warnings.append("Supplier role inferred from letterhead layout")
                if cat == "invoice":
                    cat = dec.category
                if req_ver and not best.verified:
                    r.fail("E017", f"Client {best.client_name} is not verified")
        else:
            matches = recog.match_document(text, info, rule.get("identity", "subject"))
            r.suggestions = [{"client_id": m.client_id, "client": m.client_name, "score": m.score, "method": m.method} for m in matches[:5]]
            m, code, reason, auto_ok = decide_single(matches, thr, req_ver)
            if m:
                r.client_id, r.client_name, r.score, r.method = m.client_id, m.client_name, m.score, m.method
                r.evidence += m.evidence
            if code:
                r.fail(code, reason)
        if r.suggestions:
            uniq = {}
            for s in r.suggestions:
                if s["client_id"] not in uniq or s["score"] > uniq[s["client_id"]]["score"]:
                    uniq[s["client_id"]] = s
            r.suggestions = sorted(uniq.values(), key=lambda s: -s["score"])[:5]
        if cat in ("purchase_invoice", "sales_invoice"):
            r.category = cat
            r.category_label = "Purchase Invoice" if cat == "purchase_invoice" else "Sales Invoice"
        if not r.client_id:
            return self._finish(r.fail("E001"))

        # ---- period / FY ----
        period, fy, pcode, preason, pkey = self.resolve_period(rule, info, ov)
        r.period_key = pkey
        if rule_cat == "bank_statement":
            r.period_key = f"{info.bank_code or ''}:{info.account_last4 or ''}:{pkey}"
        if pcode:
            r.fail(pcode, preason)
        fy_eff = fy if fy is not None else ((period.year if period.month >= 4 else period.year - 1) if period else None)
        if fy_eff is not None:
            r.fy = fy_label(fy_eff, self.settings.get("fy_format", "YYYY-YY"))
        if period:
            r.month = month_label(period.month, "full")
            r.period = f"{period.year}-{period.month:02d}"
        if ov.doc_date:
            r.doc_date = ov.doc_date.isoformat()

        # ---- destination ----
        client = self.master.get(r.client_id)
        client_root = Path(self.settings.get("client_root") or "")
        cpath = client["folder_path"] or ""
        if ov.dest_dir:
            dest = Path(ov.dest_dir)
            if not cpath or not is_within(dest, Path(cpath)):
                return self._finish(r.fail("E013", "Manual destination must be inside the client's folder"))
            r.dest_dir = str(dest)
            r.folder_missing = not dest.exists()
        else:
            if not cpath or not Path(cpath).exists():
                return self._finish(r.fail("E007", "Client folder path is missing or unreachable"))
            if client_root and not is_within(Path(cpath), client_root):
                return self._finish(r.fail("E013", "Client folder is outside the configured client master directory"))
            label = r.category_label
            ctx = MapContext(cpath, client["folder_name"], r.category, label, r.group, period, fy_eff,
                             info.bank_code, info.account_last4, direction)
            mr = self.mapper.resolve(ctx, r.client_id)
            if mr.error_code:
                return self._finish(r.fail(mr.error_code, mr.reason))
            r.dest_dir = str(mr.path)
            r.folder_missing = not mr.exists

        # ---- filename ----
        if ov.filename:
            from utils.security_utils import sanitize_component
            nm = sanitize_component(ov.filename, 150)
            if not nm.lower().endswith(path.suffix.lower()):
                nm += path.suffix.lower()
            r.new_name = nm
        else:
            nctx = NameContext(r.category, r.category_label, client["folder_name"],
                               ov.doc_date or info.doc_date, period, fy_eff, r.counterparty, info.invoice_no or "",
                               info.bank_code or "", info.account_last4 or "", info.notice_ref or "")
            nr = self.namer.generate(nctx, path.suffix)
            if not nr.filename:
                code = "E003" if any(m in ("Date", "YearMonth", "FY", "AY", "Period") for m in nr.missing) else "E002"
                if r.category == "bank_statement" and any(m in ("BankName", "AccountLast4") for m in nr.missing):
                    code = "E013"
                return self._finish(r.fail(code, "Missing filename components: " + ", ".join(nr.missing)))
            r.new_name = nr.filename
        r.dest_path = str(Path(r.dest_dir) / r.new_name)

        # ---- duplicates ----
        d = self.dups.check_exact(r.file_hash, r.path)
        if d.kind:
            r.duplicate_of = d.other_path
            return self._finish(r.fail("E008", d.detail))
        d = self.dups.check_business(r.client_id, r.category, r.counterparty_gstin, info.invoice_no, r.doc_date,
                                     r.amount, r.period_key if r.category == "bank_statement" else None, r.path)
        if d.kind:
            r.duplicate_of = d.other_path
            r.warnings.append("Possible business duplicate: " + d.detail)
            return self._finish(r.fail("E008", "Possible duplicate - " + d.detail))
        if r.folder_missing and not self.settings.get("auto_create_folders", False) and not ov.dest_dir:
            r.fail("E007", "Destination folder does not exist (automatic folder creation is off): " + r.dest_dir)
        min_conf = float(self.settings.get("ocr_min_confidence", 75))
        if doc.used_ocr and doc.ocr_confidence < min_conf and not (ov.client_id or ov.filename or ov.doc_date):
            r.fail("E006", f"Scanned document read with only {doc.ocr_confidence:.0f}% OCR confidence - check the "
                           f"proposed client, invoice number and date, then click Reprocess")
        if not r.error_code and not (ov.client_id or ov.filename or ov.doc_date or ov.category):
            why = self._not_certain(r, cls, doc, info, rule_cat)
            if why:
                r.fail("E020", "Not filed in the client folder because " + why)
        if not r.error_code:
            r.ready = True
        return self._finish(r)

    def _not_certain(self, r: FileResult, cls, doc, info, rule_cat: str) -> str:
        """A file goes into a client folder only when everything is certain. Returns the reason it is not ('' = ok)."""
        if cls.ambiguous:
            return f"the document type could also be {cls.runner_up}"
        if r.method not in ("GSTIN", "PAN", "TAN", "PAN_IN_GSTIN", "BANK_ACCOUNT", "LEGAL_NAME", "TRADE_NAME",
                            "ALIAS", "FOLDER_NAME"):
            return f"the client was matched only by {r.method or 'a weak clue'}"
        if len([s for s in r.suggestions if s["client_id"] != r.client_id and s["score"] >= 60]) > 0:
            return "another client also looks similar"
        if doc.used_ocr:
            from core.check_namer import _Trust
            trust = _Trust(doc)
            if rule_cat in INVOICE_LIKE and info.invoice_no and not (trust.value_ok(info.invoice_no)
                                                                     and trust.in_passes(info.invoice_no) >= 2):
                return f"the invoice number '{info.invoice_no}' was not read with certainty from the scan"
            if info.doc_date and info.doc_date_label and not any(
                    trust.word_ok(w) for w in (info.doc_date.strftime("%d/%m/%Y"), info.doc_date.strftime("%d-%m-%Y"),
                                               info.doc_date.strftime("%d.%m.%Y"))):
                if not self._date_seen_in_passes(doc, info.doc_date):
                    return "the date was not read with certainty from the scan"
        return ""

    @staticmethod
    def _date_seen_in_passes(doc, d) -> bool:
        from utils.date_utils import find_dates
        seen = 0
        for text, _c, _w in (doc.ocr_passes or []):
            if any(h.value == d for h in find_dates(text)):
                seen += 1
        return seen >= 2

    def _unrecognised(self, r: FileResult, path: Path, text: str, doc, recog: ClientRecognizer, ov: Overrides,
                      thr: float) -> FileResult:
        """Type not recognised: the document is never filed automatically, but the client is still identified from
        the client index and a destination inside that client's folder is proposed, so filing it from the Exception
        Centre needs only one click."""
        from utils.security_utils import sanitize_component
        info = self.extractor.extract(text, None, doc.pages)
        if info.doc_date:
            r.doc_date = info.doc_date.isoformat()
        if ov.client_id:
            m_id, m_name = ov.client_id, (self.master.get(ov.client_id) or {"folder_name": ""})["folder_name"]
            r.evidence.append("Client set manually")
        else:
            matches = recog.match_document(text, info, "subject")
            r.suggestions = [{"client_id": m.client_id, "client": m.client_name, "score": m.score, "method": m.method}
                             for m in matches[:5]]
            strong = [m for m in matches if m.strong and m.score >= thr]
            if len(strong) != 1:
                why = ("several clients match: " + ", ".join(m.client_name for m in strong[:4])) if strong else \
                      "the client could not be identified either"
                return self._finish(r.fail("E002", f"The document type could not be recognised automatically and {why}. "
                                                   "To file it anyway, choose the client, destination folder and filename."))
            m_id, m_name = strong[0].client_id, strong[0].client_name
            r.score, r.method = strong[0].score, strong[0].method
            r.evidence += strong[0].evidence
        r.client_id, r.client_name = m_id, m_name
        c = self.master.get(m_id)
        cpath = c["folder_path"] if c else ""
        if cpath and Path(cpath).exists():
            ctx = MapContext(cpath, c["folder_name"], "unclassified", "Other Documents", "", info.doc_date, None)
            mr = self.mapper.resolve(ctx, m_id)
            dest = mr.path if not mr.error_code and mr.path else Path(cpath) / "Other Documents"
            if not is_within(Path(dest), Path(cpath)):
                dest = Path(cpath) / "Other Documents"
            r.dest_dir = str(dest)
            r.new_name = sanitize_component(path.name, 150)
            r.dest_path = str(Path(r.dest_dir) / r.new_name)
            where = f" and proposed to file it in {r.dest_dir}"
        else:
            where = ""
        return self._finish(r.fail("E002", f"The document type could not be recognised automatically. Client "
                                           f"{m_name} was identified from the client index{where}. "
                                           "Check the document and click Reprocess to file it."))

    def _manual_unclassified(self, r: FileResult, path: Path, ov: Overrides) -> FileResult:
        """The user chose client, folder and filename for a document whose type could not be recognised."""
        from utils.security_utils import sanitize_component
        c = self.master.get(ov.client_id)
        if not c or not c["folder_path"] or not is_within(Path(ov.dest_dir), Path(c["folder_path"])):
            return self._finish(r.fail("E013", "Manual destination must be inside the client's folder"))
        r.client_id, r.client_name, r.score, r.method = ov.client_id, c["folder_name"], 100, "MANUAL"
        r.category, r.category_label, r.group = "unclassified", "Other document", ""
        nm = sanitize_component(ov.filename, 150)
        if not nm.lower().endswith(path.suffix.lower()):
            nm += path.suffix.lower()
        r.new_name, r.dest_dir = nm, str(Path(ov.dest_dir))
        r.dest_path = str(Path(ov.dest_dir) / nm)
        r.evidence.append("Filed manually: type not recognised; client, folder and filename chosen by the user")
        d = self.dups.check_exact(r.file_hash, r.path)
        if d.kind:
            r.duplicate_of = d.other_path
            return self._finish(r.fail("E008", d.detail))
        r.ready = True
        return self._finish(r)

    def _finish(self, r: FileResult) -> FileResult:
        if r.error_code:
            r.status = STATUS_FOR_CODE.get(r.error_code, E.ST_REVIEW)
        elif r.ready:
            r.status = E.ST_PREVIEW
        r.processed_at = now_iso()
        return r

    # ---- execution ---------------------------------------------------------------
    def _ensure(self, folder: Path, allowed: Path, create: bool) -> tuple[bool, str]:
        """FolderMapper.ensure, recording every folder the program creates itself. Such folders are never used
        to learn the office folder structure from (see structure_learning.pick_template_folder)."""
        missing, p = [], Path(folder)
        while not p.exists() and p != p.parent and is_within(p, allowed):
            missing.append(p)
            p = p.parent
        ok, code = self.mapper.ensure(Path(folder), allowed, create)
        if ok and missing:
            for m in missing:
                if m.is_dir():
                    self.db.execute("INSERT OR IGNORE INTO app_created_dirs(path, created_at) VALUES(?,?)",
                                    (str(m), now_iso()))
        return ok, code

    def execute(self, r: FileResult, batch_id: str, manual: bool = False) -> FileResult:
        """Move a file whose client, type, date, name and destination were all resolved reliably."""
        if not r.ready:
            return r
        client_root = Path(self.settings.get("client_root") or "")
        client = self.master.get(r.client_id)
        allowed = Path(client["folder_path"]) if client and client["folder_path"] else client_root
        create = bool(self.settings.get("auto_create_folders", False)) or manual
        ok, code = self._ensure(Path(r.dest_dir), allowed, create)
        if not ok:
            r.fail(code, "Destination folder does not exist (automatic folder creation is off)" if code == "E007"
                   else "Destination is not a safe location inside the client folder")
            r.status = STATUS_FOR_CODE.get(code, E.ST_REVIEW)
            return r
        mres = self.mover.move(Path(r.current_path or r.path), Path(r.dest_dir), r.new_name, allowed, batch_id,
                               r.record_id, expected_hash=r.file_hash)
        r.journal_id = mres.journal_id
        if not mres.ok:
            r.fail(mres.error_code, mres.detail)
            r.status = STATUS_FOR_CODE.get(mres.error_code, E.ST_ERROR)
            return r
        r.dest_path = str(mres.dest)
        r.new_name = mres.dest.name
        r.current_path = str(mres.dest)
        if mres.renamed_for_conflict:
            r.remarks = (r.remarks + " Name already existed; numbered variant used.").strip()
        r.status = E.ST_MOVED
        return r

    def rename_in_place(self, r: FileResult, batch_id: str) -> FileResult:
        """Step 1 of filing: give the file its new name inside the download folder (journaled, never overwrites)."""
        src = Path(r.current_path or r.path)
        if not r.ready or not r.new_name or src.name == r.new_name:
            return r
        mres = self.mover.move(src, src.parent, r.new_name, src.parent, batch_id, r.record_id,
                               expected_hash=r.file_hash)
        if not mres.ok:
            r.fail(mres.error_code, "Could not rename in the download folder: " + mres.detail)
            r.status = STATUS_FOR_CODE.get(mres.error_code, E.ST_ERROR)
            return r
        r.current_path = str(mres.dest)
        r.remarks = (r.remarks + f" Renamed to {mres.dest.name} in the download folder.").strip()
        return r

    # files that are still downloading / unsupported / locked stay where they are
    _NOT_PARKED = {"E009", "E010", "E011", "E012", "E014"}

    def park_folder(self, r: FileResult) -> tuple[Path | None, Path | None]:
        """(folder, allowed root) for a file that could not be filed: DUPLICATE in the download folder, or
        MANUAL CHECK, both in the common download folder."""
        src = Path(self.settings.get("download_folder") or Path(r.current_path or r.path).parent)
        if r.status == E.ST_DUPLICATE:
            return src / (self.settings.get("duplicate_folder_name") or "DUPLICATE"), src
        if r.status in (E.ST_REVIEW, E.ST_ERROR) and r.error_code not in self._NOT_PARKED:
            name = self.settings.get("manual_check_folder_name") or "MANUAL CHECK"
            # always in the common download folder: nothing goes into a client folder unless it is certain
            return src / name, src
        return None, None

    def propose_check_name(self, r: FileResult, doc) -> str:
        """Descriptive name for a file going to MANUAL CHECK (see core/check_namer.py); '' when not enough is known."""
        if doc is None or not doc.ok:
            return ""
        try:
            from core.check_namer import propose_check_name
            rule_cat = "invoice" if r.category in ("purchase_invoice", "sales_invoice") else r.category
            info = self.extractor.extract(doc.text, rule_cat, doc.pages)
            parties = extract_parties(doc.text) if rule_cat in INVOICE_LIKE else []
            return propose_check_name(Path(r.path), doc, info, parties, r.category, r.category_label,
                                      r.counterparty) or ""
        except Exception:   # naming is a convenience; never let it stop the batch
            log.exception("check name failed")
            return ""

    def park(self, r: FileResult, batch_id: str) -> FileResult:
        """Move a duplicate / unresolved file into its DUPLICATE or MANUAL CHECK folder (keeps its name)."""
        if not self.settings.get("park_exceptions", True):
            return r
        folder, allowed = self.park_folder(r)
        src = Path(r.current_path or r.path)
        if folder is None or not src.is_file() or src.parent == folder:
            return r
        ok, _code = self._ensure(folder, allowed, True)
        if not ok:
            return r
        name = src.name
        if r.status != E.ST_DUPLICATE and self.settings.get("name_manual_check_files", True):
            name = r.check_name or name
        mres = self.mover.move(src, folder, name, allowed, batch_id, r.record_id, expected_hash=r.file_hash)
        if mres.ok:
            r.current_path = str(mres.dest)
            r.parked = "duplicate" if r.status == E.ST_DUPLICATE else "manual"
            r.remarks = (r.remarks + f" Moved to {folder.name}: {folder}.").strip()
        else:
            r.warnings.append(f"Could not move to {folder.name}: {mres.detail}")
        return r

    # ---- batch -------------------------------------------------------------------
    def run_batch(self, mode: str = MODE_PREVIEW, files: list[Path] | None = None,
                  progress: Callable[[int, int, str], None] | None = None,
                  make_report: bool = True) -> tuple[BatchSummary, list[FileResult], object]:
        progress = progress or (lambda i, n, m: None)
        self.cancel_event.clear()
        src = Path(self.settings.get("download_folder") or "")
        batch_id = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
        summary = BatchSummary(batch_id, mode, now_iso(), source_dir=str(src))
        t0 = time.time()
        # Preview never writes into the download folder, so it locks locally only.
        local = Path(self.db.path).parent
        lock = ProcessingLock(src if (src.is_dir() and mode != MODE_PREVIEW) else local, local)
        if not lock.acquire():
            raise RuntimeError("Another TJC SmartFiling instance is already processing this folder.")
        try:
            self.db.execute("INSERT INTO batches(batch_id,mode,started_at,source_dir,status) VALUES(?,?,?,?,?)",
                            (batch_id, mode, summary.started_at, str(src), "Running"))
            rep = self.recovery.recover()
            if rep.examined:
                progress(0, 0, f"Recovered {rep.examined} unfinished operation(s) from a previous session")
            progress(0, 0, "Reconciling client index...")
            recon = self.index.reconcile(self.settings.get("client_root") or "", int(self.settings.get("client_discovery_level", 1)),
                                         self.settings.get("excluded_folders"), apply=True)
            summary.total_clients = recon.total_clients
            summary.new_clients = recon.count("New folder")
            summary.discrepancies = recon.discrepancies
            paths = files if files is not None else self.scan_source(src)
            summary.total_files = len(paths)
            rindex = RecognitionIndex(self.db)
            self.dups.reset_batch()
            results: list[FileResult] = []
            for i, p in enumerate(paths, start=1):
                if self.cancel_event.is_set():
                    for j, q in enumerate(paths[i - 1:], start=i):
                        rr = FileResult(j, str(q), q.name, status=E.ST_SKIPPED, error_code="E014",
                                        error_desc="Batch cancelled before this file", processed_at=now_iso())
                        results.append(rr)
                    summary.cancelled = True
                    break
                progress(i, len(paths), f"Analysing {p.name}")
                try:
                    r = self.analyse(p, i, rindex)
                except Exception as e:  # one bad file never stops the batch
                    log.exception("analyse crashed")
                    r = FileResult(i, str(p), p.name, processed_at=now_iso()).fail("E019", f"Internal error: {e.__class__.__name__}")
                    r.status = E.ST_ERROR
                if not r.ready and r.status in (E.ST_REVIEW, E.ST_ERROR) and r.error_code not in self._NOT_PARKED:
                    doc = getattr(self, "_last_doc", None)
                    if r.new_name and doc is not None and not doc.used_ocr:
                        r.check_name = r.new_name     # the normal name was complete (text PDF); only filing was unsure
                    else:
                        r.check_name = self.propose_check_name(r, doc)
                r.record_id = self._save_record(batch_id, r)
                results.append(r)
            for r in results:
                if r.record_id is None:
                    r.record_id = self._save_record(batch_id, r)
            if mode in (MODE_AUTO, MODE_MONITOR):
                ready = [r for r in results if r.ready]
                # 1) rename every file first (in the download folder) ...
                for n, r in enumerate(ready, start=1):
                    progress(n, len(ready), f"Renaming {r.original_name} -> {r.new_name}")
                    self.rename_in_place(r, batch_id)
                    self._update_record(r)
                # 2) ... then move the renamed files into the client folders
                for n, r in enumerate(ready, start=1):
                    if not r.ready:
                        continue
                    progress(n, len(ready), f"Moving {r.new_name}")
                    self.execute(r, batch_id)
                    self._update_record(r)
                # 3) duplicates -> DUPLICATE folder, everything that needs a person -> MANUAL CHECK folder
                for r in results:
                    if r.status in (E.ST_DUPLICATE, E.ST_REVIEW, E.ST_ERROR):
                        self.park(r, batch_id)
                        self._update_record(r)
            self._tally(summary, results)
            summary.finished_at = now_iso()
            summary.duration_s = round(time.time() - t0, 1)
            report = None
            if make_report:
                try:
                    from reporting.excel_report import write_batch_report
                    rdir = Path(self.settings.get("report_dir") or "") if self.settings.get("report_dir") else None
                    summary.report_path = str(write_batch_report(summary, results, recon, self.db, rdir))
                except Exception as e:
                    log.exception("report failed")
                    progress(0, 0, f"Report could not be written: {e.__class__.__name__}")
            self.db.execute("UPDATE batches SET finished_at=?, status=?, summary_json=?, report_path=? WHERE batch_id=?",
                            (summary.finished_at, "Cancelled" if summary.cancelled else "Completed",
                             json.dumps(asdict(summary)), summary.report_path, batch_id))
            self.db.audit("batch", "batch", batch_id, new={"mode": mode, "files": summary.total_files, "moved": summary.moved})
            return summary, results, recon
        finally:
            lock.release()

    @staticmethod
    def _tally(s: BatchSummary, results: list[FileResult]) -> None:
        s.moved = sum(r.status == E.ST_MOVED for r in results)
        s.preview_ready = sum(r.status == E.ST_PREVIEW for r in results)
        s.review = sum(r.status == E.ST_REVIEW for r in results)
        s.duplicates = sum(r.status == E.ST_DUPLICATE for r in results)
        s.errors = sum(r.status == E.ST_ERROR for r in results)
        s.skipped = sum(r.status == E.ST_SKIPPED for r in results)
        s.total_files = len(results)

    # ---- persistence -----------------------------------------------------------------
    def _rec_values(self, batch_id: str, r: FileResult) -> dict:
        return dict(batch_id=batch_id, serial=r.serial, original_name=r.original_name, original_path=r.path,
                    client_id=r.client_id, client_name=r.client_name, category=r.category, doc_date=r.doc_date,
                    fy=r.fy, month=r.month, reference_no=r.reference_no, counterparty=r.counterparty,
                    counterparty_gstin=r.counterparty_gstin, amount=r.amount, new_name=r.new_name,
                    dest_path=r.dest_path, status=r.status, score=r.score, method=r.method,
                    evidence=" | ".join(r.evidence)[:4000], processed_at=r.processed_at, file_hash=r.file_hash,
                    remarks=(r.remarks + (" Warnings: " + "; ".join(r.warnings) if r.warnings else "")).strip(),
                    error_code=r.error_code, error_desc=r.error_desc, retry_status="Pending" if r.error_code else "",
                    extra_json=json.dumps({"period_key": r.period_key, "category_label": r.category_label,
                                           "suggestions": r.suggestions, "dest_dir": r.dest_dir,
                                           "current_path": r.current_path, "parked": r.parked,
                                           "duplicate_of": r.duplicate_of, "period": r.period}))

    def _save_record(self, batch_id: str, r: FileResult) -> int:
        return self.db.insert("file_records", **self._rec_values(batch_id, r))

    def _update_record(self, r: FileResult) -> None:
        if r.record_id is None:
            return
        vals = self._rec_values("", r)
        vals.pop("batch_id")
        self.db.update("file_records", r.record_id, **vals)
        if r.journal_id:
            self.db.execute("UPDATE journal SET file_record_id=? WHERE id=?", (r.record_id, r.journal_id))

    # ---- exception centre ------------------------------------------------------------
    def reprocess(self, path: Path, overrides: Overrides, batch_id: str | None = None, remember_alias: str = "",
                  remember_phrase: str = "") -> FileResult:
        """Re-analyse with manual corrections and file the document if everything resolves."""
        batch_id = batch_id or ("M" + datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4])
        if not self.db.one("SELECT 1 FROM batches WHERE batch_id=?", (batch_id,)):
            self.db.execute("INSERT INTO batches(batch_id,mode,started_at,source_dir,status) VALUES(?,?,?,?,?)",
                            (batch_id, MODE_MANUAL, now_iso(), str(Path(path).parent), "Completed"))
        self.dups.reset_batch()
        r = self.analyse(Path(path), 1, overrides=overrides, check_settled=False)
        r.record_id = self._save_record(batch_id, r)
        if r.ready:
            self.execute(r, batch_id, manual=True)
            self._update_record(r)
        if r.status == E.ST_MOVED:
            self.db.audit("manual_correction", "file", r.record_id, new={k: str(v) for k, v in asdict(overrides).items() if v})
            if remember_alias and overrides.client_id:
                self.master.add_identifier(overrides.client_id, "ALIAS", remember_alias, verified=True, source="exception centre")
            if remember_phrase and overrides.category:
                self.db.execute("INSERT INTO learned_rules(kind,pattern,value,created_from,created_at) VALUES(?,?,?,?,?)",
                                ("category_phrase", remember_phrase.strip(), overrides.category, r.original_name, now_iso()))
        return r

    def open_exceptions(self) -> list:
        """Unresolved files that still exist: in the download folder, or in a DUPLICATE / MANUAL CHECK folder.
        One entry per current file location (the latest record wins). Each dict has 'current_path'."""
        rows = self.db.query("SELECT * FROM file_records ORDER BY id DESC LIMIT 20000")
        seen, out = set(), []
        for r in rows:
            d = dict(r)
            try:
                extra = json.loads(d.get("extra_json") or "{}")
            except ValueError:
                extra = {}
            loc = extra.get("current_path") or d["original_path"] or ""
            if d["status"] == E.ST_MOVED:
                loc = d["dest_path"] or loc
            key = loc.lower()
            if not loc or key in seen:
                continue
            seen.add(key)
            if d["status"] not in (E.ST_REVIEW, E.ST_ERROR, E.ST_DUPLICATE, E.ST_PREVIEW):
                continue
            if Path(loc).exists():
                d["current_path"] = loc
                d["parked"] = extra.get("parked", "")
                out.append(d)
        return out
