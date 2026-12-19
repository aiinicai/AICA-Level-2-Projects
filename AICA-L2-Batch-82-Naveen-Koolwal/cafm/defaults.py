"""Default configuration. Every business rule here is overridable via config.json."""
from __future__ import annotations
import datetime as _dt

CATEGORIES = ["Income Tax", "GST", "TDS", "Audit", "Financial Statements",
              "Bank Statements", "Other Documents"]

CLIENT_CATEGORIES = ["Individual", "Salaried Individual", "Proprietorship", "HUF",
                     "Partnership Firm / LLP", "Private Limited Company",
                     "Trust / NGO", "Other"]

# pattern entries are [regex, weight]; weights combine as 1-prod(1-w)
DOC_TYPES = {
    "ITR_V": {"label": "ITR-V", "category": "Income Tax",
              "text": [[r"\bITR[-\s]?V\b", .8], [r"Indian\s+Income\s+Tax\s+Return\s+Verification", .85]],
              "filename": [[r"itr[-_\s]?v(?![a-z0-9])", .85]]},
    "ITR_ACK": {"label": "ITR Acknowledgement", "category": "Income Tax",
                "text": [[r"Acknowledg(?:e)?ment\s+(?:Number|No)", .45], [r"Income\s+Tax\s+Return\s+Acknowledg", .8],
                         [r"successfully\s+(?:e-?)?filed", .5]],
                "filename": [[r"\back(?:nowledg(?:e)?ment)?\b", .6], [r"itr[-_\s]?ack", .85]]},
    "IT_COMPUTATION": {"label": "Income Tax Computation", "category": "Income Tax",
                       "text": [[r"Computation\s+of\s+(?:Total\s+)?Income", .8], [r"Tax\s+Computation", .6]],
                       "filename": [[r"\bcomputation\b", .7], [r"\bcomp\b", .5], [r"tax[-_\s]?comp", .75]]},
    "FORM_26AS": {"label": "Form 26AS", "category": "Income Tax",
                  "text": [[r"Form\s*26AS", .9], [r"Annual\s+Tax\s+Statement", .8]],
                  "filename": [[r"26[-_\s]?as", .85]]},
    "AIS_TIS": {"label": "AIS/TIS", "category": "Income Tax",
                "text": [[r"Annual\s+Information\s+Statement", .9], [r"Taxpayer\s+Information\s+Summary", .9]],
                "filename": [[r"\bais\b", .75], [r"\btis\b", .75]]},
    "FORM_16": {"label": "Form 16", "category": "Income Tax",
                "text": [[r"Form\s+No\.?\s*16(?![A-Za-z0-9])", .85], [r"Certificate\s+under\s+section\s+203", .8]],
                "filename": [[r"form[-_\s]?16(?![0-9ab])", .85]]},
    "PAN_CARD": {"label": "PAN Card", "category": "PAN",
                 "text": [[r"Permanent\s+Account\s+Number\s+Card", .9]],
                 "filename": [[r"\bpan[-_\s]?card\b", .85]]},
    "CHALLAN": {"label": "Challan", "category": "Income Tax",
                "text": [[r"ITNS\s*(?:No\.?)?\s*28\d", .85], [r"Challan\s+(?:No|Identification)", .6],
                         [r"GST\s+PMT[-\s]?06", .9], [r"Tax\s+Applicable\s*\(Minor\s+Head\)", .7]],
                "filename": [[r"challan", .85]]},
    "TAX_AUDIT_REPORT": {"label": "Tax Audit Report", "category": "Audit",
                         "text": [[r"Tax\s+Audit\s+Report", .85], [r"section\s+44AB", .55]],
                         "filename": [[r"tax[-_\s]?audit", .85]]},
    "FORM_3CA": {"label": "Form 3CA", "category": "Audit",
                 "text": [[r"Form\s+No\.?\s*3CA(?![A-Z])", .9]], "filename": [[r"3ca(?![a-z])", .85]]},
    "FORM_3CB": {"label": "Form 3CB", "category": "Audit",
                 "text": [[r"Form\s+No\.?\s*3CB(?![A-Z])", .9]], "filename": [[r"3cb(?![a-z])", .85]]},
    "FORM_3CD": {"label": "Form 3CD", "category": "Audit",
                 "text": [[r"Form\s+No\.?\s*3CD", .9], [r"Statement\s+of\s+particulars\s+required\s+to\s+be\s+furnished", .7]],
                 "filename": [[r"3cd", .85]]},
    "AUDIT_REPORT": {"label": "Audit Report", "category": "Audit",
                     "text": [[r"Independent\s+Auditor['’]?s?\s+Report", .9],
                              [r"Report\s+on\s+the\s+(?:Audit\s+of\s+the\s+)?(?:Standalone\s+)?Financial\s+Statements", .7]],
                     "filename": [[r"audit[-_\s]?report", .8]]},
    "GSTR1": {"label": "GSTR-1", "category": "GST",
              "text": [[r"\bGSTR[-\s]?1(?![0-9A-Za-z])", .85], [r"Details\s+of\s+outward\s+supplies", .55]],
              "filename": [[r"gstr[-_\s]?1(?![0-9a-z])", .85]]},
    "GSTR3B": {"label": "GSTR-3B", "category": "GST",
               "text": [[r"\bGSTR[-\s]?3B", .9]], "filename": [[r"gstr[-_\s]?3b", .9]]},
    "GSTR2B": {"label": "GSTR-2B", "category": "GST",
               "text": [[r"\bGSTR[-\s]?2B", .9]], "filename": [[r"gstr[-_\s]?2b", .9]]},
    "GSTR9": {"label": "GSTR-9", "category": "GST",
              "text": [[r"\bGSTR[-\s]?9(?![0-9A-Za-z])", .9]], "filename": [[r"gstr[-_\s]?9(?![0-9a-z])", .9]]},
    "GSTR9C": {"label": "GSTR-9C", "category": "GST",
               "text": [[r"\bGSTR[-\s]?9C", .95]], "filename": [[r"gstr[-_\s]?9c", .95]]},
    "GST_REG": {"label": "GST Registration Certificate", "category": "GST",
                "text": [[r"FORM\s+GST\s+REG[-\s]?06", .9], [r"Registration\s+Certificate", .5]],
                "filename": [[r"gst[-_\s]?reg", .85], [r"registration[-_\s]?certificate", .7]]},
    "TDS_RETURN": {"label": "TDS Return", "category": "TDS",
                   "text": [[r"Form\s+No\.?\s*(?:24Q|26Q|27Q|27EQ)", .85], [r"TDS\s+Return", .7],
                            [r"Quarterly\s+Statement\s+of\s+Deduction\s+of\s+Tax", .8]],
                   "filename": [[r"\b(?:24q|26q|27q|27eq)\b", .85], [r"tds[-_\s]?return", .85]]},
    "FIN_STMT": {"label": "Financial Statements", "category": "Financial Statements",
                 "text": [[r"Notes\s+forming\s+part\s+of\s+the\s+financial\s+statements", .75],
                          [r"Financial\s+Statements?", .5]],
                 "filename": [[r"financial[-_\s]?statements?", .85], [r"\bfs\b", .6]]},
    "BALANCE_SHEET": {"label": "Balance Sheet", "category": "Financial Statements",
                      "text": [[r"Balance\s+Sheet\s+as\s+(?:at|on)", .9], [r"\bBalance\s+Sheet\b", .65]],
                      "filename": [[r"balance[-_\s]?sheet", .85], [r"\bbs\b", .55]]},
    "PL_ACCOUNT": {"label": "Profit & Loss Account", "category": "Financial Statements",
                   "text": [[r"Statement\s+of\s+Profit\s+and\s+Loss", .9],
                            [r"Profit\s*(?:&|and)\s*Loss\s+(?:Account|A/c)", .9]],
                   "filename": [[r"profit[-_\s]?(?:and|&)?[-_\s]?loss", .85], [r"\bp\s?&\s?l\b", .75], [r"\bpnl\b", .8]]},
    "BANK_STATEMENT": {"label": "Bank Statement", "category": "Bank Statements",
                       "text": [[r"Statement\s+of\s+Account", .6], [r"Account\s+Statement", .6],
                                [r"Opening\s+Balance", .4], [r"Closing\s+Balance", .4], [r"\bIFSC\b", .35],
                                [r"Withdrawal", .3], [r"Cheque\s+No", .3], [r"Narration", .3]],
                       "filename": [[r"bank[-_\s]?(?:statement|stmt)", .85], [r"account[-_\s]?statement", .8],
                                    [r"\bstmt\b", .65]]},
}

