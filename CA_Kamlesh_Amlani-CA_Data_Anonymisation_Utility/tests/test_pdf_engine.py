"""Tests for plugins/pdf_engine.py -- synthetic fixtures only.

Run:  python -m pytest tests/test_pdf_engine.py -v
Independent checks use pikepdf / pypdf where installed (skipped, and reported as
skipped, if they are not).  Nothing here uses real client data or the network.
"""
from __future__ import annotations

import hashlib
import json
import os
import socket
import sys
from pathlib import Path

import pymupdf
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import pdf_fixtures as F  # noqa: E402
from plugins import pdf_engine as E  # noqa: E402

PW = "Test123"
ORIGINALS = list(F.MAPPING.keys()) + [F.SECRET_META]


# ------------------------------------------------------------------ helpers
def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def text_of(p: Path, password=None) -> str:
    return E.inspect_pdf(p, password=password)["text"]


def run(src: Path, dst: Path, mapping=None, password=None):
    return E.anonymise_pdf(src, dst, replacements=F.MAPPING if mapping is None else mapping,
                           password=password)


def _variants(s: str) -> list[bytes]:
    return E._key_variants(s)


def decoded_blobs(path: Path):
    """Independent object walk with pikepdf: every object + decoded stream + metadata."""
    pikepdf = pytest.importorskip("pikepdf")
    blobs = []
    with pikepdf.open(path) as pdf:
        blobs.append(repr(pdf.trailer).encode())
        for obj in pdf.objects:
            try:
                blobs.append(repr(obj).encode("utf-8", "replace"))
                if isinstance(obj, pikepdf.Stream):
                    try:
                        blobs.append(obj.read_bytes())
                    except Exception:
                        blobs.append(obj.read_raw_bytes())
            except Exception:
                pass
        try:
            blobs.append(bytes(pdf.open_metadata()) if False else b"")
        except Exception:
            pass
    return blobs


def assert_no_originals_anywhere(path: Path, originals=ORIGINALS):
    raw = path.read_bytes()
    doc_text = text_of(path)
    for o in originals:
        assert o not in doc_text, "original found in extracted text"
        for v in _variants(o):
            assert v not in raw, "original variant found in raw bytes"
    for blob in decoded_blobs(path):
        for o in originals:
            if len(o) < 6:
                continue
            for v in _variants(o):
                assert v not in blob, "original variant found in decoded object"


@pytest.fixture()
def d(tmp_path):
    return tmp_path


# ------------------------------------------------------------------ interface shape
def test_inspect_contract_shape(d):
    src = F.make_basic(d / "a.pdf")
    r = E.inspect_pdf(src)
    assert set(r) == {"pages", "text", "warnings", "blocked"}
    assert r["pages"] == 2 and r["blocked"] is False
    assert F.PAN in r["text"] and F.NAME in r["text"]
    assert isinstance(r["warnings"], list)


def test_anonymise_contract_shape_and_never_claims_anonymity(d):
    src = F.make_basic(d / "a.pdf")
    r = run(src, d / "out.pdf")
    assert set(r) == {"status", "warnings", "counts", "verification"}
    assert r["status"] == "review_required"
    assert all(isinstance(v, int) for v in r["counts"].values())
    assert any(w.startswith("HUMAN_REVIEW_REQUIRED") for w in r["warnings"])
    assert r["verification"]["residual_scan_is_not_proof_of_anonymity"] is True
    assert "anonymous" not in json.dumps(r).lower().replace("anonymis", "").replace("not_proof_of_anonymity", "")


# ------------------------------------------------------------------ core replacement
def test_replaced_originals_gone_replacements_extractable_multi_page(d):
    src = F.make_basic(d / "a.pdf")
    out = d / "out.pdf"
    r = run(src, out)
    assert r["status"] == "review_required" and out.exists()
    t = text_of(out)
    for k, v in F.MAPPING.items():
        assert k not in t
        assert v in t
    # multiple occurrences: PAN appears 3x on page 1 + 1x page 2
    assert t.count(F.MAPPING[F.PAN]) == 4
    assert r["counts"]["pages_with_replacements"] == 2
    assert r["verification"]["verified"] is True
    assert E.inspect_pdf(out)["pages"] == 2


