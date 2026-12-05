"""Learn the office folder structure from one sample folder and make it active automatically.

The user points at one correctly organised folder (a sample client folder or an empty template tree such as
`Template\\2026-27\\April\\Purchase`). Every folder level becomes a candidate destination; FY / AY / month /
quarter folders become variables, and the deepest folder whose name means "Purchase", "Sales", "Bank", "GST" ...
decides which document types go there. The user's own folder names (e.g. "Purchase Bills") are kept exactly.
"""
from __future__ import annotations

import re
from pathlib import Path

from database.database_manager import Database, load_rules, save_user_rules
from utils.date_utils import MONTHS_FULL, MONTHS_SHORT

_FY_DIR = re.compile(r"^(?:F\.?\s*Y\.?\s*)?((?:19|20)\d{2})\s*[-_ ]\s*(\d{2}|\d{4})$", re.I)
# placeholder year folders in an empty template: "20XX-XX", "FY 20XX-XX", "YYYY-YY", "20XX-20XX"
_FY_PLACEHOLDER = re.compile(r"^(F\.?\s*Y\.?\s*)?((?:19|20)?[XY]{2,4})\s*[-_ ]\s*((?:19|20)?[XY]{2,4})$", re.I)
_AY_DIR = re.compile(r"^A\.?\s*Y\.?\s*((?:19|20)\d{2})\s*[-_ ]\s*(\d{2}|\d{4})$", re.I)
_Q_DIR = re.compile(r"^(?:Q[1-4]|Quarter\s*[1-4]|(?:Apr|Jul|Oct|Jan)[a-z]*\s*[-_ ]\s*(?:Jun|Sep|Dec|Mar)[a-z]*)$", re.I)
_FULL = [m.lower() for m in MONTHS_FULL]
_SHORT = [m.lower() for m in MONTHS_SHORT]

GST_ALL = ["gstr1", "gstr3b", "gstr2a", "gstr2b", "gst_challan", "gstr9", "gstr9c", "gst_notice", "gst_order"]
IT_ALL = ["itr_ack", "itr", "form26as", "ais", "tis", "form16", "form16a", "tax_challan", "it_notice", "assessment_order"]
KYC_ALL = ["pan_card", "aadhaar_card", "passport"]
LEGAL_ALL = ["partnership_deed", "llp_agreement", "rent_agreement", "incorporation_certificate", "moa", "aoa",
             "udyam_registration", "shop_establishment"]
REG_ALL = ["gst_registration", "udyam_registration", "shop_establishment", "incorporation_certificate"]
AUDIT_ALL = ["audit_report", "tax_audit_report", "balance_sheet", "profit_loss", "financial_statements",
             "stock_statement", "debtor_confirmation", "creditor_confirmation"]
BANK_ALL = ["bank_statement", "loan_statement", "loan_sanction_letter", "interest_certificate", "bank_confirmation",
            "fixed_deposit_receipt", "cancelled_cheque"]
PERMANENT_ALL = KYC_ALL + LEGAL_ALL + ["gst_registration"]

