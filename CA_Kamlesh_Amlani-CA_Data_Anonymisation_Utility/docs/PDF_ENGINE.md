# PDF Anonymisation & Security Engine — technical documentation

Component: `plugins/pdf_engine.py` v1.0.0-rc1 (contract v1.0)
Owner: Claude (PDF plugin only). Integrator: ChatGPT.
Status: **release candidate for integration. NOT production-certified. NOT proof of anonymity.**
Synthetic data only. Test record: `docs/PDF_TEST_RESULTS.txt`.

---

## 1. What is delivered

| File | Purpose |
|---|---|
| `plugins/pdf_engine.py` | The plugin. Public API exactly as PLUGIN_INTERFACE.md: `inspect_pdf`, `anonymise_pdf`. |
| `tests/test_pdf_engine.py` | 59 pytest tests (acceptance gates for the PDF row + mutation tests). |
| `tests/pdf_fixtures.py` | Synthetic fixture generator (all names/PAN/TAN/amounts invented). |
| `fixtures/*.pdf` | 14 pre-generated synthetic PDFs for manual review (incl. encrypted, scanned, hidden layer). Password of `synthetic_encrypted_pw-Test123.pdf` is `Test123`. |
| `requirements-pdf.txt` / `requirements-pdf-test.txt` | Runtime / test dependencies. |
| `docs/PDF_ENGINE.md`, `docs/PDF_TEST_RESULTS.txt` | This document; executed test output. |

## 2. Public interface (unchanged)

```python
inspect_pdf(source: Path, *, password: str | None = None) -> dict
# {"pages": int, "text": str, "warnings": list[str], "blocked": bool}

anonymise_pdf(source: Path, destination: Path, *, replacements: dict[str, str],
              password: str | None = None) -> dict
# {"status": "review_required" | "blocked", "warnings": [...], "counts": {str:int}, "verification": {...}}
```

* `status` is **never** anything but `review_required` or `blocked`. There is no "ok/anonymous" state.
* **Blocked** = nothing is published at `destination`; returned as a normal result with `verification["blocking_reasons"]` (stable codes).
* **Raised** (sanitised fixed messages, no paths/values/passwords): `PdfInputError` (bad/missing/corrupt source, bad mapping, bad destination folder), `PdfPasswordError` (missing/incorrect password), `PdfDestinationExistsError`, and generic `PdfEngineError` (unexpected failure; underlying message deliberately dropped). All derive from `PdfEngineError`.
* `warnings` are strings of the form `CODE: description` with page numbers/counts only. `counts` values are ints with category labels (no per-value counts).

## 3. Pipeline (what actually happens)

1. Validate mapping (str→str; empty key rejected; keys whitespace-canonicalised; conflicting canonical duplicates rejected) and destination (must not exist, not a symlink, folder must exist, ≠ source).
2. Read source into memory, hash it, open **from memory** (the source file is never opened for writing). Authenticate if encrypted (password kept in memory only).
3. Analyse: text per page, images, scanned pages, hidden-text heuristics, annotations/links/forms/attachments/bookmarks/XMP/layers/active content/signatures. Block on: scanned or graphics-only pages, any embedded image, optional-content layers, no extractable text.
4. Strip annotations, form fields and links from the working copy; re-extract text (this is the baseline for verification).
5. Match: per text block, whitespace-flexible (`\s+` between tokens), case-sensitive, **one pass** regex with keys ordered **longest first** ⇒ longest-first, left-to-right, non-overlapping, **non-cascading** (replacements are never rescanned). Matches may span lines inside a block.
6. Redact: genuine content-stream text removal (`apply_redactions(text=REMOVE)`, images/line-art untouched) on a narrow band around the matched glyphs; then insert the replacement text as real text at the original baseline, same colour, closest base-14 family/weight/slant, original size (shrunk to ≥60 % if wider; flagged), right-aligned if it was a right-aligned numeric token.
7. Rebuild: copy pages into a **new** document (drops catalog-level names/JS/OpenAction/AcroForm/outlines/XMP/attachments/old revisions), null page-level `Thumb/AA/Metadata/PieceInfo/B/Annots`, clear Info + XMP, save with garbage-collection level 4 (no incremental data).
8. Stage in the destination folder (`.pdfstage-<random>.tmp`, mode 0600), **verify the staged file after reopening it** (below), then publish with an atomic no-overwrite hard link (fallback: exclusive create + replace). Stage is removed; if unpublished it is zero-overwritten first (best effort).

