"""Expense-type prediction that learns from confirmed lines.

Before enough history exists, predictions come from Admin-maintained keywords on each expense type.
As employees confirm lines, a text classifier (TF-IDF words and character n-grams with logistic
regression) is trained on the receipt text, vendor and purpose, and blended with the keywords.
"""
from __future__ import annotations

import json
import logging
import re
import threading
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import MODEL_DIR
from ..models import ExpenseType, LineItem, ModelRun

log = logging.getLogger("expensezest.ai")
MODEL_PATH = MODEL_DIR / "type_model.joblib"
MIN_SAMPLES = 12
_lock = threading.Lock()
_cache: dict = {}


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z][a-z0-9]+", (text or "").lower()))


def line_text(receipt_text: str, purpose: str, vendor: str = "") -> str:
    return " ".join(x for x in (vendor, receipt_text, purpose) if x)[:6000]


def keyword_scores(db: Session, text: str) -> dict[int, float]:
    toks = _tokens(text)
    low = (text or "").lower()
    scores: dict[int, float] = {}
    for et in db.scalars(select(ExpenseType).where(ExpenseType.active.is_(True))):
        words = [w.strip().lower() for w in (et.keywords or "").split(",") if w.strip()]
        words += [w for w in re.findall(r"[a-z]{4,}", et.name.lower())]
        hits = 0.0
        for w in set(words):
            if " " in w:
                hits += 1.5 if w in low else 0
            elif w in toks:
                hits += 1.0
        if hits:
            scores[et.id] = hits
    total = sum(scores.values())
    return {k: v / total for k, v in scores.items()} if total else {}


def _load():
    with _lock:
        if "model" in _cache and _cache.get("mtime") == (MODEL_PATH.stat().st_mtime if MODEL_PATH.exists() else None):
            return _cache["model"], _cache["meta"]
        if not MODEL_PATH.exists():
            _cache.update(model=None, meta={}, mtime=None)
            return None, {}
        import joblib
        bundle = joblib.load(MODEL_PATH)
        _cache.update(model=bundle["model"], meta=bundle["meta"], mtime=MODEL_PATH.stat().st_mtime)
        return bundle["model"], bundle["meta"]


def predict(db: Session, text: str, top: int = 3) -> list[dict]:
    """Return the most likely expense types with a confidence between 0 and 1."""
    kw = keyword_scores(db, text)
    model, meta = _load()
    combined: dict[int, float] = {}
    if model is not None and text.strip():
        probs = model.predict_proba([text])[0]
        classes = [int(c) for c in model.classes_]
        weight = 0.8 if meta.get("samples", 0) >= 80 else 0.6
        for c, p in zip(classes, probs):
            combined[c] = weight * float(p)
        for c, p in kw.items():
            combined[c] = combined.get(c, 0.0) + (1 - weight) * p
    else:
        # keywords only: damp confidence because no learning has happened yet
        combined = {c: p * (0.85 if len(kw) == 1 else 0.7) for c, p in kw.items()}
    active = {t.id: t.name for t in db.scalars(select(ExpenseType).where(ExpenseType.active.is_(True)))}
    ranked = sorted(((c, p) for c, p in combined.items() if c in active), key=lambda x: x[1], reverse=True)[:top]
    return [{"type_id": c, "name": active[c], "confidence": round(p, 3),
             "source": "model" if model is not None else "keywords"} for c, p in ranked]


def training_rows(db: Session) -> list[tuple[str, int]]:
    stmt = select(LineItem).where(LineItem.expense_type_id.is_not(None))
    rows = []
    for li in db.scalars(stmt).unique():
        vendor = (json.loads(li.predicted_fields_json or "{}") or {}).get("vendor") or ""
        text = line_text(li.receipt_text, li.purpose, vendor)
        if text.strip():
            rows.append((text, li.expense_type_id))
    return rows


def train(db: Session) -> ModelRun:
    rows = training_rows(db)
    labels = {y for _, y in rows}
    run = ModelRun(kind="type_classifier", trained_at=datetime.now(), samples=len(rows))
    if len(rows) < MIN_SAMPLES or len(labels) < 2:
        run.status = "insufficient_data"
        run.notes = f"Needs at least {MIN_SAMPLES} confirmed lines across 2 or more types (has {len(rows)})."
        db.add(run)
        return run
    try:
        import joblib
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.model_selection import StratifiedKFold, cross_val_score
        from sklearn.pipeline import FeatureUnion, Pipeline

        def make():
            return Pipeline([
                ("features", FeatureUnion([
                    ("words", TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True)),
                    ("chars", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1, sublinear_tf=True)),
                ])),
                ("clf", LogisticRegression(max_iter=2000, class_weight="balanced", C=4.0)),
            ])

        X, y = [r[0] for r in rows], [r[1] for r in rows]
        counts = {c: y.count(c) for c in labels}
        # Cross-validate on the types that have at least 3 examples
        keep = {c for c, n in counts.items() if n >= 3}
        if len(keep) >= 2:
            Xk = [x for x, c in zip(X, y) if c in keep]
            yk = [c for c in y if c in keep]
            folds = min(5, min(counts[c] for c in keep))
            run.accuracy = float(cross_val_score(make(), Xk, yk, cv=StratifiedKFold(folds, shuffle=True,
                                                                                     random_state=7)).mean())
        model = make().fit(X, y)
        meta = {"samples": len(rows), "classes": sorted(labels), "trained_at": run.trained_at.isoformat(),
                "accuracy": run.accuracy}
        joblib.dump({"model": model, "meta": meta}, MODEL_PATH)
        _cache.clear()
        run.status = "ok"
        run.notes = f"{len(labels)} expense types learned."
    except Exception as exc:  # noqa: BLE001
        log.exception("Type model training failed")
        run.status = "failed"
        run.notes = str(exc)[:500]
    db.add(run)
    return run


def lines_since_last_training(db: Session) -> int:
    last = db.scalar(select(func.max(ModelRun.trained_at)).where(ModelRun.kind == "type_classifier"))
    stmt = select(func.count(LineItem.id)).where(LineItem.expense_type_id.is_not(None))
    if last:
        stmt = stmt.where(func.coalesce(LineItem.updated_at, LineItem.created_at) > last)
    return int(db.scalar(stmt) or 0)


def model_info() -> dict:
    _, meta = _load()
    return meta or {}