# (folder-name regex, categories it receives, specificity). A more specific folder beats a generic one.
ROLE_RULES: list[tuple[str, list[str], int]] = [
    (r"gstr[\s\-_]*1", ["gstr1"], 3), (r"gstr[\s\-_]*3\s*b", ["gstr3b"], 3), (r"gstr[\s\-_]*2\s*a", ["gstr2a"], 3),
    (r"gstr[\s\-_]*2\s*b", ["gstr2b"], 3), (r"gstr[\s\-_]*9\s*c", ["gstr9c"], 3),
    (r"gstr[\s\-_]*9|annual\s*returns?", ["gstr9"], 3),
    (r"gst\s*challans?", ["gst_challan"], 3), (r"gst\s*(notices?|orders?)", ["gst_notice", "gst_order"], 3),
    (r"e[\s\-]?way(\s*bills?)?", ["eway_bill"], 3),
    (r"(gst\s*)?(registrations?|certificates?)", REG_ALL, 2),
    (r"itr(\s*v)?|itr\s*ack\w*|acknowledge?ments?|returns?\s*filed", ["itr_ack", "itr"], 3),
    (r"26\s*as", ["form26as"], 3), (r"ais|tis|ais\s*tis", ["ais", "tis"], 3),
    (r"form\s*16\s*a", ["form16a"], 3), (r"form\s*16", ["form16"], 3), (r"tds(\s*certificates?)?", ["form16", "form16a"], 2),
    (r"(income\s*tax\s*|it\s*)?challans?", ["tax_challan"], 2),
    (r"(income\s*tax\s*|it\s*)?notices?", ["it_notice"], 2), (r"assessments?(\s*orders?)?|orders?", ["assessment_order"], 2),
    (r"tax\s*audit(\s*reports?)?|3\s*cd", ["tax_audit_report"], 3),
    (r"audit(\s*reports?)?|audited\s*accounts?", AUDIT_ALL, 2),
    (r"financials?(\s*statements?)?|balance\s*sheets?|final\s*accounts?", ["balance_sheet", "profit_loss", "financial_statements"], 2),
    (r"stock(\s*statements?)?", ["stock_statement"], 3), (r"(balance\s*)?confirmations?", ["debtor_confirmation", "creditor_confirmation"], 2),
    (r"purchases?(\s*(bills?|invoices?|register|vouchers?))?|inward(\s*suppl(y|ies))?", ["purchase_invoice"], 3),
    (r"sales?(\s*(bills?|invoices?|register|vouchers?))?|outward(\s*suppl(y|ies))?", ["sales_invoice"], 3),
    (r"credit\s*notes?|cn", ["credit_note"], 3), (r"debit\s*notes?|dn", ["debit_note"], 3),
    (r"expenses?(\s*vouchers?)?|vouchers?", ["expense_voucher"], 2), (r"journals?(\s*vouchers?)?|jv", ["journal_voucher"], 2),
    (r"ledgers?", ["ledger"], 3), (r"trial\s*balances?|tb", ["trial_balance"], 3), (r"cash(\s*book)?", ["cash_book"], 3),
    (r"loans?", ["loan_statement", "loan_sanction_letter", "interest_certificate"], 3),
    (r"fd|fds|fixed\s*deposits?", ["fixed_deposit_receipt"], 3), (r"cheques?", ["cancelled_cheque"], 3),
    (r"banks?(\s*statements?)?|banking|bank\s*stmts?", BANK_ALL, 2),
    (r"kyc|pan(\s*card)?|aadhaa?r(\s*card)?|passports?|id\s*proofs?", KYC_ALL, 2),
    (r"legal|deeds?|agreements?|partnership(\s*deed)?|llp(\s*agreement)?|moa|aoa|constitution(\s*documents?)?", LEGAL_ALL, 2),
    (r"gst(\s*returns?)?|goods\s*and\s*services\s*tax", GST_ALL, 1),
    (r"income\s*tax|it|direct\s*tax", IT_ALL, 1),
    (r"permanent(\s*(documents?|files?|records?))?|common\s*documents?|master(\s*data)?", PERMANENT_ALL, 1),
    (r"others?(\s*documents?)?|misc(ellaneous)?(\s*documents?)?|general(\s*documents?)?|unsorted", ["unclassified"], 2),
    (r"documents?\s*[-_]\s*permanent|permanent\s*[-_]\s*documents?", PERMANENT_ALL, 2),
    (r"notices?\s*[-&/_]\s*legal|legal\s*[-&/_]\s*notices?|notices?(\s*(and|&)\s*orders?)?",
     ["gst_notice", "gst_order", "it_notice", "assessment_order"], 2),
    (r"investments?", ["fixed_deposit_receipt"], 4),
]
_ROLE_RX = [(re.compile(r"^\s*(?:\d{1,2}\s*[-_.)]?\s+|\d{1,2}\s*[-_.)]\s*)?(?:" + p + r")\s*$", re.I), cats, spec)
            for p, cats, spec in ROLE_RULES]


