"""Content + metadata extraction. `extract_file` is a pure, process-safe function."""
from __future__ import annotations
import os, re, zlib, hashlib, datetime, email, email.policy, mailbox
from pathlib import Path
from . import security


def _norm_text(t: str) -> str:
    return re.sub(r"\s+", " ", t.lower()).strip()


def _simhash(text: str, bits: int = 64) -> str | None:
    toks = re.findall(r"[a-z0-9]{2,}", text.lower())[:6000]
    if len(toks) < 20:
        return None
    v = [0] * bits
    for t in toks:
        h = int.from_bytes(hashlib.blake2b(t.encode(), digest_size=8).digest(), "big")
        for i in range(bits):
            v[i] += 1 if (h >> i) & 1 else -1
    out = 0
    for i in range(bits):
        if v[i] > 0:
            out |= 1 << i
    return f"{out:016x}"


def _iso(ts: str | None) -> str | None:
    return ts


def _pdf(path, cfg, res):
    import pymupdf as fitz
    scan = cfg["scan"]
    try:
        doc = fitz.open(path)
    except Exception as e:  # noqa: BLE001
        res["error"] = f"pdf_open:{e}"
        return
    try:
        if doc.needs_pass or doc.is_encrypted and doc.needs_pass:
            res["pwd"] = True
            res["flags"].append("password_protected")
            return
        md = doc.metadata or {}
        res["meta"].update({k: v for k, v in {"author": md.get("author"), "creator": md.get("creator"),
                            "producer": md.get("producer"), "title": md.get("title"),
                            "created": md.get("creationDate"), "modified": md.get("modDate")}.items() if v})
        res["pages"] = doc.page_count
        parts = []
        for i, page in enumerate(doc):
            if i >= scan["pdf_text_pages"]:
                break
            parts.append(page.get_text("text"))
        text = "\n".join(parts)
        if len(text.strip()) < cfg["ocr"]["scanned_pdf_min_chars"]:
            try:  # fallback: pdfplumber handles some PDFs PyMuPDF reads as empty
                import pdfplumber
                with pdfplumber.open(path) as pl:
                    text = "\n".join((p.extract_text() or "") for p in pl.pages[:scan["pdf_text_pages"]])
            except Exception:
                pass
        if len(text.strip()) < cfg["ocr"]["scanned_pdf_min_chars"]:
            res["is_scanned"] = 1
            if cfg["ocr"]["enabled"]:
                from PIL import Image
                from . import ocr
                import io
                confs, texts = [], []
                for i, page in enumerate(doc):
                    if i >= cfg["ocr"]["max_pages"]:
                        break
                    pix = page.get_pixmap(dpi=cfg["ocr"]["dpi"])
                    img = Image.open(io.BytesIO(pix.tobytes("png")))
                    t, c, err = ocr.ocr_image(img, cfg["ocr"])
                    if err:
                        res["flags"].append(err.split(":")[0])
                        break
                    texts.append(t)
                    confs.append(c)
                if confs:
                    res["ocr_conf"] = sum(confs) / len(confs)
                text = "\n".join(texts)
        res["text"] = text
    finally:
        doc.close()


def _image(path, cfg, res):
    from PIL import Image
    import imagehash
    Image.MAX_IMAGE_PIXELS = 300_000_000
    try:
        with Image.open(path) as img:
            img.load()
            res["meta"]["dimensions"] = f"{img.width}x{img.height}"
            try:
                exif = img.getexif()
                if exif:
                    for tag, name in ((306, "exif_datetime"), (271, "camera_make"), (272, "camera_model")):
                        if exif.get(tag):
                            res["meta"][name] = str(exif.get(tag))
            except Exception:
                pass
            res["phash"] = str(imagehash.phash(img.convert("RGB")))
            if cfg["ocr"]["enabled"]:
                from . import ocr
                t, c, err = ocr.ocr_image(img.convert("RGB"), cfg["ocr"])
                res["is_scanned"] = 1
                if err:
                    res["flags"].append(err.split(":")[0])
                else:
                    res["text"], res["ocr_conf"] = t, c
    except Exception as e:  # noqa: BLE001
        res["error"] = f"image:{e}"


