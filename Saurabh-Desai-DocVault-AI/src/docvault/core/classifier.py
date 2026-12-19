"""Local document classification: rule layer + TF-IDF / logistic-regression model.

* Training uses scikit-learn locally. No document is sent to any external service.
* Models are stored as plain JSON (vocabulary, IDF weights, coefficients) – never pickled –
  so restoring a model from a backup cannot execute code. Loaded JSON is validated.
* The model score is an *uncalibrated* softmax score, not a statistically verified probability.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ..util import current_user, now_iso
from .audit_log import log_event
from .categories import CATEGORIES, UNCLASSIFIED, rule_classify

MODEL_FORMAT = "docvault-tfidf-linear"
TOKEN_PATTERN = r"(?u)\b[a-zA-Z][a-zA-Z0-9]+\b"
VEC_PARAMS = {"ngram_range": [1, 2], "token_pattern": TOKEN_PATTERN, "lowercase": True, "sublinear_tf": True,
              "max_features": 6000}
MIN_SAMPLES_FOR_EVALUATION = 30
MAX_MODEL_BYTES = 50 * 1024 * 1024


class ModelValidationError(ValueError):
    pass


# --------------------------------------------------------------------------------------
# Feature text
# --------------------------------------------------------------------------------------

def feature_text(text: str, filename: str = "") -> str:
    stem = re.sub(r"[_\-.()\[\]]+", " ", Path(filename).stem) if filename else ""
    return f"{stem} {stem} {(text or '')[:20000]}"


# --------------------------------------------------------------------------------------
# Training / serialisation
# --------------------------------------------------------------------------------------

def train_model(samples: list[tuple[str, str]], test_size: float = 0.2, seed: int = 42):
    """Train on (text, label) pairs. Returns (model_dict, metrics, test_split).

    When enough labelled samples exist the data is split into a stratified held-out test set;
    otherwise the model is trained on all data and metrics are reported as not evaluated.
    """
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import accuracy_score, f1_score, precision_recall_fscore_support
    from sklearn.model_selection import train_test_split

    texts = [t for t, _ in samples]
    labels = [l for _, l in samples]
    classes = sorted(set(labels))
    if len(classes) < 2:
        raise ValueError("At least two document categories with labelled samples are required for training.")
    counts = {c: labels.count(c) for c in classes}
    evaluated = len(samples) >= MIN_SAMPLES_FOR_EVALUATION and min(counts.values()) >= 2
    if evaluated:
        stratify = labels if min(counts.values()) >= 2 else None
        x_tr, x_te, y_tr, y_te = train_test_split(texts, labels, test_size=test_size, random_state=seed,
                                                  stratify=stratify)
    else:
        x_tr, y_tr, x_te, y_te = texts, labels, [], []
    vec = TfidfVectorizer(ngram_range=tuple(VEC_PARAMS["ngram_range"]), token_pattern=TOKEN_PATTERN,
                          lowercase=True, sublinear_tf=True, max_features=VEC_PARAMS["max_features"])
    X = vec.fit_transform(x_tr)
    import inspect
    if "alpha" in inspect.signature(LogisticRegression).parameters:
        clf = LogisticRegression(max_iter=3000, alpha=0.1, random_state=seed)  # alpha = 1/C (C=10)
    else:  # older scikit-learn
        clf = LogisticRegression(max_iter=3000, C=10.0, random_state=seed)
    clf.fit(X, y_tr)
    model = {
        "format": MODEL_FORMAT, "format_version": 1, "created_at": now_iso(),
        "params": VEC_PARAMS, "vocabulary": {k: int(v) for k, v in vec.vocabulary_.items()},
        "idf": [round(float(x), 6) for x in vec.idf_], "classes": [str(c) for c in clf.classes_],
        "coef": [[round(float(x), 6) for x in row] for row in clf.coef_],
        "intercept": [round(float(x), 6) for x in clf.intercept_],
    }
    metrics = {"evaluated": evaluated, "n_samples": len(samples), "n_train": len(x_tr), "n_test": len(x_te),
               "label_counts": counts, "algorithm": "TF-IDF (1-2 grams) + multinomial logistic regression"}
    if evaluated:
        lm = LinearModel(model)
        preds = [lm.predict(t)[0] for t in x_te]
        metrics["accuracy"] = round(float(accuracy_score(y_te, preds)), 4)
        metrics["macro_f1"] = round(float(f1_score(y_te, preds, average="macro", zero_division=0)), 4)
        p, r, f, s = precision_recall_fscore_support(y_te, preds, labels=classes, zero_division=0, average=None)
        metrics["per_class"] = {c: {"precision": round(float(p[i]), 3), "recall": round(float(r[i]), 3),
                                    "f1": round(float(f[i]), 3), "support": int(s[i])} for i, c in enumerate(classes)}
        metrics["note"] = ("Held-out stratified test split ({:.0%}). Synthetic samples dominate the data, so these "
                           "figures overstate real-world performance.".format(test_size))
    else:
        metrics["note"] = (f"Not evaluated: only {len(samples)} samples / minimum class size {min(counts.values())}. "
                           f"At least {MIN_SAMPLES_FOR_EVALUATION} samples with ≥2 per category are needed.")
    return model, metrics, (x_te, y_te)


def validate_model_dict(m: dict) -> dict:
    if not isinstance(m, dict) or m.get("format") != MODEL_FORMAT or m.get("format_version") != 1:
        raise ModelValidationError("Unrecognised model format")
    vocab, idf, classes, coef, intercept = (m.get(k) for k in ("vocabulary", "idf", "classes", "coef", "intercept"))
    if not (isinstance(vocab, dict) and isinstance(idf, list) and isinstance(classes, list)
            and isinstance(coef, list) and isinstance(intercept, list)):
        raise ModelValidationError("Model structure invalid")
    n = len(idf)
    if len(vocab) != n or any(not isinstance(v, int) or v < 0 or v >= n for v in vocab.values()):
        raise ModelValidationError("Vocabulary/IDF mismatch")
    if not all(isinstance(c, str) and len(c) < 100 for c in classes) or len(classes) < 2:
        raise ModelValidationError("Invalid class labels")
    rows = len(classes) if len(classes) > 2 else 1
    if len(coef) != rows or len(intercept) != rows or any(len(r) != n for r in coef):
        raise ModelValidationError("Coefficient shape mismatch")
    flat = [x for r in coef for x in r] + idf + intercept
    if not all(isinstance(x, (int, float)) and math.isfinite(x) for x in flat):
        raise ModelValidationError("Non-numeric model values")
    return m


class LinearModel:
    """Inference using stored JSON weights (no pickle, no code execution)."""

    def __init__(self, model: dict):
        from sklearn.feature_extraction.text import CountVectorizer
        validate_model_dict(model)
        self.model = model
        p = model["params"]
        self.vec = CountVectorizer(vocabulary=model["vocabulary"], ngram_range=tuple(p["ngram_range"]),
                                   token_pattern=p["token_pattern"], lowercase=p["lowercase"])
        self.idf = np.asarray(model["idf"], dtype=float)
        self.coef = np.asarray(model["coef"], dtype=float)
        self.intercept = np.asarray(model["intercept"], dtype=float)
        self.classes = model["classes"]
        self.sublinear = bool(p.get("sublinear_tf", True))

    def _features(self, texts: list[str]):
        X = self.vec.transform(texts).astype(float)
        if self.sublinear:
            X.data = np.log(X.data) + 1.0
        X = X.multiply(self.idf).tocsr()
        norms = np.sqrt(np.asarray(X.multiply(X).sum(axis=1)).ravel())
        norms[norms == 0] = 1.0
        return X.multiply(1.0 / norms[:, None]).tocsr()

    def scores(self, text: str) -> dict[str, float]:
        X = self._features([text])
        raw = np.asarray(X @ self.coef.T).ravel() + self.intercept
        if len(self.classes) == 2:
            p1 = 1.0 / (1.0 + math.exp(-raw[0]))
            return {self.classes[0]: 1 - p1, self.classes[1]: p1}
        e = np.exp(raw - raw.max())
        sm = e / e.sum()
        return {c: float(sm[i]) for i, c in enumerate(self.classes)}

    def predict(self, text: str) -> tuple[str, float]:
        s = self.scores(text)
        best = max(s, key=s.get)
        return best, s[best]


# --------------------------------------------------------------------------------------
# Classification result
# --------------------------------------------------------------------------------------

@dataclass
class ClassificationResult:
    category: str
    score: float | None
    method: str  # rule | ml | rule+ml | none
    needs_review: bool
    reason: str
    rule_category: str | None = None
    rule_score: int = 0
    rule_matches: list[str] = field(default_factory=list)
    ml_category: str | None = None
    ml_score: float | None = None
    model_version: str | None = None

    def describe(self) -> str:
        parts = [f"method={self.method}"]
        if self.rule_category:
            parts.append(f"rule={self.rule_category} (score {self.rule_score}; {', '.join(self.rule_matches[:3])})")
        if self.ml_category:
            parts.append(f"model={self.ml_category} (uncalibrated score {self.ml_score:.2f}, {self.model_version})")
        parts.append(self.reason)
        return "; ".join(parts)


class ClassifierService:
    """Holds the active model and records model versions, samples and corrections."""

    def __init__(self, db, models_dir: Path, threshold: float = 0.60):
        self.db = db
        self.models_dir = Path(models_dir)
        self.models_dir.mkdir(parents=True, exist_ok=True)
        self.threshold = threshold
        self.model: LinearModel | None = None
        self.active_version: str | None = None
        self.active_id: int | None = None
        self.load_error: str | None = None
        self.load_active()

    # -- model files ---------------------------------------------------------------
    def _write_model(self, model: dict, label: str) -> tuple[str, str]:
        data = json.dumps(model, separators=(",", ":")).encode("utf-8")
        name = f"model_{label}.json"
        path = self.models_dir / name
        i = 2
        while path.exists():
            path = self.models_dir / f"model_{label}_{i}.json"
            i += 1
        with open(path, "xb") as f:
            f.write(data)
        return path.name, hashlib.sha256(data).hexdigest()

    def read_model_file(self, name: str, expected_sha: str | None = None) -> dict:
        path = (self.models_dir / Path(name).name)
        if path.stat().st_size > MAX_MODEL_BYTES:
            raise ModelValidationError("Model file too large")
        data = path.read_bytes()
        if expected_sha and hashlib.sha256(data).hexdigest() != expected_sha:
            raise ModelValidationError("Model file hash does not match the registered model version")
        return validate_model_dict(json.loads(data.decode("utf-8")))

    def load_active(self) -> None:
        self.model, self.active_version, self.active_id, self.load_error = None, None, None, None
        row = self.db.one("SELECT * FROM model_versions WHERE status='active' ORDER BY id DESC LIMIT 1")
        if not row:
            return
        try:
            self.model = LinearModel(self.read_model_file(row["model_file"], row["model_sha256"]))
            self.active_version, self.active_id = row["version_label"], row["id"]
        except Exception as exc:
            self.load_error = f"Active model could not be loaded: {exc}"

    @property
    def available(self) -> bool:
        return self.model is not None

    def status_text(self) -> str:
        if self.model:
            return f"Local model {self.active_version} active"
        return self.load_error or "No trained model – rule-based classification only"

    # -- classification ----------------------------------------------------------------
    def classify(self, text: str, filename: str = "") -> ClassificationResult:
        content = (text or "").strip()
        ftext = feature_text(content, filename)
        if len(content) < 15 and len(re.sub(r"[^A-Za-z]", "", Path(filename).stem)) < 4:
            return ClassificationResult(UNCLASSIFIED, None, "none", True, "insufficient text for classification")
        r_cat, r_score, r_hits, r_why = rule_classify(content + "\n" + Path(filename).stem)
        ml_cat = ml_score = None
        if self.model:
            ml_cat, ml_score = self.model.predict(ftext)
        res = ClassificationResult(UNCLASSIFIED, None, "none", True, "", r_cat, r_score, r_hits, ml_cat, ml_score,
                                   self.active_version)
        if r_cat and ml_cat:
            res.category, res.score = r_cat, ml_score if ml_cat == r_cat else None
            if ml_cat == r_cat:
                res.method, res.needs_review, res.reason = "rule+ml", False, "rule and local model agree"
            else:
                res.method, res.needs_review = "rule", True
                res.reason = f"strong rule match but local model suggests '{ml_cat}' – review recommended"
        elif r_cat:
            res.category, res.method, res.needs_review, res.reason = r_cat, "rule", False, r_why
        elif ml_cat:
            res.category, res.score, res.method = ml_cat, ml_score, "ml"
            if len(content) < 15:
                res.needs_review, res.reason = True, "classified from filename only (no extracted text)"
            elif ml_score < self.threshold:
                res.needs_review, res.reason = True, f"low model score {ml_score:.2f} < threshold {self.threshold:.2f}"
            else:
                res.needs_review, res.reason = False, f"model score {ml_score:.2f} ≥ threshold"
        else:
            res.reason = "no rule matched and no trained model available"
        return res

    # -- training samples & corrections -------------------------------------------------
    def add_sample(self, text: str, label: str, source: str, document_id: str | None = None) -> int:
        if label not in CATEGORIES:
            raise ValueError(f"Unknown category: {label}")
        cur = self.db.execute(
            "INSERT INTO training_samples(document_id, text, label, source, created_at) VALUES (?,?,?,?,?)",
            (document_id, text[:8000], label, source, now_iso()))
        return cur.lastrowid

    def record_review(self, document_id: str, new_category: str, text_for_learning: str | None) -> None:
        """User approves (same category) or corrects a document's classification."""
        if new_category not in CATEGORIES:
            raise ValueError(f"Unknown category: {new_category}")
        doc = self.db.one("SELECT * FROM documents WHERE id=?", (document_id,))
        if not doc:
            raise ValueError("Document not found")
        action = "approved" if doc["category"] == new_category else "corrected"
        with self.db.transaction():
            self.db.execute(
                "INSERT INTO classification_corrections(document_id, previous_category, new_category, previous_method,"
                " previous_score, action, user, corrected_at) VALUES (?,?,?,?,?,?,?,?)",
                (document_id, doc["category"], new_category, doc["classification_method"], doc["confidence"], action,
                 current_user(), now_iso()))
            self.db.execute(
                "UPDATE documents SET category=?, classification_method='manual', review_status=?, review_reason=NULL "
                "WHERE id=?", (new_category, action, document_id))
            if text_for_learning and len(text_for_learning.strip()) >= 15:
                self.add_sample(text_for_learning, new_category,
                                "user_correction" if action == "corrected" else "user_approval", document_id)
            log_event(self.db, "classification_" + action, document_id, doc["category"], new_category)

    def ensure_synthetic_samples(self) -> int:
        n = self.db.scalar("SELECT COUNT(*) FROM training_samples WHERE source='synthetic'", default=0)
        if n:
            return 0
        from .training_data import generate_corpus
        rows = generate_corpus()
        with self.db.transaction():
            for text, label in rows:
                self.add_sample(text, label, "synthetic")
        return len(rows)

    # -- training workflow ----------------------------------------------------------------
    def train_candidate(self, notes: str = "") -> int:
        samples = [(feature_text(r["text"]), r["label"]) for r in
                   self.db.query("SELECT text, label FROM training_samples WHERE label != ?", (UNCLASSIFIED,))]
        model, metrics, (x_te, y_te) = train_model(samples)
        comparison = None
        if self.model and x_te:
            preds = [self.model.predict(t)[0] for t in x_te]
            acc = sum(p == y for p, y in zip(preds, y_te)) / len(y_te)
            comparison = {"active_version": self.active_version, "active_accuracy_on_same_test": round(acc, 4),
                          "candidate_accuracy": metrics.get("accuracy"), "n_test": len(y_te)}
        n = self.db.scalar("SELECT COUNT(*) FROM model_versions", default=0) + 1
        label = f"v{n}"
        fname, sha = self._write_model(model, label)
        cur = self.db.execute(
            "INSERT INTO model_versions(version_label, status, algorithm, n_samples, n_train, n_test, metrics, comparison,"
            " categories, model_file, model_sha256, created_at, notes) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (label, "candidate", metrics["algorithm"], metrics["n_samples"], metrics["n_train"], metrics["n_test"],
             json.dumps(metrics), json.dumps(comparison) if comparison else None, json.dumps(model["classes"]), fname,
             sha, now_iso(), notes))
        mid = cur.lastrowid
        self.db.execute("UPDATE training_samples SET first_model_version=? WHERE first_model_version IS NULL", (mid,))
        log_event(self.db, "model_trained", label, None,
                  {"accuracy": metrics.get("accuracy"), "n_samples": metrics["n_samples"]})
        return mid

    def activate(self, model_id: int, reason: str = "user approval") -> None:
        row = self.db.one("SELECT * FROM model_versions WHERE id=?", (model_id,))
        if not row:
            raise ValueError("Model version not found")
        self.read_model_file(row["model_file"], row["model_sha256"])  # validate before activation
        prev = self.active_version
        with self.db.transaction():
            self.db.execute("UPDATE model_versions SET status='retired' WHERE status='active'")
            self.db.execute("UPDATE model_versions SET status='active', activated_at=? WHERE id=?", (now_iso(), model_id))
            log_event(self.db, "model_activated", row["version_label"], prev, row["version_label"], details=reason)
        self.load_active()

    def reject(self, model_id: int) -> None:
        self.db.execute("UPDATE model_versions SET status='rejected' WHERE id=? AND status='candidate'", (model_id,))
        log_event(self.db, "model_rejected", str(model_id))

    def rollback(self) -> int | None:
        """Re-activate the most recent retired model version."""
        row = self.db.one("SELECT id FROM model_versions WHERE status='retired' ORDER BY activated_at DESC, id DESC LIMIT 1")
        if not row:
            return None
        self.activate(row["id"], reason="rollback to previous version")
        return row["id"]

    def bootstrap(self) -> bool:
        """First run: create synthetic samples and a baseline model (activated automatically, logged)."""
        if self.db.scalar("SELECT COUNT(*) FROM model_versions", default=0):
            return False
        self.ensure_synthetic_samples()
        mid = self.train_candidate(notes="Baseline model trained on the synthetic sample corpus at first run.")
        self.activate(mid, reason="baseline model activated automatically at first run (synthetic data)")
        return True
