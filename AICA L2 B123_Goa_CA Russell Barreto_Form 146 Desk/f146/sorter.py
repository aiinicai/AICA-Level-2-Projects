"""
sorter.py - file the downloaded Form 146, Form 145 and UDIN PDFs into one folder per remittance.

Document types read from the PDF text (Dec 2026 portal layouts):
  146 / 145       the filed form ("Form No. 146", "Form No. 145")
  146 ARN / 145 ARN  the portal's "Acknowledgement Receipt" ("Form No. : Form 146" / "Form 145 [Part C]")
  UDIN            the ICAI UDIN page ("MRN/Name", "Date of Signing of Document")

Files are handled in this order, so each step can use what the earlier ones learnt:
  1. Form 146 and 146 ARN   by the form's 146 ack; else remitter PAN + remittee name + foreign amount.
                            A filed 146 also gives the UDIN.
  2. Form 145 (filed)       by the 146 ack it quotes; its own ack is learnt as the form's 145 ack.
  3. Form 145 ARN           by the 145 ack; else the remitter PAN, only if exactly one form of that
                            client is still without a 145 ack (otherwise left for the user).
  4. UDIN                   by UDIN; else remitter PAN + TDS in Rs + net foreign amount.
Renamed "Form 146 - <ack>.pdf", "Form 146 ARN - <ack>.pdf", "Form 145 - <ack>.pdf",
"Form 145 ARN - <ack>.pdf", "UDIN - <udin>.pdf". Nothing is deleted: an unmatched file stays put.
Each result carries "learned" (form145_ack / udin) for the caller to save on the form.
"""
import os
import re
import shutil

from pypdf import PdfReader

ACK = re.compile(r"\b\d{15}\b")
UDIN = re.compile(r"\b\d{8}[A-Z]{6}\d{4}\b")
ORDER = {"146": 0, "146 ARN": 1, "145": 2, "145 ARN": 3, "UDIN": 4}   # v5.1: a filed 146 before its ARN


def pdf_text(path, pages=6):
    try:
        r = PdfReader(path)
        return "\n".join((p.extract_text() or "") for p in r.pages[:pages])
    except Exception:  # noqa: BLE001 - unreadable or encrypted PDF
        return ""


def kind_of(text):
    t = text.upper()
    form_no = re.search(r"FORM\s*NO\.?\s*:?\s*(?:FORM\s*)?(14[56])\b", t)
    if "MRN/NAME" in t or "DATE OF SIGNING OF DOCUMENT" in t or (
            "UNIQUE DOCUMENT IDENTIFICATION NUMBER" in t and not form_no):
        return "UDIN"
    if not form_no:
        if "15CA" in t:
            return "145"
        if "15CB" in t:
            return "146"
        return None
    k = form_no.group(1)
    # A filed 145 quotes the "Form 146 Acknowledgement Receipt Number", so look for the receipt's own heading.
    receipt = re.search(r"ACKNOWLEDGEMENT\s+RECEIPT\s+OF\s+INCOME\s+TAX\s+FORMS", t) or (
        "ACKNOWLEDGEMENT RECEIPT" in t and "ACKNOWLEDGEMENT RECEIPT NUMBER" not in t)
    return f"{k} ARN" if receipt else k


def _norm(s):
    return re.sub(r"[^A-Z0-9]", "", str(s or "").upper())


def _amts(v):
    try:
        x = float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return []
    s = {f"{x:,.2f}", f"{x:.2f}", f"{x:g}", f"{x:,.0f}", f"{x:.0f}", f"{x:.1f}"}
    if x == int(x):  # Indian grouping, e.g. 1,14,611
        n = str(int(x))
        if len(n) > 3:
            head, tail = n[:-3], n[-3:]
            head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
            s.add(f"{head},{tail}")
    return [a for a in s if a]


def _has_amt(text, v):
    return any(re.search(r"(?<![\d,.])" + re.escape(a) + r"(?![\d])", text) for a in _amts(v))


def _own_ack(text, exclude=None):
    m = re.search(r"Acknowledgement Number\s*-?\s*(\d{15})", text)
    if m and m.group(1) != exclude:
        return m.group(1)
    for a in ACK.findall(text):
        if a != exclude:
            return a
    return None


def match(kind, text, forms):
    """Return (form, how) or (None, reason). forms: dicts with id, ack_no, form145_ack, udin, client_pan,
    remittee_name, amount_foreign, tds_amount, net_foreign, folder."""
    flat = _norm(text)
    if kind in ("146", "146 ARN", "145"):
        for f in forms:
            if f.get("ack_no") and _norm(f["ack_no"]) in flat:
                return f, "146 ack"
    if kind in ("146", "146 ARN"):
        for f in forms:
            if (f.get("client_pan") and _norm(f["client_pan"]) in flat and f.get("remittee_name")
                    and _norm(f["remittee_name"]) in flat and _has_amt(text, f.get("amount_foreign"))):
                return f, "PAN + remittee + amount"
        return None, "no form with this 146 ack"
    if kind == "145":
        return None, "the 146 ack it quotes is not on any form"
    if kind == "145 ARN":
        own = _own_ack(text)
        for f in forms:
            if own and f.get("form145_ack") == own:
                return f, "145 ack"
        cands = [f for f in forms if f.get("client_pan") and _norm(f["client_pan"]) in flat
                 and f.get("ack_no") and not f.get("form145_ack")]
        if len(cands) == 1:
            return cands[0], "PAN (only open form of this client)"
        return None, ("several forms of this client await a 145 ack: download the filed 145 too"
                      if cands else "no form of this client awaits a 145")
    if kind == "UDIN":
        for f in forms:
            if f.get("udin") and _norm(f["udin"]) in flat:
                return f, "UDIN"
        for f in forms:
            if (f.get("client_pan") and _norm(f["client_pan"]) in flat and _has_amt(text, f.get("tds_amount"))
                    and _has_amt(text, f.get("net_foreign"))):
                return f, "PAN + TDS + net amount"
        return None, "no form with this UDIN"
    return None, "not a Form 145/146/UDIN document"