def _annual_categories() -> set[str]:
    """Document types filed per year (not per month/quarter): they never go into a month or quarter folder."""
    try:
        rules = load_rules("document_rules.json")
        cats = rules.get("categories", rules) if isinstance(rules, dict) else rules
        return {c["id"] for c in cats if isinstance(c, dict) and c.get("period") in ("fy", "ay", "none")}
    except Exception:
        return set()


def classify_dir(name: str) -> tuple[str, str]:
    """Return (kind, info): kind is FY | AY | Month | Quarter | Keyword | Literal."""
    n = name.strip()
    low = n.lower()
    if _AY_DIR.match(n):
        return "AY", "AY YYYY-YY"
    m = _FY_DIR.match(n)
    if m:
        fmt = "FY YYYY-YY" if low.startswith("f") else ("YYYY-YYYY" if len(m.group(2)) == 4 else "YYYY-YY")
        return "FY", fmt
    m = _FY_PLACEHOLDER.match(n)
    if m:
        fmt = "FY YYYY-YY" if m.group(1) else ("YYYY-YYYY" if len(m.group(3)) == 4 else "YYYY-YY")
        return "FY", fmt
    mp = month_pattern(n)
    if mp:
        return "Month", mp
    qp = quarter_pattern(n)
    if qp is not None:
        return "Quarter", qp
    cats, _ = role_of(n)
    if cats:
        return "Keyword", ",".join(cats)
    return "Literal", ""


_NAMED_MONTH_FORMATS = {"{N} - {Full}": "num_full", "{FN} - {Full}": "fy_num_full", "{Full}": "full", "{Short}": "short"}


def _case_token(word: str, base: str) -> str:
    if word.isupper() and len(word) > 1:
        return "{" + base.upper() + "}"
    if word.islower():
        return "{" + base.lower() + "}"
    return "{" + base.capitalize() + "}"


def month_pattern(name: str) -> str | None:
    """'08 NOVEMBER' -> '{FN} {FULL}', '12 - December' -> 'num_full', 'Apr' -> 'short'. None if not a month folder."""
    n = name.strip()
    m = re.fullmatch(r"(?:(\d{1,2})(\s*[-_.)]?\s*))?([A-Za-z]+)", n)
    if not m:
        return None
    word = m.group(3)
    low = word.lower()
    if low in _FULL:
        month, base = _FULL.index(low) + 1, "full"
    elif low in _SHORT or low == "sept":
        month, base = (9 if low == "sept" else _SHORT.index(low) + 1), "short"
    else:
        return None
    pat = _case_token(word, base)
    if m.group(1):
        num = int(m.group(1))
        pad = len(m.group(1)) == 2
        if num == month:
            tok = "{N}" if pad else "{n}"
        elif num == (month - 4) % 12 + 1:
            tok = "{FN}" if pad else "{fn}"
        else:
            return None
        pat = tok + m.group(2) + pat
    return _NAMED_MONTH_FORMATS.get(pat, pat)


_RANGE_RX = re.compile(r"\b(apr|jul|oct|jan)[a-z]*\s*-\s*(jun|sep|dec|mar)[a-z]*\b", re.I)
_QWORD_RX = re.compile(r"\b(q|qtr|quarter)\s*([1-4])\b", re.I)
_Q_START = {"apr": 1, "jul": 2, "oct": 3, "jan": 4}