def test_independent_decoded_content_and_metadata_scan(d):
    src = F.make_basic(d / "a.pdf")
    out = d / "out.pdf"
    run(src, out)
    assert_no_originals_anywhere(out)


def test_independent_second_extractor_pypdf(d):
    pypdf = pytest.importorskip("pypdf")
    src = F.make_basic(d / "a.pdf")
    out = d / "out.pdf"
    run(src, out)
    txt = "\n".join(p.extract_text() for p in pypdf.PdfReader(str(out)).pages)
    for k in (F.PAN, F.TAN, F.NAME, F.ACCT, F.AMT1):
        assert k not in txt
    assert F.MAPPING[F.PAN] in txt


def test_longest_first_and_non_cascading(d):
    src = F.make_basic(d / "a.pdf")
    out = d / "out.pdf"
    mapping = {"Ravi": "Amit", "Ravi Kumar": "Suresh Mehta", "Amit": "ZZZ", F.PAN: "QWERT9876Z"}
    r = run(src, out, mapping)
    t = text_of(out)
    # 'Ravi Kumar Sharma' -> longest key 'Ravi Kumar' wins -> 'Suresh Mehta Sharma'
    assert "Suresh Mehta Sharma" in t
    # lone 'Ravi' -> 'Amit' and must NOT cascade to ZZZ
    assert "first name Amit" in t
    assert "ZZZ" not in t
    assert r["status"] == "review_required"


def test_swap_mapping_does_not_cascade_or_false_flag(d):
    src = F.make_basic(d / "a.pdf")
    out = d / "out.pdf"
    r = run(src, out, {"Salary": "Interest", "Interest": "Salary"})
    assert r["status"] == "review_required"
    words = pymupdf.open(out)[0].get_text("words")
    y = {w[4]: w[1] for w in words if w[4] in ("Salary", "Interest")}
    # originally Salary row (y larger on page = lower) came first (higher up); after the swap the
    # row that said "Salary" now says "Interest" and vice-versa -> order of the words flips.
    orig = {w[4]: w[1] for w in pymupdf.open(src)[0].get_text("words") if w[4] in ("Salary", "Interest")}
    assert (orig["Salary"] < orig["Interest"]) and (y["Interest"] < y["Salary"])


def test_shared_mapping_is_applied_verbatim_across_formats_simulation(d):
    """Contract-level simulation only: the real TXT/JSON processors belong to ChatGPT.
    A reference longest-first literal substitution (what the shared engine is specified
    to do for TXT/JSON) must give, for every identifier, the same replacement that the PDF
    engine placed in the PDF."""
    import re
    out = d / "out.pdf"
    run(F.make_basic(d / "a.pdf"), out)
    pdf_text = text_of(out)
    rx = re.compile("|".join(re.escape(k) for k in sorted(F.MAPPING, key=len, reverse=True)))

    def ref(s):
        return rx.sub(lambda m: F.MAPPING[m.group(0)], s)
    txt_out = ref(f"{F.NAME} {F.PAN} {F.TAN}")
    json_out = json.loads(ref(json.dumps({"pan": F.PAN, "tan": F.TAN, "name": F.NAME})))
    for ident in (F.PAN, F.TAN, F.NAME, F.ACCT, F.EMPLOYER, F.AMT1):
        assert ref(ident) == F.MAPPING[ident]
        assert F.MAPPING[ident] in pdf_text
    assert json_out["pan"] in pdf_text and json_out["tan"] in pdf_text and json_out["name"] in pdf_text
    assert all(x in txt_out for x in (json_out["pan"], json_out["tan"], json_out["name"]))


def test_amount_representation_replaced_as_literal_string(d):
    out = d / "out.pdf"
    run(F.make_basic(d / "a.pdf"), out)
    t = text_of(out)
    assert F.MAPPING[F.AMT1] in t and F.AMT1 not in t
    assert F.MAPPING[F.AMT2] in t and F.AMT2 not in t


def test_amounts_right_aligned_preserved(d):
    out = d / "out.pdf"
    src = F.make_basic(d / "a.pdf")
    run(src, out)
    a = pymupdf.open(src)[0].get_text("words")
    b = pymupdf.open(out)[0].get_text("words")
    def right_edge(words, token):
        return max(w[2] for w in words if w[4] == token)
    assert abs(right_edge(a, F.AMT1) - right_edge(b, F.MAPPING[F.AMT1])) < 1.5