## 4. Verification performed on the reopened output (all must pass or output is blocked)

* Reopens; unencrypted; page count equal.
* **Two independent text extractors** (PyMuPDF and pdfminer.six): no mapping key (case-insensitive, whitespace-collapsed; whitespace-removed for keys ≥ 8 chars) occurs more often than it does in the *expected substituted text*. This is what catches missed, case-variant, cross-block and off-page matches (pdfminer sees off-page text PyMuPDF cannot).
* **Text integrity**: non-whitespace character multiset of output equals the expected substituted text per page (detects collateral deletion/unexpected text).
* **Decoded object scan**: every object dictionary and decoded stream (not raw bytes only) scanned for key variants (UTF-8, cp1252, UTF-16 BE/LE ± BOM, hex-string forms, PDF-escaped). Keys < 6 chars, purely numeric-looking keys (collide with coordinates) and keys that appear inside any replacement value are **skipped by this scan** (counted in `raw_scan_keys_skipped`; text-layer check still applies).
* **Forbidden structures** absent: JavaScript/JS/OpenAction/AA/Launch/URI/SubmitForm/EmbeddedFile(s)/Filespec/AcroForm/XFA/OCProperties/Metadata/Outlines/StructTreeRoot/Thumb/PieceInfo/Names/Dests/Annots/RichMedia/etc.
* Info dictionary empty, XMP gone, no attachments, annotations, links, widgets, layers, bookmarks, images.
* Every page renders; source hash unchanged.

The suite includes **mutation tests** proving the verifier fires when redaction does nothing, when text is only painted over (fake redaction), when metadata survives, and when the second parser is missing.

## 5. Behaviour on special content

| Content | Behaviour |
|---|---|
| Scanned / image-only page | **Blocked** (no OCR, no image redaction). |
| Text + any embedded image (even a logo) | **Blocked** — images may carry identifiers invisible to text matching. |
| Optional-content layers (OCG) | **Blocked**. |
| Metadata, XMP, bookmarks, links, annotations, attachments, JS, signatures | **Removed**, reported in warnings/counts. Attachments are deleted, not anonymised. |
| Form fields | **Removed** (not flattened) — visible form text is lost; warned. |
| White / tiny text | Treated as ordinary text (replaced); warned `HIDDEN_TEXT_SUSPECTED`. |
| Text outside the page area | Cannot be redacted ⇒ verification **blocks** (tested). |
| `/ActualText` marked content carrying an original | Not removed by redaction ⇒ raw-object scan **blocks** (tested). |
| Rotated pages; rotated text | **Tested:** a 90° page rotation and one 90° text line. 180°/270° text is implemented but **untested**. Arbitrary-angle or vertical-writing text is not replaced ⇒ blocked at verification if it matched. |
| Key inside a longer word (`Ravi` in `Ravindra`) | Replaced literally (consistent with TXT/JSON literal semantics); **flagged** `AMBIGUOUS_EMBEDDED_MATCHES`. |
| Replacement wider than original | Shrunk to ≥60 % then flagged `LAYOUT_SHRUNK` / `LAYOUT_OVERFLOW`; may overlap neighbours. |
| Match spanning lines | Replaced; text placed on first line, other fragments blanked; flagged. |
| Replacement containing chars outside base-14 fonts (₹, Devanagari, …) | **Blocked** (`UNSUPPORTED_REPLACEMENT_CHARACTERS`). |
| Encrypted source | Needs password; output is **unencrypted** (warned). Permission flags are not enforced/propagated. |

## 6. Security limitations (read before use)