def quarter_pattern(name: str) -> str | None:
    """'01 QUARTER 1 (APR-JUN)' -> '{QQ} QUARTER {Q} ({RANGE})', 'Q1' -> '' (default). None if not a quarter folder."""
    n = name.strip()
    qm, rm = _QWORD_RX.search(n), _RANGE_RX.search(n)
    if not qm and not rm:
        return None
    q = int(qm.group(2)) if qm else _Q_START[rm.group(1).lower()]
    if qm and rm and _Q_START[rm.group(1).lower()] != q:
        return None
    pat = n
    if rm:
        r = rm.group(0)
        tok = "{RANGE}" if r.isupper() else ("{range}" if r.islower() else "{Range}")
        pat = pat[:rm.start()] + tok + pat[rm.end():]
    qm2 = _QWORD_RX.search(pat)
    if qm2:
        pat = pat[:qm2.start(2)] + "{Q}" + pat[qm2.end(2):]
    lead = re.match(r"^(\d{1,2})(?=\D)", pat)
    if lead:
        if int(lead.group(1)) != q:
            return None
        pat = ("{QQ}" if len(lead.group(1)) == 2 else "{Q}") + pat[lead.end():]
    rest = re.sub(r"\{[A-Za-z]+\}|quarter|qtr|q", "", pat, flags=re.I)
    if re.search(r"[A-Za-z0-9]", rest):
        return None
    return "" if pat.upper() == "Q{Q}" else pat


def role_of(name: str):
    for rx, cats, spec in _ROLE_RX:
        if rx.match(name.strip()):
            return cats, spec
    return None, 0


def learn_structure(reference: Path, max_depth: int = 6, ignore: set[str] | None = None) -> dict:
    """Derive destination templates for every document type from one organised folder.
    Folders in `ignore` (lower-case paths, e.g. folders the program created itself) are not looked at."""
    reference = Path(reference)
    skip = ignore or set()
    # a folder that only wraps the real template (e.g. "Sample template\00 CLIENT TEMPLET") is stepped into
    for _ in range(3):
        try:
            subs = [d for d in reference.iterdir() if d.is_dir() and not d.name.startswith((".", "$", "~"))]
        except OSError:
            break
        if len(subs) == 1 and classify_dir(subs[0].name)[0] == "Literal":
            reference = subs[0]
        else:
            break
    levels: dict[str, int] = {}
    formats: dict[str, dict[str, int]] = {"fy_format": {}, "month_format": {}, "ay_format": {}, "quarter_format": {}}
    annual = _annual_categories()

    def bump(kind, val):
        formats[kind][val] = formats[kind].get(val, 0) + 1

    def walk(p: Path, tokens: list[str], depth: int):
        if tokens:
            key = "/".join(tokens)
            levels[key] = levels.get(key, 0) + 1   # every level is a possible destination
        if depth >= max_depth:
            return
        try:
            subs = sorted(d for d in p.iterdir() if d.is_dir() and not d.name.startswith((".", "$", "~"))
                          and str(d).lower() not in skip
                          and d.name.lower() not in ("tjc kept files", "manual check", "duplicate"))
        except OSError:
            return
        for d in subs:
            kind, info = classify_dir(d.name)
            if kind == "FY":
                bump("fy_format", info)
                tok = "{FY}"
            elif kind == "AY":
                m = _AY_DIR.match(d.name.strip())
                bump("ay_format", "AY YYYY-YYYY" if m and len(m.group(2)) == 4 else "AY YYYY-YY")
                tok = "{AY}"
            elif kind == "Month":
                bump("month_format", info)
                tok = "{Month}"
            elif kind == "Quarter":
                bump("quarter_format", info)
                tok = "{Quarter}"
            else:
                tok = d.name
            walk(d, tokens + [tok], depth + 1)
    walk(reference, [], 0)

    best: dict[str, tuple] = {}
    for pattern, count in levels.items():
        parts = pattern.split("/")
        role_idx, cats, spec = None, None, 0
        for i in range(len(parts) - 1, -1, -1):
            if parts[i].startswith("{"):
                continue
            c, s = role_of(parts[i])
            if c:
                role_idx, cats, spec = i, c, s
                break
            break  # deepest named folder is not a role folder -> not a destination
        if cats is None:
            continue
        has_period = any(t in pattern for t in ("{FY}", "{AY}", "{Month}", "{Quarter}"))
        tpl = "{ClientPath}/" + pattern
        sub_year = "{Month}" in pattern or "{Quarter}" in pattern
        for cat in cats:
            if sub_year and cat in annual:
                continue    # an annual return never goes into a month / quarter folder
            # prefer: specific folder name, period folders kept, deeper (e.g. month below Purchase), frequency
            score = (spec, has_period, len(parts), count)
            if cat not in best or score > best[cat][0]:
                best[cat] = (score, tpl)
    pick = lambda d, default: max(d, key=d.get) if d else default
    return {"patterns": levels, "suggested_templates": {c: v[1] for c, v in best.items()},
            "fy_format": pick(formats["fy_format"], "YYYY-YY"), "month_format": pick(formats["month_format"], "full"),
            "ay_format": pick(formats["ay_format"], "AY YYYY-YY"), "quarter_format": pick(formats["quarter_format"], ""),
            "source": str(reference)}


