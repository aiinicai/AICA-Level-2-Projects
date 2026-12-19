"""Tally backup recognition (company / FY / backup date / validity)."""
from __future__ import annotations
import os, re, zipfile, datetime
from . import patterns as P


def is_tally(name: str, ext: str, cfg) -> bool:
    t = cfg["tally"]
    if ext in t["extensions"]:
        return True
    low = name.lower()
    return ext in t["archive_ext"] and any(h in low for h in t["name_hints"])


def _company_from(path: str, name: str) -> str:
    stem = os.path.splitext(name)[0]
    stem = re.sub(r"(?i)tally|backup|bkp|\bdata\b|\bbak\b", " ", stem)
    stem = re.sub(r"\d{1,4}[-_.]\d{1,2}[-_.]\d{1,4}|\b20\d{6}\b|\b\d{8}\b|20\d{2}[-_]\d{2,4}|\bfy\b|\bay\b", " ", stem, flags=re.I)
    stem = re.sub(r"[_\-\.]+", " ", stem)
    stem = P.norm_name(stem)
    if len(stem) < 3 or stem.isdigit():  # Tally data folders are numeric ("10001"): use grandparent
        parts = [x for x in re.split(r"[\\/]", os.path.dirname(path)) if x]
        for cand in reversed(parts):
            n = P.norm_name(cand)
            if len(n) >= 3 and not n.isdigit() and n not in ("data", "tally", "tally erp 9", "tallyprime", "backup", "backups"):
                return n
        return stem or "unknown"
    return stem


def tally_info(path: str, name: str, ext: str, cfg, meta: dict | None = None) -> dict | None:
    if not is_tally(name, ext, cfg):
        return None
    d = P.find_date(name)
    if d is None:
        try:
            d = datetime.date.fromtimestamp(os.stat(path).st_mtime)
        except OSError:
            d = None
    fy, _, _ = P.find_fy_ay(name, filename=True)
    if not fy and d:
        y = d.year if d.month >= 4 else d.year - 1
        fy = f"{y}-{(y + 1) % 100:02d}"
    valid, why = True, "ok"
    try:
        size = os.path.getsize(path)
        if size == 0:
            valid, why = False, "empty file"
        elif ext in (".zip",):
            with zipfile.ZipFile(path) as z:
                bad = z.testzip()
                if bad:
                    valid, why = False, f"corrupt entry {bad}"
        else:
            with open(path, "rb") as f:
                head = f.read(4096)
            if head.count(b"\x00") == len(head):
                valid, why = False, "header is all zeros"
            elif size < 1024:
                valid, why = False, "suspiciously small"
    except Exception as e:  # noqa: BLE001
        valid, why = False, str(e)
    return {"company": _company_from(path, name), "fy": fy, "date": d.isoformat() if d else None,
            "valid": valid, "validity_note": why}
