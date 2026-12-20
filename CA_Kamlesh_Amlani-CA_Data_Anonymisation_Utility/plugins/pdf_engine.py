"""PDF anonymisation and security engine -- CA Data Anonymisation Utility.

Implements PLUGIN_INTERFACE.md v1.0 (public entry points ``inspect_pdf`` and
``anonymise_pdf``).  Offline only; no GUI, no network, no telemetry, no logging
of document text, no persistence of passwords / originals / mappings.

IMPORTANT: this module does NOT make a document anonymous.  Every successful
run returns ``review_required``; a human must review the output before any
external sharing.  See docs/PDF_ENGINE.md for security limitations.

Libraries: PyMuPDF (redaction, rebuild)  -- AGPL-3.0 / commercial, see docs.
           pdfminer.six (independent second parser for verification) -- MIT.
"""
from __future__ import annotations

import hashlib
import io
import os
import re
import secrets
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

__all__ = [
    "inspect_pdf",
    "anonymise_pdf",
    "PdfEngineError",
    "PdfInputError",
    "PdfPasswordError",
    "PdfDestinationExistsError",
    "ENGINE_VERSION",
    "CONTRACT_VERSION",
]

ENGINE_VERSION = "1.0.0-rc1"
CONTRACT_VERSION = "1.0"

MAX_SOURCE_BYTES = 300 * 1024 * 1024
MIN_FONT_SCALE = 0.6          # replacement text may shrink to 60 % of original size
MIN_RAW_SCAN_KEY_LEN = 6      # shorter keys are verified on the text layer only


# --------------------------------------------------------------------------
# Exceptions -- messages are fixed strings; they never contain document text,
# file names, passwords or mapping values.
# --------------------------------------------------------------------------
class PdfEngineError(Exception):
    """Base class; message is always sanitised."""


class PdfInputError(PdfEngineError):
    pass


class PdfPasswordError(PdfEngineError):
    pass


class PdfDestinationExistsError(PdfEngineError):
    pass


# --------------------------------------------------------------------------
# Lazy third-party imports
# --------------------------------------------------------------------------
def _pymupdf():
    try:
        import pymupdf  # type: ignore
        return pymupdf
    except ImportError:  # pragma: no cover
        try:
            import fitz as pymupdf  # type: ignore  # older PyMuPDF
            return pymupdf
        except ImportError:
            raise PdfEngineError("The PDF library (PyMuPDF) is not installed.") from None


def _pdfminer_extract():
    try:
        from pdfminer.high_level import extract_text  # type: ignore
        return extract_text
    except ImportError:
        return None


def _text_flags(pm) -> int:
    """Extraction flags: no media-box clipping (so off-page text is seen) and
    no ligature preservation (so 'fi' matches a key containing 'fi')."""
    f = pm.TEXTFLAGS_TEXT
    f &= ~pm.TEXT_MEDIABOX_CLIP
    f &= ~pm.TEXT_PRESERVE_LIGATURES
    return f


