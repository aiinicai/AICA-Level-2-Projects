"""Word -> PDF conversion using locally installed MS Word (docx2pdf) or LibreOffice. Fully offline."""
import shutil
import subprocess
import tempfile
from pathlib import Path


def docx_to_pdf(docx_bytes, cfg):
    """Returns (pdf_bytes, method) or raises RuntimeError with a clear message."""
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "statements.docx"
        out = Path(tmp) / "statements.pdf"
        src.write_bytes(docx_bytes)
        errors = []
        try:
            from docx2pdf import convert  # Windows/Mac with Microsoft Word installed
            convert(str(src), str(out))
            if out.exists():
                return out.read_bytes(), "Microsoft Word"
        except Exception as e:  # noqa: BLE001
            errors.append(f"Microsoft Word: {e}")
        cands = [c for c in cfg["settings"]["soffice_candidates"] if Path(c).exists()]
        which = shutil.which("soffice") or shutil.which("libreoffice")
        if which:
            cands.append(which)
        for exe in cands:
            try:
                subprocess.run([exe, "--headless", "--convert-to", "pdf", "--outdir", tmp, str(src)],
                               check=True, capture_output=True, timeout=180)
                if out.exists():
                    return out.read_bytes(), "LibreOffice"
            except Exception as e:  # noqa: BLE001
                errors.append(f"LibreOffice: {e}")
        raise RuntimeError("Word-to-PDF needs Microsoft Word or LibreOffice installed. Use 'PDF (direct)' instead. " + " | ".join(errors))
