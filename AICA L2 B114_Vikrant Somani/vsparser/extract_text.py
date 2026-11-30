"""Text extraction: native PDF text layer first, OCR (Tesseract) only when needed."""
import os
import re
import shutil

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
_WIN_TESS = [r"C:\Program Files\Tesseract-OCR\tesseract.exe",
             r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"]


def find_tesseract(configured=""):
    if configured and os.path.exists(configured):
        return configured
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for c in (os.path.join(here, "Tesseract-OCR", "tesseract.exe"), os.path.join(here, "tesseract", "tesseract.exe")):
        if os.path.exists(c):                      # portable copy shipped next to the tool
            os.environ.setdefault("TESSDATA_PREFIX", os.path.join(os.path.dirname(c), "tessdata"))
            return c
    p = shutil.which("tesseract")
    if p:
        return p
    for c in _WIN_TESS:
        if os.path.exists(c):
            return c
    return ""


def remove_table_lines(g):
    """Whiten long horizontal / vertical rules (table borders): OCR otherwise skips rows that sit inside ruled boxes."""
    try:
        import cv2
        import numpy as np
    except Exception:
        return g
    a = np.array(g)
    bw = cv2.threshold(a, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    n = max(40, a.shape[1] // 30)
    hor = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (n, 1)))
    ver = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, n)))
    mask = cv2.dilate(cv2.bitwise_or(hor, ver), np.ones((3, 3), np.uint8))
    a[mask > 0] = 255
    from PIL import Image
    return Image.fromarray(a)


def ocr_image(img, tess_cmd="", psm=6, width=1600):
    import pytesseract
    cmd = find_tesseract(tess_cmd)
    if not cmd:
        raise RuntimeError("Tesseract OCR is not installed (needed only for scanned files)")
    pytesseract.pytesseract.tesseract_cmd = cmd
    from PIL import ImageOps
    g = remove_table_lines(ImageOps.autocontrast(img.convert("L")))
    if g.width < width:
        k = width / g.width
        g = g.resize((int(g.width * k), int(g.height * k)))
    return pytesseract.image_to_string(g, config=f"--psm {psm}")


def ocr_words(img, tess_cmd=""):
    """Every OCR'd word with its position (for rebuilding tables on scans)."""
    import pytesseract
    cmd = find_tesseract(tess_cmd)
    if not cmd:
        return []
    pytesseract.pytesseract.tesseract_cmd = cmd
    from PIL import ImageOps
    g = remove_table_lines(ImageOps.autocontrast(img.convert("L")))
    d = pytesseract.image_to_data(g, config="--psm 6", output_type=pytesseract.Output.DICT)
    out = []
    for i, t in enumerate(d["text"]):
        if t and t.strip() and float(d["conf"][i]) >= 0:
            out.append({"text": t, "left": d["left"][i], "top": d["top"][i], "width": d["width"][i], "height": d["height"][i]})
    return out


def ocr_variants(img, tess_cmd=""):
    """Scans are read more than once with different page-segmentation modes / sizes: OCR makes different mistakes each time,
    so the key fields can later be settled by majority vote."""
    outs = [ocr_image(img, tess_cmd, 6)]
    for psm, w in ((4, 0), (6, 3400)):
        try:
            outs.append(ocr_image(img, tess_cmd, psm, w or 1600))
        except Exception:
            pass
    return outs


def open_pdf(path, passwords=()):
    import pdfplumber
    last = None
    for pw in [None] + [p for p in passwords if p]:
        try:
            return pdfplumber.open(path, password=pw) if pw else pdfplumber.open(path)
        except Exception as e:  # wrong/missing password
            last = e
    raise RuntimeError(f"Cannot open PDF (password protected?): {last}")


def render_pages(path, max_pages=2, resolution=200, passwords=()):
    """List of PIL images for a pdf/image (used for QR, OCR and the on-screen viewer)."""
    from PIL import Image
    ext = os.path.splitext(path)[1].lower()
    if ext in IMAGE_EXT:
        return [Image.open(path).convert("RGB")]
    out = []
    with open_pdf(path, passwords) as pdf:
        for p in pdf.pages[:max_pages]:
            out.append(p.to_image(resolution=resolution).original.convert("RGB"))
    return out


_COPY_RX = re.compile(r"\b(original|duplicate|triplicate|quadruplicate|customer|transporter|transport|extra|office|supplier|"
                      r"recipient|buyer|consignee|accounts?)\s*(?:copy|for\s+(?:recipient|transporter|supplier|buyer|consignee|"
                      r"office|accounts?))\b|\b(?:original|duplicate|triplicate)\s+for\s+\w+", re.I)


def first_copy_pages(pages):
    """Many invoices are printed as several copies (Customer / Transporter / Extra, or Original / Duplicate / Triplicate).
    Returns the indexes of the pages that belong to the first copy, so figures are not counted three times."""
    labels, cur = [], None
    for t in pages:
        m = _COPY_RX.search((t or "")[:700])
        if m:
            cur = re.sub(r"\s+", " ", m.group(0).lower())
        labels.append(cur)
    distinct = [l for l in dict.fromkeys(labels) if l]
    if len(distinct) < 2:
        return list(range(len(pages))), 0
    keep = [i for i, l in enumerate(labels) if l == distinct[0] or l is None]
    return keep, len(distinct) - 1


_KEYS = re.compile(r"invoice|gstin|total|date|taxable|hsn|igst|cgst|sgst|amount|qty|rate|bill|state", re.I)


