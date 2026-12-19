"""Application state for the single local user: open company / year, the input pack, the computed statements (cached)."""
import traceback
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from engine.compute import build
from engine.config import load_config
from engine.db import Store, vlabel
from engine.diffs import audit_summary
from engine.forms import sync_disclosures
from engine.library import effective_cfg
from engine.loader import empty_pack, load_pack, normalise_sheet
from engine.mapper import Mapper
from engine.rollforward import roll_forward
from engine.situations import by_id
from engine.utils import current_user, file_name, to_date

ROOT = Path(__file__).resolve().parent.parent


HELP_DIR = ROOT / "config" / load_config()["settings"].get("help_dir", "help")


def fy_label(fy_end):
    d = to_date(fy_end)
    return f"FY {d.year - 1}-{str(d.year)[2:]}" if d else str(fy_end)


class AppState:
    def __init__(self):
        self.base_cfg = load_config()
        self.shipped_settings = dict(self.base_cfg["settings"])
        self.db = Store(ROOT / self.base_cfg["settings"]["database_file"])
        self.user = current_user()
        self.undo_stack = []
        if not self.db.problem:
            self.apply_user_settings()
        self.cid = self.yid = None
        self.pack = None
        self._R, self._cfg, self._mapper = None, None, None
        self.error = None
        self.outputs = {}
        self.last_saved = None
        self.lib_version = 0
        self._prior = {}
        if not self.db.problem:
            self.restore_last()
            self.housekeeping()

    # ------------------------------------------------------------------ user settings over the shipped defaults
    def apply_user_settings(self):
        over = self.db.get_template("app", "settings") or {}
        merged = dict(self.shipped_settings)
        for k, v in over.items():
            merged[k] = (dict(merged[k]) | v) if isinstance(v, dict) and isinstance(merged.get(k), dict) else v
        self.base_cfg["settings"] = merged
        self._cfg, self._R = None, None

    @property
    def settings(self):
        return self.base_cfg["settings"]

    def set_setting(self, key, value):
        over = self.db.get_template("app", "settings") or {}
        old = self.settings.get(key)
        over[key] = value
        self.db.save_template("app", "settings", over)
        self.apply_user_settings()
        self.db.log(self.yid, "Settings", "Change", key, str(old), str(value), self.cid)

    def reset_setting(self, key):
        over = self.db.get_template("app", "settings") or {}
        if key in over:
            old = over.pop(key)
            self.db.save_template("app", "settings", over)
            self.apply_user_settings()
            self.db.log(self.yid, "Settings", "Reset to default", key, str(old), str(self.settings.get(key)), self.cid)

    def housekeeping(self):
        """Empty the recycle bin of old items and take the automatic backup when it is due."""
        try:
            self.db.purge_older_than(int(self.settings.get("recycle_bin_days", 30)))
            self.auto_backup()
        except Exception:  # noqa: BLE001 - housekeeping must never stop the app
            pass

    def backup_dir(self):
        d = Path(self.settings.get("auto_backup", {}).get("folder") or "data/backups")
        return d if d.is_absolute() else ROOT / d

    def auto_backup(self, force=False):
        ab = self.settings.get("auto_backup", {})
        if not (ab.get("enabled", True) or force) or not self.db.companies():
            return None
        d = self.backup_dir()
        d.mkdir(parents=True, exist_ok=True)
        existing = sorted(d.glob("Auto backup *.fsbackup"))
        if existing and not force:
            age = datetime.now() - datetime.fromtimestamp(existing[-1].stat().st_mtime)
            if age.total_seconds() < float(ab.get("every_hours", 24)) * 3600:
                return None
        f = d / f"Auto backup {datetime.now():%Y-%m-%d %H%M%S}.fsbackup"
        f.write_bytes(self.db.backup_bytes())
        for old in sorted(d.glob("Auto backup *.fsbackup"))[:-int(ab.get("keep", 10))]:
            old.unlink(missing_ok=True)
        return f

    # ------------------------------------------------------------------ configuration (library-aware)
    @property
    def cfg(self):
        fy = self.db.year(self.yid).get("fy_end") if self.yid else None
        key = (self.cid, fy, self.lib_version)
        if self._cfg is None or self._cfg[0] != key:
            self._cfg = (key, effective_cfg(self.base_cfg, self.db, self.cid, fy))
            self._mapper = None
        return self._cfg[1]

    @property
    def mapper(self):
        _ = self.cfg  # a library change rebuilds the configuration and with it the mapper
        if self._mapper is None:
            self._mapper = Mapper(self.cfg)
        return self._mapper

    def library_changed(self):
        self.lib_version += 1
        self._R = None

    # ------------------------------------------------------------------ companies / years
    @property
    def has(self):
        return self.yid is not None and self.pack is not None

    def companies(self):
        return self.db.companies()

    def years(self, cid=None):
        return self.db.years(cid or self.cid) if (cid or self.cid) else []

    def open(self, cid, yid):
        self.cid, self.yid = cid, yid
        self.db.save_template("app", "last_opened", {"cid": cid, "yid": yid})
        self.pack = self.db.load_pack(yid, self.cfg)
        self._R, self.outputs, self.error = None, {}, None

    def close(self):
        self.cid = self.yid = self.pack = None
        self._R = None

    def restore_last(self):
        last = self.db.get_template("app", "last_opened")
        if last and any(y["id"] == last["yid"] for c in self.db.companies() for y in self.db.years(c["id"])):
            try:
                self.open(last["cid"], last["yid"])
            except Exception:  # noqa: BLE001 - a damaged last session must not stop the app
                self.close()

    def unique_name(self, name):
        existing = self.db.all_names()
        base, i = name, 2
        while name in existing:
            name, i = f"{base} ({i})", i + 1
        return name

    def create_company(self, name, fy_end, unit, ctype, situation, copy_mapping_from=None):
        cfg = self.base_cfg
        pack = empty_pack(cfg)
        fy = to_date(fy_end) or date(date.today().year, 3, 31)
        py = fy.replace(year=fy.year - 1)
        sit = by_id(situation, cfg) if isinstance(situation, str) else None
        first_year = bool(sit["first_year"]) if sit else bool(situation)
        vals = {"Company Name": name, "Financial Year End": fy.isoformat(), "Previous Year End": py.isoformat(), "Reporting Unit": unit,
                "Company Type": ctype, "First Financial Year": "Yes" if first_year else "No"}
        if sit:
            vals["Starting Situation"] = sit["label"]
        co = pack["Company"].copy()
        for k, v in vals.items():
            if (co["Field"] == k).any():
                co.loc[co["Field"] == k, "Value"] = v
            else:
                co = pd.concat([co, pd.DataFrame([{"Field": k, "Value": v}])], ignore_index=True)
        pack["Company"] = co
        name = self.unique_name(name)
        cid = self.db.create_company(name)
        yid = self.db.create_year(cid, fy.isoformat(), pack)
        if copy_mapping_from:
            mm = self.db.mapping_master(copy_mapping_from)
            if len(mm):
                self.db.save_mapping_master(cid, mm)
        self.db.log(yid, "All", "Create", f"Company '{name}' created", company_id=cid)
        self.open(cid, yid)
        self.backup("Company created", "Create")
        return cid, yid

    def create_from_pack(self, pack, name=None):
        co = pack["Company"].set_index("Field")["Value"].to_dict()
        name = self.unique_name(name or co.get("Company Name") or "New company")
        cid = self.db.create_company(name)
        yid = self.db.create_year(cid, str(to_date(co.get("Financial Year End")) or date.today()), pack)
        if len(pack["Mapping"]):
            self.db.save_mapping_master(cid, pack["Mapping"].merge(pack["TB"][["GL Code", "GL Name"]], on="GL Code", how="left"))
        self.db.log(yid, "All", "Create", f"Company '{name}' created", company_id=cid)
        self.open(cid, yid)
        self.backup("Company created", "Create")
        return cid, yid

    def roll_forward(self):
        """Creates next year from the open year (last year's final figures become comparatives) and opens it."""
        R = self.R
        p2, fy2 = roll_forward(self.pack, R, self.cfg)
        p2 = {k: normalise_sheet(v, k, self.cfg) for k, v in p2.items() if k in self.cfg["schema"]["sheets"]}
        y2 = self.db.create_year(self.cid, fy2, p2)
        self.db.log(y2, "All", "Roll forward", f"Created from {fy_label(R.fy_end)} {self.current_version()}", company_id=self.cid)
        self.open(self.cid, y2)
        self.backup(f"Rolled forward from {fy_label(R.fy_end)}", "Create")
        return y2

    def load_demo(self, path):
        pack, _ = load_pack(Path(path).read_bytes(), self.base_cfg)
        return self.create_from_pack(pack)

    # ------------------------------------------------------------------ saving
    @property
    def locked(self):
        return bool(self.yid and self.db.is_locked(self.yid))

    def save(self, sheet, df, action="Edit", details=""):
        self.save_many({sheet: df}, action, details)

    def save_many(self, sheets, action="Edit", details="", undoable=True):
        """Save one or more sheets in one transaction; the audit trail gets what changed (before -> after); Undo can reverse it."""
        new = {k: normalise_sheet(v, k, self.cfg) for k, v in sheets.items()}
        old = {k: self.pack.get(k) for k in new}
        self.db.save_sheets(self.yid, new)  # raises YearLocked when the year is Final
        self.pack.update(new)
        n = int(self.settings.get("audit_change_lines", 25))
        for k in new:
            summ, before, after = audit_summary(old[k], new[k], n)
            self.db.log(self.yid, k, action, f"{details} ({summ})" if details else summ, before, after, self.cid)
        if undoable:
            self.undo_stack.append({"yid": self.yid, "sheets": old, "label": f"{action}: {details}" if details else action})
            del self.undo_stack[:-int(self.settings.get("undo_steps", 30))]
        self._R, self.outputs = None, {}
        self.last_saved = datetime.now()

    def can_undo(self):
        return bool(self.undo_stack) and self.undo_stack[-1]["yid"] == self.yid

    def undo(self):
        if not self.can_undo():
            return None
        step = self.undo_stack.pop()
        self.save_many({k: v for k, v in step["sheets"].items() if v is not None}, "Undo", step["label"], undoable=False)
        return step["label"]

    def backup(self, label, event="Manual", issue=False):
        """Numbered version of the whole year (v0.x drafts, v1.0 first issue ...)."""
        st = self.db.year(self.yid).get("status", "")
        v = self.db.save_version(self.yid, label, self.pack, event, st, issue)
        self.db.log(self.yid, "Versions", "Version saved", f"{v['label']} {label} ({event})", company_id=self.cid)
        return v

    def current_version(self):
        v = self.db.latest_version(self.yid) if self.yid else None
        return vlabel(v["major"], v["minor"]) if v else "v0.0"

    def is_issued(self):
        return self.db.year(self.yid).get("status") == self.settings.get("final_status", "Final") if self.yid else False

    def out_name(self, doc_key, ext, version=None, when=None):
        """Output file name from the pattern in settings - company, document, year, version, date and time."""
        st = self.settings
        when = when or datetime.now()
        co = self.company()
        tokens = {"company": co.get("Company Name") or self.db.company_name(self.cid), "document": st.get("documents", {}).get(doc_key, doc_key),
                  "fy": fy_label(co.get("Financial Year End")), "version": version or self.current_version(),
                  "date": when.strftime(st.get("file_date_format", "%Y-%m-%d")), "time": when.strftime(st.get("file_time_format", "%H%M")),
                  "status": self.db.year(self.yid).get("status", "") if self.yid else ""}
        return file_name(st.get("file_name_pattern", "{company} - {document} - {version}"), tokens, ext)

    # ------------------------------------------------------------------ attached reports (auditor's report etc.)
    def add_attachment(self, name, data):
        sha = self.db.add_file(self.yid, None, name, "Attachment", data)
        fid = next(f["id"] for f in self.db.files(self.yid) if f["sha256"] == sha and f["kind"] == "Attachment")
        self.db.log(self.yid, "Report set", "Attach file", name, company_id=self.cid)
        return fid

    def attachments(self):
        """{file id as text: (kind 'pdf'|'docx', name, bytes)} for the files named in the report set."""
        from engine.docstyle import report_set
        out = {}
        for fid in report_set(self.pack, self.cfg)["Attachment"]:
            if str(fid).strip():
                try:
                    name, data = self.db.file_bytes(int(float(fid)))
                except (TypeError, ValueError):
                    continue
                if data:
                    out[str(fid)] = ("docx" if name.lower().endswith(".docx") else "pdf", name, data)
        return out

    def file_name_of(self, fid):
        f = next((f for f in self.db.files(self.yid) if str(f["id"]) == str(fid).split(".")[0]), None)
        return f["name"] if f else ""

    # ------------------------------------------------------------------ custom mapping rules
    def rules(self):
        from engine.rules import upgrade
        raw = self.db.get_template("rules", "Custom rules") or []
        up = upgrade(raw, self.base_cfg)
        if up != raw:
            self.db.save_template("rules", "Custom rules", up)
        return up

    def save_rules(self, rules, action, details, before="", after=""):
        self.db.save_template("rules", "Custom rules", rules)
        self.db.log(self.yid, "Mapping rules", action, details, before, after, self.cid)

    def captions(self):
        ns = self.pack["Note_Settings"]
        return {k[4:]: v for k, v in zip(ns["Key"], ns["Face Label"]) if str(k).startswith("ROW:") and str(v).strip()}

    # ------------------------------------------------------------------ chart of accounts (one per company)
    def coa_settings(self):
        d = self.db.get_template("coa_settings", str(self.cid)) or {}
        return {"maker_checker": d.get("maker_checker", self.cfg["settings"].get("chart_of_accounts", {}).get("maker_checker_default", False))}

    def save_coa_settings(self, **kw):
        self.db.save_template("coa_settings", str(self.cid), self.coa_settings() | kw)

    def chart(self):
        return self.db.coa(self.cid)

    def apply_chart_cf(self):
        """Copies the chart's cash flow class of each GL into this year's mapping (the statements read it from there)."""
        mp = self.pack["Mapping"].copy()
        if not len(mp) or self.locked:  # a Final year is never changed automatically
            return
        ch = self.chart()
        cf = dict(zip(ch["GL Code"].astype(str), ch["CF Class"].astype(str)))
        new = mp["GL Code"].astype(str).map(lambda g: cf.get(g, "")).fillna("")
        old = mp["CF Class"].astype(str).fillna("") if "CF Class" in mp.columns else pd.Series("", index=mp.index)
        if (new.values != old.values).any():
            mp["CF Class"] = new
            self.save("Mapping", mp, "Chart", "Cash flow classes taken from the chart of accounts")

    def sync_forms(self):
        if self.locked:  # a Final year is never changed automatically
            return 0
        disc, n = sync_disclosures(self.pack["Disclosures"], self.pack, self.cfg)
        if n:
            self.save("Disclosures", disc, "Sync", f"{n} note form(s) switched on")
        return n

    # ------------------------------------------------------------------ computed statements
    @property
    def R(self):
        if self._R is None and self.has:
            try:
                self._R = build(self.pack, self.cfg)
                self.error = None
            except Exception as e:  # noqa: BLE001
                self.error = f"{e}\n{traceback.format_exc(limit=3)}"
                self._R = None
        return self._R

    def company(self):
        return self.pack["Company"].set_index("Field")["Value"].to_dict() if self.has else {}

    def prior(self):
        """Last year's final build in this app (same company, year ending on this year's previous year end), or None."""
        if not self.has:
            return None
        py_end = to_date(self.company().get("Previous Year End"))
        for y in self.years():
            if to_date(y["fy_end"]) == py_end and y["id"] != self.yid:
                key = (y["id"], y.get("updated"))
                if key not in self._prior:
                    self._prior = {key: build(self.db.load_pack(y["id"], self.cfg), self.cfg)}
                return self._prior[key]
        return None

    # ------------------------------------------------------------------ progress
    def _layout_status(self):
        from engine.docstyle import report_set
        rs = report_set(self.pack, self.cfg)
        inc = rs[rs["Include"].str.lower() == "yes"]
        missing = inc[inc["Source"].str.startswith("Attach") & (inc["Attachment"].astype(str).str.strip() == "")]
        return "wip" if len(missing) else "done"

    def checks(self):
        R = self.R
        return pd.DataFrame(R.checks) if R else pd.DataFrame(columns=["Area", "Check", "Year", "A", "B", "Difference", "Status"])

    def counts(self):
        ck = self.checks()
        return {"ok": int(ck["Status"].isin(["OK", "Rounding"]).sum()), "warn": int((ck["Status"] == "Warning").sum()),
                "err": int((ck["Status"] == "Error").sum()) + sum(1 for i in (self.R.issues if self.R else []) if i[0] == "Error")}

    def status(self):
        """done / wip / todo for each workflow step."""
        R = self.R
        if not R:
            return {}
        tb = R.tb
        live = tb[(tb["Final CY"].abs() > 0) | (tb["Final PY"].abs() > 0)]
        unm = int((live["Line Code"] == "").sum())
        ck = self.checks()
        errs = int((ck["Status"] == "Error").sum())
        ppl = self.pack["People"]
        adj = R.adjustments
        unbal = sum(abs(g["Debit"].sum() - g["Credit"].sum()) > 0.005 for _, g in adj.groupby("Adj No")) if len(adj) else 0
        form_warn = int(((ck["Area"] == "Note forms") & (ck["Status"] != "OK")).sum())
        ns = self.pack["Note_Settings"]
        reviewed = int((ns["Status"] == "Reviewed").sum())
        co = R.company
        prior = self.prior() is not None or len(self.pack["PY_Reported"])
        tb_ok = len(tb) and abs(R.tb_diff_CY) < 0.5 and abs(R.tb_diff_PY) < 0.5 and not R.tb_arith_fail and not R.tb_cont_fail
        return {
            "company": "done" if co.get("Company Name") and co.get("Financial Year End") and (ppl["Signs FS"] == "Yes").any() else
                       ("wip" if co.get("Company Name") else "todo"),
            "import": "done" if len(tb) and tb["CY Closing"].abs().sum() > 0 else "todo",
            "tb": "done" if tb_ok and len(live) else ("wip" if len(tb) else "todo"),
            "pycheck": ("done" if R.py_unresolved == 0 else "wip") if prior and not R.first_year else "na",
            "map": "done" if len(live) and unm == 0 else ("wip" if len(live) else "todo"),
            "adjustments": "done" if len(adj) and unbal == 0 else ("wip" if unbal else "todo"),
            "checklist": "done" if form_warn == 0 and len(self.pack["Questionnaire"]) else "wip",
            "studio": "done" if reviewed and reviewed >= len(R.notes) else ("wip" if reviewed else "todo"),
            "review": "done" if errs == 0 and len(live) else "wip",
            "layout": self._layout_status(),
            "coa": self._coa_status(live),
            "export": "done" if self.outputs or self._exported() else "todo",
        }

    def _coa_status(self, live):
        """Chart of accounts: done when every GL in this year's trial balance is in the chart and approved."""
        try:
            ch = self.chart()
        except Exception:  # noqa: BLE001
            return "todo"
        if not len(ch):
            return "todo"
        erp = live[live["GL Type"].astype(str) != "Presentation"] if "GL Type" in live.columns else live
        codes = set(erp["GL Code"].astype(str))  # presentation GLs (adjustments, splits) live only in the app, not in the ERP chart
        inchart = ch[ch["GL Code"].astype(str).isin(codes)]
        pending = int((~inchart["Status"].astype(str).str.strip().str.lower().isin(["", "approved"])).sum())
        return "done" if len(inchart) == len(codes) and pending == 0 else "wip"

    def _exported(self):
        """An export is logged for this year (so the step stays done after the app is restarted)."""
        try:
            return self.db.has_action(self.yid, "Export")
        except Exception:  # noqa: BLE001
            return False

STATE = AppState()