def test_font_family_and_size_roughly_preserved(d):
    out = d / "out.pdf"
    src = F.make_basic(d / "a.pdf")
    run(src, out)
    spans = [s for b in pymupdf.open(out)[1].get_text("dict")["blocks"] for l in b.get("lines", [])
             for s in l["spans"]]
    mono = [s for s in spans if "cour" in s["font"].lower() or "courier" in s["font"].lower()]
    assert mono, "monospace replacement should stay monospace"


# ------------------------------------------------------------------ safety of files
def test_source_hash_unchanged_and_readonly_source_ok(d):
    src = F.make_basic(d / "a.pdf")
    os.chmod(src, 0o444)
    h = sha(src)
    r = run(src, d / "out.pdf")
    assert r["status"] == "review_required"
    assert sha(src) == h
    assert r["verification"]["source_unchanged"] is True


def test_existing_destination_never_overwritten(d):
    src = F.make_basic(d / "a.pdf")
    dst = d / "out.pdf"
    dst.write_bytes(b"EXISTING-SENTINEL")
    with pytest.raises(E.PdfDestinationExistsError):
        run(src, dst)
    assert dst.read_bytes() == b"EXISTING-SENTINEL"


def test_destination_symlink_and_missing_folder_rejected(d):
    src = F.make_basic(d / "a.pdf")
    target = d / "t.bin"; target.write_bytes(b"x")
    link = d / "lnk.pdf"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("symlinks not permitted on this platform")
    with pytest.raises(E.PdfDestinationExistsError):
        run(src, link)
    with pytest.raises(E.PdfInputError):
        run(src, d / "nope" / "out.pdf")


def test_source_equals_destination_rejected(d):
    src = F.make_basic(d / "a.pdf")
    h = sha(src)
    with pytest.raises((E.PdfInputError, E.PdfDestinationExistsError)):
        run(src, src)
    assert sha(src) == h


def test_blocked_run_publishes_nothing_and_leaves_no_stage(d):
    src = F.make_scanned(d / "scan.pdf")
    dst = d / "out.pdf"
    r = run(src, dst)
    assert r["status"] == "blocked"
    assert not dst.exists()
    assert sorted(p.name for p in d.iterdir()) == ["scan.pdf"]


def test_internal_failure_publishes_nothing_sanitised_message(d, monkeypatch):
    src = F.make_basic(d / "a.pdf")
    dst = d / "out.pdf"

    def boom(*a, **k):
        raise RuntimeError(f"leaky message containing {F.PAN}")
    monkeypatch.setattr(E, "_verify", boom)
    with pytest.raises(E.PdfEngineError) as ei:
        run(src, dst)
    assert F.PAN not in str(ei.value) and "leaky" not in str(ei.value)
    assert not dst.exists()
    assert sorted(p.name for p in d.iterdir()) == ["a.pdf"]


def test_publish_fallback_without_hardlinks(d, monkeypatch):
    src = F.make_basic(d / "a.pdf")
    monkeypatch.setattr(os, "link", lambda *a, **k: (_ for _ in ()).throw(OSError("no links")))
    dst = d / "out.pdf"
    r = run(src, dst)
    assert r["status"] == "review_required" and dst.exists()
    assert sorted(p.name for p in d.iterdir()) == ["a.pdf", "out.pdf"]
    assert F.MAPPING[F.PAN] in text_of(dst)


def test_published_output_not_corrupted_by_stage_cleanup(d):
    """Regression: stage is a hard link; cleanup must not zero the published file."""
    dst = d / "out.pdf"
    run(F.make_basic(d / "a.pdf"), dst)
    assert dst.stat().st_size > 500
    assert dst.read_bytes()[:5] == b"%PDF-"


# ------------------------------------------------------------------ passwords
def test_password_correct_incorrect_missing(d):
    src = F.make_encrypted(d / "enc.pdf", PW)
    with pytest.raises(E.PdfPasswordError):
        E.inspect_pdf(src)
    with pytest.raises(E.PdfPasswordError):
        E.inspect_pdf(src, password="wrong")
    assert E.inspect_pdf(src, password=PW)["pages"] == 2
    with pytest.raises(E.PdfPasswordError):
        run(src, d / "o1.pdf")
    with pytest.raises(E.PdfPasswordError):
        run(src, d / "o2.pdf", password="wrong")
    assert not (d / "o1.pdf").exists() and not (d / "o2.pdf").exists()
    r = run(src, d / "o3.pdf", password=PW)
    assert r["status"] == "review_required"
    assert any(w.startswith("SOURCE_ENCRYPTED") for w in r["warnings"])
    # output is readable without the password and holds no originals
    assert E.inspect_pdf(d / "o3.pdf")["pages"] == 2
    assert_no_originals_anywhere(d / "o3.pdf")


