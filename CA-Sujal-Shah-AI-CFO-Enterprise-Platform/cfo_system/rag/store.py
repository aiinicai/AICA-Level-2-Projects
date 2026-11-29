"""Policy knowledge base: loading, chunking, BM25 retrieval, citations and machine-readable policy thresholds.

Why BM25 and not embeddings?  It runs everywhere with zero downloads (important for a free, key-less deployment),
is deterministic and explainable to assessors.  Retrieved chunks are handed to the LLM (or the offline analyst) with
their citation ids so every statement can be traced back to a policy clause.
"""
from __future__ import annotations

import io
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_DIR = Path(__file__).resolve().parents[2] / "knowledge_base"
STOP = set("a an and are as at be by for from has have in is it its of on or that the this to was were will with not no any all must should may shall than then which who per into their there these those if each".split())
THRESH_RE = re.compile(r"^THRESHOLD\s+(?P<key>\w+)\s*=\s*(?P<val>-?[\d.,]+)\s*(?P<unit>[A-Za-z%]+)?\s*\|\s*(?P<desc>.+)$")


def tokenize(text: str) -> list[str]:
    toks = re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", text.lower())
    out = []
    for t in toks:
        if t in STOP or len(t) < 2:
            continue
        for suf in ("ing", "ed", "es", "s"):          # light stemming
            if len(t) > 5 and t.endswith(suf):
                t = t[: -len(suf)]
                break
        out.append(t)
    return out


@dataclass
class Chunk:
    cid: str
    doc_id: str
    title: str
    section: str
    text: str
    page: int | None = None

    @property
    def citation(self) -> str:
        sec = f" - {self.section}" if self.section else ""
        pg = f", p.{self.page}" if self.page else ""
        return f"[{self.doc_id}{sec}{pg}]"


@dataclass
class Hit:
    chunk: Chunk
    score: float


@dataclass
class Threshold:
    key: str
    value: float
    unit: str
    description: str
    citation: str