1. **Nothing here proves anonymity.** Verification only shows that the *caller's listed strings* are absent from what two parsers and a stream scan can see. Unlisted identifiers, context, layout, writing style, amounts, dates and combinations can still identify a person. Human review is mandatory.
2. **Only strings in the mapping are handled.** Discovery is the caller's job; `inspect_pdf().text` is provided for it.
3. **Text rendered as vector outlines, Type 3 glyph procedures, or text inside images is invisible to matching.** Image-bearing and graphics-only pages are blocked, but a text page that draws a name as vector paths would pass undetected.
4. **Glyph-ID-encoded text** (Identity-H fonts without usable ToUnicode) is not found by the raw scan and is found by the extractors only if they can map it.
5. **Short / numeric keys** are verified on the text layer only (see §4).
6. **Embedded fonts** from the source remain (needed for untouched text). They can reveal the set of characters used, not strings.
7. **Secure deletion is best effort.** Staging-file zeroing is not guaranteed on SSD/journaling/cloud-synced folders. The source bytes and extracted text live in process memory until garbage-collected; no memory scrubbing.
8. No timeout, page cap (300 MB size cap only) or decompression-bomb defence; malicious PDFs are not a supported input (PyMuPDF/MuPDF parser attack surface applies).
9. Tagged-PDF structure/accessibility, PDF/A conformance, bookmarks and links are dropped.
10. Digital signatures are destroyed (expected).
11. Redaction band heuristic: a tight neighbouring line could in principle lose glyphs; the integrity check blocks if that happens (not seen in fixtures, but fixtures are simple).
12. Reading order in the output text layer: replacement text is appended to the page content stream, so **unsorted** extraction lists replacements after surrounding text (e.g. `Assessee: \n PAN:` … `Amit Verma Nair`). Spatially sorted extraction (and `inspect_pdf().text`, which sorts) reads correctly; the visual layout is correct. Downstream tools that rely on stream order may be affected.
13. Replacement fonts are the PDF base-14 (Helvetica/Times/Courier) — original typeface is not preserved; width differs; non-Latin and ₹ unsupported.

## 7. Untested / not claimed

* **Windows 10/11 never run** (tests executed on Linux x86-64 only). Path, file-locking, AV-scanner and hard-link behaviour on NTFS/network/OneDrive folders are untested; the no-hard-link fallback is unit-tested with a mock only.
* **No PyInstaller/EXE build attempted.** Likely needs `--collect-all pymupdf` and pdfminer data files; unverified.
* **No real-world PDFs.** Bank statements, 26AS/AIS/TIS PDFs, Tally PDFs, scanned-then-OCR'd PDFs, multi-column or tabular real layouts, complex fonts, Indian-language documents: untested. Fixtures are simple reportlab/PyMuPDF documents.
* **No integration with ChatGPT's core/mapping/TXT/JSON code.** The "same replacement across TXT/JSON/PDF" gate is covered only by a *simulation* that proves the PDF engine applies the supplied mapping verbatim; the real end-to-end gate is **open**.
* No adobe/Foxit/Edge rendering checks beyond PyMuPDF rendering; no PDF validator (qpdf/veraPDF) run.
* No performance testing beyond a 40-page file; no memory profiling.
* No fuzzing, no malformed-PDF corpus.
* Python 3.11 and 3.13 tested; other versions not.

## 8. Proposed deviations / clarifications (need ChatGPT's approval — none change the public signatures)

1. **Blocked outcomes are returned; invalid input is raised.** The contract allows both; stated here so the GUI handles both paths.
2. **Exception classes** `PdfEngineError` (+ `PdfInputError`, `PdfPasswordError`, `PdfDestinationExistsError`) — additive; GUI may catch the base class.
3. **Matching semantic**: keys are matched whitespace-flexibly (`\s+`) and case-sensitively; keys equal after whitespace canonicalisation but with different values raise `PdfInputError`. This is slightly looser than strictly "literal" and should be mirrored (or consciously not) in the TXT/JSON processors to keep outputs consistent.
4. **Extra keys** in `counts` and `verification` (all ints/bools/short strings, none sensitive): see §10. GUI should treat unknown keys as informational.
5. **Hard-block policy on any embedded image** is stricter than the minimum. Proposal for a later contract revision: optional keyword `image_policy="block"|"strip"` (strip = remove images, warn). Not implemented.
6. **Proposal**: bundle one OFL Unicode font (e.g. Noto Sans) to support ₹ and Devanagari replacements. Not implemented; needs a font-licence decision and asset packaging.
7. **Proposal**: pass the discovery matches' locations back to the GUI for side-by-side review. Not implemented.
8. `inspect_pdf().text` uses spatial sorting; the engine's internal matching uses stream order per block.
9. Extra test-only files (`pdf_fixtures.py`, `requirements-pdf-test.txt`, this doc and results) beyond the five listed deliverables.

