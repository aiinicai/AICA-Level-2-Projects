"""Test helpers: build Line objects from plain strings (no PDF needed)."""
from __future__ import annotations

from core.layout import build_lines
from core.models import Word


def make_lines(rows: list[list[str]], page: int = 0, top0: float = 40.0, step: float = 14.0, size: float = 9.0):
    """Each row is a list of cell strings; cells are placed with a wide gap between them."""
    words: list[Word] = []
    y = top0
    for row in rows:
        x = 40.0
        for cell in row:
            for tok in cell.split():
                w = len(tok) * size * 0.5
                words.append(Word(tok, x, x + w, y, y + size, 1.0, page))
                x += w + size * 0.3
            x += size * 2.5
        y += step
    return build_lines(words, page), {page: (595.0, 842.0)}