def text_quality(t):
    """Rough score of how readable a text layer is: real invoice words, GSTINs and amounts score high, junk scores low."""
    t = t or ""
    words = re.findall(r"[A-Za-z]{3,}", t)
    if not words:
        return 0.0
    common = sum(1 for w in words if _KEYS.fullmatch(w) or w.lower() in _COMMON)
    keys = len(_KEYS.findall(t))
    gst = len(re.findall(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]Z[0-9A-Z]\b", t))
    amts = len(re.findall(r"\b\d{1,3}(?:,\d{2,3})*\.\d{2}\b", t))
    return keys * 2 + common + gst * 5 + amts + 0.0


_COMMON = set("the and for limited private india road state code name date number order value goods tax payable "
              "customer details supplier address place supply invoice bill ship consignee recipient pvt ltd".split())


def page_is_scan(page):
    """True when one picture covers most of the page (a scanned sheet, whatever junk text layer sits on top)."""
    area = float(page.width * page.height) or 1.0
    for im in page.images:
        w = (im.get("x1", 0) - im.get("x0", 0))
        h = (im.get("bottom", 0) - im.get("top", 0))
        if w * h / area > 0.6:
            return True
    return False


def extract_document(path, tess_cmd="", passwords=()):
    """-> {text, pages, tables, method, warnings}. Tables only come from digital PDFs."""
    ext = os.path.splitext(path)[1].lower()
    res = {"text": "", "pages": [], "tables": [], "method": "text", "warnings": []}
    if ext in IMAGE_EXT:
        from PIL import Image
        try:
            t = ocr_image(Image.open(path), tess_cmd)
            res.update(text=t, pages=[t], method="ocr")
        except Exception as e:
            res["warnings"].append(str(e))
        return res
    if ext != ".pdf":
        res["warnings"].append(f"Unsupported file type {ext}")
        return res
    ocr_pages = 0
    imgs = {}
    with open_pdf(path, passwords) as pdf:
        for i, page in enumerate(pdf.pages):
            t = page.extract_text(x_tolerance=2, y_tolerance=3) or ""
            scan = page_is_scan(page)
            if scan and len(t.strip()) >= 40:
                # scanned sheet with a poor built-in text layer: OCR it and keep whichever reads better
                try:
                    img = page.to_image(resolution=300).original
                    o = ocr_image(img, tess_cmd)
                    if text_quality(o) >= text_quality(t) * 0.8:
                        t = o
                        ocr_pages += 1
                        res["pages"].append(t)
                        imgs[i] = img
                        continue
                except Exception as e:
                    res["warnings"].append(f"Page {i + 1} looks scanned and its built-in text is poor; OCR unavailable ({e})")
            if len(t.strip()) < 40:
                try:
                    img = page.to_image(resolution=300).original
                    t = ocr_image(img, tess_cmd)
                    imgs[i] = img
                    ocr_pages += 1
                except Exception as e:
                    res["warnings"].append(f"Page {i + 1}: no text layer and OCR unavailable ({e})")
            else:
                try:
                    for tb in page.extract_tables():
                        rows = [[(c or "").replace("\n", " ").strip() for c in r] for r in tb if r]
                        if rows:
                            res["tables"].append({"page": i + 1, "rows": rows})
                except Exception:
                    pass
            res["pages"].append(t)
    keep, extra = first_copy_pages(res["pages"])
    if extra:
        res["pages"] = [res["pages"][i] for i in keep]
        ks = {i + 1 for i in keep}
        res["tables"] = [t for t in res["tables"] if t["page"] in ks]
        res["warnings"].append(f"This file holds {extra + 1} copies of the invoice (e.g. customer / transporter); only the first copy was read.")
    res["text"] = "\n".join(res["pages"])
    if imgs and not extra:
        pages_now = list(res["pages"])
        order = sorted(imgs)

        def variants_fn():
            """Second and third OCR readings (different segmentation / size) of the scanned pages, used for a majority vote."""
            outs = []
            for psm, w in ((4, 1600), (6, 3400)):
                parts = []
                for k, txt in enumerate(pages_now):
                    if k in imgs:
                        try:
                            parts.append(ocr_image(imgs[k], tess_cmd, psm, w))
                        except Exception:
                            parts.append(txt)
                    else:
                        parts.append(txt)
                outs.append("\n".join(parts))
            return outs
        res["variants_fn"] = variants_fn

        def tables_fn():
            """Item table rebuilt from word positions on the scanned pages."""
            from .ocr_table import table_from_words
            out = []
            for k in sorted(imgs):
                try:
                    tb = table_from_words(ocr_words(imgs[k], tess_cmd), k + 1)
                    if tb:
                        out.append(tb)
                except Exception:
                    pass
            return out
        res["tables_fn"] = tables_fn

        def tables_alt_fn():
            """Same table, rows split at the line holding the amounts (for layouts that print the HSN on a second line)."""
            from .ocr_table import table_from_words
            out = []
            for k in sorted(imgs):
                try:
                    tb = table_from_words(ocr_words(imgs[k], tess_cmd), k + 1, by="amounts")
                    if tb:
                        out.append(tb)
                except Exception:
                    pass
            return out
        res["tables_alt_fn"] = tables_alt_fn
    if ocr_pages:
        res["method"] = "ocr" if ocr_pages == len(res["pages"]) else "mixed"
    return res


def page_count(path, passwords=()):
    if os.path.splitext(path)[1].lower() in IMAGE_EXT:
        return 1
    if os.path.splitext(path)[1].lower() != ".pdf":
        return 0
    with open_pdf(path, passwords) as pdf:
        return len(pdf.pages)


def render_page(path, n, resolution=90, passwords=()):
    """One page as a PIL image for the on-screen viewer (n is 0-based)."""
    from PIL import Image
    if os.path.splitext(path)[1].lower() in IMAGE_EXT:
        return Image.open(path).convert("RGB")
    with open_pdf(path, passwords) as pdf:
        return pdf.pages[n].to_image(resolution=resolution).original.convert("RGB")