def _docx(path, cfg, res):
    import docx
    d = docx.Document(path)
    cp = d.core_properties
    res["meta"].update({k: v for k, v in {"author": cp.author, "last_modified_by": cp.last_modified_by,
                        "title": cp.title, "subject": cp.subject,
                        "created": str(cp.created) if cp.created else None,
                        "modified": str(cp.modified) if cp.modified else None}.items() if v})
    parts = [p.text for p in d.paragraphs]
    for t in d.tables[:20]:
        for row in t.rows[:200]:
            parts.append(" | ".join(c.text for c in row.cells))
    res["text"] = "\n".join(parts)


def _xlsx(path, cfg, res):
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        p = wb.properties
        res["meta"].update({k: v for k, v in {"author": p.creator, "last_modified_by": p.lastModifiedBy,
                            "title": p.title, "created": str(p.created) if p.created else None,
                            "modified": str(p.modified) if p.modified else None}.items() if v})
        res["meta"]["sheets"] = wb.sheetnames[:30]
        parts, budget = [], 20000
        for ws in wb.worksheets[:15]:
            parts.append(f"[{ws.title}]")
            for row in ws.iter_rows(values_only=True, max_row=1500):
                for v in row:
                    if v is not None and v != "":
                        parts.append(str(v))
                        budget -= 1
                if budget <= 0:
                    break
            if budget <= 0:
                break
        res["text"] = " ".join(parts)
    finally:
        wb.close()


def _eml(path, cfg, res):
    with open(path, "rb") as f:
        m = email.message_from_binary_file(f, policy=email.policy.default)
    res["meta"].update({"email_from": str(m.get("From", "")), "email_to": str(m.get("To", "")),
                        "email_subject": str(m.get("Subject", "")), "email_date": str(m.get("Date", ""))})
    body = m.get_body(preferencelist=("plain", "html"))
    text = body.get_content() if body else ""
    res["text"] = f"{res['meta']['email_subject']}\n{text}"


def _mbox(path, cfg, res):
    mb = mailbox.mbox(path)
    msgs = []
    for i, m in enumerate(mb):
        if i == 0:
            res["meta"].update({"email_from": str(m.get("From", "")), "email_to": str(m.get("To", "")),
                                "email_subject": str(m.get("Subject", "")), "email_date": str(m.get("Date", ""))})
        if i < 20:
            msgs.append(str(m.get("Subject", "")))
    res["meta"]["email_count"] = len(mb)
    res["text"] = "\n".join(msgs)


def _txt(path, cfg, res):
    with open(path, "rb") as f:
        res["text"] = f.read(200_000).decode("utf-8", errors="ignore")


_HANDLERS = {".pdf": _pdf, ".docx": _docx, ".xlsx": _xlsx, ".xlsm": _xlsx, ".eml": _eml, ".mbox": _mbox,
             ".txt": _txt, ".csv": _txt, ".jpg": _image, ".jpeg": _image, ".png": _image, ".bmp": _image,
             ".tif": _image, ".tiff": _image, ".webp": _image}


def extract_file(path: str, cfg: dict, extract_content: bool = True) -> dict:
    """Never raises. Returns dict(text, text_hash, simhash, phash, meta, flags, pwd, is_scanned, ocr_conf, error)."""
    name = os.path.basename(path)
    ext = os.path.splitext(name)[1].lower()
    res = {"text": "", "text_hash": None, "simhash": None, "phash": None, "meta": {}, "flags": [],
           "pwd": 0, "is_scanned": 0, "ocr_conf": None, "error": None, "pages": 0}
    try:
        st = os.stat(path)
        res["meta"]["fs_created"] = datetime.datetime.fromtimestamp(st.st_ctime).isoformat(timespec="seconds")
        res["meta"]["fs_modified"] = datetime.datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds")
        res["flags"] = security.flags_for(path, name, ext, cfg)
        if "password_protected" in res["flags"]:
            res["pwd"] = 1
        h = _HANDLERS.get(ext)
        too_big = st.st_size > cfg["scan"]["max_extract_mb"] * 1024 * 1024
        if h and extract_content and not too_big and not res["pwd"]:
            h(path, cfg, res)
        if res["flags"] and "password_protected" in res["flags"]:
            res["pwd"] = 1
        text = (res["text"] or "")[: cfg["scan"]["text_chars"]]
        res["text"] = text
        norm = _norm_text(text)
        if len(norm) >= cfg["duplicates"]["min_text_len"]:
            res["text_hash"] = hashlib.sha1(norm.encode("utf-8", "ignore")).hexdigest()
            res["simhash"] = _simhash(norm)
    except Exception as e:  # noqa: BLE001
        res["error"] = f"{type(e).__name__}: {e}"
    return res
