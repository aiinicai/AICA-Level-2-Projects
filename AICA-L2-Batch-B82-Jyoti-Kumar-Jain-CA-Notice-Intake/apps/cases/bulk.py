"""Case import from Excel: template with drop-downs, preview, validation, duplicates, error report, commit.

Reuses masters.BulkUpload (master="case") to hold the preview, so nothing is saved until the user confirms.
"""
import datetime as dt
import re
from io import BytesIO

from django.core.exceptions import ValidationError
from django.db import transaction
from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

from apps.accounts.models import User
from apps.masters.bulk import DUPLICATE, ERROR, MAX_ROWS, VALID, WARN, _cell_str, summary
from apps.masters.models import Assessee, Authority, Group, ProceedingType

from .models import Case, validate_ay

KEY = "case"
PAN_RE = re.compile(r"[A-Z]{5}[0-9]{4}[A-Z]")

# (header, required, help). Order = template order. "auto" columns are formulas and are ignored on import.
COLUMNS = [
    ("Assessee", True, "Pick from list: NAME | PAN. Type part of the name to search (Excel 365). A bare PAN also works."),
    ("PAN (auto)", None, "Filled from the Assessee column. Do not type."),
    ("Group", False, "Optional. Group code or name. Blank = assessee's primary group."),
    ("Proceeding Type", True, "Pick from list (CODE – Name). The code alone also works."),
    ("Period Needed (auto)", None, "Which period column this proceeding type needs. Do not type."),
    ("Assessment Year", False, "Needed when Period Needed = Assessment year. Like 2023-24."),
    ("Tax Year", False, "Needed when Period Needed = Tax year (Income-tax Act, 2025). Like 2026-27."),
    ("Block Period", False, "Needed when Period Needed = Block period. e.g. 2016-17 to 2022-23"),
    ("Search Date", False, "Needed when Period Needed = Search date. dd-mm-yyyy"),
    ("Authority", False, "Optional. Name as in the Authorities master. A new name is added to the master (shown in preview)."),
    ("Accountable Partner (username)", True, "Pick from list: login username of a partner."),
    ("Restricted (Y/N)", False, "Y or N. Blank = N. Y only if you may restrict cases."),
    ("Restricted Users (usernames)", False, "Only if Restricted = Y. Login usernames separated by commas."),
    ("Status", False, "Open or Closed. Blank = Open."),
    ("Description", False, "Optional free text."),
]
HEADERS = [h for h, _, _ in COLUMNS]
INPUT_HEADERS = [h for h, req, _ in COLUMNS if req is not None]
REQUIRED = [h for h, req, _ in COLUMNS if req]
PERIOD_COL = {"AY": "Assessment Year", "TAX_YEAR": "Tax Year", "BLOCK": "Block Period", "SEARCH_DATE": "Search Date"}
NEW_AUTH = "__new__:"


def _norm_header(h):
    return re.sub(r"\s*\*\s*$", "", _cell_str(h)).strip().lower()


# ---------------------------------------------------------------- template

def _ay_list(first, last):
    return [f"{y}-{(y + 1) % 100:02d}" for y in range(first, last + 1)]


