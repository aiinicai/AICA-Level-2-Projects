from __future__ import annotations

import io
import re
from typing import Any

from pypdf import PdfReader


def extract_notice_text(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def classify_notice(text: str) -> str:
    upper = text.upper()
    if "DRC-01" in upper or "DRC 01" in upper:
        return "DRC-01"
    if "ASMT-10" in upper:
        return "ASMT-10"
    return "SCN"


def chunk_text(text: str, source: str, max_len: int = 1200) -> list[dict[str, Any]]:
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    chunks: list[dict[str, Any]] = []
    buf = ""
    idx = 0
    for p in paragraphs:
        if len(buf) + len(p) > max_len and buf:
            chunks.append({"source": source, "content": buf, "meta": {"chunk_index": idx}})
            idx += 1
            buf = p
        else:
            buf = f"{buf}\n\n{p}".strip() if buf else p
    if buf:
        chunks.append({"source": source, "content": buf, "meta": {"chunk_index": idx}})
    return chunks


def extract_allegations(text: str) -> list[dict[str, Any]]:
    allegations: list[dict[str, Any]] = []
    patterns = [
        r"(?:Allegation|Charge|Demand)\s*(?:No\.?|#)?\s*(\d+)[:\.\-\s]+(.+?)(?=(?:Allegation|Charge|Demand)\s*(?:No\.?|#)?\s*\d+|$)",
    ]
    for pat in patterns:
        for m in re.finditer(pat, text, re.I | re.S):
            body = m.group(2).strip()
            amt = None
            am = re.search(r"(?:Rs\.?|INR)\s*([\d,]+(?:\.\d+)?)", body, re.I)
            if am:
                amt = float(am.group(1).replace(",", ""))
            theme = "itc_mismatch" if re.search(r"itc|input tax|2b|3b", body, re.I) else "general"
            allegations.append(
                {
                    "seq": int(m.group(1)),
                    "text": body[:4000],
                    "amount": amt,
                    "theme": theme,
                }
            )
    if not allegations:
        for i, block in enumerate(chunk_text(text, "notice", 800)[:5], start=1):
            allegations.append(
                {
                    "seq": i,
                    "text": block["content"],
                    "amount": None,
                    "theme": "itc_mismatch" if "itc" in block["content"].lower() else "general",
                }
            )
    return allegations


def parse_recon_file(data: bytes, filename: str) -> list[dict[str, Any]]:
    import pandas as pd

    ext = filename.lower().split(".")[-1]
    if ext in ("xlsx", "xls"):
        df = pd.read_excel(io.BytesIO(data))
    else:
        df = pd.read_csv(io.BytesIO(data))
    chunks = []
    text = df.to_csv(index=False)
    for ch in chunk_text(text, "gstr_recon", 1500):
        chunks.append(ch)
    return chunks