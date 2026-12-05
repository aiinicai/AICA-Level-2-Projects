"""Configurable, Windows-safe filenames. Missing components are never invented."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from database.database_manager import load_rules
from utils.date_utils import ay_label, fy_label
from utils.security_utils import WINDOWS_RESERVED, sanitize_component

_TOKEN = re.compile(r"\{(\w+)\}")
TOKENS = ["Date", "YearMonth", "FY", "AY", "Counterparty", "InvoiceNo", "BankName", "AccountLast4", "ClientName",
          "Period", "Reference", "DocumentType"]


@dataclass
class NameContext:
    category: str
    document_type: str
    client_name: str = ""
    doc_date: date | None = None
    period: date | None = None         # month that the document belongs to
    fy_start: int | None = None
    counterparty: str = ""
    invoice_no: str = ""
    bank: str = ""
    account_last4: str = ""
    reference: str = ""


@dataclass
class NameResult:
    filename: str | None
    missing: list[str] = field(default_factory=list)
    template: str = ""


def _short_party(name: str, max_words: int = 3) -> str:
    """'XYZ Traders Private Limited' -> 'XYZ_Traders'."""
    drop = {"PRIVATE", "PVT", "LIMITED", "LTD", "LLP", "M/S", "MS", "THE", "AND", "&"}
    words = [w for w in re.split(r"[\s.,]+", name or "") if w and w.upper().strip(".") not in drop]
    return "_".join(words[:max_words])


class FilenameGenerator:
    def __init__(self, rules: dict | None = None):
        self.rules = rules or load_rules("naming_rules.json")
        self.max_comp = self.rules.get("max_component_length", 40)
        self.max_len = self.rules.get("max_filename_length", 120)

    def template_for(self, category: str) -> dict:
        return self.rules.get("templates", {}).get(category) or self.rules.get("default", {"template": "{DocumentType}_{Date}", "required": []})

    def values(self, ctx: NameContext) -> dict[str, str]:
        per = ctx.period or ctx.doc_date
        fy = ctx.fy_start if ctx.fy_start is not None else (
            (per.year if per.month >= 4 else per.year - 1) if per else None)
        return {
            "Date": ctx.doc_date.isoformat() if ctx.doc_date else "",
            "YearMonth": f"{per.year}-{per.month:02d}" if per else "",
            "FY": fy_label(fy) if fy else "",
            "AY": ay_label(fy, "YYYY-YY") if fy else "",
            "Counterparty": _short_party(ctx.counterparty),
            "InvoiceNo": ctx.invoice_no or "",
            "BankName": ctx.bank or "",
            "AccountLast4": (ctx.account_last4 or "")[-4:],
            "ClientName": _short_party(ctx.client_name, 5),
            "Period": f"{per.year}-{per.month:02d}" if per else "",
            "Reference": ctx.reference or "",
            "DocumentType": ctx.document_type.replace(" ", "_"),
        }

    def generate(self, ctx: NameContext, extension: str, template: dict | None = None) -> NameResult:
        t = template or self.template_for(ctx.category)
        tpl = t["template"]
        vals = self.values(ctx)
        missing = [k for k in t.get("required", []) if not vals.get(k)]
        if missing:
            return NameResult(None, missing, tpl)

        def sub(m):
            v = vals.get(m.group(1), "")
            return sanitize_component(v, self.max_comp).replace(" ", "_")
        name = _TOKEN.sub(sub, tpl)
        name = re.sub(r"(?:(?<=_)|^)(?:Inv|Ref|AY|FY)(?=_|$)", "", name)  # drop label prefixes left without values
        name = re.sub(r"[_\-]{2,}", "_", name).strip("_- .")
        name = sanitize_component(name, self.max_len)
        if not name:
            return NameResult(None, ["all components"], tpl)
        if name.upper() in WINDOWS_RESERVED:
            name = "_" + name
        ext = extension.lower() if extension.startswith(".") else "." + extension.lower()
        return NameResult(name + ext, [], tpl)


def variant(name: str, n: int) -> str:
    """Conflict-avoiding variant: Report.pdf -> Report_2.pdf."""
    p = Path(name)
    return f"{p.stem}_{n}{p.suffix}"