def template_workbook():
    today = dt.date.today()
    cur = today.year if today.month >= 4 else today.year - 1
    assessees = [f"{a.name.strip()} | {a.pan}" for a in Assessee.objects.filter(is_active=True).order_by("name")]
    groups = [g.name for g in Group.objects.filter(is_active=True).order_by("name")]
    procs = list(ProceedingType.objects.filter(is_active=True).order_by("code"))
    partners = list(User.objects.filter(role=User.PARTNER, is_active=True).order_by("username")
                    .values_list("username", flat=True))
    ays = list(reversed(_ay_list(2000, cur)))
    tys = _ay_list(2026, max(cur + 5, 2031))

    F = "Arial"
    hfont, norm = Font(name=F, bold=True, color="FFFFFF"), Font(name=F)
    hfill, pfill = PatternFill("solid", fgColor="1F4E78"), PatternFill("solid", fgColor="2E75B6")
    auto, pink = PatternFill("solid", fgColor="E7E6E6"), PatternFill("solid", fgColor="F8CBAD")
    widths = [42, 13, 34, 48, 18, 15, 12, 24, 13, 28, 22, 11, 26, 10, 40]
    N = 1000

    wb = Workbook()
    ws = wb.active
    ws.title = "Cases"
    for i, ((h, req, tip), w) in enumerate(zip(COLUMNS, widths), 1):
        c = ws.cell(1, i, h + (" *" if req else ""))
        c.font, c.fill = hfont, (pfill if h in PERIOD_COL.values() else hfill)
        c.alignment = Alignment(wrap_text=True, vertical="center")
        c.comment = Comment(tip, "Template")
        ws.column_dimensions[c.column_letter].width = w
    ws.row_dimensions[1].height = 32
    ws.freeze_panes = "B2"

    L = wb.create_sheet("Lists")
    cols = [("Assessee", assessees), ("Group", groups), ("Proceeding Type", [f"{p.code} – {p.name}" for p in procs]),
            ("Period Kind", [p.get_period_kind_display() for p in procs]), ("Assessment Year", ays), ("Tax Year", tys),
            ("Partner username", partners), ("Y/N", ["Y", "N"]), ("Status", ["Open", "Closed"])]
    names = ["lstAssessee", "lstGroup", "lstProc", "lstProcKind", "lstAY", "lstTY", "lstPartner", "lstYN", "lstStatus"]
    for i, ((h, vals), nm) in enumerate(zip(cols, names), 1):
        c = L.cell(1, i, h)
        c.font, c.fill = hfont, hfill
        for r, v in enumerate(vals, 2):
            L.cell(r, i, v).font = norm
        letter = c.column_letter
        L.column_dimensions[letter].width = max(10, min(56, max([len(str(v)) for v in vals] + [len(h)]) + 2))
        wb.defined_names[nm] = DefinedName(nm, attr_text=f"Lists!${letter}$2:${letter}${max(len(vals), 1) + 1}")

    def dv(formula, rng, title, msg):
        d = DataValidation(type="list", formula1=formula, allow_blank=True, showErrorMessage=True,
                           errorTitle=title, error=msg, errorStyle="stop")
        d.add(rng)
        ws.add_data_validation(d)
    dv("=lstAssessee", f"A2:A{N}", "Assessee", "Pick an assessee from the list. Add new assessees in the app first.")
    dv("=lstGroup", f"C2:C{N}", "Group", "Pick a group from the list.")
    dv("=lstProc", f"D2:D{N}", "Proceeding type", "Pick a proceeding type from the list.")
    dv("=lstAY", f"F2:F{N}", "Assessment year", "Pick an AY like 2023-24.")
    dv("=lstTY", f"G2:G{N}", "Tax year", "Pick a tax year like 2026-27.")
    dv("=lstPartner", f"K2:K{N}", "Partner", "Pick a partner username.")
    dv("=lstYN", f"L2:L{N}", "Restricted", "Y or N.")
    dv("=lstStatus", f"N2:N{N}", "Status", "Open or Closed.")
    dd = DataValidation(type="date", operator="between", formula1="DATE(1990,1,1)", formula2="DATE(2100,12,31)",
                        allow_blank=True, showErrorMessage=True, errorTitle="Search date", error="Enter a date as dd-mm-yyyy.")
    dd.add(f"I2:I{N}")
    ws.add_data_validation(dd)

    for r in range(2, N + 1):
        ws.cell(r, 2, f'=IF(A{r}="","",RIGHT(A{r},10))').fill = auto
        ws.cell(r, 5, f'=IF(D{r}="","",IFERROR(INDEX(lstProcKind,MATCH(D{r},lstProc,0)),"?"))').fill = auto
        ws.cell(r, 9).number_format = "dd-mm-yyyy"
        for c in range(1, len(COLUMNS) + 1):
            ws.cell(r, c).font = norm
    for col, kind in (("F", "Assessment year"), ("G", "Tax year"), ("H", "Block period"), ("I", "Search date")):
        ws.conditional_formatting.add(f"{col}2:{col}{N}", FormulaRule(formula=[f'AND($E2="{kind}",{col}2="")'], fill=pink))
    ws.conditional_formatting.add(f"K2:K{N}", FormulaRule(formula=['AND($A2<>"",K2="")'], fill=pink))
    ws.conditional_formatting.add(f"D2:D{N}", FormulaRule(formula=['AND($A2<>"",D2="")'], fill=pink))
    ws.conditional_formatting.add(f"M2:M{N}", FormulaRule(formula=['AND($L2<>"Y",M2<>"")'], fill=pink))

    info = wb.create_sheet("Instructions", 0)
    info.append(["How to use this template"])
    info["A1"].font = Font(name=F, bold=True, size=13)
    for line in [
        "1. Fill one case per row on the Cases sheet, starting at row 2. Columns marked * are required.",
        "2. Grey columns (PAN, Period Needed) fill themselves. Do not type in them.",
        "3. Fill only the one period column that 'Period Needed' names. A pink cell means something required is missing.",
        "4. Case ID is not in the file: the app gives it on import (proceeding prefix + running number from 101).",
        "5. The drop-down lists come from the app on the day you downloaded this file. Add a new assessee in the app first.",
        "6. In the app: Cases > Import cases > choose this file > check the preview > Import valid rows.",
        "   A case that already exists (same assessee, proceeding type and period) is skipped.",
        "",
    ]:
        info.append([line])
    info.append(["Column", "Required", "What to enter"])
    for c in info[info.max_row]:
        c.font, c.fill = hfont, hfill
    for h, req, tip in COLUMNS:
        info.append([h, "Yes" if req else ("Auto" if req is None else "No"), tip])
    info.column_dimensions["A"].width = 34
    info.column_dimensions["B"].width = 10
    info.column_dimensions["C"].width = 100
    wb.active = 1
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------- parsing