def _raw_flags(pm) -> int:
    f = pm.TEXTFLAGS_RAWDICT
    f &= ~pm.TEXT_MEDIABOX_CLIP
    f &= ~pm.TEXT_PRESERVE_LIGATURES
    return f


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------
def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _norm_ws_lower(s: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", s).lower().split())


def _norm_nows_lower(s: str) -> str:
    return "".join(unicodedata.normalize("NFKC", s).lower().split())


def _key_tokens(key: str) -> list[str]:
    return key.split()


def _canon_key(key: str) -> str:
    return " ".join(key.split())


_NUMERICISH = re.compile(r"^[\d.,\-+()/ ]+$")


def _is_numeric_like(s: str) -> bool:
    return bool(s) and bool(_NUMERICISH.match(s)) and any(c.isdigit() for c in s)


def _wipe_and_remove(path: Path) -> None:
    """Best-effort overwrite then delete (staging files only)."""
    try:
        size = path.stat().st_size
        with open(path, "r+b") as fh:
            fh.write(b"\x00" * size)
            fh.flush()
            os.fsync(fh.fileno())
    except OSError:
        pass
    try:
        path.unlink()
    except OSError:
        pass


# --------------------------------------------------------------------------
# Source opening
# --------------------------------------------------------------------------
def _read_source(source: Path) -> bytes:
    if not isinstance(source, Path):
        source = Path(source)
    try:
        if not source.is_file():
            raise PdfInputError("The source file was not found.")
        if source.stat().st_size > MAX_SOURCE_BYTES:
            raise PdfInputError("The source file is too large for this engine.")
        data = source.read_bytes()
    except PdfInputError:
        raise
    except OSError:
        raise PdfInputError("The source file could not be read.") from None
    if b"%PDF-" not in data[:1024]:
        raise PdfInputError("The source file is not a PDF.")
    return data


def _open_document(pm, data: bytes, password: str | None):
    try:
        doc = pm.open(stream=data, filetype="pdf")
    except Exception:
        raise PdfInputError("The file could not be opened as a PDF.") from None
    was_encrypted = bool(doc.needs_pass or doc.is_encrypted)
    try:
        if doc.needs_pass:
            if password is None:
                doc.close()
                raise PdfPasswordError("A password is required to open this PDF.")
            if not doc.authenticate(password):
                doc.close()
                raise PdfPasswordError("The password was not accepted.")
        if doc.page_count < 1:
            doc.close()
            raise PdfInputError("The PDF has no pages.")
    except PdfEngineError:
        raise
    except Exception:
        try:
            doc.close()
        except Exception:
            pass
        raise PdfInputError("The file could not be opened as a PDF.") from None
    return doc, was_encrypted


# --------------------------------------------------------------------------
# Object-level scanning (decoded streams + object dictionaries)
# --------------------------------------------------------------------------
_FORBIDDEN_NAMES = [
    "JavaScript", "JS", "OpenAction", "AA", "Launch", "URI", "SubmitForm",
    "ImportData", "EmbeddedFile", "EmbeddedFiles", "Filespec", "AcroForm",
    "XFA", "OCProperties", "OCGs", "Metadata", "Outlines", "StructTreeRoot",
    "Thumb", "PieceInfo", "Names", "Dests", "RichMedia", "Movie", "Sound",
    "GoToR", "GoToE", "Annots", "Collection", "Perms", "Legal", "OutputIntents",
    "Threads", "SpiderInfo", "Requirements", "DSS",
]
_FORBIDDEN_RE = re.compile(
    rb"/(" + b"|".join(n.encode() for n in _FORBIDDEN_NAMES) + rb")(?![A-Za-z0-9_.\-])"
)


def _key_variants(key: str) -> list[bytes]:
    out: set[bytes] = set()
    out.add(key.encode("utf-8"))
    try:
        out.add(key.encode("cp1252"))
    except UnicodeEncodeError:
        pass
    u16 = key.encode("utf-16-be")
    out.add(u16)
    out.add(key.encode("utf-16-le"))
    out.add(b"\xfe\xff" + u16)
    for raw in (u16, b"\xfe\xff" + u16):
        out.add(raw.hex().encode())
        out.add(raw.hex().upper().encode())
    try:
        l1 = key.encode("latin-1")
        out.add(l1.hex().encode())
        out.add(l1.hex().upper().encode())
    except UnicodeEncodeError:
        pass
    # PDF literal strings escape parentheses and backslash
    esc = key.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    if esc != key:
        out.add(esc.encode("utf-8"))
    return [v for v in out if v]


def _raw_scan_eligible(key: str, all_values: list[str]) -> bool:
    k = key.strip()
    if len(k) < MIN_RAW_SCAN_KEY_LEN:
        return False
    if re.fullmatch(r"[\d.\-+ ]+", k):   # pure number-like: collides with coordinates
        return False
    if any(k in v for v in all_values):    # legitimately present inside a replacement
        return False
    return True


def _scan_objects(doc, scan_keys: list[tuple[int, list[bytes]]] | None = None):
    """Walk every object in the file.  Returns (forbidden_names, leaked_key_ids,
    unreadable_streams).  Only structural names and key *indices* are returned,
    never document text."""
    forbidden: set[str] = set()
    leaked: set[int] = set()
    unreadable = 0
    n = doc.xref_length()
    # trailer + objects
    blobs = []
    try:
        blobs.append(doc.pdf_trailer().encode("utf-8", "replace"))
    except Exception:
        pass
    for x in range(1, n):
        try:
            obj = doc.xref_object(x, compressed=False)
        except Exception:
            continue
        ob = obj.encode("utf-8", "replace")
        blobs.append(ob)
        is_image = b"/Subtype /Image" in ob or b"/Subtype/Image" in ob
        if not is_image:
            try:
                if doc.xref_is_stream(x):
                    st = doc.xref_stream(x)
                    if st:
                        blobs.append(st)
            except Exception:
                unreadable += 1
    for blob in blobs:
        for m in _FORBIDDEN_RE.finditer(blob):
            forbidden.add(m.group(1).decode())
        if scan_keys:
            for kid, variants in scan_keys:
                if kid in leaked:
                    continue
                for v in variants:
                    if v in blob:
                        leaked.add(kid)
                        break
    return forbidden, leaked, unreadable


# --------------------------------------------------------------------------
# Analysis (shared by inspect_pdf and anonymise_pdf)
# --------------------------------------------------------------------------
@dataclass
class _Analysis:
    pages: int = 0
    page_text: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    block_reasons: list[str] = field(default_factory=list)
    info: dict[str, int] = field(default_factory=dict)

    def warn(self, msg: str) -> None:
        if msg not in self.warnings:
            self.warnings.append(msg)

    def block(self, code: str, msg: str) -> None:
        if code not in self.block_reasons:
            self.block_reasons.append(code)
        self.warn(f"BLOCKED/{code}: {msg}")


def _page_list(nums: list[int]) -> str:
    nums = sorted(set(nums))
    shown = ", ".join(str(n) for n in nums[:15])
    return shown + (" ..." if len(nums) > 15 else "")


def _analyse(pm, doc, was_encrypted: bool = False) -> _Analysis:
    a = _Analysis(pages=doc.page_count)
    tflags = _text_flags(pm)
    scanned: list[int] = []
    imaged: list[int] = []
    hidden_text = 0
    annot_count = link_count = widget_count = 0
    rotated: list[int] = []
    vertical_or_odd: list[int] = []

    for i in range(doc.page_count):
        page = doc.load_page(i)
        txt = page.get_text("text", flags=tflags)
        a.page_text.append(txt)
        has_text = bool(txt.strip())

        n_img = 0
        try:
            n_img = max(len(page.get_images(full=True)), len(page.get_image_info()))
        except Exception:
            a.block("UNREADABLE_IMAGES", f"page {i + 1}: image inventory failed.")
        if n_img:
            (imaged if has_text else scanned).append(i + 1)
        elif not has_text:
            try:
                if page.get_cdrawings():
                    scanned.append(i + 1)   # graphics but no text layer
            except Exception:
                pass

        if page.rotation:
            rotated.append(i + 1)

        # hidden/suspicious text heuristics
        try:
            d = page.get_text("dict", flags=tflags)
            prect = page.rect
            for b in d["blocks"]:
                if b.get("type") != 0:
                    continue
                for ln in b["lines"]:
                    if abs(ln["dir"][0]) < 0.99 or ln.get("wmode", 0):
                        if abs(ln["dir"][1]) < 0.99 or ln.get("wmode", 0):
                            vertical_or_odd.append(i + 1)
                    for sp in ln["spans"]:
                        if not sp["text"].strip():
                            continue
                        r = pm.Rect(sp["bbox"])
                        if (sp["color"] == 0xFFFFFF or sp["size"] < 1.5
                                or not prect.intersects(r)):
                            hidden_text += 1
        except Exception:
            a.warn("HIDDEN_TEXT_CHECK_FAILED: hidden-text heuristics could not run on some page.")

        try:
            for an in (page.annots() or []):
                annot_count += 1
            link_count += len(page.get_links())
            for _ in (page.widgets() or []):
                widget_count += 1
        except Exception:
            a.warn("ANNOTATION_CHECK_FAILED: annotations/forms could not be fully inventoried.")

    a.info.update(annotations=annot_count, links=link_count, form_fields=widget_count,
                  hidden_text_spans=hidden_text)

    if scanned:
        a.block("SCANNED_OR_IMAGE_ONLY_PAGES",
                f"page(s) {_page_list(scanned)} have no text layer (scanned/graphics only); "
                "OCR/image redaction is not supported.")
    if imaged:
        a.block("EMBEDDED_IMAGES",
                f"page(s) {_page_list(imaged)} contain embedded images that may hold identifiers "
                "invisible to text matching; unsupported.")
    if not any(t.strip() for t in a.page_text) and not scanned:
        a.block("NO_EXTRACTABLE_TEXT", "the document has no extractable text.")
    if vertical_or_odd:
        a.warn(f"NON_HORIZONTAL_TEXT: page(s) {_page_list(vertical_or_odd)} contain text that is not "
               "axis-aligned horizontal/vertical or is vertical-writing; matches there may be "
               "unreplaced and will block the output at verification.")
    if rotated:
        a.warn(f"ROTATED_PAGES: page(s) {_page_list(rotated)} use a page rotation; "
               "output rotation is preserved but layout needs visual review.")
    if hidden_text:
        a.warn(f"HIDDEN_TEXT_SUSPECTED: {hidden_text} text span(s) are white, tiny or outside the page; "
               "they are treated as ordinary text for replacement; review required.")

    # document-level content
    try:
        meta = doc.metadata or {}
        if any(v for k, v in meta.items() if k != "format" and v):
            a.warn("METADATA_PRESENT: document information fields exist (removed on output).")
        if doc.xref_xml_metadata():
            a.warn("XMP_METADATA_PRESENT: XMP metadata exists (removed on output).")
    except Exception:
        a.warn("METADATA_CHECK_FAILED: metadata inventory incomplete.")
    try:
        ne = doc.embfile_count()
        if ne:
            a.warn(f"EMBEDDED_FILES_PRESENT: {ne} attachment(s) (removed on output; not anonymised).")
        a.info["embedded_files"] = ne
    except Exception:
        a.warn("ATTACHMENT_CHECK_FAILED: attachment inventory incomplete.")
    try:
        if doc.is_form_pdf or widget_count:
            a.warn("FORM_FIELDS_PRESENT: interactive form fields exist; they are REMOVED on output, "
                   "so visible form content is lost.")
        if doc.get_sigflags() > 0:
            a.warn("DIGITAL_SIGNATURE_PRESENT: signatures are removed/invalidated on output.")
    except Exception:
        pass
    try:
        if doc.get_ocgs():
            a.block("HIDDEN_LAYERS", "optional-content layers (OCG) are present; hidden layers "
                    "cannot be verified and are unsupported.")
    except Exception:
        a.warn("LAYER_CHECK_FAILED: optional-content check failed.")
    try:
        toc = doc.get_toc()
        if toc:
            a.warn(f"BOOKMARKS_PRESENT: {len(toc)} bookmark(s) (removed on output).")
        a.info["bookmarks"] = len(toc)
    except Exception:
        pass
    if annot_count:
        a.warn(f"ANNOTATIONS_PRESENT: {annot_count} annotation(s)/comment(s) (removed on output).")
    if link_count:
        a.warn(f"LINKS_PRESENT: {link_count} link(s) (removed on output).")

    try:
        forbidden, _, unreadable = _scan_objects(doc)
        extra = sorted(forbidden & {"JavaScript", "JS", "OpenAction", "AA", "Launch",
                                    "SubmitForm", "ImportData", "RichMedia", "XFA"})
        if extra:
            a.warn("ACTIVE_CONTENT_PRESENT: " + ", ".join(extra) + " (removed on output).")
        if unreadable:
            a.warn(f"UNREADABLE_STREAMS: {unreadable} stream(s) could not be decoded for scanning.")
    except Exception:
        a.warn("OBJECT_SCAN_FAILED: structural scan incomplete.")
    try:
        if was_encrypted or doc.is_encrypted:
            a.warn("SOURCE_ENCRYPTED: output is written WITHOUT encryption; apply protection separately.")
    except Exception:
        pass
    return a


# --------------------------------------------------------------------------
# Public: inspect
# --------------------------------------------------------------------------
def inspect_pdf(source: Path, *, password: str | None = None) -> dict:
    """Return {"pages", "text", "warnings", "blocked"}.  ``text`` is sensitive and
    memory-only.  Raises sanitised exceptions for unreadable/password failures."""
    pm = _pymupdf()
    data = _read_source(Path(source))
    doc, was_enc = _open_document(pm, data, password)
    try:
        a = _analyse(pm, doc, was_enc)
        # natural reading order (spatially sorted) for discovery / review of the output
        tflags = _text_flags(pm)
        text = "\n".join(doc.load_page(i).get_text("text", flags=tflags, sort=True)
                         for i in range(doc.page_count))
        return {"pages": a.pages, "text": text, "warnings": list(a.warnings),
                "blocked": bool(a.block_reasons)}
    finally:
        doc.close()


# --------------------------------------------------------------------------
# Matching
# --------------------------------------------------------------------------
@dataclass
class _Matcher:
    regex: re.Pattern
    canon_to_repl: dict[str, str]
    per_key: list[tuple[re.Pattern, str]]      # (pattern, canon) for overlap/ambiguity reporting


def _validate_mapping(replacements) -> dict[str, str]:
    if not isinstance(replacements, dict):
        raise PdfInputError("The replacement mapping must be a dict of str to str.")
    canon: dict[str, str] = {}
    for k, v in replacements.items():
        if not isinstance(k, str) or not isinstance(v, str):
            raise PdfInputError("Replacement keys and values must be strings.")
        ck = _canon_key(k)
        if not ck:
            raise PdfInputError("Replacement keys must not be empty.")
        if ck in canon and canon[ck] != v:
            raise PdfInputError("The replacement mapping has conflicting entries for one key.")
        canon[ck] = v
    return canon


def _build_matcher(canon: dict[str, str]) -> _Matcher | None:
    if not canon:
        return None
    keys = sorted(canon, key=lambda k: (-len(k), k))
    pats = [(r"(?<!\w)" if k[0].isalnum() else "") + r"\s+".join(re.escape(t) for t in k.split(" ")) + (r"(?!\w)" if k[-1].isalnum() else "") if canon[k].startswith("PA_") else r"\s+".join(re.escape(t) for t in k.split(" ")) for k in keys]
    regex = re.compile("|".join(pats))
    per_key = [(re.compile(p), k) for p, k in zip(pats, keys)]
    return _Matcher(regex, canon, per_key)


def _apply_text(matcher: _Matcher | None, text: str, ignore_case: bool = False) -> str:
    """Reference non-cascading substitution on plain text (used for expected-text checks).
    With ``ignore_case`` case-variants of keys are substituted too, so a surviving
    case-variant is detected as residual by _verify."""
    if matcher is None:
        return text
    if not ignore_case:
        return matcher.regex.sub(lambda m: matcher.canon_to_repl[_canon_key(m.group(0))], text)
    lowered = {k.lower(): v for k, v in matcher.canon_to_repl.items()}
    rx = re.compile(matcher.regex.pattern, re.IGNORECASE)

    def sub(m):
        c = _canon_key(m.group(0))
        return matcher.canon_to_repl.get(c, lowered.get(c.lower(), ""))
    return rx.sub(sub, text)


@dataclass
class _Frag:
    rect: object            # pymupdf.Rect, band used for redaction
    full: object            # full bbox of fragment
    line: int


@dataclass
class _PlannedReplacement:
    repl: str
    frags: list[_Frag]
    origin: tuple[float, float]
    size: float
    flags: int
    color: int
    direction: tuple[float, float]
    first_width: float
    right_align: bool


_FONT_TABLE = {
    # (mono, serif, bold, italic) -> base-14 name
}


def _pick_font(flags: int, fontname: str) -> str:
    name = (fontname or "").lower()
    mono = bool(flags & 8) or "courier" in name or "mono" in name
    serif = bool(flags & 4) or "times" in name or "serif" in name
    bold = bool(flags & 16) or "bold" in name
    italic = bool(flags & 2) or "italic" in name or "oblique" in name
    if mono:
        base = {(0, 0): "cour", (1, 0): "cobo", (0, 1): "coit", (1, 1): "cobi"}
    elif serif and "sans" not in name:
        base = {(0, 0): "tiro", (1, 0): "tibo", (0, 1): "tiit", (1, 1): "tibi"}
    else:
        base = {(0, 0): "helv", (1, 0): "hebo", (0, 1): "heit", (1, 1): "hebi"}
    return base[(int(bold), int(italic))]


def _plan_page(pm, page, matcher: _Matcher, counts: Counter, warnings: list[str],
               used_repl: Counter) -> list[_PlannedReplacement]:
    plans: list[_PlannedReplacement] = []
    d = page.get_text("rawdict", flags=_raw_flags(pm))
    for b in d["blocks"]:
        if b.get("type") != 0:
            continue
        entries: list[dict | None] = []   # None => synthetic line joiner
        chars_text: list[str] = []
        for li, ln in enumerate(b["lines"]):
            if li > 0:
                entries.append(None)
                chars_text.append(" ")
            for sp in ln["spans"]:
                for ch in sp["chars"]:
                    c = ch["c"]
                    for sub in c:
                        entries.append({"c": sub, "bbox": ch["bbox"], "origin": ch["origin"],
                                        "line": li, "span": sp, "dir": ln["dir"],
                                        "wmode": ln.get("wmode", 0)})
                        chars_text.append(sub)
        t = "".join(chars_text)
        if not t.strip():
            continue
        chosen: list[tuple[int, int]] = []
        for m in matcher.regex.finditer(t):
            s, e = m.span()
            canon = _canon_key(m.group(0))
            repl = matcher.canon_to_repl[canon]
            chosen.append((s, e))
            # ambiguity: key embedded inside a larger alphanumeric token
            left = t[s - 1] if s > 0 else ""
            right = t[e] if e < len(t) else ""
            if (left.isalnum() and m.group(0)[0].isalnum()) or (right.isalnum() and m.group(0)[-1].isalnum()):
                counts["ambiguous_embedded_in_word"] += 1
            frag_chars: dict[int, list[dict]] = {}
            for idx in range(s, e):
                ent = entries[idx]
                if ent is None:
                    continue
                frag_chars.setdefault(ent["line"], []).append(ent)
            if not frag_chars:
                continue
            first_line = min(frag_chars)
            lead = next((x for x in frag_chars[first_line] if not x["c"].isspace()), frag_chars[first_line][0])
            sp = lead["span"]
            direction = tuple(lead["dir"])
            horizontal = abs(direction[1]) < 1e-3 and abs(abs(direction[0]) - 1) < 1e-3
            vertical = abs(direction[0]) < 1e-3 and abs(abs(direction[1]) - 1) < 1e-3
            if lead["wmode"] or not (horizontal or vertical):
                counts["unsupported_direction_matches"] += 1
                continue   # left in place; verification will block the output
            size = float(sp["size"])
            frags = []
            for li, lst in sorted(frag_chars.items()):
                x0 = min(c["bbox"][0] for c in lst); y0 = min(c["bbox"][1] for c in lst)
                x1 = max(c["bbox"][2] for c in lst); y1 = max(c["bbox"][3] for c in lst)
                full = pm.Rect(x0, y0, x1, y1)
                # shrink: stay clear of neighbouring lines / glyphs (see docs, "redaction band")
                if horizontal:
                    oy = lst[0]["origin"][1]
                    band = pm.Rect(x0 + 0.2, max(y0, oy - 0.7 * size), x1 - 0.2, min(y1, oy + 0.15 * size))
                else:
                    ox = lst[0]["origin"][0]
                    band = pm.Rect(max(x0, ox - 0.7 * size), y0 + 0.2, min(x1, ox + 0.15 * size), y1 - 0.2)
                if band.is_empty:
                    band = full
                frags.append(_Frag(band, full, li))
            last_line = max(frag_chars)
            tail = [entries[k] for k in range(e, len(entries)) if entries[k] is not None and entries[k]["line"] == last_line]
            ends_line = all(x["c"].isspace() for x in tail)
            right_align = (horizontal and direction[0] > 0 and ends_line
                           and _is_numeric_like(m.group(0)) and _is_numeric_like(repl))
            first_full = frags[0].full
            first_w = first_full.width if horizontal else first_full.height
            plans.append(_PlannedReplacement(repl, frags, tuple(lead["origin"]), size,
                                             int(sp["flags"]), int(sp["color"]), direction,
                                             first_w, right_align))
            counts["replacements_applied"] += 1
            used_repl[repl] += 1
            if len(frag_chars) > 1:
                counts["cross_line_matches"] += 1
        # overlap conflicts: candidate matches of any key that partly overlap a chosen match
        for rx, canon in matcher.per_key:
            for pos in range(len(t)):
                m2 = rx.match(t, pos)
                if not m2:
                    continue
                s2, e2 = m2.span()
                for s, e in chosen:
                    if s2 < e and s < e2 and not (s <= s2 and e2 <= e):
                        counts["overlap_conflicts"] += 1
                        break
    return plans


def _rgb(color: int) -> tuple[float, float, float]:
    return (((color >> 16) & 255) / 255.0, ((color >> 8) & 255) / 255.0, (color & 255) / 255.0)


def _apply_page(pm, page, plans: list[_PlannedReplacement], counts: Counter,
                warnings: list[str], min_font_scale: float = MIN_FONT_SCALE) -> None:
    if not plans:
        return
    for p in plans:
        for fr in p.frags:
            page.add_redact_annot(fr.rect, fill=False)
    page.apply_redactions(images=pm.PDF_REDACT_IMAGE_NONE,
                          graphics=pm.PDF_REDACT_LINE_ART_NONE,
                          text=pm.PDF_REDACT_TEXT_REMOVE)
    for p in plans:
        if not p.repl:
            continue
        fontname = _pick_font(p.flags, "")
        horizontal = abs(p.direction[1]) < 1e-3
        width = pm.get_text_length(p.repl, fontname=fontname, fontsize=p.size)
        size = p.size
        avail = p.first_width if p.first_width > 0 else width
        if width > avail + 0.01:
            scale = max(min_font_scale, avail / width)
            if scale < 1.0:
                size = p.size * scale
                counts["layout_shrunk"] += 1
                width = pm.get_text_length(p.repl, fontname=fontname, fontsize=size)
            if width > avail + 0.5:
                counts["layout_overflow"] += 1
        ox, oy = p.origin
        if horizontal:
            if p.direction[0] > 0:
                x = (p.frags[-1].full.x1 - width) if p.right_align else ox
                point = pm.Point(x, oy); rot = 0
            else:
                point = pm.Point(ox, oy); rot = 180
        else:
            point = pm.Point(ox, oy)
            rot = 90 if p.direction[1] < 0 else 270
        page.insert_text(point, p.repl, fontname=fontname, fontsize=size,
                         color=_rgb(p.color), rotate=rot)


def _check_glyphs(pm, replacements_used: list[str]) -> list[str]:
    """Return the base-14 fonts cannot render list (as indices only)."""
    bad = []
    fonts = [pm.Font(n) for n in ("helv", "tiro", "cour")]
    for i, r in enumerate(replacements_used):
        for ch in r:
            if ch.isspace():
                continue
            if not all(f.has_glyph(ord(ch)) for f in fonts):
                bad.append(i)
                break
    return bad


# --------------------------------------------------------------------------
# Sanitise / rebuild
# --------------------------------------------------------------------------
def _strip_interactive(pm, work_doc, counts: Counter) -> None:
    """Delete annotations, form fields and links from the working copy BEFORE text is
    extracted for matching, so the expected-text baseline equals what will survive."""
    try:
        counts["bookmarks_removed"] += len(work_doc.get_toc())
    except Exception:
        pass
    try:
        counts["embedded_files_removed"] += work_doc.embfile_count()
    except Exception:
        pass
    for pg in work_doc:
        try:
            for w in list(pg.widgets() or []):
                pg.delete_widget(w)
                counts["form_fields_removed"] += 1
        except Exception:
            pass
        try:
            for an in list(pg.annots() or []):
                pg.delete_annot(an)
                counts["annotations_removed"] += 1
        except Exception:
            pass
        try:
            for lk in pg.get_links():
                pg.delete_link(lk)
                counts["links_removed"] += 1
        except Exception:
            pass


def _producer_notice(pm) -> str:
    return f"PyMuPDF {pm.VersionBind} / MuPDF {pm.VersionFitz}; Copyright Artifex Software, Inc."


def _rebuild_clean(pm, work_doc, counts: Counter) -> object:
    """Create a fresh document from the working pages, dropping everything that is
    not page content (annotations, links, forms, outlines, names, JS, XMP, files)."""
    new = pm.open()
    new.insert_pdf(work_doc, links=False, annots=False, widgets=False)
    # null page-level keys that carry non-visible data
    for i in range(new.page_count):
        xref = new[i].xref
        for key in ("Thumb", "AA", "Metadata", "PieceInfo", "B", "Annots", "StructParents"):
            try:
                if new.xref_get_key(xref, key)[0] != "null":
                    new.xref_set_key(xref, key, "null")
            except Exception:
                pass
    new.set_metadata({"producer": _producer_notice(pm)})
    try:
        new.del_xml_metadata()
    except Exception:
        pass
    counts["metadata_cleared"] = 1
    return new


# --------------------------------------------------------------------------
# Verification
# --------------------------------------------------------------------------
def _count_sub(hay: str, needle: str) -> int:
    if not needle:
        return 0
    c = start = 0
    while True:
        j = hay.find(needle, start)
        if j < 0:
            return c
        c += 1
        start = j + 1


def _nonws_counter(s: str) -> Counter:
    return Counter(c for c in unicodedata.normalize("NFKC", s) if not c.isspace())


def _verify(pm, staged: Path, *, expected_pages: int, canon: dict[str, str],
            expected_text: list[str], expected_text_ci: list[str], source_hash_ok: bool, any_replaced: bool):
    v: dict = {"source_unchanged": bool(source_hash_ok)}
    problems: list[str] = []
    warns: list[str] = []

    data = staged.read_bytes()
    try:
        doc = pm.open(stream=data, filetype="pdf")
    except Exception:
        return {"reopened": False, **v}, ["VERIFICATION_FAILED: output could not be reopened."], warns
    try:
        v["reopened"] = True
        v["unencrypted"] = not (doc.needs_pass or doc.is_encrypted)
        v["page_count_matches"] = doc.page_count == expected_pages
        if not v["page_count_matches"] or not v["unencrypted"]:
            problems.append("VERIFICATION_FAILED: page count / encryption check failed.")
            return v, problems, warns

        tflags = _text_flags(pm)
        out_text = [doc.load_page(i).get_text("text", flags=tflags) for i in range(doc.page_count)]

        # second, independent parser
        extract = _pdfminer_extract()
        miner_pages: list[str] | None = None
        if extract is None:
            v["second_parser"] = "unavailable"
            problems.append("SECOND_PARSER_UNAVAILABLE: pdfminer.six is required for verification.")
        else:
            try:
                full = extract(io.BytesIO(data))
                miner_pages = full.split("\x0c")
                if miner_pages and not miner_pages[-1].strip():
                    miner_pages = miner_pages[:-1]
                v["second_parser"] = "pdfminer.six"
                v["second_parser_pages_match"] = len(miner_pages) == doc.page_count
                if len(miner_pages) != doc.page_count:
                    warns.append("SECOND_PARSER_PAGE_MISMATCH: second parser saw a different page count.")
            except Exception:
                v["second_parser"] = "failed"
                problems.append("SECOND_PARSER_FAILED: independent text extraction failed.")

        # --- residual originals on the text layer ---------------------------------
        residual_hits = 0
        keys = sorted(canon)
        nkeys = [(_norm_ws_lower(k), _norm_nows_lower(k)) for k in keys]
        for pno in range(doc.page_count):
            exp_ws = _norm_ws_lower(expected_text_ci[pno])
            exp_nw = _norm_nows_lower(expected_text_ci[pno])
            variants = [("pymupdf", out_text[pno])]
            if miner_pages is not None and pno < len(miner_pages):
                variants.append(("pdfminer", miner_pages[pno]))
            for _, txt in variants:
                o_ws = _norm_ws_lower(txt)
                o_nw = _norm_nows_lower(txt)
                for nk_ws, nk_nw in nkeys:
                    if _count_sub(o_ws, nk_ws) > _count_sub(exp_ws, nk_ws):
                        residual_hits += 1
                    elif len(nk_nw) >= 8 and _count_sub(o_nw, nk_nw) > _count_sub(exp_nw, nk_nw):
                        residual_hits += 1
        v["residual_original_text_hits"] = residual_hits
        if residual_hits:
            problems.append(f"RESIDUAL_ORIGINAL_TEXT: {residual_hits} original string occurrence(s) "
                            "remain on the text layer (missed, cross-block, case-variant or "
                            "unsupported-layout matches).")

        # --- integrity: output text equals expected substituted text ---------------
        bad_pages = []
        for pno in range(doc.page_count):
            if _nonws_counter(out_text[pno]) != _nonws_counter(expected_text[pno]):
                bad_pages.append(pno + 1)
        v["text_integrity_pages_mismatch"] = len(bad_pages)
        if bad_pages:
            problems.append(f"TEXT_INTEGRITY_MISMATCH: page(s) {_page_list(bad_pages)} differ from the "
                            "expected substituted text (collateral loss or unexpected text).")

        # --- structure -------------------------------------------------------------
        all_values = list(canon.values())
        scan_keys = [(i, _key_variants(k)) for i, k in enumerate(keys)
                     if _raw_scan_eligible(k, all_values)]
        forbidden, leaked, unreadable = _scan_objects(doc, scan_keys)
        v["forbidden_structures_found"] = sorted(forbidden)
        v["raw_decoded_object_leaks"] = len(leaked)
        v["raw_scan_keys_checked"] = len(scan_keys)
        v["raw_scan_keys_skipped"] = len(keys) - len(scan_keys)
        v["unreadable_streams"] = unreadable
        if forbidden:
            problems.append("FORBIDDEN_STRUCTURE: output still contains " + ", ".join(sorted(forbidden)) + ".")
        if leaked:
            problems.append(f"RAW_OBJECT_LEAK: {len(leaked)} original string(s) found in decoded "
                            "objects/streams/metadata.")
        if unreadable:
            problems.append(f"UNREADABLE_STREAMS: {unreadable} stream(s) could not be decoded; "
                            "cannot verify.")

        meta = doc.metadata or {}
        meta_left = [k for k, val in meta.items() if k not in ("format", "producer") and val]
        v["producer_notice_valid"] = meta.get("producer") == _producer_notice(pm)
        if not v["producer_notice_valid"]:
            meta_left.append("producer")
        v["metadata_empty"] = not meta_left
        if meta_left:
            problems.append("METADATA_REMAINS: " + ", ".join(sorted(meta_left)) + ".")
        v["xmp_removed"] = not bool(doc.xref_xml_metadata())
        v["attachments_removed"] = doc.embfile_count() == 0
        v["layers_removed"] = not bool(doc.get_ocgs())
        v["bookmarks_removed"] = not doc.get_toc()
        no_annots = no_links = no_widgets = no_images = True
        for i in range(doc.page_count):
            pg = doc.load_page(i)
            if (pg.annots() and any(True for _ in pg.annots())):
                no_annots = False
            if pg.get_links():
                no_links = False
            if pg.widgets() and any(True for _ in pg.widgets()):
                no_widgets = False
            if pg.get_images(full=True) or pg.get_image_info():
                no_images = False
        v.update(annotations_removed=no_annots, links_removed=no_links,
                 forms_removed=no_widgets, no_images=no_images, form_pdf=bool(doc.is_form_pdf))
        for name, ok in (("attachments", v["attachments_removed"]), ("layers", v["layers_removed"]),
                         ("bookmarks", v["bookmarks_removed"]), ("annotations", no_annots),
                         ("links", no_links), ("forms", no_widgets), ("images", no_images),
                         ("xmp", v["xmp_removed"])):
            if not ok:
                problems.append(f"CONTENT_REMAINS: {name} still present in output.")

        # --- renders -----------------------------------------------------------------
        try:
            for i in range(doc.page_count):
                doc.load_page(i).get_pixmap(matrix=pm.Matrix(0.25, 0.25), colorspace=pm.csGRAY)
            v["render_check"] = True
        except Exception:
            v["render_check"] = False
            problems.append("RENDER_FAILED: output pages could not be rendered.")
        if not source_hash_ok:
            problems.append("SOURCE_CHANGED: source file hash changed during processing.")
    finally:
        doc.close()
    v["residual_scan_is_not_proof_of_anonymity"] = True
    return v, problems, warns


# --------------------------------------------------------------------------
# Publishing (no overwrite)
# --------------------------------------------------------------------------
def _publish_no_overwrite(stage: Path, dest: Path) -> None:
    try:
        os.link(stage, dest)            # atomic, fails if dest exists
        return
    except FileExistsError:
        raise PdfDestinationExistsError("The destination already exists; it was not overwritten.") from None
    except OSError:
        pass                            # filesystem without hard links
    try:
        fd = os.open(dest, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise PdfDestinationExistsError("The destination already exists; it was not overwritten.") from None
    except OSError:
        raise PdfEngineError("The output could not be published to the destination.") from None
    os.close(fd)
    try:
        os.replace(stage, dest)
    except OSError:
        try:
            dest.unlink()
        except OSError:
            pass
        raise PdfEngineError("The output could not be published to the destination.") from None


# --------------------------------------------------------------------------
# Public: anonymise
# --------------------------------------------------------------------------
def anonymise_pdf(source: Path, destination: Path, *, replacements: dict[str, str],
                  password: str | None = None, min_font_scale: float = MIN_FONT_SCALE) -> dict:
    """Replace caller-supplied literal strings in ``source`` and write a rebuilt,
    sanitised PDF to ``destination`` (never overwritten).

    Returns {"status": "review_required"|"blocked", "warnings", "counts",
    "verification"}.  On "blocked" nothing is published at ``destination``.
    Raises sanitised PdfEngineError subclasses for invalid input, wrong password,
    existing destination.
    """
    pm = _pymupdf()
    source = Path(source)
    destination = Path(destination)
    canon = _validate_mapping(replacements)

    try:
        if destination.exists() or destination.is_symlink():
            raise PdfDestinationExistsError("The destination already exists; it was not overwritten.")
        if not destination.parent.is_dir():
            raise PdfInputError("The destination folder does not exist.")
        if source.exists() and destination.resolve() == source.resolve():
            raise PdfInputError("Source and destination must differ.")
    except PdfEngineError:
        raise
    except OSError:
        raise PdfInputError("The destination could not be checked.") from None

    data = _read_source(source)
    src_hash = _sha256(data)
    doc, was_enc = _open_document(pm, data, password)

    counts: Counter = Counter()
    warnings: list[str] = []
    stage: Path | None = None
    published = False
    work = clean = None
    try:
        a = _analyse(pm, doc, was_enc)
        warnings.extend(a.warnings)
        counts["pages"] = a.pages
        counts["warnings_total"] = 0
        verification: dict = {"engine_version": ENGINE_VERSION, "contract_version": CONTRACT_VERSION,
                              "source_sha256_prefix": src_hash[:12]}

        def blocked(reason_list: list[str]) -> dict:
            counts["warnings_total"] = len(warnings)
            verification["blocking_reasons"] = list(reason_list)
            return {"status": "blocked", "warnings": warnings, "counts": dict(counts),
                    "verification": verification}

        if a.block_reasons:
            return blocked(a.block_reasons)

        matcher = _build_matcher(canon)
        if matcher is None:
            warnings.append("EMPTY_MAPPING: no replacements supplied; output is only a sanitised rebuild.")
        counts["mapping_entries"] = len(canon)
        short = sum(1 for k in canon if len(k) < 3)
        if short:
            counts["very_short_keys"] = short
            warnings.append(f"SHORT_KEYS: {short} mapping key(s) shorter than 3 characters; "
                            "high risk of over-matching; review required.")

        # --- plan on a working copy ---------------------------------------------------
        # `doc` was opened from an in-memory copy of the source; the source file itself is
        # never opened for writing.  Work on it directly (decrypted in memory).
        work = doc
        orig_rotation = [work[i].rotation for i in range(work.page_count)]
        for i in range(work.page_count):
            work[i].set_rotation(0)

        _strip_interactive(pm, work, counts)
        tflags_w = _text_flags(pm)
        base_text = [work.load_page(i).get_text("text", flags=tflags_w) for i in range(work.page_count)]

        used_repl: Counter = Counter()
        plans_by_page: list[list[_PlannedReplacement]] = []
        for i in range(work.page_count):
            plans_by_page.append(_plan_page(pm, work[i], matcher, counts, warnings, used_repl)
                                 if matcher else [])
        bad = _check_glyphs(pm, list(used_repl))
        if bad:
            warnings.append(f"UNSUPPORTED_REPLACEMENT_CHARACTERS: {len(bad)} replacement value(s) "
                            "contain characters the built-in fonts cannot render (e.g. non-Latin "
                            "script or the rupee sign); output blocked.")
            return blocked(["UNSUPPORTED_REPLACEMENT_CHARACTERS"])

        expected_text = [_apply_text(matcher, t) for t in base_text]
        expected_text_ci = [_apply_text(matcher, t, ignore_case=True) for t in base_text]

        # unmatched keys: informational (count only)
        full_norm = _norm_ws_lower("\n".join(base_text))
        unmatched = sum(1 for k in canon if _norm_ws_lower(k) not in full_norm)
        counts["mapping_keys_not_found"] = unmatched
        if unmatched:
            warnings.append(f"KEYS_NOT_FOUND: {unmatched} mapping key(s) not found in this document.")
        if not sum(len(p) for p in plans_by_page):
            warnings.append("NO_REPLACEMENTS_APPLIED: no mapping key matched; review the output carefully.")

        pages_hit = 0
        for i in range(work.page_count):
            if plans_by_page[i]:
                pages_hit += 1
            _apply_page(pm, work[i], plans_by_page[i], counts, warnings, min_font_scale)
        counts["pages_with_replacements"] = pages_hit
        for i, rot in enumerate(orig_rotation):
            work[i].set_rotation(rot)

        if counts["ambiguous_embedded_in_word"]:
            warnings.append(f"AMBIGUOUS_EMBEDDED_MATCHES: {counts['ambiguous_embedded_in_word']} match(es) sit "
                            "inside a longer word/number; replaced literally; review required.")
        if counts["overlap_conflicts"]:
            warnings.append(f"OVERLAPPING_KEYS: {counts['overlap_conflicts']} partly-overlapping candidate "
                            "match(es) resolved longest-first/leftmost; review required.")
        if counts["cross_line_matches"]:
            warnings.append(f"CROSS_LINE_MATCHES: {counts['cross_line_matches']} match(es) spanned lines; "
                            "replacement placed on the first line; review layout.")
        if counts["layout_shrunk"]:
            warnings.append(f"LAYOUT_SHRUNK: {counts['layout_shrunk']} replacement(s) set at reduced font size.")
        if counts["layout_overflow"]:
            warnings.append(f"LAYOUT_OVERFLOW: {counts['layout_overflow']} replacement(s) are wider than the "
                            "original text and may overlap neighbours; review required.")
        if counts["unsupported_direction_matches"]:
            warnings.append(f"UNSUPPORTED_TEXT_DIRECTION: {counts['unsupported_direction_matches']} match(es) in "
                            "rotated/vertical-writing text were not replaced.")

        # --- rebuild, sanitise, stage ------------------------------------------------
        clean = _rebuild_clean(pm, work, counts)
        out_bytes = clean.tobytes(garbage=4, deflate=True, clean=True)
        token = secrets.token_hex(8)
        stage = destination.parent / f".pdfstage-{token}.tmp"
        fd = os.open(stage, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(out_bytes)
            fh.flush()
            os.fsync(fh.fileno())

        source_ok = _sha256(source.read_bytes()) == src_hash
        v, problems, vwarns = _verify(pm, stage, expected_pages=a.pages, canon=canon,
                                      expected_text=expected_text, expected_text_ci=expected_text_ci, source_hash_ok=source_ok,
                                      any_replaced=bool(used_repl))
        verification.update(v)
        warnings.extend(vwarns)
        if problems:
            warnings.extend("BLOCKED/" + p for p in problems)
            verification["verified"] = False
            return blocked([p.split(":", 1)[0] for p in problems])
        verification["verified"] = True

        _publish_no_overwrite(stage, destination)
        published = True
        verification["output_sha256_prefix"] = _sha256(out_bytes)[:12]
        warnings.append("HUMAN_REVIEW_REQUIRED: verification is not proof of anonymity; review the output "
                        "locally before any external sharing.")
        warnings.append("RESIDUAL_RISK: embedded fonts, layout, context and unmatched identifiers can still "
                        "identify a person or entity.")
        counts["warnings_total"] = len(warnings)
        return {"status": "review_required", "warnings": warnings, "counts": dict(counts),
                "verification": verification}
    except PdfEngineError:
        raise
    except Exception:
        # sanitised: never include the underlying message (may contain text)
        raise PdfEngineError("Unexpected failure while anonymising the PDF; no output was published.") from None
    finally:
        for d in (clean, doc):
            try:
                if d is not None:
                    d.close()
            except Exception:
                pass
        if stage is not None and stage.exists():
            if published:
                # the stage may be a hard link to the published file: NEVER overwrite it
                try:
                    stage.unlink()
                except OSError:
                    pass
            else:
                _wipe_and_remove(stage)
