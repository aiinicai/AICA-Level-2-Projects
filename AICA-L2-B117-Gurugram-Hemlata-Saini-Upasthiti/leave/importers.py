"""Excel importers for holidays, quota overrides and opening leave data."""
import datetime
from decimal import Decimal, InvalidOperation

from core.dates import fy_label, fy_of
from masters.importing import BaseImporter, Col
from masters.models import Employee

from .models import Holiday, LeaveType, OpeningBalance, OpeningCompOff, QuotaOverride

ZERO = Decimal("0")


def fmt_days(d) -> str:
    """5.50 → '5.5', 6.00 → '6'."""
    s = format(Decimal(d).normalize(), "f")
    return s


def to_days(value, label, r, allow_negative=False):
    """Number of days; blank = 0; must be a multiple of 0.5 and (normally) not negative."""
    if value is None or str(value).strip() in ("", "-"):
        return ZERO
    try:
        d = Decimal(str(value).strip()).quantize(Decimal("0.01"))
    except InvalidOperation:
        r.errors.append(f"{label}: '{value}' is not a number.")
        return ZERO
    if d < 0 and not allow_negative:
        r.errors.append(f"{label} cannot be negative.")
    elif (d * 2) % 1:
        r.warnings.append(f"{label} = {fmt_days(d)} is not a whole or half day.")
    return d


def prefill_employees(imp, wb, with_company=False):
    """Put every active employee in the template, so only the numbers need typing."""
    ws = wb.worksheets[0]
    for e in Employee.objects.filter(company=imp.company, status=Employee.ACTIVE).order_by("employee_id"):
        ws.append(([imp.company.code] if with_company else []) + [e.employee_id, e.name])
    return wb


class HolidayImporter(BaseImporter):
    title = "Holidays"
    template_name = "Upasthiti_Holidays_Template.xlsx"
    columns = [
        Col("date", "Date", True, aliases=("Holiday Date",), help="DD-MM-YYYY", width=14),
        Col("name", "Holiday Name", True, aliases=("Holiday", "Name", "Occasion", "Festival"), width=32),
    ]

    def prepare(self, results):
        self.seen = set()

    def check_row(self, r):
        d = self.date(r, "date", "Date")
        if not d:
            return
        if d in self.seen:
            r.errors.append(f"{d:%d-%m-%Y} appears twice in this file.")
        self.seen.add(d)
        r.data = {"date": d, "name": self.text(r, "name")}
        r.target = Holiday.objects.filter(company=self.company, date=d).first()
        if r.target:
            self.compare(r, r.target, {"name": "Holiday Name"})

    def save_row(self, r):
        h = r.target or Holiday(company=self.company, date=r.data["date"])
        h.name = r.data["name"]
        h.save()


