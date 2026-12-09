"""
Excel importers for each master: companies, lookup lists, employees and aliases.
Each one lists its columns (with the other header spellings we accept) and
says how to check and save one row.
"""
import re

from django.core.exceptions import ValidationError

from core.permissions import has_right

from . import validators as v
from .importing import BaseImporter, Col
from .models import Company, Department, Designation, Employee, EmployeeAlias, Project, Team

YES = {"yes", "y", "true", "1", "active"}
NO = {"no", "n", "false", "0", "inactive"}
DAY_NAMES = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6,
             "m": 0, "tu": 1, "w": 2, "th": 3, "f": 4, "sa": 5, "su": 6}


def parse_bool(value, default=True):
    s = v.clean_text(value).lower()
    if s in YES:
        return True
    if s in NO:
        return False
    if s == "":
        return default
    raise ValidationError(f"'{value}' should be Yes or No.")


def parse_weekly_offs(value) -> str:
    """'Saturday, Sunday' / 'Sat & Sun' / 'SA,SU' → '5,6'."""
    s = v.clean_text(value).lower()
    if not s:
        return "5,6"
    days = set()
    for part in re.split(r"[,;/&+ ]+|\band\b", s):
        part = part.strip()
        if not part:
            continue
        key = part if part in DAY_NAMES else part[:3]
        if key not in DAY_NAMES:
            raise ValidationError(f"Weekly offs: '{part}' is not a day name.")
        days.add(DAY_NAMES[key])
    return ",".join(str(d) for d in sorted(days))


# ================================================================ companies
class CompanyImporter(BaseImporter):
    title = "Companies"
    template_name = "Upasthiti_Company_Master_Template.xlsx"
    columns = [
        Col("sr_no", "Sr No", width=7),
        Col("code", "Company Code", True, help="Short code, e.g. DEMOTECH. Matches existing companies on re-import.", width=16),
        Col("name", "Company Name", help="Full legal name. If left blank and Company Code holds the full name, the code is made from its first word.", width=40),
        Col("short_name", "Short Name", help="Used in report titles, e.g. DEMOTECH", width=14),
        Col("pan", "PAN", width=13),
        Col("gstin", "GSTIN", aliases=("GST", "GST No", "GSTIN No"), width=18),
        Col("tan", "TAN", width=13),
        Col("cin", "CIN", width=24),
        Col("address", "Address", width=40),
        Col("state", "State"),
        Col("director", "Director", width=24),
        Col("authorised_signatory", "Authorised Signatory", width=24),
        Col("contact_person", "Contact Person"),
        Col("esi_no", "ESI No"),
        Col("pf_no", "PF No"),
        Col("email", "Email ID", aliases=("Email", "E-mail"), width=26),
        Col("phone", "Phone", aliases=("Phone No", "Contact No")),
        Col("weekly_offs", "Weekly Offs", help="Day names, e.g. Saturday, Sunday (default)"),
        Col("fy_start_month", "FY Start Month", help="Month number, 4 = April (default)", width=10),
        Col("comp_off_expiry_days", "Comp-off Expiry Days", help="Default 90", width=12),
        Col("is_active", "Active", choices=("Yes", "No"), width=8),
    ]
    LABELS = {c.key: c.header for c in columns}

    def prepare(self, results):
        self.seen = set()

    def check_row(self, r):
        code = self.text(r, "code")
        name = self.text(r, "name")
        if not name and (" " in code or len(code) > 20):
            # The sample file puts the full company name in the code column.
            name = code
            code = re.sub(r"[^A-Z0-9]", "", code.split()[0].upper())[:20]
            r.warnings.append(f"Company Code held a full name; using '{name}' as the name and '{code}' as the code.")
        if not name:
            name = code
        code = code.upper()
        d = {
            "code": code, "name": name,
            "short_name": self.text(r, "short_name") or (name.split()[0].upper() if name else ""),
            "pan": self.text(r, "pan", upper=True), "gstin": self.text(r, "gstin", upper=True),
            "tan": self.text(r, "tan", upper=True), "cin": self.text(r, "cin", upper=True),
            "address": self.text(r, "address"), "state": self.text(r, "state"),
            "director": self.text(r, "director"), "authorised_signatory": self.text(r, "authorised_signatory"),
            "contact_person": self.text(r, "contact_person"), "esi_no": self.text(r, "esi_no"),
            "pf_no": self.text(r, "pf_no"), "email": self.text(r, "email"), "phone": self.text(r, "phone"),
        }
        if self.text(r, "sr_no").isdigit():
            d["sr_no"] = int(self.text(r, "sr_no"))
        try:
            if "weekly_offs" in r.raw and self.text(r, "weekly_offs"):
                d["weekly_offs"] = parse_weekly_offs(r.raw["weekly_offs"])
            if self.text(r, "fy_start_month"):
                m = int(float(self.text(r, "fy_start_month")))
                if not 1 <= m <= 12:
                    raise ValidationError("FY Start Month must be 1 to 12.")
                d["fy_start_month"] = m
            if self.text(r, "comp_off_expiry_days"):
                d["comp_off_expiry_days"] = int(float(self.text(r, "comp_off_expiry_days")))
            if "is_active" in r.raw:
                d["is_active"] = parse_bool(r.raw["is_active"])
        except (ValueError, ValidationError) as e:
            r.errors.extend(e.messages if isinstance(e, ValidationError) else [str(e)])

        for key, fn in (("pan", v.validate_pan), ("gstin", v.validate_gstin), ("tan", v.validate_tan),
                        ("cin", v.validate_cin), ("email", v.validate_email_list)):
            try:
                fn(d[key])
            except ValidationError as e:
                r.errors.extend(e.messages)
        try:
            v.check_pan_matches_gstin(d["pan"], d["gstin"])
        except ValidationError as e:
            r.errors.extend(sum(e.message_dict.values(), []))

        if code in self.seen:
            r.errors.append(f"Company Code {code} appears twice in this file.")
        self.seen.add(code)
        r.data = d
        r.target = Company.objects.filter(code__iexact=code).first() or Company.objects.filter(name__iexact=name).first()
        if r.target:
            self.compare(r, r.target, self.LABELS)

    def save_row(self, r):
        obj = r.target or Company()
        for k, val in r.data.items():
            setattr(obj, k, val)
        obj.save()


