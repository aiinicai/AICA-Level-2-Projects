from django import forms

from apps.accounts.models import User
from apps.masters.models import Assessee, Section

from .models import Case, Notice, NoticeLink

DATE = {"format": "%d-%m-%Y", "attrs": {"placeholder": "dd-mm-yyyy"}}


class CaseForm(forms.ModelForm):
    class Meta:
        model = Case
        fields = ["assessee", "group", "proceeding_type", "assessment_year", "tax_year", "block_period", "search_date",
                  "authority", "accountable_partner", "is_restricted", "restricted_users", "status", "description"]
        widgets = {"search_date": forms.DateInput(**DATE),
                   "assessment_year": forms.TextInput(attrs={"placeholder": "2023-24"}),
                   "tax_year": forms.TextInput(attrs={"placeholder": "2026-27"}),
                   "restricted_users": forms.CheckboxSelectMultiple}

    def __init__(self, *args, user=None, can_restrict=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["assessee"].queryset = Assessee.objects.filter(is_active=True)
        self.fields["accountable_partner"].queryset = User.objects.filter(role=User.PARTNER, is_active=True)
        self.fields["restricted_users"].queryset = User.objects.filter(is_active=True)
        self.fields["group"].required = False
        self.fields["group"].help_text = "Blank = assessee's primary group"
        if not can_restrict:
            self.fields["is_restricted"].disabled = True
            self.fields["restricted_users"].disabled = True

    def clean(self):
        d = super().clean()
        a, g = d.get("assessee"), d.get("group")
        if a and g and not a.groups.filter(pk=g.pk).exists() and a.primary_group_id != g.pk:
            self.add_error("group", "The assessee is not in this group.")
        return d


class NoticeForm(forms.ModelForm):
    earlier_notice = forms.ModelChoiceField(queryset=Notice.objects.none(), required=False,
                                            help_text="If this revises, corrects, adjourns or follows up an earlier notice")
    relation = forms.ChoiceField(choices=[("", "---")] + NoticeLink.RELATIONS, required=False)
    create_tasks = forms.BooleanField(required=False, initial=True,
                                      label="Create suggested tasks from the task templates for this proceeding")

    class Meta:
        model = Notice
        fields = ["act", "section", "din", "notice_date", "service_date", "receipt_date", "stated_deadline",
                  "hearing_at", "authority", "demand_amount", "penalty_amount", "description"]
        widgets = {f: forms.DateInput(**DATE) for f in ["notice_date", "service_date", "receipt_date", "stated_deadline"]}
        widgets["hearing_at"] = forms.DateTimeInput(format="%d-%m-%Y %H:%M", attrs={"placeholder": "dd-mm-yyyy hh:mm"})

    def __init__(self, *args, case=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["section"].queryset = Section.objects.filter(is_active=True)
        if case is not None:
            qs = Notice.objects.filter(case__assessee=case.assessee)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
                del self.fields["create_tasks"]
            self.fields["earlier_notice"].queryset = qs
        if not self.initial.get("authority") and case is not None and case.authority_id:
            self.initial["authority"] = case.authority_id

    def clean(self):
        d = super().clean()
        if d.get("earlier_notice") and not d.get("relation"):
            self.add_error("relation", "Choose how this notice relates to the earlier one.")
        return d


class CaseImportForm(forms.Form):
    file = forms.FileField(help_text=".xlsx made from the case import template")
    default_partner = forms.ModelChoiceField(
        queryset=User.objects.none(), required=False, label="Accountable partner for rows that leave it blank",
        help_text="Used only when a row has no partner and the assessee's group has no accountable partner.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["default_partner"].queryset = User.objects.filter(role=User.PARTNER, is_active=True)

    def clean_file(self):
        from apps.masters.forms import UploadForm
        return UploadForm.clean_file(self)
