"""Read each client's own identity documents and record the client's GSTIN, PAN and bank accounts.

An identifier is accepted AUTOMATICALLY only with reliable evidence: it comes from the client's own identity
document (GST registration certificate, PAN card, ITR acknowledgement, Form 26AS, bank statement), from the
document header, there is exactly one candidate, AND the client's name (folder / legal / trade name) appears in
that document. In that case the identifier is stored as verified and the client is marked Verified.
Everything else (name not found, several candidates) is only a suggestion, because a GSTIN or PAN inside a
client's folder may belong to a supplier or customer.
"""
from __future__ import annotations

from pathlib import Path

from core.client_master import ClientMaster
from core.document_classifier import DocumentClassifier
from core.document_reader import DocumentReader, SUPPORTED
from core.information_extractor import InformationExtractor
from database.database_manager import now_iso
from utils.validation_utils import canonical_name, core_name, find_gstins, find_pans, pan_from_gstin

IDENTITY_CATEGORIES = {"gst_registration", "pan_card", "itr_ack", "itr", "bank_statement", "form26as"}
PRIORITY_WORDS = ("gst", "reg", "certificate", "pan", "kyc", "permanent", "itr", "acknow", "26as", "bank", "statement")
MAX_FILES = 150
MAX_BYTES = 25 * 1024 * 1024


def _priority(p: Path, root: Path) -> int:
    rel = str(p.relative_to(root)).lower()
    return 0 if any(w in rel for w in PRIORITY_WORDS) else 1


def _name_in(names: list[str], text: str) -> bool:
    canon = " " + canonical_name(text) + " "
    core = " " + core_name(text) + " "
    for n in names:
        if n and len(n) >= 4 and (f" {canonical_name(n)} " in canon or (len(core_name(n)) >= 4 and f" {core_name(n)} " in core)):
            return True
    return False


def scan_client_folder(master: ClientMaster, client_id: int, reader: DocumentReader, max_files: int = MAX_FILES,
                       progress=None, auto_accept: bool = True) -> dict:
    """Returns {'accepted': n, 'suggested': n, 'files': n}."""
    out = {"accepted": 0, "suggested": 0, "files": 0}
    c = master.get(client_id)
    if not c or not c["folder_path"] or not Path(c["folder_path"]).exists():
        return out
    root = Path(c["folder_path"])
    clf, ext = DocumentClassifier(), InformationExtractor()
    names = [n for n in (c["legal_name"], c["trade_name"], c["folder_name"]) if n]
    names += [i["value"] for i in master.identifiers(client_id, "ALIAS")]
    try:
        files = [p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED and p.stat().st_size < MAX_BYTES]
    except OSError:
        files = []
    files.sort(key=lambda p: (_priority(p, root), len(p.parts)))
    files = files[:max_files]
    verified_any = False
    for i, p in enumerate(files):
        if progress:
            progress(i + 1, len(files), f"{c['folder_name']}: {p.name}")
        out["files"] += 1
        doc = reader.read(p)
        if not doc.ok:
            continue
        cls = clf.classify(doc.text, p.name)
        if cls.category not in IDENTITY_CATEGORIES:
            continue
        head = doc.text[:2500]
        name_found = _name_in(names, head)
        ev = f"{cls.label} '{p.name}'; client name {'found' if name_found else 'NOT found'} in document"
        found: list[tuple[str, str, str]] = []   # (kind, value, label)
        if cls.category == "gst_registration":
            g = {x for x, _ in find_gstins(head)}
            if len(g) == 1:
                gst = g.pop()
                found += [("GSTIN", gst, ""), ("PAN", pan_from_gstin(gst), "")]
        elif cls.category in ("pan_card", "itr_ack", "itr", "form26as"):
            pans = {x for x, _ in find_pans(head)}
            if len(pans) == 1:
                found.append(("PAN", pans.pop(), ""))
        elif cls.category == "bank_statement":
            info = ext.extract(doc.text, "bank_statement")
            if len(info.account_numbers) == 1:
                found.append(("BANK_ACCOUNT", info.account_numbers[0], info.bank_code or ""))
        for kind, value, label in found:
            if auto_accept and name_found:
                if master.add_identifier(client_id, kind, value, label=label, verified=True,
                                         source=f"auto: {cls.label} ({p.name})", check=False):
                    out["accepted"] += 1
                verified_any = True
            else:
                master.suggest_identifier(client_id, kind, value, label=label, source_file=str(p),
                                          doc_category=cls.category, evidence=ev)
                out["suggested"] += 1
    if verified_any and c["verification_status"] != "Verified":
        master.update(client_id, verification_status="Verified",
                      notes=((c["notes"] or "") + " Auto-verified from own identity documents.").strip())
    master.db.execute("UPDATE clients SET identity_scanned_at=? WHERE id=?", (now_iso(), client_id))
    return out