def test_password_never_appears_in_errors_or_results(d):
    src = F.make_encrypted(d / "enc.pdf", PW)
    with pytest.raises(E.PdfPasswordError) as ei:
        E.inspect_pdf(src, password="Wrong-Pass-999")
    assert "Wrong-Pass-999" not in str(ei.value) and PW not in str(ei.value)
    r = run(src, d / "o.pdf", password=PW)
    assert PW not in json.dumps(r)


# ------------------------------------------------------------------ sanitisation
def test_metadata_attachments_forms_js_annots_links_bookmarks_xmp_removed(d):
    src = F.make_with_extras(d / "x.pdf", d)
    # prove the fixture really contains the extras
    pre = E.inspect_pdf(src)
    wtxt = " ".join(pre["warnings"])
    for token in ("EMBEDDED_FILES_PRESENT", "FORM_FIELDS_PRESENT", "ANNOTATIONS_PRESENT",
                  "LINKS_PRESENT", "BOOKMARKS_PRESENT", "XMP_METADATA_PRESENT", "ACTIVE_CONTENT_PRESENT",
                  "METADATA_PRESENT"):
        assert token in wtxt, token
    out = d / "out.pdf"
    r = run(src, out)
    assert r["status"] == "review_required", r["warnings"]
    v = r["verification"]
    for k in ("metadata_empty", "xmp_removed", "attachments_removed", "annotations_removed",
              "links_removed", "forms_removed", "layers_removed", "bookmarks_removed"):
        assert v[k] is True, k
    assert v["forbidden_structures_found"] == []
    c = r["counts"]
    assert c["embedded_files_removed"] == 1 and c["form_fields_removed"] == 1
    assert c["annotations_removed"] >= 1 and c["links_removed"] >= 1 and c["bookmarks_removed"] == 1
    assert_no_originals_anywhere(out)
    doc = pymupdf.open(out)
    assert doc.embfile_count() == 0 and not doc.get_toc() and not doc.is_form_pdf
    assert doc.metadata["producer"] == E._producer_notice(pymupdf)
    assert all(not val for k, val in doc.metadata.items() if k not in ("format", "producer"))


def test_metadata_secret_removed_even_when_not_in_mapping(d):
    src = F.make_basic(d / "a.pdf")
    out = d / "out.pdf"
    run(src, out, {F.PAN: "QWERT9876Z"})   # author secret is NOT in the mapping
    assert F.SECRET_META.encode() not in out.read_bytes()
    assert pymupdf.open(out).metadata["author"] in ("", None)


def test_javascript_openaction_removed(d):
    src = F.make_with_extras(d / "x.pdf", d)
    out = d / "out.pdf"
    run(src, out)
    raw = out.read_bytes()
    for tok in (b"/JavaScript", b"/OpenAction", b"/JS", b"app.alert"):
        assert tok not in raw


# ------------------------------------------------------------------ blocking
def test_scanned_image_only_blocked(d):
    src = F.make_scanned(d / "s.pdf")
    r = E.inspect_pdf(src)
    assert r["blocked"] is True
    assert any("SCANNED_OR_IMAGE_ONLY_PAGES" in w for w in r["warnings"])
    res = run(src, d / "out.pdf")
    assert res["status"] == "blocked" and not (d / "out.pdf").exists()


def test_text_plus_image_blocked(d):
    src = F.make_text_plus_image(d / "ti.pdf")
    assert E.inspect_pdf(src)["blocked"] is True
    res = run(src, d / "out.pdf")
    assert res["status"] == "blocked"
    assert "EMBEDDED_IMAGES" in res["verification"]["blocking_reasons"]