SKIP_SHEETS = {"instructions", "lists"}


def _case_sheets(wb):
    """Every sheet (except Instructions and Lists) whose first row has the required case columns."""
    found = []
    for ws in wb.worksheets:
        if ws.title.strip().lower() in SKIP_SHEETS:
            continue
        header = [_norm_header(h) for h in (next(ws.iter_rows(max_row=1, values_only=True), None) or [])]
        if all(h.lower() in header for h in REQUIRED):
            found.append((ws, header))
    return found


def _find_assessee(raw):
    pans = PAN_RE.findall(raw.upper())
    if pans:
        a = Assessee.objects.filter(pan=pans[-1]).first()
        return a, (None if a else f"Assessee: no assessee with PAN {pans[-1]}. Add the assessee first.")
    qs = Assessee.objects.filter(name__iexact=raw.strip())
    if qs.count() == 1:
        return qs.first(), None
    if qs.count() > 1:
        return None, f"Assessee: more than one assessee is named '{raw}'. Use NAME | PAN from the list."
    return None, f"Assessee: '{raw}' not found. Add the assessee first."


def _find_proceeding(raw):
    s = raw.strip()
    code = re.split(r"\s+[–—-]\s+", s, maxsplit=1)[0].strip()
    p = (ProceedingType.objects.filter(code__iexact=code).first()
         or ProceedingType.objects.filter(code__iexact=s).first()
         or ProceedingType.objects.filter(name__iexact=s).first())
    return p, (None if p else f"Proceeding Type: '{raw}' not found.")


def _find_user(raw, partner=False):
    s = raw.strip()
    qs = User.objects.filter(is_active=True)
    if partner:
        qs = qs.filter(role=User.PARTNER)
    u = qs.filter(username__iexact=s).first()
    if not u and " " in s:
        first, _, last = s.partition(" ")
        u = qs.filter(first_name__iexact=first, last_name__iexact=last.strip()).first()
    return u


def _date(raw, original):
    if isinstance(original, dt.datetime):
        return original.date()
    if isinstance(original, dt.date):
        return original
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(raw, fmt).date()
        except ValueError:
            pass
    return None


def _period_filter(data):
    return {"assessment_year": data["assessment_year"], "tax_year": data["tax_year"],
            "block_period__iexact": data["block_period"], "search_date": data["search_date"]}


