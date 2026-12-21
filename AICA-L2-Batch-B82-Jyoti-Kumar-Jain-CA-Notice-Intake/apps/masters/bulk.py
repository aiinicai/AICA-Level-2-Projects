"""Excel template and bulk upload: preview, validation, duplicates, error report, commit."""
import datetime as dt
from io import BytesIO

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

from apps.accounts.models import User

from .models import AssesseeAlias, AssesseeEmail, Group

VALID, WARN, DUPLICATE, ERROR = "VALID", "WARN", "DUPLICATE", "ERROR"
NEW_GROUP = "__new__:"
MAX_ROWS = 5000


def _choices(spec, col):
    return spec.model._meta.get_field(col.field).choices or []


def _convert_soft(spec, col, raw, original):
    """Like _convert, but a bad value is dropped with a note instead of failing the row."""
    val, msg, warn = _convert(spec, col, raw, original)
    if msg and not warn:
        return None, f"{msg} Left blank.", True
    if val and not col.extra:
        val = val.upper() if col.kind == "str" else val
        try:
            spec.model._meta.get_field(col.field).run_validators(val)
        except ValidationError as e:
            return None, f"{col.header}: {' '.join(e.messages)} Left blank.", True
    return val, msg, warn


def template_workbook(spec):
    wb = Workbook()
    ws = wb.active
    ws.title = spec.title[:31]
    for i, col in enumerate(spec.bulk, start=1):
        c = ws.cell(row=1, column=i, value=col.header)
        c.font = Font(bold=True)
        ws.column_dimensions[c.column_letter].width = max(16, len(col.header) + 4)
    info = wb.create_sheet("Instructions")
    info.append(["Column", "Required", "What to enter"])
    for col in spec.bulk:
        hint = {
            "date": "Date as dd-mm-yyyy",
            "bool": "Y or N",
            "int": "Whole number",
            "user": "Login username of a partner",
            "group": "Group code or name. A new group is created if it does not exist (shown in preview).",
            "email": "Email address",
            "proceeding": "Proceeding code, e.g. SC-02",
            "tasktype": "Task type name (or its code, e.g. SC-02)",
        }.get(col.kind, "Text")
        if col.kind == "choice":
            hint = "One of: " + ", ".join(label for _, label in _choices(spec, col))
        if col.optional:
            hint += " (column optional)"
        info.append([col.header, "Yes" if col.required else "No", hint])
    info.append([])
    info.append(["Use synthetic or real data only as your firm allows. Rows with errors are never imported."])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _cell_str(v):
    if v is None:
        return ""
    if isinstance(v, (dt.datetime, dt.date)):
        return v.strftime("%d-%m-%Y")
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def _convert(spec, col, raw, original):
    """Return (value_for_json, message_or_None, is_warning)."""
    if raw in ("", None):
        if col.required:
            return None, f"{col.header} is required.", False
        return (False if col.kind == "bool" else None), None, False
    if col.kind == "str":
        return _cell_str(raw), None, False
    if col.kind == "email":
        v = raw.strip()
        try:
            validate_email(v)
        except ValidationError:
            return None, f"{col.header}: '{v}' is not a valid email; skipped.", True
        return v.lower(), None, False
    if col.kind == "date":
        if isinstance(original, dt.datetime):
            return original.date().isoformat(), None, False
        if isinstance(original, dt.date):
            return original.isoformat(), None, False
        for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%Y-%m-%d"):
            try:
                return dt.datetime.strptime(raw, fmt).date().isoformat(), None, False
            except ValueError:
                pass
        return None, f"{col.header}: '{raw}' is not a date (use dd-mm-yyyy).", False
    if col.kind == "bool":
        v = raw.strip().lower()
        if v in ("y", "yes", "true", "1"):
            return True, None, False
        if v in ("n", "no", "false", "0"):
            return False, None, False
        return None, f"{col.header}: use Y or N.", False
    if col.kind == "int":
        try:
            return int(float(raw)), None, False
        except ValueError:
            return None, f"{col.header}: '{raw}' is not a number.", False
    if col.kind == "choice":
        for value, label in _choices(spec, col):
            if raw.strip().lower() in (str(value).lower(), str(label).lower()):
                return value, None, False
        return None, f"{col.header}: '{raw}' is not an allowed value.", False
    if col.kind == "user":
        u = User.objects.filter(username__iexact=raw.strip(), role=User.PARTNER).first()
        if not u:
            return None, f"{col.header}: no partner with username '{raw}'.", False
        return u.pk, None, False
    if col.kind == "group":
        g = Group.objects.filter(code__iexact=raw.strip()).first() or Group.objects.filter(name__iexact=raw.strip()).first()
        if g:
            return g.pk, None, False
        return NEW_GROUP + raw.strip(), f"New group '{raw.strip()}' will be created.", True
    if col.kind == "proceeding":
        from .models import ProceedingType
        v = raw.strip()
        code = v.split(" ")[0].split("–")[0].strip()
        pt = (ProceedingType.objects.filter(code__iexact=v).first() or ProceedingType.objects.filter(code__iexact=code).first()
              or ProceedingType.objects.filter(name__iexact=v).first())
        if not pt:
            return None, f"{col.header}: no proceeding type '{v}'. Add it in Proceeding types first.", False
        return pt.pk, None, False
    if col.kind == "tasktype":
        from .models import TaskType
        v = raw.strip()
        tt = TaskType.objects.filter(name__iexact=v).first() or TaskType.objects.filter(name__istartswith=v + " ").first()
        if not tt:
            return None, f"{col.header}: no task type '{v}'. Add it in Task types first.", False
        return tt.pk, None, False
    raise ValueError(col.kind)