class QuotaOverrideImporter(BaseImporter):
    """Per-employee annual quotas. A blank cell leaves that leave type unchanged."""
    title = "Quota overrides"
    template_name = "Upasthiti_Quota_Overrides_Template.xlsx"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.types = list(LeaveType.objects.filter(has_quota=True, is_active=True))
        self.columns = [
            Col("employee_id", "Employee ID", True, aliases=("Empl ID", "Emp ID"), width=12),
            Col("employee_name", "Employee Name", help="For reference only", width=24),
            Col("fy", "FY", help="Start year of the financial year, e.g. 2026 for FY 2026-27. Blank = current FY.", width=8),
        ] + [Col(f"q_{t.code}", f"{t.code} Quota", aliases=(t.code,), help=f"Annual {t.name} days", width=10) for t in self.types]
        self.notes = ["A blank quota cell means 'no change' for that leave type.",
                      "Only Admin, or a user with the 'edit opening leave and quotas' right, can import this."]

    def template_workbook(self):
        return prefill_employees(self, super().template_workbook())

    def prepare(self, results):
        self.emps = {e.employee_id.upper(): e for e in Employee.objects.filter(company=self.company)}
        self.default_fy = fy_of(datetime.date.today(), self.company.fy_start_month)

    def check_row(self, r):
        e = self.emps.get(self.text(r, "employee_id", upper=True))
        if not e:
            r.errors.append(f"Employee ID {self.text(r, 'employee_id')} is not in the employee master.")
            return
        fy = self.text(r, "fy")
        try:
            fy = int(fy[:4]) if fy else self.default_fy
        except ValueError:
            r.errors.append(f"FY '{fy}' should be a year like 2026.")
            return
        r.data = {"_employee": e, "_fy": fy, "_values": {}}
        existing = {o.leave_type.code: o for o in QuotaOverride.objects.filter(employee=e, fy=fy).select_related("leave_type")}
        found_any = False
        for t in self.types:
            raw = r.raw.get(f"q_{t.code}")
            if raw is None or str(raw).strip() == "":
                continue
            days = to_days(raw, f"{t.code} Quota", r)
            r.data["_values"][t.code] = days
            if t.code in existing:
                found_any = True
                if existing[t.code].days != days:
                    r.changes[f"{t.code} quota {fy_label(fy)}"] = [f"{fmt_days(existing[t.code].days)}", f"{fmt_days(days)}"]
            else:
                r.changes[f"{t.code} quota {fy_label(fy)}"] = ["(company default)", f"{fmt_days(days)}"]
        if not r.data["_values"]:
            r.warnings.append("No quota values given; nothing to change.")
            r.data["_skip"] = True
        elif not r.changes:
            r.data["_skip"] = True
        elif found_any:
            r.target = e

    def save_row(self, r):
        e, fy = r.data["_employee"], r.data["_fy"]
        for t in self.types:
            if t.code in r.data["_values"]:
                o = QuotaOverride.objects.filter(employee=e, fy=fy, leave_type=t).first() or \
                    QuotaOverride(company=self.company, employee=e, fy=fy, leave_type=t)
                o.days = r.data["_values"][t.code]
                o.save()