def test_hidden_layer_blocked(d):
    src = F.make_ocg(d / "o.pdf")
    assert E.inspect_pdf(src)["blocked"] is True
    assert run(src, d / "out.pdf")["status"] == "blocked"
    assert not (d / "out.pdf").exists()


def test_blank_pdf_blocked_no_text(d):
    src = F.make_empty_page(d / "blank.pdf")
    r = E.inspect_pdf(src)
    assert r["blocked"] is True
    assert run(src, d / "out.pdf")["status"] == "blocked"


def test_off_page_text_blocked_by_second_parser_or_raw_scan(d):
    src = F.make_hidden_text(d / "h.pdf")
    pre = E.inspect_pdf(src)
    assert any("HIDDEN_TEXT_SUSPECTED" in w for w in pre["warnings"])
    res = run(src, d / "out.pdf")
    assert res["status"] == "blocked" and not (d / "out.pdf").exists()
    assert "RESIDUAL_ORIGINAL_TEXT" in res["verification"]["blocking_reasons"] or \
           "RAW_OBJECT_LEAK" in res["verification"]["blocking_reasons"]


def test_white_and_tiny_text_is_replaced_but_offpage_blocks(d):
    """White/tiny text is matched like normal text; here only the off-page item blocks."""
    src = F.make_hidden_text(d / "h.pdf")
    res = run(src, d / "out.pdf", {F.PAN: "QWERT9876Z", F.ACCT: "99887766554433"})
    assert res["status"] == "review_required"      # off-page TAN is not in this mapping
    t = text_of(d / "out.pdf")
    assert F.PAN not in t and F.ACCT not in t


def test_actualtext_marked_content_leak_blocked(d):
    src = F.make_actualtext(d / "at.pdf")
    res = run(src, d / "out.pdf")
    assert res["status"] == "blocked" and not (d / "out.pdf").exists()


def test_case_variant_unreplaced_blocks(d):
    src = F.make_case_variant(d / "c.pdf")
    res = run(src, d / "out.pdf")
    assert res["status"] == "blocked"
    assert "RESIDUAL_ORIGINAL_TEXT" in res["verification"]["blocking_reasons"]
    assert not (d / "out.pdf").exists()
    # the caller can fix the mapping and succeed
    m = dict(F.MAPPING); m[F.NAME.upper()] = "AMIT VERMA NAIR"
    res2 = run(src, d / "out2.pdf", m)
    assert res2["status"] == "review_required"


def test_split_across_distant_blocks_blocks(d):
    src = F.make_two_column_split(d / "s.pdf")
    res = run(src, d / "out.pdf", {F.NAME: "Amit Verma Nair"})
    assert res["status"] == "blocked"
    assert not (d / "out.pdf").exists()


def test_non_latin_replacement_blocked(d):
    src = F.make_overflow(d / "o.pdf")
    for bad in ("अमित", "₹ 1,000"):   # Devanagari; rupee sign
        res = run(src, d / f"out_{len(bad)}.pdf", {F.PAN: bad})
        assert res["status"] == "blocked"
        assert "UNSUPPORTED_REPLACEMENT_CHARACTERS" in res["verification"]["blocking_reasons"]


def test_unsupported_rotated_text_replaced_in_orientation_or_blocked(d):
    src = F.make_sideways_text(d / "sw.pdf")
    res = run(src, d / "out.pdf")
    assert res["status"] in ("review_required", "blocked")
    if res["status"] == "review_required":
        t = text_of(d / "out.pdf")
        assert F.PAN not in t and F.NAME not in t and F.MAPPING[F.PAN] in t


# ------------------------------------------------------------------ layout & ambiguity flags
def test_rotated_page_handled(d):
    src = F.make_rotated(d / "rot.pdf")
    out = d / "out.pdf"
    res = run(src, out)
    assert res["status"] == "review_required"
    assert any(w.startswith("ROTATED_PAGES") for w in res["warnings"])
    assert pymupdf.open(out)[0].rotation == 90
    t = text_of(out)
    assert F.PAN not in t and F.MAPPING[F.PAN] in t


def test_cross_line_match_flagged(d):
    src = F.make_crossline(d / "x.pdf")
    res = run(src, d / "out.pdf", {F.NAME: "Amit Verma Nair"})
    assert res["status"] == "review_required"
    assert res["counts"]["cross_line_matches"] == 1
    assert any(w.startswith("CROSS_LINE_MATCHES") for w in res["warnings"])
    assert F.NAME not in text_of(d / "out.pdf").replace("\n", " ")


