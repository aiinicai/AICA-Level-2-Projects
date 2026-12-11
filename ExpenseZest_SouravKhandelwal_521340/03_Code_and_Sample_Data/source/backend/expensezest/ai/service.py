"""Receipt analysis and automatic retraining."""
from __future__ import annotations

import json
import logging
import threading
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Attachment, ExpenseType
from ..settings_store import base_currency, get_setting
from ..storage import attachment_path
from . import extract, reader, type_model

log = logging.getLogger("expensezest.ai")


def analyze_attachment(db: Session, att: Attachment) -> dict:
    """Read the receipt, extract fields and predict the expense type. Stores the result on the attachment."""
    started = time.perf_counter()
    text = ""
    if get_setting(db, "ai.enabled") == "1":
        text = reader.read_text(attachment_path(att), att.content_type)
    fields = extract.extract_fields(text, base_currency=base_currency(db), locale=get_setting(db, "org.locale"))
    predictions = type_model.predict(db, type_model.line_text(text, "", fields.get("vendor") or "")) if text else []
    try:
        threshold = float(get_setting(db, "ai.autofill_confidence"))
    except ValueError:
        threshold = 0.55
    suggested = predictions[0] if predictions and predictions[0]["confidence"] >= threshold else None
    type_fields = {}
    if suggested:
        et = db.get(ExpenseType, suggested["type_id"])
        if et:
            type_fields = extract.extract_type_fields(text, et.fields)
    result = {
        "text": text[:20000],
        "fields": fields,
        "predictions": predictions,
        "suggested_type_id": suggested["type_id"] if suggested else None,
        "type_fields": type_fields,
        "threshold": threshold,
        "ocr": reader.ocr_status() if att.content_type != "application/pdf" else {"available": True},
        "seconds": round(time.perf_counter() - started, 2),
    }
    att.analysis_json = json.dumps(result)
    return result


def type_field_suggestions(db: Session, att: Attachment | None, expense_type_id: int) -> dict:
    if att is None:
        return {}
    et = db.get(ExpenseType, expense_type_id)
    text = att.analysis.get("text", "")
    return extract.extract_type_fields(text, et.fields) if et and text else {}


_retrain_lock = threading.Lock()


def maybe_retrain(session_factory) -> None:
    """Called after lines are saved: retrain once enough new confirmed lines have arrived."""
    if not _retrain_lock.acquire(blocking=False):
        return
    try:
        db: Session = session_factory()
        try:
            every = int(get_setting(db, "ai.retrain_every") or 20)
            if type_model.lines_since_last_training(db) >= max(every, 1):
                type_model.train(db)
                db.commit()
        finally:
            db.close()
    except Exception:  # noqa: BLE001
        log.exception("Automatic retraining failed")
    finally:
        _retrain_lock.release()


def active_type_names(db: Session) -> dict[int, str]:
    return {t.id: t.name for t in db.scalars(select(ExpenseType).where(ExpenseType.active.is_(True)))}