def parse(fileobj, user, default_partner=None):
    """Return (rows, file_error). Each row: {row, raw, data, status, messages}.

    Reads every sheet that has the case columns (so a sheet renamed from 'Cases', or several sheets, work).
    A blank Accountable Partner falls back to the assessee's group partner, then to default_partner.
    A blank Assessee falls back to an extra column whose header starts with 'PAN' (e.g. 'PAN (as in folder)').
    """
    from apps.core.permissions import has_cap
    can_restrict = has_cap(user, "set_restricted")
    try:
        wb = load_workbook(fileobj, read_only=True, data_only=True)
    except Exception:
        return [], "This is not a readable .xlsx file. Use the downloaded template."
    sheets = _case_sheets(wb)
    if not sheets:
        return [], "Missing columns: " + ", ".join(REQUIRED) + ". Use the case import template."
    many = len(sheets) > 1

    rows, seen, count = [], {}, 0
    for ws, header in sheets:
        index = {h: header.index(h.lower()) for h in HEADERS if h.lower() in header}
        pan_alt = next((i for i, h in enumerate(header) if h.startswith("pan") and h != "pan (auto)"), None)
        for row_no, values in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            values = list(values or [])
            originals = {h: (values[index[h]] if h in index and index[h] < len(values) else None) for h in INPUT_HEADERS}
            raws = {h: _cell_str(v) for h, v in originals.items()}
            if not any(v for h, v in raws.items() if h not in ("Restricted (Y/N)", "Status")):
                continue
            count += 1
            if count > MAX_ROWS:
                return rows, f"More than {MAX_ROWS} rows. Split the file."
            alt = _cell_str(values[pan_alt]) if pan_alt is not None and pan_alt < len(values) else ""
            label = f"{ws.title} {row_no}" if many or ws.title.lower() != "cases" else row_no
            rows.append(_parse_row(label, raws, originals, alt, user, can_restrict, default_partner, seen))
    return rows, None


def _parse_row(row_no, raws, originals, pan_alt, user, can_restrict, default_partner, seen):
    errs, notes = [], []
    data = {"assessee": None, "group": None, "proceeding_type": None, "assessment_year": "", "tax_year": "",
            "block_period": raws.get("Block Period", ""), "search_date": None, "authority": None,
            "accountable_partner": None, "is_restricted": False, "restricted_users": [],
            "status": Case.OPEN, "description": raws.get("Description", "")}

    a = None
    if not raws["Assessee"] and pan_alt:
        raws["Assessee"] = pan_alt
        notes.append(f"Assessee taken from the PAN column ({pan_alt}).")
    if not raws["Assessee"]:
        errs.append("Assessee is required.")
    else:
        a, msg = _find_assessee(raws["Assessee"])
        if msg:
            errs.append(msg)
        else:
            data["assessee"] = a.pk
    p = None
    if not raws["Proceeding Type"]:
        errs.append("Proceeding Type is required.")
    else:
        p, msg = _find_proceeding(raws["Proceeding Type"])
        if msg:
            errs.append(msg)
        else:
            data["proceeding_type"] = p.pk

    g_raw = raws.get("Group", "")
    if g_raw:
        g = Group.objects.filter(code__iexact=g_raw).first() or Group.objects.filter(name__iexact=g_raw).first()
        if not g:
            errs.append(f"Group: '{g_raw}' not found.")
        elif a and a.primary_group_id != g.pk and not a.groups.filter(pk=g.pk).exists():
            errs.append(f"Group: {a.name} is not in group '{g.name}'.")
        else:
            data["group"] = g.pk

    for h, fld in (("Assessment Year", "assessment_year"), ("Tax Year", "tax_year")):
        v = raws.get(h, "")
        if v:
            try:
                validate_ay(v)
                data[fld] = v
            except ValidationError:
                errs.append(f"{h}: '{v}' – use the form 2023-24.")
    if raws.get("Search Date"):
        d = _date(raws["Search Date"], originals.get("Search Date"))
        if d:
            data["search_date"] = d.isoformat()
        else:
            errs.append(f"Search Date: '{raws['Search Date']}' is not a date (use dd-mm-yyyy).")
    if p and not errs:
        need = PERIOD_COL.get(p.period_kind)
        if need and not raws.get(need):
            errs.append(f"{need} is required for {p.code}.")
        others = [h for h in PERIOD_COL.values() if h != need and raws.get(h)]
        if others:
            notes.append(f"{', '.join(others)} filled but {p.code} uses {need}; kept as entered.")

    au = raws.get("Authority", "")
    if au:
        auth = (Authority.objects.filter(name__iexact=au).first()
                or next((x for x in Authority.objects.filter(is_active=True) if str(x).lower() == au.lower()), None))
        if auth:
            data["authority"] = auth.pk
        else:
            data["authority"] = NEW_AUTH + au
            notes.append(f"New authority '{au}' will be added to the Authorities master.")

    if not raws["Accountable Partner (username)"]:
        grp = Group.objects.filter(pk=data["group"] or (a.primary_group_id if a else None)).first()
        fallback = (grp.accountable_partner if grp and grp.accountable_partner_id else None) or default_partner
        if fallback:
            data["accountable_partner"] = fallback.pk
        else:
            errs.append("Accountable Partner is required (or choose a default partner on the upload page).")
    else:
        u = _find_user(raws["Accountable Partner (username)"], partner=True)
        if u:
            data["accountable_partner"] = u.pk
        else:
            errs.append(f"Accountable Partner: no active partner '{raws['Accountable Partner (username)']}'.")

    r = raws.get("Restricted (Y/N)", "").lower()
    if r in ("y", "yes"):
        if can_restrict:
            data["is_restricted"] = True
        else:
            errs.append("Restricted: you are not allowed to set restricted cases.")
    elif r not in ("", "n", "no"):
        errs.append("Restricted: use Y or N.")
    ru = [x.strip() for x in re.split(r"[,;]", raws.get("Restricted Users (usernames)", "")) if x.strip()]
    if ru and not data["is_restricted"]:
        notes.append("Restricted Users ignored because Restricted is not Y.")
    elif ru:
        for name in ru:
            u = _find_user(name)
            if u:
                data["restricted_users"].append(u.pk)
            else:
                errs.append(f"Restricted Users: no active user '{name}'.")

    st = raws.get("Status", "").lower()
    if st in ("closed", "close"):
        data["status"] = Case.CLOSED
    elif st not in ("", "open"):
        errs.append("Status: use Open or Closed.")

    status = ERROR if errs else (WARN if notes else VALID)
    msgs = errs + notes
    if status != ERROR:
        key = (data["assessee"], data["proceeding_type"], data["assessment_year"], data["tax_year"],
               data["block_period"].lower(), data["search_date"])
        if key in seen:
            status = ERROR
            msgs.append(f"Same case as row {seen[key]} in this file.")
        else:
            seen[key] = row_no
            existing = Case.objects.filter(assessee_id=data["assessee"], proceeding_type_id=data["proceeding_type"],
                                           **_period_filter(data)).first()
            if existing:
                status = DUPLICATE
                msgs.append(f"Case {existing.case_code} already exists; will be skipped.")
    return {"row": row_no, "raw": raws, "data": data, "status": status, "messages": msgs}


