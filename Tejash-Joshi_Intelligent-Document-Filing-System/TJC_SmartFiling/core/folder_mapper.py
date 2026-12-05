"""Destination folder templates, client overrides, preview and scan-and-learn."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from database.database_manager import Database, load_rules
from utils.date_utils import ay_label, fy_label, fy_month_number, month_label, quarter, quarter_label
from utils.security_utils import has_reparse_in_chain, is_within, sanitize_component

VARIABLES = ["ClientPath", "ClientName", "FY", "AY", "CalendarYear", "Month", "MonthNumber",
             "FinancialYearMonthNumber", "Quarter", "DocumentType", "BankName", "AccountLast4", "Direction"]
_VAR_RX = re.compile(r"\{(\w+)\}")


@dataclass
class MapContext:
    client_path: str
    client_name: str
    category: str
    document_type: str            # human label e.g. "Purchase Invoice"
    group: str = ""
    period: date | None = None    # date that decides FY/Month
    fy_start: int | None = None
    bank: str | None = None
    account_last4: str | None = None
    direction: str = ""


@dataclass
class MapResult:
    path: Path | None
    template: str = ""
    missing_vars: list[str] = field(default_factory=list)
    error_code: str = ""
    reason: str = ""
    exists: bool = False


class FolderMapper:
    def __init__(self, db: Database | None = None, rules: dict | None = None, settings: dict | None = None):
        self.db = db
        self.rules = rules or load_rules("folder_rules.json")
        s = settings or {}
        f = self.rules.get("formats", {})
        self.fy_format = s.get("fy_format") or f.get("fy_format", "YYYY-YY")
        self.ay_format = s.get("ay_format") or f.get("ay_format", "AY YYYY-YY")
        self.month_format = s.get("month_format") or f.get("month_format", "full")
        self.quarter_format = s.get("quarter_format") or f.get("quarter_format", "")

    def template_for(self, category: str, group: str = "", client_id: int | None = None) -> str:
        if client_id and self.db is not None:
            r = self.db.one("SELECT template FROM folder_overrides WHERE client_id=? AND category=?", (client_id, category))
            if r and r["template"]:
                return r["template"]
        t = self.rules.get("templates", {}).get(category)
        if t:
            return t
        return self.rules.get("group_defaults", {}).get(group) or self.rules.get("fallback", "")

    def variables(self, ctx: MapContext) -> dict[str, str | None]:
        fy = ctx.fy_start
        if fy is None and ctx.period:
            fy = ctx.period.year if ctx.period.month >= 4 else ctx.period.year - 1
        m = ctx.period.month if ctx.period else None
        return {
            "ClientPath": ctx.client_path, "ClientName": ctx.client_name,
            "FY": fy_label(fy, self.fy_format) if fy else None,
            "AY": ay_label(fy, self.ay_format) if fy else None,
            "CalendarYear": str(ctx.period.year) if ctx.period else None,
            "Month": month_label(m, self.month_format) if m else None,
            "MonthNumber": f"{m:02d}" if m else None,
            "FinancialYearMonthNumber": f"{fy_month_number(m):02d}" if m else None,
            "Quarter": quarter_label(m, self.quarter_format) if m else None,
            "DocumentType": ctx.document_type, "BankName": ctx.bank, "AccountLast4": ctx.account_last4,
            "Direction": ctx.direction or None,
        }

    def resolve(self, ctx: MapContext, client_id: int | None = None, template: str | None = None) -> MapResult:
        tpl = template or self.template_for(ctx.category, ctx.group, client_id)
        if not tpl:
            return MapResult(None, "", [], "E013", "No folder template for this category")
        if not tpl.startswith("{ClientPath}"):
            return MapResult(None, tpl, [], "E013", "Template must start with {ClientPath} (filing is restricted to client folders)")
        vals = self.variables(ctx)
        missing = [v for v in _VAR_RX.findall(tpl) if vals.get(v) in (None, "")]
        unknown = [v for v in _VAR_RX.findall(tpl) if v not in vals]
        if unknown:
            return MapResult(None, tpl, unknown, "E013", f"Unknown template variables: {', '.join(unknown)}")
        if missing:
            code = "E003" if any(v in ("FY", "AY", "Month", "MonthNumber", "Quarter", "CalendarYear",
                                       "FinancialYearMonthNumber") for v in missing) else "E013"
            return MapResult(None, tpl, missing, code, f"Missing values for {', '.join(missing)}")
        rest = tpl[len("{ClientPath}"):]
        parts = [p for p in re.split(r"[\\/]+", rest) if p]
        path = Path(ctx.client_path)
        for p in parts:
            comp = _VAR_RX.sub(lambda m: str(vals[m.group(1)]), p)
            comp = sanitize_component(comp)
            if comp in ("", ".", ".."):
                return MapResult(None, tpl, [], "E013", "Template produced an empty or unsafe folder name")
            path = path / comp
        if not is_within(path, Path(ctx.client_path)):
            return MapResult(None, tpl, [], "E013", "Resolved path escapes the client folder")
        return MapResult(path, tpl, exists=path.exists())

    @staticmethod
    def ensure(path: Path, client_root: Path, create: bool) -> tuple[bool, str]:
        """Make sure the destination exists and is safe. Returns (ok, error_code)."""
        if not is_within(path, client_root):
            return False, "E013"
        if path.exists():
            if has_reparse_in_chain(path, client_root):
                return False, "E013"
            return True, ""
        if not create:
            return False, "E007"
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError:
            return False, "E007"
        return True, ""

    # ---- persistence of user templates ------------------------------------
    def set_override(self, client_id: int, category: str, template: str) -> None:
        self.db.execute("INSERT INTO folder_overrides(client_id,category,template) VALUES(?,?,?) "
                        "ON CONFLICT(client_id,category) DO UPDATE SET template=excluded.template",
                        (client_id, category, template))

    def remove_override(self, client_id: int, category: str) -> None:
        # never deleted: the override is cleared (empty = use the normal template)
        self.db.execute("UPDATE folder_overrides SET template='' WHERE client_id=? AND category=?", (client_id, category))




# Structure learning lives in core/structure_learning.py (re-exported for compatibility)
from core.structure_learning import classify_dir, learn_and_apply, learn_structure  # noqa: E402,F401