def _instance_kwargs(spec, data):
    kw = {}
    for col in spec.bulk:
        if col.extra:
            continue
        v = data.get(col.field)
        f = spec.model._meta.get_field(col.field)
        if col.kind == "group" and isinstance(v, str) and v.startswith(NEW_GROUP):
            continue
        if f.is_relation:
            kw[f.attname] = v
        elif col.kind == "date" and v:
            kw[col.field] = dt.date.fromisoformat(v)
        elif v is not None:
            kw[col.field] = v
        elif f.has_default():
            kw[col.field] = f.get_default()
        elif f.get_internal_type() in ("CharField", "EmailField", "TextField"):
            kw[col.field] = ""
        else:
            kw[col.field] = None
    return kw


def _dup_filter(spec, kw):
    flt = {}
    for k in spec.dup_key:
        f = spec.model._meta.get_field(k)
        key = f.attname if f.is_relation else k
        val = kw.get(key)
        if isinstance(val, str):
            flt[f"{key}__iexact"] = val
        elif val is None:
            flt[f"{key}__isnull"] = True
        else:
            flt[key] = val
    return flt


def parse(spec, fileobj):
    """Return (rows, file_error)."""
    try:
        wb = load_workbook(fileobj, read_only=True, data_only=True)
    except Exception:
        return [], "This is not a readable .xlsx file. Use the downloaded template."
    ws = wb.worksheets[0]
    it = ws.iter_rows(values_only=True)
    header = [(_cell_str(h)).lower() for h in (next(it, None) or [])]
    index = {}
    missing = []
    for col in spec.bulk:
        if col.header.lower() in header:
            index[col.header] = header.index(col.header.lower())
        elif not col.optional:
            missing.append(col.header)
    if missing:
        return [], "Missing columns: " + ", ".join(missing) + ". Use the downloaded template."
    rows, seen = [], {}
    for row_no, values in enumerate(it, start=2):
        if row_no - 1 > MAX_ROWS:
            return rows, f"More than {MAX_ROWS} rows. Split the file."
        values = list(values or [])
        originals = {c.header: (values[index[c.header]] if c.header in index and index[c.header] < len(values) else None)
                     for c in spec.bulk}
        raws = {h: _cell_str(v) for h, v in originals.items()}
        if not any(raws.values()):
            continue
        if spec.key == "assessee":
            raws["PAN"] = raws["PAN"].upper()
        data, msgs, status = {}, [], VALID
        for col in spec.bulk:
            conv = _convert_soft if col.soft else _convert
            val, msg, warn = conv(spec, col, raws[col.header], originals[col.header])
            data[col.field] = val
            if msg:
                msgs.append(msg)
                if not warn:
                    status = ERROR
                elif status == VALID:
                    status = WARN
        if status != ERROR:
            kw = _instance_kwargs(spec, data)
            obj = spec.model(**kw)
            try:
                obj.full_clean(validate_unique=False, validate_constraints=False,
                               exclude=[c.field for c in spec.bulk if c.kind == "group" or c.extra])
            except ValidationError as e:
                status = ERROR
                for fld, errs in e.message_dict.items():
                    msgs.extend(f"{fld}: {x}" if fld != "__all__" else x for x in errs)
            if status != ERROR:
                key = tuple(str(data.get(k)).lower() for k in spec.dup_key)
                if spec.dup_key and key in seen:
                    status = ERROR
                    msgs.append(f"Duplicate of row {seen[key]} in this file.")
                elif spec.dup_key and spec.model.objects.filter(**_dup_filter(spec, kw)).exists():
                    status = DUPLICATE
                    msgs.append("Already exists; will be skipped.")
                if spec.dup_key:
                    seen.setdefault(key, row_no)
        rows.append({"row": row_no, "raw": raws, "data": data, "status": status, "messages": msgs})
    return rows, None


