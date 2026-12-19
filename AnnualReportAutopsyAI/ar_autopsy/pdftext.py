"""Read an annual report PDF (or NSE's zip of PDFs) and examine the words."""
import io
import re
import zipfile
from pathlib import Path

import pypdfium2 as pdfium

CIN_IN_TEXT = re.compile(r"\b[LU]\d{5}[A-Z]{2}\d{4}(?:PLC|GOI|SGC)\d{6}\b")
MAX_PDF_BYTES = 400 * 1024 * 1024

# (severity, title, pattern). Headings are matched on their own line to avoid boilerplate.
AUDIT_CHECKS = [
    ("high", "Qualified audit opinion", r"(?im)^\s*(?:basis\s+for\s+)?qualified\s+opinion\b"),
    ("high", "Adverse audit opinion", r"(?im)^\s*(?:basis\s+for\s+)?adverse\s+opinion\b"),
    ("high", "Auditor disclaimed an opinion", r"(?im)^\s*(?:basis\s+for\s+)?disclaimer\s+of\s+opinion\b"),
    ("high", "Going-concern uncertainty", r"(?im)^\s*material\s+uncertainty\s+(?:related\s+to|on)\s+going\s+concern"),
    ("medium", "Emphasis of matter", r"(?im)^\s*emphasis\s+of\s+(?:a\s+)?matters?\b"),
    ("high", "Fraud reported by auditor under section 143(12)",
     r"(?i)we\s+have\s+reported\s+(?:a\s+)?fraud[^.]{0,120}143\s*\(12\)"),
    ("medium", "Auditor resigned", r"(?i)resignation\s+of\s+(?:the\s+)?(?:statutory\s+)?auditors?\s+(?:of\s+the\s+company\s+)?(?:with\s+effect|during\s+the\s+year)"),
    ("medium", "Undisputed statutory dues overdue", r"(?i)dues\s+(?:were\s+)?outstanding\s+for\s+(?:a\s+period\s+of\s+)?more\s+than\s+six\s+months\s+from\s+the\s+date\s+they\s+became\s+payable,?\s+(?:are\s+)?as\s+(?:follows|under)"),
    ("high", "Default in repaying lenders", r"(?i)company\s+has\s+defaulted\s+in\s+(?:the\s+)?repayment"),
]
TOPICS = {
    "Key audit matters": r"(?i)key\s+audit\s+matters?",
    "Management discussion": r"(?i)management.{0,3}s?\s+discussion\s+and\s+analysis",
    "Contingent liabilities": r"(?i)contingent\s+liabilit",
    "Related party transactions": r"(?i)related\s+part(?:y|ies)\s+(?:transactions|disclosures)",
    "Risk factors": r"(?i)risks?\s+and\s+concerns|enterprise\s+risk\s+management|key\s+risks",
    "Pledged shares": r"(?i)shares?\s+(?:pledged|encumbered)",
    "Litigation": r"(?i)litigations?\b",
    "Whistle-blower": r"(?i)whistle.?blower",
}


class PDFError(RuntimeError):
    pass


def pdf_bytes(path: Path) -> list[tuple[str, bytes]]:
    path = Path(path)
    head = path.read_bytes()[:4]
    if head == b"%PDF":
        return [(path.name, path.read_bytes())]
    if head[:2] == b"PK":
        out, total = [], 0
        with zipfile.ZipFile(path) as z:  # members are read into memory, never extracted to disk
            for info in z.infolist():
                if info.filename.lower().endswith(".pdf"):
                    total += info.file_size
                    if total > MAX_PDF_BYTES:
                        raise PDFError("Zip contents exceed the safety limit")
                    out.append((Path(info.filename).name, z.read(info)))
        if out:
            return out
    raise PDFError(f"{path.name} is not a PDF or a zip containing PDFs")


def extract_pages(path: Path, progress=lambda msg: None) -> list[str]:
    pages = []
    for name, blob in pdf_bytes(path):
        try:
            doc = pdfium.PdfDocument(io.BytesIO(blob))
        except pdfium.PdfiumError as e:
            raise PDFError(f"Could not open {name}: {e}") from e
        for i in range(len(doc)):
            if i % 50 == 0:
                progress(f"Reading {name}: page {i + 1} of {len(doc)}")
            page = doc[i]
            tp = page.get_textpage()
            pages.append(tp.get_text_bounded().replace("\r", ""))
            tp.close()
            page.close()
        doc.close()
    return pages


def snippet(text: str, start: int, width: int = 280) -> str:
    return " ".join(text[max(0, start - 40): start + width].split())


def examine(pages: list[str]) -> dict:
    chars = sum(len(p) for p in pages)
    out = {"pages": len(pages), "scanned": bool(pages) and chars / len(pages) < 100,
           "cins": [], "audit_findings": [], "topics": {}}
    cins: dict[str, int] = {}
    for p in pages:
        for c in CIN_IN_TEXT.findall(p):
            cins[c] = cins.get(c, 0) + 1
    out["cins"] = sorted(cins, key=cins.get, reverse=True)
    for sev, title, pattern in AUDIT_CHECKS:
        hits = [(n, m) for n, p in enumerate(pages, 1) if (m := re.search(pattern, p))]
        if hits:
            n, m = hits[0]
            out["audit_findings"].append({
                "severity": sev, "title": title, "page": n, "pages": [h[0] for h in hits][:10],
                "excerpt": snippet(pages[n - 1], m.start())})
    for topic, pattern in TOPICS.items():
        counts = [(len(re.findall(pattern, p)), n) for n, p in enumerate(pages, 1)]
        counts = [c for c in counts if c[0]]
        if counts:
            _, best = max(counts, key=lambda c: (c[0], -c[1]))
            m = re.search(pattern, pages[best - 1])
            out["topics"][topic] = {"mentions": sum(c for c, _ in counts), "page": best,
                                    "excerpt": snippet(pages[best - 1], m.start(), 500)}
    return out


def add_to_result(result: dict, text: dict, rescore) -> None:
    result["text"] = text
    for f in text["audit_findings"]:
        result["flags"].append({
            "severity": f["severity"], "title": f["title"], "source": "annual report",
            "detail": f"Found on PDF page {f['page']}. Read that page to confirm the context."})
    cin = result["company"].get("cin")
    if text["cins"] and not cin:
        result["company"]["cin"] = text["cins"][0]
        result["notes"].append("CIN was read from the annual report text.")
    elif cin and text["cins"] and cin not in text["cins"]:
        result["notes"].append(f"WARNING: CIN {cin} was not found in this PDF. Check that the report "
                               "belongs to this company.")
    if text["scanned"]:
        result["notes"].append("The PDF appears to be scanned images; text checks are unreliable.")
    rescore(result)