# ---------------------------------------------------------------- commit / report

@transaction.atomic
def commit(upload, user):
    created, codes, new_auth = 0, [], {}
    for r in upload.rows:
        if r["status"] not in (VALID, WARN):
            continue
        d = dict(r["data"])
        if Case.objects.filter(assessee_id=d["assessee"], proceeding_type_id=d["proceeding_type"],
                               **_period_filter(d)).exists():
            continue  # appeared since preview
        auth = d["authority"]
        if isinstance(auth, str) and auth.startswith(NEW_AUTH):
            name = auth[len(NEW_AUTH):]
            if name.lower() not in new_auth:
                new_auth[name.lower()] = (Authority.objects.filter(name__iexact=name).first()
                                          or Authority.objects.create(name=name))
            auth = new_auth[name.lower()].pk
        case = Case(assessee_id=d["assessee"], group_id=d["group"], proceeding_type_id=d["proceeding_type"],
                    assessment_year=d["assessment_year"], tax_year=d["tax_year"], block_period=d["block_period"],
                    search_date=dt.date.fromisoformat(d["search_date"]) if d["search_date"] else None,
                    authority_id=auth, accountable_partner_id=d["accountable_partner"],
                    is_restricted=d["is_restricted"], status=d["status"], description=d["description"],
                    created_by=user)
        case.full_clean(exclude=["case_code"])
        case.save()
        if d["is_restricted"] and d["restricted_users"]:
            case.restricted_users.set(d["restricted_users"])
        created += 1
        codes.append(case.case_code)
    upload.status = upload.COMMITTED
    upload.summary = {**summary(upload.rows), "created": created, "new_authorities": len(new_auth),
                      "first_code": codes[0] if codes else "", "last_code": codes[-1] if codes else ""}
    upload.save()
    return created


def error_report(upload):
    wb = Workbook()
    ws = wb.active
    ws.title = "Cases"
    ws.append(INPUT_HEADERS + ["Row", "Status", "Messages"])
    red = PatternFill("solid", fgColor="F8D7DA")
    for r in upload.rows:
        if r["status"] == VALID:
            continue
        ws.append([r["raw"].get(h, "") for h in INPUT_HEADERS] + [r["row"], r["status"], " | ".join(r["messages"])])
        if r["status"] == ERROR:
            for cell in ws[ws.max_row]:
                cell.fill = red
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