def summary(rows):
    out = {VALID: 0, WARN: 0, DUPLICATE: 0, ERROR: 0}
    for r in rows:
        out[r["status"]] += 1
    return out


@transaction.atomic
def commit(spec, upload):
    created = 0
    new_groups = {}
    for r in upload.rows:
        if r["status"] not in (VALID, WARN):
            continue
        data = dict(r["data"])
        for col in spec.bulk:
            v = data.get(col.field)
            if col.kind == "group" and isinstance(v, str) and v.startswith(NEW_GROUP):
                name = v[len(NEW_GROUP):]
                if name.lower() not in new_groups:
                    g = Group.objects.filter(name__iexact=name).first()
                    if not g:
                        code = _unique_group_code(name)
                        g = Group.objects.create(code=code, name=name)
                    new_groups[name.lower()] = g
                data[col.field] = new_groups[name.lower()].pk
        kw = _instance_kwargs(spec, data)
        if spec.model.objects.filter(**_dup_filter(spec, kw)).exists():
            continue  # appeared since preview
        obj = spec.model(**kw)
        obj.full_clean(validate_constraints=False)
        obj.save()
        _save_extras(spec, obj, data)
        created += 1
    upload.status = upload.COMMITTED
    upload.summary = {**summary(upload.rows), "created": created, "new_groups": len(new_groups)}
    upload.save()
    return created


def _save_extras(spec, obj, data):
    for col in spec.bulk:
        v = data.get(col.field)
        if not col.extra or not v:
            continue
        if col.extra == "email":
            AssesseeEmail.objects.get_or_create(assessee=obj, email=v)
        elif col.extra == "alias" and v.strip().lower() != obj.name.strip().lower():
            AssesseeAlias.objects.get_or_create(assessee=obj, name=v, kind=AssesseeAlias.BUSINESS)


def _unique_group_code(name):
    base = "".join(ch for ch in name.upper() if ch.isalnum())[:8] or "GRP"
    code, n = base, 1
    while Group.objects.filter(code=code).exists():
        n += 1
        code = f"{base[:6]}{n}"
    return code


def error_report(spec, upload):
    wb = Workbook()
    ws = wb.active
    ws.append([c.header for c in spec.bulk] + ["Row", "Status", "Messages"])
    red = PatternFill("solid", fgColor="F8D7DA")
    for r in upload.rows:
        if r["status"] == VALID:
            continue
        ws.append([r["raw"].get(c.header, "") for c in spec.bulk] + [r["row"], r["status"], " | ".join(r["messages"])])
        if r["status"] == ERROR:
            for cell in ws[ws.max_row]:
                cell.fill = red
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