def structure_quality(res: dict) -> tuple:
    """How well organised a folder is: document types with a destination, how many of those use year/month
    folders, and how many folders there are in total."""
    t = res.get("suggested_templates") or {}
    roles = {tpl for tpl in t.values()}
    with_period = sum(1 for tpl in roles if any(x in tpl for x in ("{FY}", "{AY}", "{Month}", "{Quarter}")))
    return (len(roles), with_period, len(res.get("patterns") or {}))


def pick_template_folder(folders, time_budget_s: float = 30.0, max_depth: int = 6,
                         ignore: set[str] | None = None) -> tuple[Path | None, dict | None]:
    """Choose the best organised client folder from the client index to learn the office structure from.
    A folder only qualifies when it has at least one document-type folder below a year or month folder."""
    import time
    t0 = time.monotonic()
    best = (None, None, (0, 0, 0))
    for f in folders:
        if time.monotonic() - t0 > time_budget_s:
            break
        p = Path(f)
        try:
            if not p.is_dir():
                continue
        except OSError:
            continue
        if str(p).lower() in (ignore or set()):
            continue
        res = learn_structure(p, max_depth, ignore)
        q = structure_quality(res)
        if q[1] >= 1 and q > best[2]:
            best = (p, res, q)
    return best[0], best[1]


def app_made_dirs(db: Database) -> set[str]:
    """Lower-case paths of folders made by the program itself, which must never be learned from:
    * folders recorded when the program created them;
    * folders (also from older versions) that contain nothing but documents the program filed there
      and other such folders - found from the move journal."""
    made = {r["path"].lower() for r in db.query("SELECT path FROM app_created_dirs")}
    filed = {r["dest_path"].lower() for r in db.query("SELECT dest_path FROM journal WHERE dest_path IS NOT NULL")}
    cands: set[Path] = set()
    for f in filed:
        p = Path(f).parent
        for _ in range(6):
            cands.add(p)
            p = p.parent
    for d in sorted(cands, key=lambda x: len(x.parts), reverse=True):   # deepest first
        try:
            entries = list(Path(d).iterdir())
        except OSError:
            continue
        if all((e.is_file() and str(e).lower() in filed) or (e.is_dir() and str(e).lower() in made)
               for e in entries):
            made.add(str(d).lower())
    return made


def learn_and_apply(db: Database, reference: Path | str) -> dict:
    """Learn from the template folder and make it the active folder structure immediately.
    Document types that have no matching folder in the template keep their previous template."""
    res = learn_structure(Path(reference))
    if not res["suggested_templates"]:
        return res
    rules = load_rules("folder_rules.json")
    rules.setdefault("templates", {}).update(res["suggested_templates"])
    rules["formats"] = {**rules.get("formats", {}), "fy_format": res["fy_format"], "month_format": res["month_format"],
                        "ay_format": res["ay_format"], "quarter_format": res["quarter_format"]}
    rules["learned_from"] = res["source"]
    save_user_rules("folder_rules.json", rules)
    for k in ("fy_format", "month_format", "ay_format", "quarter_format"):
        db.set_setting(k, res[k])
    db.set_setting("structure_template", res["source"])
    db.audit("folder_structure_learned", "settings", "", new={"source": res["source"],
                                                              "document_types": len(res["suggested_templates"])})
    return res