class OpeningImporter(BaseImporter):
    """
    Opening leave data as of the day before tracking starts (30 Nov 2026):
    opening quota for quota types, leave taken from 1 April for every type,
    and comp off earned / used to date.
    """
    title = "Opening leave data"
    template_name = "Upasthiti_Opening_Leave_Template.xlsx"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.all_types = list(LeaveType.objects.filter(is_active=True))
        self.quota_types = [t for t in self.all_types if t.has_quota]
        self.taken_types = [t for t in self.all_types if not t.is_comp_off]
        self.as_of = self.company.opening_date if self.company else None
        self.fy = fy_of(self.as_of, self.company.fy_start_month) if self.company else None
        self.columns = [
            Col("company_code", "Company Code", help="Optional; must be the selected company", width=12),
            Col("employee_id", "Employee ID", True, aliases=("Empl ID", "Emp ID"), width=12),
            Col("employee_name", "Employee Name", help="For reference only", width=24),
        ] + [Col(f"b_{t.code}", f"{t.code} Brought Forward", aliases=(f"{t.code} B/F", f"{t.code} BF"),
                 help=f"{t.name}: balance carried in from earlier years", width=11)
             for t in self.quota_types] \
          + [Col(f"q_{t.code}", f"{t.code} Opening Quota", aliases=(f"{t.code} Quota", f"Opening {t.code}"),
                 help=f"{t.name}: FY quota incl. intern additions up to the opening date", width=11)
             for t in self.quota_types] \
          + [Col(f"t_{t.code}", f"{t.code} Taken", aliases=(f"{t.code} Taken Apr-Nov", f"Taken {t.code}"),
                 help=f"{t.name} days taken from the FY start to the opening date", width=9)
             for t in self.taken_types] \
          + [Col("co_earned", "Comp Off Earned", aliases=("CO Earned",), help="Comp off earned to the opening date", width=10),
             Col("co_used", "Comp Off Used", aliases=("CO Used", "CO Taken", "Comp Off Taken"), help="Comp off used to the opening date", width=10)]
        if self.as_of:
            self.notes = [f"Opening date: {self.as_of:%d-%m-%Y} ({fy_label(self.fy)}). Daily tracking in Upasthiti starts the next day.",
                          "Blank cells count as 0. Half days as 0.5.",
                          "Remaining balance = Brought forward + Opening quota + intern additions after the opening date − taken (opening + later).",
                          "Brought Forward may be left blank if it was already loaded from the employee master sheet; a blank cell keeps the stored value."]

    def template_workbook(self):
        return prefill_employees(self, super().template_workbook(), with_company=True)

    def prepare(self, results):
        self.emps = {e.employee_id.upper(): e for e in Employee.objects.filter(company=self.company)}
        self.seen = set()

    def check_row(self, r):
        cc = self.text(r, "company_code")
        if cc and cc.upper() not in {self.company.code.upper(), self.company.name.upper()}:
            r.errors.append(f"Company Code '{cc}' is not the selected company ({self.company.code}).")
        eid = self.text(r, "employee_id", upper=True)
        e = self.emps.get(eid)
        if not e:
            r.errors.append(f"Employee ID {eid} is not in the employee master.")
            return
        if eid in self.seen:
            r.errors.append(f"Employee ID {eid} appears twice in this file.")
        self.seen.add(eid)
        old = {o.leave_type.code: o for o in OpeningBalance.objects.filter(employee=e, fy=self.fy).select_related("leave_type")}
        vals = {}
        for t in self.all_types:
            raw_bf = r.raw.get(f"b_{t.code}")
            if not t.has_quota:
                bf = ZERO
            elif raw_bf is None or str(raw_bf).strip() == "":
                bf = old[t.code].brought_forward if t.code in old else ZERO     # blank = keep
            else:
                bf = to_days(raw_bf, f"{t.code} Brought Forward", r, allow_negative=True)
            q = to_days(r.raw.get(f"q_{t.code}"), f"{t.code} Opening Quota", r) if t.has_quota else ZERO
            tk = to_days(r.raw.get(f"t_{t.code}"), f"{t.code} Taken", r) if not t.is_comp_off else ZERO
            vals[t.code] = (bf, q, tk)
        co = (to_days(r.raw.get("co_earned"), "Comp Off Earned", r), to_days(r.raw.get("co_used"), "Comp Off Used", r))
        if co[1] > co[0]:
            r.warnings.append("Comp off used is more than earned.")
        for t in self.quota_types:
            bf, q, tk = vals[t.code]
            if tk > bf + q:
                r.warnings.append(f"{t.code}: taken ({fmt_days(tk)}) is more than brought forward + opening quota ({fmt_days(bf + q)}) — balance will be negative.")
        r.data = {"_employee": e, "_vals": vals, "_co": co}

        old_co = OpeningCompOff.objects.filter(employee=e, fy=self.fy).first()
        if old or old_co:
            r.target = e
        for t in self.all_types:
            bf, q, tk = vals[t.code]
            o = old.get(t.code)
            obf, oq, otk = (o.brought_forward, o.opening_quota, o.taken) if o else (ZERO, ZERO, ZERO)
            if t.has_quota and obf != bf:
                r.changes[f"{t.code} brought forward"] = [f"{fmt_days(obf)}", f"{fmt_days(bf)}"]
            if t.has_quota and oq != q:
                r.changes[f"{t.code} opening quota"] = [f"{fmt_days(oq)}", f"{fmt_days(q)}"]
            if otk != tk:
                r.changes[f"{t.code} taken"] = [f"{fmt_days(otk)}", f"{fmt_days(tk)}"]
        oco = (old_co.earned, old_co.used) if old_co else (ZERO, ZERO)
        if oco != co:
            r.changes["Comp off earned / used"] = [f"{fmt_days(oco[0])} / {fmt_days(oco[1])}", f"{fmt_days(co[0])} / {fmt_days(co[1])}"]
        if not r.target and not r.changes:
            r.changes["Opening data"] = ["", "all zero"]

    def save_row(self, r):
        e = r.data["_employee"]
        for t in self.all_types:
            bf, q, tk = r.data["_vals"][t.code]
            o = OpeningBalance.objects.filter(employee=e, fy=self.fy, leave_type=t).first()
            if o is None and bf == 0 and q == 0 and tk == 0:
                continue
            o = o or OpeningBalance(company=self.company, employee=e, fy=self.fy, leave_type=t)
            o.as_of, o.brought_forward, o.opening_quota, o.taken = self.as_of, bf, q, tk
            o.save()
        earned, used = r.data["_co"]
        co = OpeningCompOff.objects.filter(employee=e, fy=self.fy).first()
        if co or earned or used:
            co = co or OpeningCompOff(company=self.company, employee=e, fy=self.fy)
            co.as_of, co.earned, co.used = self.as_of, earned, used
            co.save()