def match_uploaded(kind, text, forms):
    """v5.1, Filing box 2: a filed Form 146 or its ARN among the uploaded forms, with no batch to pick.
    By the 146 ack when the form knows it; a filed 146 whose ack is not known yet by client PAN + remittee + amount
    (its ack is then read from the PDF). An ARN only by the ack. Returns (form, how) or (None, why refused)."""
    flat = _norm(text)
    by_ack = [f for f in forms if f.get("ack_no") and _norm(f["ack_no"]) in flat]
    if len(by_ack) == 1:
        return by_ack[0], "146 ack"
    if len(by_ack) > 1:
        return None, "ambiguous: its 146 ack fits forms " + ", ".join(f"#{f['id']}" for f in by_ack)
    if kind == "146 ARN":
        return None, ("no uploaded form has the 146 acknowledgement on this ARN yet. Drop its filed Form 146 first "
                      "(or both together)")
    cands = [f for f in forms if not f.get("ack_no") and f.get("client_pan") and _norm(f["client_pan"]) in flat
             and f.get("remittee_name") and _norm(f["remittee_name"]) in flat and _has_amt(text, f.get("amount_foreign"))]
    if len(cands) == 1:
        return cands[0], "PAN + remittee + amount"
    if len(cands) > 1:
        return None, ("ambiguous: it fits forms " + ", ".join(f"#{f['id']}" for f in cands)
                      + " (same client, remittee and amount). Open the right form and note its 146 ack first")
    return None, ("no uploaded form matches: none has this 146 ack, and none still waiting has this client PAN, "
                  "remittee and amount")


def target_name(kind, text, src, form=None):
    if kind == "UDIN":
        m = UDIN.search(text.upper())
        return f"UDIN - {m.group(0)}.pdf" if m else f"UDIN - {os.path.basename(src)}"
    if kind:
        own = _own_ack(text, exclude=(form or {}).get("ack_no") if kind.startswith("145") else None)
        return f"Form {kind} - {own}.pdf" if own else f"Form {kind} - {os.path.basename(src)}"
    return os.path.basename(src)


def sort_folder(src_dir, root, forms, dry_run=False):
    """Move matching PDFs from src_dir into root/<form folder>/. Returns a list of result dicts."""
    paths = [os.path.join(src_dir, n) for n in sorted(os.listdir(src_dir))]
    return sort_files(paths, root, forms, dry_run=dry_run, move=True)


def sort_files(paths, root, forms, dry_run=False, move=True):
    """v2: file the given PDFs (e.g. dropped by the user). move=False copies, leaving the user's file in place."""
    forms = [dict(f) for f in forms]
    items = []
    for src in paths:
        name = os.path.basename(src)
        if os.path.isfile(src) and name.lower().endswith(".pdf"):
            text = pdf_text(src)
            items.append((name, src, text, kind_of(text)))
    items.sort(key=lambda i: (ORDER.get(i[3], 9), i[0]))
    results = []
    for name, src, text, kind in items:
        f, how = match(kind, text, forms) if kind else (None, "unknown document")
        if not f:
            results.append({"file": name, "kind": kind, "form_id": None, "moved_to": None, "how": how, "learned": {}})
            continue
        learned = {}
        if kind in ("146", "146 ARN") and not f.get("ack_no"):     # v2: 146 ack read from a manual download
            own = _own_ack(text)
            if own:
                learned["ack_no"] = f["ack_no"] = own
        if kind == "146" and not f.get("udin"):
            m = UDIN.search(text.upper())
            if m:
                learned["udin"] = f["udin"] = m.group(0)
        if kind in ("145", "145 ARN") and not f.get("form145_ack"):
            own = _own_ack(text, exclude=f.get("ack_no"))
            if own:
                learned["form145_ack"] = f["form145_ack"] = own
        dest_dir = os.path.join(root, f["folder"])
        dest = os.path.join(dest_dir, target_name(kind, text, src, f))
        base, ext = os.path.splitext(dest)
        if os.path.exists(dest) and os.path.getsize(dest) == os.path.getsize(src):
            import filecmp
            if filecmp.cmp(src, dest, shallow=False):          # same file filed before: do not copy it twice
                results.append({"file": name, "kind": kind, "form_id": f["id"], "moved_to": dest,
                                "how": how + ", already in the folder", "learned": learned})
                continue
        n = 2
        while os.path.exists(dest):
            dest = f"{base} ({n}){ext}"
            n += 1
        if not dry_run:
            os.makedirs(dest_dir, exist_ok=True)
            (shutil.move if move else shutil.copy2)(src, dest)
        results.append({"file": name, "kind": kind, "form_id": f["id"], "moved_to": dest, "how": how, "learned": learned})
    return results
