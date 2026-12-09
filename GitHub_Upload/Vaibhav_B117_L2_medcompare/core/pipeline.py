"""Pipeline orchestration (no GUI imports): ingest -> classify -> words -> layout -> fields -> validate."""
from __future__ import annotations

import json
import os
from typing import Callable, Optional

import cv2

from . import dates as dts
from . import ingest, ocr, paths
from .extract import build_parameters, extract_narratives, has_modality
from .layout import reconstruct
from .logutil import get_logger
from .models import PageInfo, Report, Word, report_from_dict, to_dict
from .patient import extract_patient
from .settings import Settings, load_settings
from .validate import validate_report

log = get_logger("pipeline")

ProgressCb = Callable[[str, int, int], None]      # (stage, done, total)
CancelCb = Callable[[], bool]


class Cancelled(Exception):
    pass


def _check(cancel: Optional[CancelCb]) -> None:
    if cancel is not None and cancel():
        raise Cancelled()


def _cache_file(sha: str, s: Settings):
    sig = f"{sha}_{int(s.confidence_threshold * 100)}_{s.ocr_dpi}"
    return paths.cache_dir() / f"{sig}.json"


def process_file(path: str, password: Optional[str] = None, settings: Optional[Settings] = None,
                 progress: Optional[ProgressCb] = None, cancel: Optional[CancelCb] = None,
                 engine: Optional[ocr.OcrEngine] = None, sequence: int = 0) -> Report:
    """Run the whole extraction pipeline on one PDF. Never raises for bad input: the returned
    Report carries status 'Failed' (or 'Password needed') with a plain-language message."""
    s = settings or load_settings()
    report = Report(source_file=path, sequence=sequence, status="Reading")

    def emit(stage: str, done: int, total: int) -> None:
        if progress:
            progress(stage, done, total)

    try:
        handle = ingest.open_pdf(path, password)
    except ingest.IngestError as e:
        report.status = "Password needed" if e.code in ("PASSWORD_REQUIRED", "WRONG_PASSWORD") else "Failed"
        report.error, report.error_code = e.message, e.code
        return report
    except Exception:
        log.exception("unexpected error while opening a PDF")
        report.status, report.error, report.error_code = "Failed", "The file could not be opened.", "UNREADABLE"
        return report

    try:
        report.file_hash = handle.sha256
        report.page_count = handle.page_count
        if s.cache_results:
            cf = _cache_file(handle.sha256, s)
            if cf.exists():
                try:
                    cached = report_from_dict(json.loads(cf.read_text(encoding="utf-8")))
                    cached.source_file, cached.sequence = path, sequence
                    for p in cached.parameters:
                        p.source_file = path
                    return cached
                except Exception:
                    pass
        words_by_page: dict[int, list[Word]] = {}
        sizes: dict[int, tuple[float, float]] = {}
        n = handle.page_count
        for i in range(n):
            _check(cancel)
            emit("Reading", i, n)
            info, words = ingest.extract_text_words(handle, i)
            is_scan = info.char_count < s.text_page_min_chars or ingest.looks_like_garbled_text(words)
            if is_scan:
                emit("OCR", i, n)
                _check(cancel)
                pil = ingest.render_page(handle, i, s.ocr_dpi)
                res = ocr.ocr_page(pil, i, s.ocr_dpi, engine)
                _check(cancel)
                info.kind, info.rotation, info.skew, info.ocr_conf = "scan", res.rotation, res.skew, res.mean_conf
                info.width, info.height = res.width_pt, res.height_pt
                info.char_count = sum(len(w.text) for w in res.words)
                words = res.words
                try:
                    out = paths.session_temp_dir() / f"p_{handle.sha256[:10]}_{i}.jpg"
                    cv2.imwrite(str(out), res.image, [cv2.IMWRITE_JPEG_QUALITY, 80])
                    info.image_path = str(out)
                except Exception:
                    info.image_path = None
            elif password:
                # The password is never stored, so the review screen could not reopen this file later:
                # keep a low-resolution preview in the per-session temp folder (wiped on exit).
                try:
                    pil = ingest.render_page(handle, i, 110)
                    out = paths.session_temp_dir() / f"p_{handle.sha256[:10]}_{i}.jpg"
                    pil.save(str(out), "JPEG", quality=80)
                    info.image_path = str(out)
                except Exception:
                    info.image_path = None
            report.pages.append(info)
            words_by_page[i] = words
            sizes[i] = (info.width, info.height)
        emit("Reading", n, n)
        _check(cancel)
        layout = reconstruct(words_by_page, sizes)
        _check(cancel)
        report.layout_adapter = layout.adapter
        report.patient = extract_patient(layout.lines, sizes)
        labelled = dts.find_labelled_dates([l.text for l in layout.lines], s.date_day_first)
        report.dates = dts.choose_report_date(labelled, handle.metadata_date)
        report.parameters = build_parameters(layout.rows, report.patient, path, s)
        _check(cancel)
        modality = has_modality(layout.lines)
        if modality or len(report.parameters) < 3:
            report.narratives = extract_narratives(layout.lines, sizes)
        if report.narratives and report.parameters:
            report.kind = "mixed" if len(report.parameters) >= 3 else "narrative"
        elif report.narratives:
            report.kind = "narrative"
        else:
            report.kind = "lab"
        for p in report.parameters:
            p.source_file = path
        validate_report(report, s)
        if s.cache_results:
            try:
                paths.cache_dir().mkdir(parents=True, exist_ok=True)
                _cache_file(handle.sha256, s).write_text(json.dumps(to_dict(report)), encoding="utf-8")
            except OSError:
                pass
        return report
    except Cancelled:
        report.status, report.error = "Cancelled", "Cancelled by the user."
        return report
    except Exception:
        log.exception("processing failed")
        report.status, report.error_code = "Failed", "UNREADABLE"
        report.error = "This file could not be processed. It may be damaged or in an unsupported layout."
        return report
    finally:
        handle.close()


def collect_pdfs(inputs: list[str]) -> tuple[list[str], list[str]]:
    """Expand files and folders into PDF paths. Returns (pdfs, rejected_names)."""
    pdfs: list[str] = []
    rejected: list[str] = []
    for p in inputs:
        if os.path.isdir(p):
            try:
                names = sorted(os.listdir(p))
            except OSError:
                continue
            for nme in names:
                full = os.path.join(p, nme)
                if os.path.isfile(full):
                    if nme.lower().endswith(".pdf"):
                        pdfs.append(full)
        elif os.path.isfile(p):
            if p.lower().endswith(".pdf"):
                pdfs.append(p)
            else:
                rejected.append(os.path.basename(p))
    return pdfs, rejected