## 9. Licensing — **decision needed before distributing an EXE**

* **PyMuPDF (MuPDF) is AGPL-3.0, or a paid commercial licence from Artifex.** Using it internally inside a firm is generally treated differently from distributing it, but *giving the EXE to clients, staff of other entities, or hosting it* may trigger AGPL source-offer obligations for the whole application. This is a legal question — I am not a lawyer; obtain advice or buy the commercial licence if the utility will be distributed.
* pdfminer.six — MIT. reportlab — BSD (tests only). pikepdf — MPL-2.0 (tests only). pypdf — BSD (tests only).
* The engine isolates all PyMuPDF use in `plugins/pdf_engine.py`, so a permissive-licence backend could replace it, but no equally capable permissive library for *true redaction + text insertion* was identified; an alternative backend would be a rewrite and would need to pass the same tests.

## 10. Reference: result keys (informational)

`counts` (ints): `pages, mapping_entries, replacements_applied, pages_with_replacements, mapping_keys_not_found, ambiguous_embedded_in_word, overlap_conflicts, cross_line_matches, layout_shrunk, layout_overflow, unsupported_direction_matches, very_short_keys, annotations_removed, links_removed, form_fields_removed, embedded_files_removed, bookmarks_removed, metadata_cleared, warnings_total`.

`verification`: `engine_version, contract_version, source_sha256_prefix, source_unchanged, reopened, unencrypted, page_count_matches, second_parser, residual_original_text_hits, text_integrity_pages_mismatch, forbidden_structures_found, raw_decoded_object_leaks, raw_scan_keys_checked, raw_scan_keys_skipped, metadata_empty, xmp_removed, attachments_removed, annotations_removed, links_removed, forms_removed, layers_removed, bookmarks_removed, no_images, render_check, residual_scan_is_not_proof_of_anonymity, verified, output_sha256_prefix, blocking_reasons`.

Blocking-reason codes: `SCANNED_OR_IMAGE_ONLY_PAGES, EMBEDDED_IMAGES, HIDDEN_LAYERS, NO_EXTRACTABLE_TEXT, UNSUPPORTED_REPLACEMENT_CHARACTERS, RESIDUAL_ORIGINAL_TEXT, TEXT_INTEGRITY_MISMATCH, RAW_OBJECT_LEAK, FORBIDDEN_STRUCTURE, CONTENT_REMAINS, METADATA_REMAINS, UNREADABLE_STREAMS, SECOND_PARSER_UNAVAILABLE, SECOND_PARSER_FAILED, RENDER_FAILED, SOURCE_CHANGED, VERIFICATION_FAILED`.

## 11. Integration notes for ChatGPT

* Call `inspect_pdf` → run discovery on `text` → build the shared mapping (include **every** representation, e.g. amounts as printed `1,23,456.00` *and* any variants such as `123456.00`, upper-case forms of names, PAN with spaces) → user review → `anonymise_pdf`.
* A `blocked` result with `RESIDUAL_ORIGINAL_TEXT` usually means a missing variant in the mapping; add it and rerun (the failed run published nothing).
* Keep `warnings` in the GUI review; `counts`/`verification` are safe to write to reports (no original values). Do not log `inspect_pdf().text`.
* Destination must be a new filename; choose a name that carries no client identifier (the engine never echoes paths).
* Run the PDF tests in your CI: `python -m pytest tests/test_pdf_engine.py` (needs `requirements-pdf-test.txt`). Put `tests/` on `sys.path` or keep the layout.
* PyInstaller: collect PyMuPDF and pdfminer data (unverified, see §7).

## 12. Changelog

* **1.0.0-rc1** — first release candidate. Bug found and fixed during development by executed runs: published file was zeroed by staging cleanup because stage and destination were hard links (regression test `test_published_output_not_corrupted_by_stage_cleanup`); form widgets survived rebuild; case-variants slipped past verification; encryption warning lost after authentication; off-page and ActualText leaks found by the second parser / raw scan (now deliberate blocks).
