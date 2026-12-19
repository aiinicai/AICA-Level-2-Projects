"""Assemble the clean submission folder, scan it for secrets / sensitive data, and create the ZIP packages.

Usage:
  .venv\\Scripts\\python scripts\\make_submission.py [--out D:\\path\\Saurabh-Desai-DocVault-AI]
                                                  [--extra-terms FILE] [--exe-zip]

--extra-terms FILE  optional text file (kept OUTSIDE the submission) with one private term per line - for
                    example the developer's e-mail address, Windows account or computer name - that must not
                    appear anywhere in the package. The terms themselves are never printed.
--exe-zip           also zip dist\\DocVaultAI into <out>-win64-exe.zip (distributed separately).
"""
from __future__ import annotations

import argparse
import fnmatch
import io
import json
import os
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INCLUDE = ["README.md", "THIRD_PARTY_NOTICES.md", "requirements.txt", "pyproject.toml", ".gitignore", "setup.bat", "run.bat", "build.bat",
           "DocVaultAI.spec", "src", "tests", "assets", "samples", "docs", "scripts", "licences"]
EXCLUDE_GLOBS = ["__pycache__", "*.pyc", ".pytest_cache", "*.db", "*.db-wal", "*.db-shm", "*.sqlite", "*.dvbak",
                 "*.log", ".venv", "build", "dist", "*.dvtmp-*", "Thumbs.db", "desktop.ini", ".env"]

SECRET_PATTERNS = {
    "private key": re.compile(r"-----BEGIN (RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    "AWS key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "OpenAI/Anthropic-style key": re.compile(r"\bsk-(ant-)?[A-Za-z0-9_-]{20,}"),
    "Google API key": re.compile(r"AIza[0-9A-Za-z_-]{35}"),
    "GitHub token": re.compile(r"gh[pousr]_[A-Za-z0-9]{36}"),
    "Slack token": re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
    "hard-coded password": re.compile(r"(?i)\b(password|passwd|pwd|secret|api_key|apikey|token)\s*[:=]\s*['\"][^'\"\s]{6,}['\"]"),
    "e-mail address": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "Indian mobile number": re.compile(r"(?<![0-9A-Za-z])(\+91[\s-]?)?[6-9]\d{9}(?![0-9A-Za-z])"),
    "user-profile path": re.compile(r"(?i)[A-Z]:\\Users\\[^\\\s\"']+"),
    "real-looking PAN (not ZZZ test)": re.compile(r"\b(?!ZZZ)[A-Z]{3}[ABCFGHLJPT][A-Z]\d{4}[A-Z]\b"),
}
# Known, reviewed false positives (fictional sample identifiers and documentation examples)
ALLOW = [
    re.compile(r"AAPFU0939F"),           # public GSTIN check-character example used in tests/docs
    re.compile(r"AAAAA9999A"),           # PAN format example in a validation message
    re.compile(r"example\.(com|org)"),
    re.compile(r"pytest-dev|python\.org|noreply|users\.noreply"),
    # documented, non-secret test/demo values: test-suite backup password, screenshot-script backup password,
    # and the password of the synthetic "password-protected" sample PDF
    re.compile(r"Correct-Horse-42|Demo-Backup-2024|sample-password|sample-owner"),
]
TEXT_EXT = {".py", ".md", ".txt", ".toml", ".bat", ".spec", ".json", ".csv", ".xml", ".cfg", ".ini", ".yml",
            ".yaml", ".gitignore", ".html", ".qss", ""}


def excluded(rel: Path) -> bool:
    return any(fnmatch.fnmatch(part, g) for part in rel.parts for g in EXCLUDE_GLOBS)


def build_folder(out: Path) -> int:
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    n = 0
    for item in INCLUDE:
        src = ROOT / item
        if src.is_file():
            shutil.copy2(src, out / item); n += 1
        elif src.is_dir():
            for p in src.rglob("*"):
                rel = p.relative_to(ROOT)
                if excluded(rel) or not p.is_file():
                    continue
                dest = out / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, dest); n += 1
        else:
            print("WARNING: missing", item)
    return n


