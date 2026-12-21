from django import forms

from apps.accounts.models import User
from apps.masters.models import Priority, TaskType

from .models import Task, TaskEvidence

DATE = {"format": "%d-%m-%Y", "attrs": {"placeholder": "dd-mm-yyyy"}}


class TaskForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ["title", "task_type", "priority", "description", "internal_deadline", "statutory_deadline",
                  "estimated_hours", "blocked_by"]
        widgets = {"internal_deadline": forms.DateInput(**DATE), "statutory_deadline": forms.DateInput(**DATE)}

    def __init__(self, *args, case=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["task_type"].queryset = TaskType.objects.filter(is_active=True)
        self.fields["priority"].queryset = Priority.objects.filter(is_active=True)
        self.fields["statutory_deadline"].help_text = "Typed limitation. A partner confirms it on the task page."
        qs = Task.objects.filter(case=case, is_closed=False) if case else Task.objects.none()
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        self.fields["blocked_by"].queryset = qs


class WorkUpdateForm(forms.ModelForm):
    """What any participant can update on their own task."""

    class Meta:
        model = Task
        fields = ["actual_hours", "pending_info"]
        widgets = {"pending_info": forms.Textarea(attrs={"rows": 2})}


class AllotForm(forms.Form):
    executor = forms.ModelChoiceField(User.objects.none(), required=False, label="Owner (current executor)")
    senior = forms.ModelChoiceField(User.objects.none(), required=False)
    junior = forms.ModelChoiceField(User.objects.none(), required=False)
    reviewer = forms.ModelChoiceField(User.objects.none(), required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        active = User.objects.filter(is_active=True)
        self.fields["executor"].queryset = active
        self.fields["senior"].queryset = active.filter(role__in=["SENIOR", "PARTNER"])
        self.fields["junior"].queryset = active.filter(role="JUNIOR")
        self.fields["reviewer"].queryset = active.filter(role__in=["SENIOR", "PARTNER"])


class TransitionForm(forms.Form):
    transition = forms.IntegerField(widget=forms.HiddenInput)
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}))


class PartnerCloseForm(forms.Form):
    reason = forms.CharField(widget=forms.Textarea(attrs={"rows": 2}), min_length=10)


class LimitationForm(forms.Form):
    date = forms.DateField(widget=forms.DateInput(**DATE), label="Statutory limitation date")
    reason = forms.CharField(required=False, label="Basis / note")


class AdjournmentForm(forms.Form):
    requested_to = forms.DateField(required=False, widget=forms.DateInput(**DATE), label="Adjournment requested to")
    approved_to = forms.DateField(required=False, widget=forms.DateInput(**DATE), label="Adjournment approved to")
    reason = forms.CharField(required=False)


class EvidenceForm(forms.ModelForm):
    file = forms.FileField()

    class Meta:
        model = TaskEvidence
        fields = ["kind", "note"]

    def clean_file(self):
        from apps.core.files import validate_upload

        f = self.cleaned_data["file"]
        validate_upload(f)
        return f


class NoticeAllotForm(AllotForm):
    """One row of the allotment window shown after a notice is recorded."""

    internal_deadline = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    priority = forms.ModelChoiceField(None, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.masters.models import Priority
        self.fields["priority"].queryset = Priority.objects.filter(is_active=True).order_by("rank")