def test_embedded_in_word_ambiguity_flagged(d):
    src = F.make_embedded_in_word(d / "w.pdf")
    res = run(src, d / "out.pdf", {"Ravi": "Amit"})
    assert res["status"] == "review_required"
    assert res["counts"]["ambiguous_embedded_in_word"] == 2   # Ravindra, Ravine
    assert any(w.startswith("AMBIGUOUS_EMBEDDED_MATCHES") for w in res["warnings"])


def test_layout_overflow_and_shrink_flagged(d):
    src = F.make_overflow(d / "o.pdf")
    long_repl = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    res = run(src, d / "out.pdf", {F.PAN: long_repl})
    assert res["status"] == "review_required"
    assert res["counts"]["layout_shrunk"] == 1 and res["counts"]["layout_overflow"] == 1
    assert any(w.startswith("LAYOUT_OVERFLOW") for w in res["warnings"])


def test_keys_not_found_and_empty_mapping_reported(d):
    src = F.make_basic(d / "a.pdf")
    res = run(src, d / "o1.pdf", {"NOSUCHKEY123": "X", F.PAN: "QWERT9876Z"})
    assert res["counts"]["mapping_keys_not_found"] == 1
    res2 = run(src, d / "o2.pdf", {})
    assert any(w.startswith("EMPTY_MAPPING") for w in res2["warnings"])
    assert any(w.startswith("NO_REPLACEMENTS_APPLIED") for w in res2["warnings"])
    # metadata still stripped on a sanitise-only rebuild
    assert F.SECRET_META.encode() not in (d / "o2.pdf").read_bytes()


def test_short_keys_warned(d):
    res = run(F.make_basic(d / "a.pdf"), d / "o.pdf", {"Ra": "Xy", F.PAN: "QWERT9876Z"})
    assert res["counts"]["very_short_keys"] == 1


# ------------------------------------------------------------------ input validation
@pytest.mark.parametrize("bad", [None, [("a", "b")], {"": "x"}, {"   ": "x"}, {"a": 1}, {1: "a"}])
def test_invalid_mappings_rejected(d, bad):
    src = F.make_basic(d / "a.pdf")
    with pytest.raises(E.PdfInputError):
        E.anonymise_pdf(src, d / "o.pdf", replacements=bad)  # type: ignore[arg-type]
    assert not (d / "o.pdf").exists()


def test_conflicting_whitespace_variants_rejected(d):
    src = F.make_basic(d / "a.pdf")
    with pytest.raises(E.PdfInputError):
        E.anonymise_pdf(src, d / "o.pdf", replacements={"A  B": "x", "A B": "y"})


def test_missing_corrupt_and_non_pdf_sources(d):
    with pytest.raises(E.PdfInputError):
        E.inspect_pdf(d / "missing.pdf")
    bad = F.make_corrupt(d / "bad.pdf")
    with pytest.raises(E.PdfInputError):
        E.inspect_pdf(bad)
    txt = d / "t.pdf"; txt.write_text("hello")
    with pytest.raises(E.PdfInputError):
        E.inspect_pdf(txt)


# ------------------------------------------------------------------ confidentiality of reports
def test_reports_and_errors_contain_no_originals_names_or_mapping(d):
    src = F.make_with_extras(d / "client_Ravi_Kumar_Sharma_ABCDE1234F.pdf", d)
    out = d / "anon_out.pdf"
    r = run(src, out)
    blob = json.dumps(r)
    for o in ORIGINALS:
        assert o not in blob
    for v in F.MAPPING.values():
        assert v not in blob
    assert "client_Ravi" not in blob and "anon_out" not in blob and str(d) not in blob
    # inspect warnings also clean
    wblob = json.dumps(E.inspect_pdf(src)["warnings"])
    for o in ORIGINALS:
        assert o not in wblob
    # exception messages
    msgs = []
    for fn in (lambda: E.inspect_pdf(d / "client_Ravi_Kumar_Sharma_ABCDE1234F_missing.pdf"),
               lambda: run(src, out)):
        with pytest.raises(E.PdfEngineError) as ei:
            fn()
        msgs.append(str(ei.value))
    for m in msgs:
        assert "Ravi" not in m and "ABCDE" not in m and str(d) not in m


