"""
classifier.py - the machine-learning part. Runs fully offline.

It reads a ledger narration such as "Being housekeeping bill for August" and suggests the
nature of payment under section 393. The model is multinomial logistic regression on
TF-IDF features, written in plain numpy so nothing is hidden and the EXE stays small.

The model only SUGGESTS a category. It never computes tax. Low-confidence rows go to the
Review Desk, where the Chartered Accountant decides.
"""
import csv
import re
from collections import Counter
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parent.parent / "data"
_STOP = set("being the of for to and a an on in at by from with as per paid payment bill no m s ms our "
            "misc miscellaneous general sundry other expense expenses amount towards".split())


def _stem(w):
    for suf in ("ings", "ing", "ies", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            return w[: -len(suf)]
    return w


def features(text):
    words = [_stem(w) for w in re.findall(r"[a-z]+", str(text).lower()) if w not in _STOP and len(w) > 1]
    feats = Counter({"w:" + w: 1.0 for w in words})
    for a, b in zip(words, words[1:]):
        feats["b:" + a + " " + b] += 1.0
    for w in words:                                   # word beginnings help with spelling variants
        if len(w) >= 5:
            feats["p:" + w[:5]] += 0.5
    return feats


def read_csv(name):
    with open(DATA / name, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return [r["narration"] for r in rows], [r["nature"] for r in rows]


class NatureClassifier:
    def __init__(self, texts=None, labels=None, epochs=400, lr=6.0, l2=1e-4):
        if texts is None:
            texts, labels = read_csv("training_narrations.csv")
        self.classes = sorted(set(labels))
        docs = [features(t) for t in texts]
        df = Counter(f for d in docs for f in d)
        self.vocab = {f: i for i, f in enumerate(sorted(df))}
        n = len(docs)
        self.idf = np.array([np.log((1 + n) / (1 + df[f])) + 1 for f in sorted(df)])
        X = np.vstack([self._vec(d) for d in docs])
        y = np.array([self.classes.index(c) for c in labels])
        Y = np.eye(len(self.classes))[y]
        weight = (n / (len(self.classes) * np.bincount(y)))[y][:, None]      # balance small classes
        self.W = np.zeros((X.shape[1], len(self.classes)))
        self.b = np.zeros(len(self.classes))
        for _ in range(epochs):
            err = (self._softmax(X @ self.W + self.b) - Y) * weight
            self.W -= lr * (X.T @ err / n + l2 * self.W)
            self.b -= lr * err.mean(0)

    @staticmethod
    def _softmax(z):
        e = np.exp(z - z.max(1, keepdims=True))
        return e / e.sum(1, keepdims=True)

    def _vec(self, feats):
        v = np.zeros(len(self.vocab))
        for f, c in feats.items():
            i = self.vocab.get(f)
            if i is not None:
                v[i] = c * self.idf[i]
        norm = np.linalg.norm(v)
        return v / norm if norm else v

    def predict(self, text):
        """Returns (nature, confidence 0-1, words that drove the answer)."""
        v = self._vec(features(text))
        if not v.any():
            return "NOT_LIABLE", 0.0, "no known words"
        p = self._softmax((v @ self.W + self.b)[None])[0]
        k = int(p.argmax())
        # If most words are new to the model, it is guessing: lower the confidence.
        known = [("w:" + w) in self.vocab for w in {_stem(w) for w in re.findall(r"[a-z]+", str(text).lower())
                                                   if w not in _STOP and len(w) > 2}]
        coverage = sum(known) / len(known) if known else 0
        contrib = v * self.W[:, k]
        names = {i: f for f, i in self.vocab.items() if f[0] in "wb" and v[self.vocab[f]]}
        top = sorted(names, key=lambda i: -contrib[i])[:3]
        why = ", ".join(names[i][2:] for i in top if contrib[i] > 0)
        return self.classes[k], float(p[k]) * (0.4 + 0.6 * coverage), why


def evaluate():
    """Score on narrations the model has never seen (data/holdout_narrations.csv)."""
    model = NatureClassifier()
    texts, labels = read_csv("holdout_narrations.csv")
    out = []
    for t, y in zip(texts, labels):
        k, c, _ = model.predict(t)
        out.append({"narration": t, "actual": y, "predicted": k, "confidence": round(c, 2), "correct": k == y})
    return out


if __name__ == "__main__":
    import time
    t = time.time()
    r = evaluate()
    print(f"{sum(x['correct'] for x in r)} of {len(r)} correct, {time.time() - t:.1f}s")
    for x in r:
        if not x["correct"] or x["confidence"] < 0.6:
            print(x)
