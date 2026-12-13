"""True redaction: content must be gone from the file, not just covered."""
import pymupdf
import pytest

import pdf_engine as E
from conftest import NAME, PAN, all_bytes, encodings

PATTERNS = [E.PRESET_PATTERNS[k][0] for k in
            ("PAN", "Aadhaar", "GSTIN", "TAN", "IFSC", "Mobile (India)", "Email", "Bank / card number")]


def test_engine_self_test_passes():
    assert E.redaction_self_test() is None


def test_text_and_identifiers_are_removed_and_neighbours_kept(samples, out):
    spec = E.RedactionSpec(terms=[NAME, "Andheri"], patterns=PATTERNS)
    r = E.redact_pdf(samples / "statement.pdf", out / "red.pdf", spec)
    assert not r["leftovers"] and not r["warnings"]
    doc = pymupdf.open(r["output"])
    text = "".join(p.get_text() for p in doc)
    for secret in (PAN, "4567 8901", "Ramesh", "98765", "example.com", "HDFC0001234", "50100234567890", "Andheri"):
        assert secret not in text
    for kept in ("Line kept after redaction", "Opening" if False else "Narration", "Withdrawal"):
        assert kept in text
    assert doc.metadata["author"] == "" and doc.get_xml_metadata() == ""
    assert not list(doc[0].annots())                        # the comment quoting the PAN is gone
    raw = all_bytes(r["output"])
    for secret in ("Ramesh", PAN, "example.com"):
        assert not any(v in raw for v in encodings(secret)), secret


def test_rotated_page_search_and_box(samples, out):
    r = E.redact_pdf(samples / "rotated.pdf", out / "rot.pdf",
                     E.RedactionSpec(patterns=[E.PRESET_PATTERNS["PAN"][0]]))
    text = pymupdf.open(r["output"])[0].get_text()
    assert "ZZZPK9876Q" not in text and "This second line must survive" in text


def test_scanned_page_pixels_are_overwritten(samples, out):
    doc = pymupdf.open(samples / "scanned.pdf")
    page_rect = doc[0].rect
    r = E.redact_pdf(samples / "scanned.pdf", out / "scan.pdf", E.RedactionSpec(areas={0: [(40, 60, 560, 120)]}))
    red = pymupdf.open(r["output"])
    img = pymupdf.Pixmap(red, red[0].get_images()[0][0])
    sx, sy = img.width / page_rect.width, img.height / page_rect.height
    values = {img.pixel(int(x * sx), int(y * sy)) for x in range(60, 540, 40) for y in range(70, 110, 15)}
    assert len(values) <= 2                                   # uniform: the original pixels are gone
    assert r["scanned_pages"] == [1]


def test_bookmarks_tags_and_boxed_text_everywhere(samples, out):
    """Regression test for a real leak: names survived in bookmarks after the pages were redacted."""
    doc = pymupdf.open(samples / "replica.pdf")
    p = doc[1]
    areas = {0: [(55, 105, 300, 172)],
             1: [tuple(p.search_for("Meera Khanna")[0] + (-1, -1, 1, 1)), tuple(p.search_for("48213")[0] + (-1, -1, 1, 1))]}
    r = E.redact_pdf(samples / "replica.pdf", out / "Meera_Redacted.pdf", E.RedactionSpec(areas=areas))
    assert not r["leftovers"]
    assert r["bookmarks_removed"] == 6
    assert any("meera" in w for w in r["warnings"])          # file-name warning
    result = pymupdf.open(r["output"])
    text = "".join(pg.get_text() for pg in result)
    assert "Meera" not in text and "Growth Fund" in text and "Fort, Mumbai 400 001" in text
    raw = all_bytes(r["output"])
    for secret in ("Meera Khanna", "Khanna", "48213", "48,213", "Bandra"):
        assert not any(v in raw for v in encodings(secret)), secret


def test_kept_bookmarks_are_cleaned_and_tags_reported(samples, out):
    doc = pymupdf.open(samples / "replica.pdf")
    areas = {1: [tuple(doc[1].search_for("Meera Khanna")[0] + (-1, -1, 1, 1))]}
    r = E.redact_pdf(samples / "replica.pdf", out / "keep.pdf", E.RedactionSpec(areas=areas), remove_navigation=False)
    titles = [t for _, t, _ in pymupdf.open(r["output"]).get_toc()]
    assert not any("Meera" in t for t in titles)
    assert any("accessibility tags" in x for x in r["leftovers"])


def test_hyphenated_names_across_lines(out):
    doc = pymupdf.open()
    doc.new_page().insert_textbox(pymupdf.Rect(50, 90, 170, 200), "Borrower Ramesh Ku-\nmar Sharma signed.", fontsize=12)
    doc.save(out / "hyph.pdf")
    r = E.redact_pdf(out / "hyph.pdf", out / "hyph_red.pdf", E.RedactionSpec(terms=[NAME]))
    assert r["text_hits"] >= 2 and not r["leftovers"]


def test_nothing_to_redact_is_refused(samples, out):
    with pytest.raises(E.PDFToolError):
        E.redact_pdf(samples / "statement.pdf", out / "x.pdf", E.RedactionSpec())


@pytest.mark.skipif(not E.ocr_available(), reason="Tesseract not installed")
def test_ocr_finds_text_inside_scans(samples, out):
    spec = E.RedactionSpec(terms=[NAME], patterns=[E.PRESET_PATTERNS["PAN"][0]], use_ocr=True)
    r = E.redact_pdf(samples / "scanned.pdf", out / "ocr.pdf", spec)
    assert r["text_hits"] >= 2 and r["ocr_pages"] == [1]