def file_text(p: Path) -> str | None:
    ext = p.suffix.lower()
    try:
        if ext in TEXT_EXT or p.name.startswith("."):
            return p.read_text(encoding="utf-8", errors="replace")
        if ext == ".pdf":
            from pypdf import PdfReader
            r = PdfReader(str(p))
            if r.is_encrypted:  # the synthetic password-protected sample: scan its raw bytes instead
                return p.read_bytes().decode("latin-1")
            meta = " ".join(str(v) for v in (r.metadata or {}).values())
            return meta + "\n" + "\n".join((pg.extract_text() or "") for pg in r.pages)
        if ext == ".docx":
            import docx
            d = docx.Document(str(p))
            cp = d.core_properties
            return f"{cp.author} {cp.last_modified_by}\n" + "\n".join(x.text for x in d.paragraphs)
        if ext == ".xlsx":
            import openpyxl
            wb = openpyxl.load_workbook(str(p), read_only=True)
            props = f"{wb.properties.creator} {wb.properties.lastModifiedBy}"
            return props + "\n" + "\n".join(" ".join(str(c) for c in row if c is not None)
                                            for ws in wb.worksheets for row in ws.iter_rows(values_only=True))
        if ext in {".png", ".jpg", ".jpeg", ".ico", ".tif", ".tiff"}:
            from PIL import Image
            with Image.open(p) as im:
                return " ".join(f"{k}={v}" for k, v in (im.info or {}).items() if isinstance(v, (str, bytes)))
    except Exception:  # noqa: BLE001 - unparseable file (e.g. the deliberately corrupt sample): scan raw bytes
        return p.read_bytes().decode("latin-1")
    raw = p.read_bytes()
    if b"\x00" not in raw[:8192]:  # other plain-text files (LICENSE.APACHE, .tally sample, ...)
        return raw.decode("utf-8", errors="replace")
    return None


def scan(out: Path, extra_terms: list[str]) -> dict:
    findings, scanned, binary_skipped = [], 0, []
    for p in sorted(out.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(out).as_posix()
        if rel.startswith("licences/texts/"):
            # upstream licence texts legitimately contain authors' e-mail addresses. Public form contact details must be scanned.
            pats = {k: v for k, v in SECRET_PATTERNS.items() if k not in ("e-mail address", "Indian mobile number")}
        else:
            pats = SECRET_PATTERNS
        text = file_text(p)
        if text is None:
            binary_skipped.append(rel)
            continue
        scanned += 1
        for name, rx in pats.items():
            for m in rx.finditer(text):
                ctx = text[max(0, m.start() - 30): m.end() + 30]
                if any(a.search(ctx) for a in ALLOW):
                    continue
                findings.append({"file": rel, "type": name, "match": m.group(0)[:80]})
        low = text.lower()
        for i, term in enumerate(extra_terms):
            if term.lower() in low:
                findings.append({"file": rel, "type": f"private term #{i + 1}", "match": "<hidden>"})
    return {"scanned_files": scanned, "not_text_scanned": binary_skipped, "findings": findings}


def make_zip(folder: Path, zip_path: Path) -> int:
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(folder.rglob("*")):
            if p.is_file():
                z.write(p, Path(folder.name) / p.relative_to(folder))
    return zip_path.stat().st_size


def make_exe_zip(dist: Path, zip_path: Path) -> int:
    """Zip the one-folder build together with third-party notices and licence texts (LGPL notice)."""
    if zip_path.exists():
        zip_path.unlink()
    top = Path(dist.name)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(dist.rglob("*")):
            if p.is_file():
                z.write(p, top / p.relative_to(dist))
        for name in ("THIRD_PARTY_NOTICES.md",):
            z.write(ROOT / name, top / name)
        for p in sorted((ROOT / "licences").rglob("*")):
            if p.is_file():
                z.write(p, top / "licences" / p.relative_to(ROOT / "licences"))
    return zip_path.stat().st_size


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT.parent / "Saurabh-Desai-DocVault-AI"))
    ap.add_argument("--extra-terms")
    ap.add_argument("--exe-zip", action="store_true")
    ap.add_argument("--exe-dir", default=str(ROOT / "dist" / "DocVaultAI"), help="one-folder build to zip")
    a = ap.parse_args()
    out = Path(a.out).resolve()
    if out == ROOT or ROOT in out.parents:
        sys.exit("The submission folder must be outside the development folder.")
    terms = []
    if a.extra_terms:
        terms = [t.strip() for t in Path(a.extra_terms).read_text(encoding="utf-8").splitlines() if t.strip()]
    n = build_folder(out)
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    result = scan(out, terms)
    print(f"submission folder: {out}  files: {n}  size: {size / 1e6:.2f} MB")
    print(f"scanned as text: {result['scanned_files']}  not text-scanned: {len(result['not_text_scanned'])}")
    for f in result["findings"]:
        print(f"  FINDING [{f['type']}] {f['file']}: {f['match']}")
    print("findings:", len(result["findings"]))
    if result["findings"]:
        print("ZIP NOT CREATED - review the findings above.")
        return 1
    zsize = make_zip(out, out.with_suffix(".zip"))
    print(f"ZIP: {out.with_suffix('.zip')}  {zsize / 1e6:.2f} MB")
    if a.exe_zip:
        dist = Path(a.exe_dir)
        if dist.exists():
            ez = out.parent / f"{out.name}-win64-exe.zip"
            print(f"EXE ZIP: {ez}  {make_exe_zip(dist, ez) / 1e6:.2f} MB")
        else:
            print("EXE ZIP skipped: dist\\DocVaultAI not found")
    report = {"folder": str(out), "files": n, "bytes": size, "scan": {k: v for k, v in result.items()}}
    (out.parent / f"{out.name}_scan_result.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
