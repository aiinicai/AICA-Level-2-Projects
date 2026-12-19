"""Hashing helpers: cheap partial hash first, full SHA-256 only when candidates collide."""
from __future__ import annotations
import hashlib, os
from concurrent.futures import ThreadPoolExecutor, as_completed


def cpu_workers(n: int = 0) -> int:
    return n if n > 0 else max(2, (os.cpu_count() or 4))


def partial_hash(path: str, size: int, n: int = 65536) -> str:
    h = hashlib.sha256()
    h.update(str(size).encode())
    with open(path, "rb") as f:
        h.update(f.read(n))
        if size > 3 * n:
            f.seek(size // 2 - n // 2)
            h.update(f.read(n))
        if size > 2 * n:
            f.seek(max(0, size - n))
            h.update(f.read(n))
    return h.hexdigest()[:32]


def full_sha256(path: str, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def parallel_map(fn, items, workers: int = 0, cancel=None, on_result=None):
    """Run fn(item) across threads (hashlib/IO release the GIL). Yields (item, result|None, error|None)."""
    items = list(items)
    out = []
    with ThreadPoolExecutor(max_workers=cpu_workers(workers)) as ex:
        it = iter(items)
        pending = {}
        window = cpu_workers(workers) * 4

        def submit_more():
            while len(pending) < window:
                if cancel is not None and cancel.is_set():
                    return
                try:
                    x = next(it)
                except StopIteration:
                    return
                pending[ex.submit(fn, x)] = x
        submit_more()
        while pending:
            for fut in as_completed(list(pending)):
                x = pending.pop(fut)
                try:
                    r, e = fut.result(), None
                except Exception as exc:  # noqa: BLE001
                    r, e = None, str(exc)
                if on_result:
                    on_result(x, r, e)
                out.append((x, r, e))
                submit_more()
                break
    return out
