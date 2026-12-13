#!/usr/bin/env python3
"""
PDF Toolkit - command line.  Same engine as the desktop app.

Examples
  python3 pdf_cli.py merge a.pdf b.pdf receipt.jpg -o merged.pdf
  python3 pdf_cli.py split big.pdf --ranges "1-3, 4-end"
  python3 pdf_cli.py split big.pdf --max-mb 4.5
  python3 pdf_cli.py redact kyc.pdf -o kyc_redacted.pdf --preset PAN --preset Aadhaar --term "Ramesh Kumar"
  python3 pdf_cli.py redact scan.pdf -o out.pdf --area "1:40,60,560,120"     (page:x0,y0,x1,y1 in points)
  python3 pdf_cli.py compress scan.pdf -o small.pdf --level strong
  python3 pdf_cli.py excel statement.pdf -o statement.xlsx --detect text

Add --password XXXX for password-protected PDFs.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pdf_engine as E  # noqa: E402


def progress(fraction, message):
    print(f"\r  [{int(fraction * 100):3d}%] {message[:60]:<60}", end="", flush=True)
    if fraction >= 1:
        print()


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pdf_cli.py", description="PDF Toolkit command line",
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    m = sub.add_parser("merge", help="merge PDFs / images")
    m.add_argument("inputs", nargs="+")
    m.add_argument("-o", "--output", required=True)
    m.add_argument("--no-bookmarks", action="store_true")

    s = sub.add_parser("split", help="split a PDF")
    s.add_argument("input")
    s.add_argument("-d", "--out-dir")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--each", action="store_true", help="every page separately")
    g.add_argument("--ranges", help='one file per range, e.g. "1-3, 4-end"')
    g.add_argument("--every", type=int, help="N pages per file")
    g.add_argument("--extract", help='pages into one file, e.g. "1, 3, 5-7"')
    g.add_argument("--max-mb", type=float, help="maximum size of each part in MB")

    r = sub.add_parser("redact", help="permanently redact text / areas")
    r.add_argument("input")
    r.add_argument("-o", "--output", required=True)
    r.add_argument("--term", action="append", default=[], help="word or phrase (repeatable)")
    r.add_argument("--preset", action="append", default=[], choices=list(E.PRESET_PATTERNS),
                   help="built-in identifier pattern (repeatable)")
    r.add_argument("--regex", action="append", default=[], help="custom regular expression (repeatable)")
    r.add_argument("--area", action="append", default=[], help="page:x0,y0,x1,y1 in points, page from 1")
    r.add_argument("--ocr", action="store_true", help="also read scanned images with Tesseract")
    r.add_argument("--keep-metadata", action="store_true")
    r.add_argument("--keep-bookmarks", action="store_true", help="keep bookmarks/tags (redacted text is blanked in titles)")
    r.add_argument("--boxes-only", action="store_true", help="don't search for boxed text elsewhere")
    r.add_argument("--no-deep-clean", action="store_true")
    r.add_argument("--remove-hidden-text", action="store_true")
    r.add_argument("--white", action="store_true", help="white boxes instead of black")

    c = sub.add_parser("compress", help="reduce file size")
    c.add_argument("input")
    c.add_argument("-o", "--output", required=True)
    c.add_argument("--level", choices=list(E.COMPRESSION_LEVELS), default="medium")
    c.add_argument("--gray", action="store_true")
    c.add_argument("--strip-metadata", action="store_true")

    x = sub.add_parser("excel", help="extract tables to Excel")
    x.add_argument("input")
    x.add_argument("-o", "--output", required=True)
    x.add_argument("--pages", default="")
    x.add_argument("--detect", choices=list(E.DETECTION_MODES), default="auto")
    x.add_argument("--layout", choices=list(E.EXCEL_LAYOUTS), default="per_table")
    x.add_argument("--no-numbers", action="store_true")
    x.add_argument("--ocr", action="store_true")

    for p in (m, s, r, c, x):
        p.add_argument("--password", help="password of an encrypted PDF")
    a = ap.parse_args(argv)

    try:
        if a.cmd == "merge":
            pw = {p: a.password for p in a.inputs} if a.password else {}
            res = E.merge_pdfs(a.inputs, a.output, passwords=pw, bookmarks=not a.no_bookmarks, progress=progress)
            print(f"Merged {res['files']} files, {res['pages']} pages -> {res['output']}")

        elif a.cmd == "split":
            mode, value = (("each", None) if a.each else ("ranges", a.ranges) if a.ranges else
                           ("every_n", a.every) if a.every else ("extract", a.extract) if a.extract else
                           ("size", a.max_mb))
            out_dir = a.out_dir or str(Path(a.input).with_name(Path(a.input).stem + " - split"))
            res = E.split_pdf(a.input, out_dir, mode, value, password=a.password, progress=progress)
            for w in res["warnings"]:
                print("WARNING:", w)
            print(f"{len(res['outputs'])} file(s) in {res['folder']}")

        elif a.cmd == "redact":
            areas = {}
            for item in a.area:
                page, coords = item.split(":", 1)
                areas.setdefault(int(page) - 1, []).append(tuple(float(v) for v in coords.split(",")))
            spec = E.RedactionSpec(terms=a.term, patterns=[E.PRESET_PATTERNS[p][0] for p in a.preset] + a.regex,
                                   areas=areas, use_ocr=a.ocr, everywhere=not a.boxes_only)
            warning = E.redaction_self_test()
            if warning:
                print("WARNING:", warning)
            res = E.redact_pdf(a.input, a.output, spec, password=a.password,
                               fill=(1, 1, 1) if a.white else (0, 0, 0),
                               remove_metadata=not a.keep_metadata, deep_clean=not a.no_deep_clean,
                               remove_navigation=not a.keep_bookmarks,
                               remove_hidden_text=a.remove_hidden_text, progress=progress)
            print(f"{res['text_hits']} match(es), {res['area_boxes']} box(es) removed on pages {res['pages_redacted']}")
            if res["bookmarks_removed"]:
                print(f"{res['bookmarks_removed']} bookmark(s), page labels and tags removed")
            for w in res["warnings"]:
                print("WARNING:", w)
            if res["scanned_pages"]:
                print("Scanned pages without text (use --area or --ocr):", res["scanned_pages"])
            if res["leftovers"]:
                print("CHECK - still found in output:")
                for item in res["leftovers"]:
                    print("  ", item)
                return 2
            print("Verified: nothing redacted can be found in", res["output"])

        elif a.cmd == "compress":
            res = E.compress_pdf(a.input, a.output, a.level, grayscale=a.gray,
                                 remove_metadata=a.strip_metadata, password=a.password, progress=progress)
            print(f"{E.human_size(res['original_size'])} -> {E.human_size(res['new_size'])} "
                  f"({res['saved_pct']:.0f}% smaller) -> {res['output']}")

        elif a.cmd == "excel":
            res = E.pdf_to_excel(a.input, a.output, pages=a.pages, detection=a.detect, layout=a.layout,
                                 convert_numbers=not a.no_numbers, use_ocr=a.ocr, password=a.password,
                                 progress=progress)
            for note in res["notes"]:
                print("NOTE:", note)
            print(f"{res['tables']} table(s) from {res['pages']} page(s) -> {res['output']}")
    except E.PDFToolError as exc:
        print("\nERROR:", exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