# ================================================================ lookup lists
LOOKUPS = {
    "department": (Department, "Departments"),
    "project": (Project, "Projects"),
    "team": (Team, "Teams"),
    "designation": (Designation, "Designations"),
}


class LookupImporter(BaseImporter):
    def __init__(self, kind, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.kind = kind
        self.model, self.title = LOOKUPS[kind]
        self.template_name = f"Upasthiti_{self.title}_Template.xlsx"
        cols = [Col("name", "Name", True, aliases=(kind.title(),), width=30)]
        if kind == "project":
            cols.append(Col("full_name", "Project Name", help="Longer name, if any", width=40))
        if kind == "team":
            cols.append(Col("project", "Project", help="Project this team belongs to (must be in the Projects list)", width=24))
        cols.append(Col("is_active", "Active", choices=("Yes", "No"), width=8))
        self.columns = cols

    def prepare(self, results):
        self.seen = set()

    def check_row(self, r):
        name = self.text(r, "name")
        d = {"name": name}
        if "full_name" in r.raw:
            d["full_name"] = self.text(r, "full_name")
        if "project" in r.raw and self.text(r, "project"):
            p = Project.objects.filter(company=self.company, name__iexact=self.text(r, "project")).first()
            if not p:
                r.errors.append(f"Project '{self.text(r, 'project')}' is not in the Projects list.")
            d["project"] = p
        if "is_active" in r.raw:
            try:
                d["is_active"] = parse_bool(r.raw["is_active"])
            except ValidationError as e:
                r.errors.extend(e.messages)
        if name.lower() in self.seen:
            r.errors.append(f"'{name}' appears twice in this file.")
        self.seen.add(name.lower())
        r.data = d
        r.target = self.model.objects.filter(company=self.company, name__iexact=name).first()
        if r.target:
            self.compare(r, r.target, {"name": "Name", "full_name": "Project Name", "project": "Project", "is_active": "Active"})

    def save_row(self, r):
        obj = r.target or self.model(company=self.company)
        for k, val in r.data.items():
            setattr(obj, k, val)
        obj.save()


# ================================================================ employees
class EmployeeImporter(BaseImporter):
    title = "Employees"
    template_name = "Upasthiti_Employee_Master_Template.xlsx"
    columns = [
        Col("company_code", "Company Code", help="Optional. If filled, must be the company selected in Upasthiti.", width=12),
        Col("employee_id", "Employee ID", True, aliases=("Empl ID", "Emp ID", "Employee Code", "Emp Code", "EmpID"), width=12),
        Col("salutation", "Salutation", aliases=("Initials", "Title"), choices=("Mr.", "Ms.", "Mrs.", "Dr."), width=10),
        Col("name", "Employee Name", True, aliases=("Name", "Emp Name"), width=26),
        Col("gender", "Gender", choices=("Male", "Female", "Other"), width=9),
        Col("employee_type", "Employee Type", aliases=("Type",), choices=("Employee", "Intern", "Consultant"), help="Employee (default), Intern or Consultant", width=12),
        Col("department", "Department", help="Must be in the Departments list", width=18),
        Col("sub_department", "Sub-Department", aliases=("Sub Department",)),
        Col("project", "Project", aliases=("Projects",), help="Main project; must be in the Projects list. Several projects can be separated by '/' — the first is the main one.", width=22),
        Col("project_name", "Project Name", help="Optional longer project name; updates the Projects list", width=22),
        Col("team", "Team", help="Must be in the Teams list", width=22),
        Col("designation", "Designation", aliases=("Role", "Designation/Role", "Designation / Role"), help="Must be in the Designations list", width=18),
        Col("team_leader", "Team Leader", aliases=("TL", "Team Lead"), help="Employee ID (best) or exact name of the team leader", width=18),
        Col("reporting_manager", "Reporting Manager", aliases=("Manager", "RM"), help="Employee ID (best) or exact name", width=18),
        Col("email", "Mail ID", aliases=("Email", "Email ID", "Mail", "E-mail"), width=26),
        Col("date_of_joining", "Date of Joining", aliases=("DOJ", "Joining Date"), width=13),
        Col("last_working_day", "Last Working Day", aliases=("LWD",), width=13),
        Col("status", "Status", choices=("Active", "Inactive"), help="Active (default) or Inactive", width=9),
        Col("date_of_birth", "Date of Birth", aliases=("DOB",), width=13),
        Col("father_name", "Father's Name", aliases=("Fathers Name", "Father Name"), width=22),
        Col("pan", "PAN Number", aliases=("PAN", "PAN Card", "PAN No"), width=13),
        Col("address", "Address", width=30),
        Col("mobile", "Mobile Number", aliases=("Mobile", "Phone number", "Phone", "Mobile No", "Contact No"), width=14),
        Col("remarks", "Remarks", width=24),
    ]
    LABELS = {c.key: c.header for c in columns}
    notes = [
        "Import the lookup lists (Departments, Projects, Teams, Designations) first, or tick "
        "'Add missing list values automatically' on the import screen.",
        "Team Leader / Reporting Manager may refer to people in the same file.",
        "EL, CL, SL, M columns = leave balance brought forward from earlier years into the opening "
        "financial year (saved with the opening leave data). Leave them blank if not known.",
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from leave.models import LeaveType
        self.bf_types = list(LeaveType.objects.filter(has_quota=True, is_active=True))
        self.columns = list(type(self).columns) + [
            Col(f"bf_{t.code}", f"{t.code} Brought Forward", aliases=(t.code, f"{t.code} B/F", f"{t.code} BF"),
                help=f"{t.name} balance carried in from earlier years (optional)", width=10)
            for t in self.bf_types]

    def prepare(self, results):
        self.can_personal = has_right(self.user, "edit_personal_data")
        self.can_opening = has_right(self.user, "edit_opening_leave")
        if self.company:
            from core.dates import fy_of
            from leave.models import OpeningBalance
            self.opening_fy = fy_of(self.company.opening_date, self.company.fy_start_month)
            self.old_bf = {(o.employee.employee_id.upper(), o.leave_type.code): o.brought_forward
                           for o in OpeningBalance.objects.filter(company=self.company, fy=self.opening_fy)
                           .select_related("employee", "leave_type")}
        self.auto_lookups = bool(self.options.get("auto_lookups"))
        self.existing = {e.employee_id.upper(): e for e in Employee.objects.filter(company=self.company)}
        self.file_ids = {}
        self.file_names = {}
        for r in results:
            eid = self.text(r, "employee_id", upper=True)
            if eid:
                self.file_ids.setdefault(eid, r.row_no)
                self.file_names.setdefault(self.text(r, "name").lower(), []).append(eid)
        self.lookup_cache = {}
        self.new_lookups = {}

    # --- lookups ---------------------------------------------------
    def _lookup(self, r, model, label, value):
        if not value:
            return None
        key = (model, value.lower())
        if key in self.lookup_cache:
            return self.lookup_cache[key]
        obj = model.objects.filter(company=self.company, name__iexact=value).first()
        if obj is None:
            if self.auto_lookups:
                self.new_lookups.setdefault(model, set()).add(value)
                r.warnings.append(f"{label} '{value}' will be added to the {label} list.")
                obj = ("new", model, value)
            else:
                r.errors.append(f"{label} '{value}' is not in the {label} list.")
                return None
        self.lookup_cache[key] = obj
        return obj

    def _person(self, r, label, value):
        """Team leader / manager: an Employee ID or an exact name, in the database or this file."""
        if not value:
            return None
        vid = value.upper()
        if vid in self.existing or vid in self.file_ids:
            return vid
        by_name = [e for e in self.existing.values() if e.name.lower() == value.lower()]
        in_file = self.file_names.get(value.lower(), [])
        ids = {e.employee_id.upper() for e in by_name} | set(in_file)
        if len(ids) == 1:
            return ids.pop()
        if len(ids) > 1:
            r.errors.append(f"{label} '{value}' matches more than one employee. Use the Employee ID.")
        else:
            r.errors.append(f"{label} '{value}' is not a known employee.")
        return None

    # --- row -------------------------------------------------------
    def check_row(self, r):
        eid = self.text(r, "employee_id", upper=True)
        cc = self.text(r, "company_code")
        if cc and cc.upper() not in {self.company.code.upper(), self.company.name.upper()}:
            r.errors.append(f"Company Code '{cc}' is not the selected company ({self.company.code}).")
        if self.file_ids.get(eid) != r.row_no:
            r.errors.append(f"Employee ID {eid} appears more than once in this file (first at row {self.file_ids.get(eid)}).")

        d = {"employee_id": eid, "name": self.text(r, "name"), "sub_department": self.text(r, "sub_department"),
             "email": self.text(r, "email"), "remarks": self.text(r, "remarks")}
        sal = self.text(r, "salutation")
        if sal:
            sal = sal.rstrip(".").title() + "."
            if sal not in dict(Employee.SALUTATIONS):
                r.errors.append(f"Salutation '{self.text(r, 'salutation')}' should be Mr., Ms., Mrs. or Dr.")
            d["salutation"] = sal
        g = self.text(r, "gender").lower()
        if g:
            d["gender"] = {"male": "M", "m": "M", "female": "F", "f": "F", "other": "O", "o": "O"}.get(g)
            if not d["gender"]:
                r.errors.append(f"Gender '{g}' should be Male, Female or Other.")
        elif sal in ("Mr.",):
            d["gender"] = "M"
        elif sal in ("Ms.", "Mrs."):
            d["gender"] = "F"
        t = self.text(r, "employee_type").title()
        if t:
            if t not in dict(Employee.TYPES):
                r.errors.append(f"Employee Type '{t}' should be Employee, Intern or Consultant.")
            d["employee_type"] = t
        s = self.text(r, "status").title()
        if s:
            if s not in dict(Employee.STATUSES):
                r.errors.append(f"Status '{s}' should be Active or Inactive.")
            d["status"] = s

        d["date_of_joining"] = self.date(r, "date_of_joining", "Date of Joining")
        d["last_working_day"] = self.date(r, "last_working_day", "Last Working Day")
        if d["date_of_joining"] and d["last_working_day"] and d["last_working_day"] < d["date_of_joining"]:
            r.errors.append("Last Working Day is before Date of Joining.")
        try:
            v.validate_email_list(d["email"])
        except ValidationError as e:
            r.errors.extend(e.messages)

        # lookups
        d["department"] = self._lookup(r, Department, "Department", self.text(r, "department"))
        projects = [p.strip() for p in self.text(r, "project").split("/") if p.strip()]
        d["project"] = self._lookup(r, Project, "Project", projects[0]) if projects else None
        d["_other_projects"] = [self._lookup(r, Project, "Project", p) for p in projects[1:]]
        if len(projects) > 1:
            r.warnings.append(f"Several projects given; '{projects[0]}' is the main project, the rest are saved as other projects.")
        d["_project_name"] = self.text(r, "project_name")
        d["team"] = self._lookup(r, Team, "Team", self.text(r, "team"))
        d["designation"] = self._lookup(r, Designation, "Designation", self.text(r, "designation"))
        d["_team_leader"] = self._person(r, "Team Leader", self.text(r, "team_leader"))
        d["_reporting_manager"] = self._person(r, "Reporting Manager", self.text(r, "reporting_manager"))

        # personal data
        personal = {
            "date_of_birth": self.date(r, "date_of_birth", "Date of Birth"),
            "father_name": self.text(r, "father_name"),
            "pan": self.text(r, "pan", upper=True),
            "address": self.text(r, "address"),
            "mobile": v.normalise_mobile(r.raw.get("mobile")) if self.text(r, "mobile") else "",
        }
        for key, fn in (("pan", v.validate_pan), ("mobile", v.validate_mobile)):
            try:
                fn(personal[key])
            except ValidationError as e:
                r.errors.extend(e.messages)

        r.target = self.existing.get(eid)
        if self.can_personal:
            d.update(personal)
        else:
            old = r.target
            if any(personal[k] and (old is None or (getattr(old, k) or None) != (personal[k] or None)) for k in personal):
                r.warnings.append("Personal data (PAN, DOB, address, mobile, father's name) was not changed: you don't have the right to edit it.")

        # leave brought forward (EL, CL, SL, M columns)
        bf = self._brought_forward(r, eid)
        d["_bf"] = bf if self.can_opening else {}
        if bf and not self.can_opening:
            r.warnings.append("Leave brought forward (EL/CL/SL/M) was not imported: you don't have the right to edit opening leave data.")

        r.data = d
        if r.target and not r.errors:
            self._compare_employee(r)
        if not r.errors:
            for code, val in d["_bf"].items():
                old = self.old_bf.get((eid, code))
                if old is None or old != val:
                    r.changes[f"{code} brought forward"] = [self.show(old if old is not None else ""), str(val.normalize())]

    def validate(self, path):
        results = super().validate(path)
        from core.permissions import has_right
        if self.user is not None and not has_right(self.user, "edit_masters"):
            # Users with only the 'Add employees' right may add new people, not change existing ones.
            for r in results:
                if r.action == "update":
                    r.errors.append("This employee already exists. Changing an existing employee needs the "
                                    "'Edit employee and company master data' right — leave this row out.")
                    r.action = "error"
        return results

    def _brought_forward(self, r, eid):
        """{code: Decimal} for the EL/CL/SL/M columns that have a value."""
        from decimal import Decimal, InvalidOperation
        out = {}
        for t in self.bf_types:
            raw = r.raw.get(f"bf_{t.code}")
            if raw is None or str(raw).strip() in ("", "-"):
                continue
            try:
                out[t.code] = Decimal(str(raw).strip()).quantize(Decimal("0.01"))
            except InvalidOperation:
                r.errors.append(f"{t.code} brought forward: '{raw}' is not a number.")
        return out

    def _compare_employee(self, r):
        e = r.target
        for key, val in r.data.items():
            if key.startswith("_"):
                continue
            old = getattr(e, key)
            if isinstance(val, tuple):      # lookup value to be created
                r.changes[self.LABELS.get(key, key)] = [self.show(old), val[2]]
            elif (old or None) != (val or None):
                r.changes[self.LABELS.get(key, key)] = [self.show(old), self.show(val)]
        for key, field in (("_team_leader", "team_leader"), ("_reporting_manager", "reporting_manager")):
            old = getattr(e, field)
            old_id = old.employee_id.upper() if old else None
            if (r.data[key] or None) != old_id:
                r.changes[self.LABELS[field]] = [str(old or ""), r.data[key] or ""]
        old_other = {p.pk for p in e.other_projects.all()}
        new_other = {p.pk for p in r.data["_other_projects"] if p and not isinstance(p, tuple)}
        if old_other != new_other or any(isinstance(p, tuple) for p in r.data["_other_projects"]):
            r.changes["Other projects"] = [", ".join(p.name for p in e.other_projects.all()),
                                           ", ".join(p.name if not isinstance(p, tuple) else p[2] for p in r.data["_other_projects"] if p)]
        if r.data["_project_name"] and e.project and e.project.full_name != r.data["_project_name"]:
            r.changes["Project Name"] = [e.project.full_name, r.data["_project_name"]]

    def _resolve_new(self, val):
        if isinstance(val, tuple):
            _, model, name = val
            obj, _ = model.objects.get_or_create(company=self.company, name__iexact=name,
                                                 defaults={"name": name, "company": self.company})
            return obj
        return val

    def save_row(self, r):
        e = r.target or Employee(company=self.company)
        for key, val in r.data.items():
            if not key.startswith("_"):
                setattr(e, key, self._resolve_new(val))
        e.save()
        e.other_projects.set([self._resolve_new(p) for p in r.data["_other_projects"] if p])
        if r.data["_project_name"] and e.project and e.project.full_name != r.data["_project_name"]:
            e.project.full_name = r.data["_project_name"]
            e.project.save()
        r.target = e

    def _save_bf(self, e, bf):
        from leave.models import LeaveType, OpeningBalance
        for code, val in bf.items():
            t = LeaveType.objects.get(code=code)
            o = OpeningBalance.objects.filter(employee=e, fy=self.opening_fy, leave_type=t).first() or \
                OpeningBalance(company=self.company, employee=e, fy=self.opening_fy, leave_type=t)
            if o.pk is None or o.brought_forward != val:
                o.as_of, o.brought_forward = self.company.opening_date, val
                o.save()

    def after_save(self, results):
        """Second pass: link team leaders and managers, now that everyone exists; save leave brought forward."""
        ids = {e.employee_id.upper(): e for e in Employee.objects.filter(company=self.company)}
        for r in results:
            if r.action not in ("new", "update"):
                continue
            e = r.target
            self._save_bf(e, r.data.get("_bf") or {})
            tl = ids.get(r.data["_team_leader"]) if r.data["_team_leader"] else None
            rm = ids.get(r.data["_reporting_manager"]) if r.data["_reporting_manager"] else None
            if e.team_leader_id != (tl.pk if tl else None) or e.reporting_manager_id != (rm.pk if rm else None):
                e.team_leader, e.reporting_manager = tl, rm
                e.save()


# ================================================================ aliases
class AliasImporter(BaseImporter):
    title = "Name aliases"
    template_name = "Upasthiti_Name_Aliases_Template.xlsx"
    columns = [
        Col("employee_id", "Employee ID", True, aliases=("Empl ID", "Emp ID", "Employee Code"), width=12),
        Col("employee_name", "Employee Name", help="For your reference only; not imported", width=26),
        Col("alias", "Alias", True, aliases=("Alternate Name", "Name in chat", "Short Name"), help="How the name appears in chat files, e.g. Md Mohinia", width=26),
    ]

    def prepare(self, results):
        self.emps = {e.employee_id.upper(): e for e in Employee.objects.filter(company=self.company)}
        self.seen = {}

    def check_row(self, r):
        eid = self.text(r, "employee_id", upper=True)
        alias = self.text(r, "alias")
        emp = self.emps.get(eid)
        if not emp:
            r.errors.append(f"Employee ID {eid} is not in the employee master.")
            return
        key = v.name_key(alias)
        if not key:
            r.errors.append("Alias is empty after removing punctuation.")
            return
        if key in self.seen:
            if self.seen[key] != eid:
                r.errors.append(f"Alias '{alias}' is given for two employees in this file.")
            else:
                r.warnings.append("Same alias as an earlier row; skipped.")
                r.data = {"_skip": True}
            return
        self.seen[key] = eid
        existing = EmployeeAlias.objects.filter(company=self.company, alias_key=key).select_related("employee").first()
        r.data = {"employee": emp, "alias": alias}
        if existing:
            r.target = existing
            if existing.employee_id != emp.pk:
                r.changes["Employee"] = [str(existing.employee), str(emp)]

    def save_row(self, r):
        obj = r.target or EmployeeAlias(company=self.company, source="import")
        obj.employee = r.data["employee"]
        obj.alias = r.data["alias"]
        obj.save()


def importer_for(kind, company, user, options=None):
    if kind == "company":
        return CompanyImporter(company, user, options)
    if kind == "employee":
        return EmployeeImporter(company, user, options)
    if kind == "alias":
        return AliasImporter(company, user, options)
    if kind in LOOKUPS:
        return LookupImporter(kind, company, user, options)
    from leave.importers import HolidayImporter, OpeningImporter, QuotaOverrideImporter
    if kind == "holiday":
        return HolidayImporter(company, user, options)
    if kind == "quota":
        return QuotaOverrideImporter(company, user, options)
    if kind == "opening":
        return OpeningImporter(company, user, options)
    raise KeyError(kind)
