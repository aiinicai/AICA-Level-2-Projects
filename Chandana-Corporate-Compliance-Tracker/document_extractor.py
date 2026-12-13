"""
document_extractor.py - Reads text out of PDF and DOCX files.

Output format (same for both file types):
{
  "file_name": "...",
  "file_type": "pdf" or "docx",
  "units": [ {"label": "Page 1", "text": "..."}, ... ],
  "total_chars": 12345,
  "warnings": [ ... ]
}
"label" is the source reference (page number for PDF, section for DOCX)
that we later attach to every extracted field.
"""
from pathlib import Path

import pymupdf  # PyMuPDF (current import name; replaces the old "fitz")
from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph


def extract_pdf(path: Path) -> dict:
    units, warnings = [], []
    with pymupdf.open(path) as pdf:
        for number, page in enumerate(pdf, start=1):
            text = page.get_text("text").strip()
            if not text:
                warnings.append(f"Page {number} has no extractable text (may be a scanned image).")
            units.append({"label": f"Page {number}", "text": text})
    return {"units": units, "warnings": warnings}


def _table_to_text(table: Table) -> str:
    """Turn a Word table into lines with ' | ' between cells."""
    lines = []
    for row in table.rows:
        cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
        lines.append(" | ".join(cells))
    return "\n".join(lines)


def extract_docx(path: Path) -> dict:
    """Reads paragraphs and tables in document order.
    Word files have no fixed pages, so we start a new section at each Heading."""
    document = Document(path)
    units, warnings = [], []
    current_label, current_lines = "Section 1 (start of document)", []

    def close_section():
        text = "\n".join(current_lines).strip()
        if text:
            units.append({"label": current_label, "text": text})

    for child in document.element.body.iterchildren():
        if child.tag.endswith("}p"):
            paragraph = Paragraph(child, document)
            text = paragraph.text.strip()
            if not text:
                continue
            if paragraph.style is not None and paragraph.style.name.startswith("Heading"):
                close_section()
                current_label = f"Section: {text[:60]}"
                current_lines = [text]
            else:
                current_lines.append(text)
        elif child.tag.endswith("}tbl"):
            current_lines.append(_table_to_text(Table(child, document)))
    close_section()

    if not units:
        warnings.append("No text found in the Word document.")
    return {"units": units, "warnings": warnings}


def extract_text(path) -> dict:
    """Main function: picks the right reader and never crashes the app."""
    path = Path(path)
    ext = path.suffix.lower()
    result = {"file_name": path.name, "file_type": ext.lstrip("."),
              "units": [], "total_chars": 0, "warnings": []}
    if not path.exists():
        result["warnings"].append(f"File not found: {path}")
        return result
    try:
        if ext == ".pdf":
            result.update(extract_pdf(path))
        elif ext == ".docx":
            result.update(extract_docx(path))
        else:
            result["warnings"].append(f"Unsupported file type: {ext}")
    except Exception as error:  # corrupt, password-protected, etc.
        result["warnings"].append(f"Could not read the file: {type(error).__name__}")
    result["total_chars"] = sum(len(u["text"]) for u in result["units"])
    if result["units"] and result["total_chars"] < 200:
        result["warnings"].append("Very little text found. The file may be scanned and need OCR.")
    return result