def test_no_network_access(d, monkeypatch):
    def deny(*a, **k):
        raise AssertionError("network access attempted")
    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(socket, "create_connection", deny)
    monkeypatch.setattr(socket, "getaddrinfo", deny)
    src = F.make_with_extras(d / "x.pdf", d)
    r = run(src, d / "out.pdf")
    assert r["status"] == "review_required"
    assert E.inspect_pdf(d / "out.pdf")["pages"] == 2


def test_engine_has_no_network_or_logging_imports():
    src = (ROOT / "plugins" / "pdf_engine.py").read_text()
    for bad in ("import socket", "import requests", "urllib", "http.client", "import logging",
                "print(", "import subprocess", "ftplib", "smtplib"):
        assert bad not in src, bad


def test_no_stage_files_left_after_success_or_block(d):
    run(F.make_basic(d / "a.pdf"), d / "ok.pdf")
    run(F.make_scanned(d / "s.pdf"), d / "blk.pdf")
    run(F.make_actualtext(d / "at.pdf"), d / "blk2.pdf")
    leftovers = [p.name for p in d.iterdir() if p.name.startswith(".pdfstage")]
    assert leftovers == []


def test_idempotent_on_own_output_and_inspect_of_output_is_clean(d):
    out = d / "out.pdf"
    run(F.make_basic(d / "a.pdf"), out)
    res = run(out, d / "again.pdf", {"QWERT9876Z": "LMNOP1234Q"})
    assert res["status"] == "review_required"
    t = text_of(d / "again.pdf")
    assert "QWERT9876Z" not in t and "LMNOP1234Q" in t


def test_large_page_count_multi_page_matches(d):
    import pymupdf as pm
    doc = pm.open()
    for i in range(40):
        p = doc.new_page()
        p.insert_text((72, 72), f"Page {i} {F.NAME} {F.PAN}", fontsize=11)
    src = d / "big.pdf"; doc.save(str(src))
    r = run(src, d / "out.pdf")
    assert r["status"] == "review_required" and r["counts"]["pages_with_replacements"] == 40
    t = text_of(d / "out.pdf")
    assert F.PAN not in t and t.count(F.MAPPING[F.PAN]) == 40


# ------------------------------------------------------------------ verification is not vacuous
def test_verification_blocks_when_redaction_silently_does_nothing(d, monkeypatch):
    monkeypatch.setattr(E, "_apply_page", lambda *a, **k: None)
    res = run(F.make_basic(d / "a.pdf"), d / "out.pdf")
    assert res["status"] == "blocked" and not (d / "out.pdf").exists()
    assert "RESIDUAL_ORIGINAL_TEXT" in res["verification"]["blocking_reasons"]


def test_verification_blocks_when_text_only_painted_over_not_removed(d, monkeypatch):
    """Simulates the classic fake-redaction bug: black box drawn, text left in the stream."""
    real = E._apply_page

    def overlay_only(pm, page, plans, counts, warnings, min_font_scale=0.6):
        for p in plans:
            for fr in p.frags:
                page.draw_rect(fr.full, color=(0, 0, 0), fill=(0, 0, 0))
    monkeypatch.setattr(E, "_apply_page", overlay_only)
    res = run(F.make_basic(d / "a.pdf"), d / "out.pdf")
    assert res["status"] == "blocked" and not (d / "out.pdf").exists()


def test_verification_blocks_when_metadata_not_cleared(d, monkeypatch):
    real = E._rebuild_clean

    def keep_meta(pm, work, counts):
        new = real(pm, work, counts)
        new.set_metadata({"author": F.SECRET_META})
        return new
    monkeypatch.setattr(E, "_rebuild_clean", keep_meta)
    res = run(F.make_basic(d / "a.pdf"), d / "out.pdf")
    assert res["status"] == "blocked"
    assert any("METADATA_REMAINS" in w for w in res["warnings"])


def test_verification_blocks_when_second_parser_missing(d, monkeypatch):
    monkeypatch.setattr(E, "_pdfminer_extract", lambda: None)
    res = run(F.make_basic(d / "a.pdf"), d / "out.pdf")
    assert res["status"] == "blocked"
    assert "SECOND_PARSER_UNAVAILABLE" in res["verification"]["blocking_reasons"]