ID_PATTERNS = {
    "pan": r"\b[A-Z]{5}[0-9]{4}[A-Z]\b",
    "gstin": r"\b[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b",
    "cin": r"\b[LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6}\b",
}

# Version / copy markers stripped when grouping "Final", "Final2", "Final_new" ... together
VERSION_TOKENS = r"(final|new|latest|copy|revised|rev\d*|updated|v\d+|version\s*\d+|old|backup|bkp|draft|edited|\(\d+\)|\d+)"


def current_fy(today: _dt.date | None = None) -> str:
    t = today or _dt.date.today()
    y = t.year if t.month >= 4 else t.year - 1
    return f"{y}-{(y + 1) % 100:02d}"


def recent_fys(n: int = 3, today: _dt.date | None = None) -> list[str]:
    t = today or _dt.date.today()
    y = t.year if t.month >= 4 else t.year - 1
    return [f"{y - i}-{(y - i + 1) % 100:02d}" for i in range(n)][::-1]


DEFAULT_CONFIG = {
    "version": 1,
    "database_path": "",
    "source_folders": [],
    "destination_root": "",
    "quarantine_path": "",
    "quarantine_days": 30,
    "theme": "light",
    "exclusions": {
        "dir_names": ["$RECYCLE.BIN", "System Volume Information", "Windows", "Program Files",
                      "Program Files (x86)", "ProgramData", "AppData", ".git", "node_modules",
                      ".venv", "__pycache__", "Quarantine"],
        "path_contains": [],
        "file_globs": ["~$*", "*.tmp", "*.crdownload", "*.part", "desktop.ini", "Thumbs.db",
                       "*.tmp.drivedownload", "*.tmp.driveupload", ".DS_Store"],
    },
    "scan": {"extract_content": True, "max_extract_mb": 100, "text_chars": 60000,
             "pdf_text_pages": 30, "workers": 0, "batch_size": 200, "use_processes": True},
    "ocr": {"enabled": True, "tesseract_cmd": "", "lang": "eng", "dpi": 200,
            "max_pages": 3, "min_confidence": 60, "scanned_pdf_min_chars": 40},
    "hashing": {"partial_bytes": 65536, "workers": 0, "algorithm": "sha256"},
    "classification": {"auto_move_threshold": 0.85, "review_threshold": 0.45,
                       "name_min_length": 5, "weights": {"client": 0.5, "doc_type": 0.35, "fy": 0.15},
                       "fuzzy_cutoff": 0.86},
    "duplicates": {"content_similarity": 0.90, "image_hamming": 6, "version_similarity": 0.5,
                   "min_text_len": 200, "max_bucket": 400},
    "rename": {"enabled": False, "pattern": "{client}_{doc}_{fy}", "keep_original": False, "max_length": 120},
    "folders": {"client_root": "{client}", "fy_folder": "FY {fy}", "category_template": "{fy_folder}/{category}",
                "non_fy_template": "{category}", "pan_folder_name": "PAN",
                "categories": CATEGORIES, "skeleton_fys": 3},
    "watcher": {"enabled": False, "folders": [], "stable_seconds": 3, "auto_move": True,
                "ignore_ext": [".crdownload", ".part", ".tmp", ".download"]},
    "reports": {"weekly_day": "Monday", "weekly_time": "09:00", "output_dir": "", "auto": False},
    "security": {
        "executable_ext": [".exe", ".msi", ".bat", ".cmd", ".com", ".scr", ".ps1", ".vbs", ".js", ".jar", ".pif", ".wsf"],
        "suspicious_ext": [".exe", ".scr", ".pif", ".com", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".hta", ".cpl",
                           ".lnk", ".jar", ".reg", ".dll", ".bat", ".cmd", ".ps1"],
        "macro_ext": [".xlsm", ".docm", ".pptm", ".xltm", ".dotm", ".xlam"],
        "document_ext": [".pdf", ".doc", ".docx", ".xls", ".xlsx", ".jpg", ".jpeg", ".png", ".txt", ".csv", ".zip"],
        "download_folder_names": ["Downloads"],
    },
    "cloud": {"skip_recent_seconds": 30, "extra_sync_roots": [], "retry_minutes": 10},
    "tally": {"extensions": [".tbk", ".900", ".001", ".bkp"], "name_hints": ["tally"],
              "archive_ext": [".zip", ".rar", ".7z", ".bak"]},
    "supported_ext": {"pdf": [".pdf"], "image": [".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"],
                      "word": [".docx"], "excel": [".xlsx", ".xlsm"], "email": [".eml", ".mbox"],
                      "text": [".txt", ".csv"]},
    "filename_patterns": [
        # extra user rules: {"regex": "...", "field": "doc_type|fy|client|version", "value": "..."}
    ],
    "doc_types": DOC_TYPES,
    "satisfies": {"FIN_STMT": ["BALANCE_SHEET", "PL_ACCOUNT"], "ITR_ACK": ["ITR_V"],
                  "TAX_AUDIT_REPORT": ["FORM_3CA", "FORM_3CB"], "AIS_TIS": []},
    "requirements": {
        "default": {"BANK_STATEMENT": "yes", "FORM_26AS": "yes", "AIS_TIS": "yes", "IT_COMPUTATION": "yes",
                    "ITR_ACK": "yes", "FIN_STMT": "yes", "TAX_AUDIT_REPORT": "flag:tax_audit",
                    "FORM_3CD": "flag:tax_audit", "GSTR1": "has_gst", "GSTR3B": "has_gst",
                    "GSTR9": "has_gst", "GSTR9C": "flag:gstr9c"},
        "by_category": {
            "Salaried Individual": {"FIN_STMT": "no", "TAX_AUDIT_REPORT": "no", "FORM_3CD": "no",
                                    "FORM_16": "yes"},
            "Individual": {"FIN_STMT": "flag:books"},
            "HUF": {"FIN_STMT": "flag:books"},
        },
        "by_fy": {},
    },
}
