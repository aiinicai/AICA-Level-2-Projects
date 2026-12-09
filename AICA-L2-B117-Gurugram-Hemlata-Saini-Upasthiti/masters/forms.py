from django import forms

from core.permissions import has_right

from .models import Company, Department, Designation, Employee, EmployeeAlias, Project, Team

DATE_WIDGET = forms.DateInput(format="%d-%m-%Y", attrs={"placeholder": "DD-MM-YYYY", "class": "date"})


class ReasonMixin(forms.Form):
    reason = forms.CharField(required=False, widget=forms.TextInput(attrs={"placeholder": "Why is this being changed? (saved in the audit log)"}),
                             label="Reason for change")


class CompanyForm(ReasonMixin, forms.ModelForm):
    weekly_off_days = forms.MultipleChoiceField(choices=Company.WEEKDAYS, widget=forms.CheckboxSelectMultiple,
                                                required=False, label="Weekly offs")
    fy_start_month = forms.TypedChoiceField(coerce=int, label="FY start month", choices=[
        (i, m) for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July", "August",
                                      "September", "October", "November", "December"], start=1)])

    class Meta:
        model = Company
        fields = ["code", "name", "short_name", "logo", "pan", "gstin", "tan", "cin", "address", "state",
                  "director", "authorised_signatory", "contact_person", "esi_no", "pf_no", "email", "phone",
                  "fy_start_month", "comp_off_expiry_days", "tracking_start", "is_active", "sr_no"]
        widgets = {"address": forms.Textarea(attrs={"rows": 2}), "tracking_start": DATE_WIDGET}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["tracking_start"].input_formats = ["%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"]
        self.initial.setdefault("weekly_off_days", [str(d) for d in (self.instance.weekly_off_days if self.instance.pk else {5, 6})])

    def clean(self):
        data = super().clean()
        for f in ("code", "pan", "gstin", "tan", "cin"):
            if data.get(f):
                data[f] = data[f].strip().upper()
        for f in ("name", "short_name", "address", "director", "authorised_signatory"):
            if data.get(f):
                data[f] = data[f].replace("\xa0", " ").strip()
        return data

    def save(self, commit=True):
        self.instance.weekly_offs = ",".join(sorted(self.cleaned_data.get("weekly_off_days") or []))
        return super().save(commit)


LOOKUP_MODELS = {"department": Department, "project": Project, "team": Team, "designation": Designation}


def lookup_form_class(kind):
    model = LOOKUP_MODELS[kind]
    fields = ["name"] + (["full_name"] if kind == "project" else []) + (["project"] if kind == "team" else []) + ["is_active"]

    class LookupForm(forms.ModelForm):
        class Meta:
            pass
        Meta.model = model
        Meta.fields = fields

        def __init__(self, *args, company=None, **kwargs):
            super().__init__(*args, **kwargs)
            self.company = company
            if "project" in self.fields:
                self.fields["project"].queryset = Project.objects.filter(company=company)

        def clean_name(self):
            name = self.cleaned_data["name"].replace("\xa0", " ").strip()
            qs = model.objects.filter(company=self.company, name__iexact=name).exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError(f"'{name}' is already in the list.")
            return name

    return LookupForm


class EmployeeForm(ReasonMixin, forms.ModelForm):
    class Meta:
        model = Employee
        fields = ["employee_id", "salutation", "name", "gender", "employee_type", "status",
                  "department", "sub_department", "project", "other_projects", "team", "designation",
                  "team_leader", "reporting_manager", "email", "date_of_joining", "last_working_day",
                  "date_of_birth", "father_name", "pan", "mobile", "address", "remarks"]
        widgets = {
            "date_of_joining": DATE_WIDGET, "last_working_day": DATE_WIDGET, "date_of_birth": DATE_WIDGET,
            "address": forms.Textarea(attrs={"rows": 2}), "remarks": forms.Textarea(attrs={"rows": 2}),
            "other_projects": forms.SelectMultiple(attrs={"size": 4}),
        }

    def __init__(self, *args, company=None, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.company = company
        for name, model in (("department", Department), ("project", Project), ("team", Team), ("designation", Designation)):
            self.fields[name].queryset = model.objects.filter(company=company, is_active=True) | \
                model.objects.filter(pk=getattr(self.instance, f"{name}_id", None))
        self.fields["other_projects"].queryset = Project.objects.filter(company=company)
        people = Employee.objects.filter(company=company).exclude(pk=self.instance.pk).order_by("name")
        self.fields["team_leader"].queryset = people
        self.fields["reporting_manager"].queryset = people
        for f in ("date_of_joining", "last_working_day", "date_of_birth"):
            self.fields[f].input_formats = ["%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"]
        self.personal_locked = not has_right(user, "edit_personal_data")
        if self.personal_locked:
            for f in Employee.PERSONAL_FIELDS:
                self.fields[f].disabled = True
                self.fields[f].help_text = "Only Admin or a user with the 'edit personal data' right can change this."

    def clean_employee_id(self):
        eid = self.cleaned_data["employee_id"].strip().upper()
        if Employee.objects.filter(company=self.company, employee_id__iexact=eid).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError(f"Employee ID {eid} already exists in this company.")
        return eid

    def clean_pan(self):
        return (self.cleaned_data.get("pan") or "").strip().upper()

    def clean(self):
        data = super().clean()
        doj, lwd = data.get("date_of_joining"), data.get("last_working_day")
        if doj and lwd and lwd < doj:
            self.add_error("last_working_day", "Last Working Day is before Date of Joining.")
        return data


class AliasForm(forms.ModelForm):
    class Meta:
        model = EmployeeAlias
        fields = ["employee", "alias"]

    def __init__(self, *args, company=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.company = company
        self.fields["employee"].queryset = Employee.objects.filter(company=company).order_by("name")

    def clean_alias(self):
        from .validators import name_key
        alias = self.cleaned_data["alias"].strip()
        found = EmployeeAlias.objects.filter(company=self.company, alias_key=name_key(alias)).first()
        if found:
            raise forms.ValidationError(f"'{alias}' is already an alias of {found.employee.name}.")
        return alias


class ImportUploadForm(forms.Form):
    file = forms.FileField(label="Excel file (.xlsx)")
    auto_lookups = forms.BooleanField(required=False, label="Add missing list values (department, project, team, designation) automatically")

    def clean_file(self):
        f = self.cleaned_data["file"]
        if not f.name.lower().endswith((".xlsx", ".xlsm")):
            raise forms.ValidationError("Please upload an Excel .xlsx file. (Old .xls files: open in Excel and 'Save As' .xlsx.)")
        return f
