"""Page editor, password protection, pre-send check and stamping."""
import os

import pymupdf
import pytest
from PIL import Image

import pdf_engine as E


# ---------------------------------------------------------------- pages
def test_build_pages_reorders_rotates_and_inserts(samples, out):
    six, locked = str(samples / "six_pages.pdf"), str(samples / "locked.pdf")
    refs = [E.PageRef(six, 2), E.PageRef(six, 0, rotate=90), E.PageRef(None), E.PageRef(locked, 0, rotate=270)]
    r = E.build_pages(refs, out / "edited.pdf", passwords={locked: "1234"})
    doc = pymupdf.open(r["output"])
    assert [p.rotation for p in doc] == [0, 90, 0, 270]
    assert "page 3" in doc[0].get_text() and doc[2].get_text() == ""


def test_export_images(samples, out):
    r = E.export_images(samples / "six_pages.pdf", out / "img", pages="1-2", fmt="jpg", dpi=100)
    assert len(r["outputs"]) == 2 and Image.open(r["outputs"][0]).size == (827, 1170)


# ---------------------------------------------------------------- protect
def test_protect_with_password_and_restrictions(samples, out):
    r = E.protect_pdf(samples / "six_pages.pdf", out / "p.pdf", open_password="Open#1", allow_copy=False)
    doc = pymupdf.open(r["output"])
    assert doc.needs_pass and doc.authenticate("wrong") == 0 and doc.authenticate("Open#1")
    assert not doc.permissions & pymupdf.PDF_PERM_COPY and doc.permissions & pymupdf.PDF_PERM_PRINT
    assert r["generated_permissions_password"]


def test_protect_requires_something_to_protect(samples, out):
    with pytest.raises(E.PDFToolError):
        E.protect_pdf(samples / "six_pages.pdf", out / "x.pdf")


def test_unlock_with_known_passwords(samples, out):
    ok = E.batch(E.unlock_pdf, [str(samples / "locked.pdf")], "_unlocked", passwords=["no", "1234"])
    assert ok[0]["ok"] and not pymupdf.open(ok[0]["output"]).is_encrypted
    bad = E.batch(E.unlock_pdf, [str(samples / "locked.pdf")], "_x", passwords=["wrong"])
    assert not bad[0]["ok"]


def test_pre_send_check_and_clean(samples, out):
    titles = " | ".join(f["title"] for f in E.inspect_pdf(samples / "six_pages.pdf")).lower()
    for finding in ("earlier version", "properties", "bookmark", "comment", "white text", "outside the visible page"):
        assert finding in titles
    E.sanitize_pdf(samples / "six_pages.pdf", out / "clean.pdf")
    after = " | ".join(f["title"] for f in E.inspect_pdf(out / "clean.pdf") if f["level"] == "warn").lower()
    for finding in ("earlier version", "properties", "bookmark", "comment"):
        assert finding not in after


# ---------------------------------------------------------------- stamp
def _bottom_words(page, word):
    for w in page.get_text("words"):
        if w[4] == word:
            return pymupdf.Rect(w[:4]) * page.rotation_matrix
    return None


def test_page_numbers_skip_cover_and_follow_rotation(samples, out):
    spec = E.StampSpec(text="Page {n} of {total}", skip_first=True,
                       style=E.StampStyle(position="bottom-center", size=10))
    doc = pymupdf.open(E.stamp_pdf(samples / "six_pages.pdf", out / "n.pdf", spec)["output"])
    assert _bottom_words(doc[0], "Page") is None
    assert "Page 1 of 5" in doc[1].get_text() and "Page 5 of 5" in doc[5].get_text()
    for page in doc[1:]:
        box = _bottom_words(page, "Page")
        assert box.y0 > page.rect.height - 60           # at the bottom of the page as displayed (incl. rotated)


def test_bates_numbers_and_designs(samples, out):
    spec = E.StampSpec(text="{bates}", bates_prefix="ANX/PNB/", bates_digits=5, start=101,
                       style=E.StampStyle(position="bottom-right", design="stamp", angle=12))
    doc = pymupdf.open(E.stamp_pdf(samples / "six_pages.pdf", out / "b.pdf", spec)["output"])
    assert "ANX/PNB/00101" in doc[0].get_text() and "ANX/PNB/00106" in doc[5].get_text()


def test_diagonal_watermark_reads_upwards(samples, out):
    spec = E.StampSpec(text="DRAFT", style=E.StampStyle(font="hebo", size=80, angle=45, opacity=0.2, position="center"))
    page = pymupdf.open(E.stamp_pdf(samples / "six_pages.pdf", out / "w.pdf", spec)["output"])[0]
    line = next(l for b in page.get_text("dict")["blocks"] for l in b.get("lines", [])
                if "DRAFT" in "".join(s["text"] for s in l["spans"]))
    cos, sin = line["dir"]
    assert cos > 0.6 and sin < -0.6                    # 45 degrees, counter-clockwise


def test_missing_glyph_is_reported(samples, out):
    r = E.stamp_pdf(samples / "six_pages.pdf", out / "r.pdf", E.StampSpec(text="₹ 1,00,000"))
    assert r["warnings"] and "₹" in r["warnings"][0]


def test_signature_image_on_last_page_with_white_removed(samples, out):
    spec = E.StampSpec(kind="image", image=str(samples / "signature.jpg"), image_width_mm=45, remove_white=True,
                       pages="last", style=E.StampStyle(position="bottom-right"))
    doc = pymupdf.open(E.stamp_pdf(samples / "six_pages.pdf", out / "s.pdf", spec)["output"])
    assert len(doc[5].get_images(full=True)) >= 1 and not doc[0].get_images()


def test_live_preview_renders(samples):
    png = E.stamp_preview(pymupdf.open(samples / "six_pages.pdf"), 3, E.StampSpec(text="Annexure {n}"), height=300)
    assert png[:4] == b"\x89PNG"


def test_settings_free_fonts_list():
    fonts = E.font_choices()
    assert "Helvetica" in fonts and fonts["Helvetica"] == "helv"
    assert os.path.isfile(next((v for k, v in fonts.items() if v not in E.BUILTIN_FONTS.values()), __file__))