class KnowledgeBase:
    def __init__(self):
        self.chunks: list[Chunk] = []
        self.docs: dict[str, dict] = {}
        self.thresholds: dict[str, Threshold] = {}
        self._tf: list[Counter] = []
        self._df: Counter = Counter()
        self._len: list[int] = []
        self._avg = 0.0

    # ---------------------------------------------------------------- loading
    def add_text(self, doc_id: str, title: str, text: str, source: str = "built-in", pages: list[str] | None = None):
        self.docs[doc_id] = {"title": title, "source": source, "chars": len(text)}
        sections = pages if pages is not None else [text]
        for pno, body in enumerate(sections, 1):
            page = pno if pages is not None else None
            self._chunk(doc_id, title, body, page)
        self._reindex()

    def _chunk(self, doc_id, title, body, page):
        sec_title, buf = "", []

        def flush():
            txt = " ".join(buf).strip()
            if not txt:
                return
            words = txt.split()
            step, size = 110, 140
            for i in range(0, max(len(words), 1), step):
                piece = " ".join(words[i:i + size])
                if piece.strip():
                    self.chunks.append(Chunk(f"{doc_id}#{len(self.chunks)}", doc_id, title, sec_title, piece, page))
                if i + size >= len(words):
                    break

        for line in body.splitlines():
            ln = line.strip()
            m = THRESH_RE.match(ln)
            if m:
                try:
                    val = float(m["val"].replace(",", ""))
                except ValueError:
                    val = math.nan
                sec = f"{sec_title}" if sec_title else ""
                self.thresholds[m["key"]] = Threshold(m["key"], val, (m["unit"] or "").strip(), m["desc"].strip(),
                                                      f"[{doc_id}{' - ' + sec if sec else ''}]")
                buf.append(f"Threshold {m['key'].replace('_', ' ')} is {m['val']} {m['unit'] or ''}: {m['desc']}")
                continue
            if ln.startswith("#"):
                flush(); buf = []
                head = ln.lstrip("# ").strip()
                if not ln.startswith("# "):               # sub-heading becomes the section label
                    sec_title = head
                continue
            if ln:
                buf.append(ln)
        flush()

    def add_file(self, name: str, data: bytes):
        stem = Path(name).stem
        doc_id = re.sub(r"[^A-Za-z0-9\-]+", "_", stem)[:40] or "DOC"
        low = name.lower()
        if low.endswith((".md", ".txt")):
            self.add_text(doc_id, stem.replace("_", " "), data.decode("utf-8", "ignore"), "uploaded")
        elif low.endswith(".pdf"):
            from pypdf import PdfReader
            pages = [(p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages]
            if not any(pages):
                raise ValueError("This PDF has no text layer (scanned). Use the OCR page to extract text first.")
            self.add_text(doc_id, stem.replace("_", " "), "", "uploaded", pages=pages)
        elif low.endswith(".docx"):
            import docx
            d = docx.Document(io.BytesIO(data))
            text = "\n".join(("## " + p.text if p.style.name.lower().startswith("heading") else p.text) for p in d.paragraphs)
            self.add_text(doc_id, stem.replace("_", " "), text, "uploaded")
        else:
            raise ValueError("Supported policy formats: .md .txt .pdf .docx")
        return doc_id

    def _reindex(self):
        self._tf = [Counter(tokenize(c.title + " " + c.section + " " + c.text)) for c in self.chunks]
        self._len = [sum(t.values()) for t in self._tf]
        self._df = Counter()
        for t in self._tf:
            self._df.update(t.keys())
        self._avg = (sum(self._len) / len(self._len)) if self._len else 0.0

    # --------------------------------------------------------------- retrieval
    def search(self, query: str, k: int = 4, doc_filter: str | None = None, k1: float = 1.5, b: float = 0.75) -> list[Hit]:
        q = tokenize(query)
        n = len(self.chunks)
        if not q or n == 0:
            return []
        scores = []
        for i, tf in enumerate(self._tf):
            if doc_filter and self.chunks[i].doc_id != doc_filter:
                continue
            s = 0.0
            for term in q:
                f = tf.get(term, 0)
                if not f:
                    continue
                idf = math.log(1 + (n - self._df[term] + 0.5) / (self._df[term] + 0.5))
                s += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * self._len[i] / (self._avg or 1)))
            if s > 0:
                scores.append((s, i))
        scores.sort(reverse=True)
        return [Hit(self.chunks[i], round(s, 3)) for s, i in scores[:k]]

    def threshold(self, key: str, default: float | None = None) -> float | None:
        t = self.thresholds.get(key)
        return t.value if t and not math.isnan(t.value) else default

    def cite(self, key: str) -> str:
        t = self.thresholds.get(key)
        return t.citation if t else "[no policy reference]"

    def context_for(self, query: str, k: int = 4) -> str:
        """Text block for an LLM prompt: retrieved clauses with their citation ids."""
        return "\n".join(f"{h.chunk.citation}: {h.chunk.text}" for h in self.search(query, k))

    def doc_table(self):
        import pandas as pd
        return pd.DataFrame([{"Doc ID": d, "Title": v["title"], "Source": v["source"],
                              "Chunks": sum(1 for c in self.chunks if c.doc_id == d)} for d, v in self.docs.items()])


def load_default_kb(directory: Path | str | None = None) -> KnowledgeBase:
    kb = KnowledgeBase()
    folder = Path(directory) if directory else DEFAULT_DIR
    for f in sorted(folder.glob("*.md")):
        text = f.read_text(encoding="utf-8")
        title = next((ln.lstrip("# ").strip() for ln in text.splitlines() if ln.startswith("# ")), f.stem)
        doc_id = f.stem.split("_")[0]
        kb.add_text(doc_id, title, text, "built-in")
    return kb
