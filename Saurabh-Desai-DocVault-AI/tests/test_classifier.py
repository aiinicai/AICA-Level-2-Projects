"""Local classification, correction persistence, retraining, activation and rollback."""
import json

import pytest

from docvault.core.audit import run_audit
from docvault.core.classifier import LinearModel, ModelValidationError, train_model, validate_model_dict
from docvault.core.categories import UNCLASSIFIED


def test_baseline_model_active(ctx):
    """T-CLS-01 A baseline model trained on synthetic data is active with recorded, non-fabricated metrics."""
    row = ctx.db.one("SELECT * FROM model_versions WHERE status='active'")
    assert row is not None
    m = json.loads(row["metrics"])
    assert m["evaluated"] and m["n_test"] > 0 and 0 <= m["accuracy"] <= 1
    assert "overstate" in m["note"]
    assert ctx.db.scalar("SELECT COUNT(*) FROM training_samples WHERE source='synthetic'") == 720


def test_rule_and_ml_classification(ctx):
    """T-CLS-02 Rule layer and model are distinguished; agreement → rule+ml, model-only → ml."""
    r = ctx.classifier.classify("Form GSTR-3B Return period March 2024 outward taxable supplies", "gstr.pdf")
    assert r.category == "GST return" and r.method == "rule+ml" and not r.needs_review
    r = ctx.classifier.classify("Savings account narration UPI debit NEFT credit closing figures", "stmt.pdf")
    assert r.method == "ml" and r.ml_category == "Bank statement"


def test_low_confidence_routed_to_review(ctx):
    """T-CLS-03 Low model scores and empty text are routed to manual review."""
    ctx.classifier.threshold = 0.99
    r = ctx.classifier.classify("please see attached follow up next week regards", "misc.docx")
    assert r.needs_review and "low model score" in r.reason
    r = ctx.classifier.classify("", "x1.pdf")
    assert r.category == UNCLASSIFIED and r.needs_review


def test_correction_persistence_and_learning_register(ctx, src):
    """T-CLS-04 A user correction is stored with history and a labelled training sample, and survives re-audit."""
    run_audit(ctx, src)
    doc = ctx.db.one("SELECT * FROM documents WHERE filename='b.txt'")
    text = (src / "sub" / "b.txt").read_text()
    ctx.classifier.record_review(doc["id"], "Agreement", text)
    corr = ctx.db.one("SELECT * FROM classification_corrections WHERE document_id=?", (doc["id"],))
    assert corr["previous_category"] == doc["category"] and corr["new_category"] == "Agreement"
    assert ctx.db.scalar("SELECT COUNT(*) FROM training_samples WHERE source='user_correction'") == 1
    run_audit(ctx, src)  # unchanged file keeps its manual classification
    again = ctx.db.one("SELECT category, classification_method FROM documents WHERE id=?", (doc["id"],))
    assert tuple(again) == ("Agreement", "manual")
    with pytest.raises(ValueError):
        ctx.classifier.record_review(doc["id"], "Not a category", text)


def test_retrain_requires_approval_and_rollback(ctx):
    """T-CLS-05 Retraining creates a candidate evaluated against the active model; activation needs approval; rollback works."""
    v1 = ctx.classifier.active_id
    for i in range(5):
        ctx.classifier.add_sample(f"Custom engagement letter for audit services number {i} scope fees", "Correspondence",
                                  "user_correction")
    cid = ctx.classifier.train_candidate()
    cand = ctx.db.one("SELECT * FROM model_versions WHERE id=?", (cid,))
    assert cand["status"] == "candidate"
    assert ctx.classifier.active_id == v1  # not auto-activated
    comp = json.loads(cand["comparison"])
    assert comp["n_test"] > 0 and "active_accuracy_on_same_test" in comp
    ctx.classifier.activate(cid)
    assert ctx.classifier.active_id == cid
    assert ctx.classifier.rollback() == v1
    assert ctx.classifier.active_id == v1


def test_insufficient_data_reported_honestly():
    """T-CLS-06 With too little data, metrics are explicitly 'not evaluated' rather than fabricated."""
    model, metrics, _ = train_model([("gst return gstr", "GST return"), ("bank statement balance", "Bank statement")] * 3)
    assert metrics["evaluated"] is False and "accuracy" not in metrics and "Not evaluated" in metrics["note"]


def test_model_json_validation_rejects_tampering(ctx):
    """T-CLS-07 Model files are JSON weights validated before use; malformed/tampered files are rejected."""
    row = ctx.db.one("SELECT * FROM model_versions WHERE status='active'")
    model = ctx.classifier.read_model_file(row["model_file"], row["model_sha256"])
    LinearModel(model)
    bad = dict(model, coef=[[1.0]])
    with pytest.raises(ModelValidationError):
        validate_model_dict(bad)
    with pytest.raises(ModelValidationError):
        validate_model_dict({"format": "pickle", "payload": "cos\nsystem\n"})
    p = ctx.paths.models / row["model_file"]
    p.write_bytes(p.read_bytes().replace(b'"classes"', b'"classez"', 1))
    with pytest.raises(ModelValidationError):
        ctx.classifier.read_model_file(row["model_file"], row["model_sha256"])
