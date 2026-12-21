from django import forms

from .models import AssesseeAlias, AssesseeEmail, AssesseeGroup


def master_form(spec):
    widgets = {}
    for name in spec.form_fields:
        f = spec.model._meta.get_field(name)
        if f.get_internal_type() == "DateField":
            widgets[name] = forms.DateInput(format="%d-%m-%Y", attrs={"placeholder": "dd-mm-yyyy"})
    return forms.modelform_factory(spec.model, fields=spec.form_fields, widgets=widgets)


class UploadForm(forms.Form):
    file = forms.FileField(help_text=".xlsx made from the downloaded template")

    def clean_file(self):
        f = self.cleaned_data["file"]
        if not f.name.lower().endswith(".xlsx"):
            raise forms.ValidationError("Upload an .xlsx file.")
        if f.size > 10 * 1024 * 1024:
            raise forms.ValidationError("File is larger than 10 MB.")
        return f


class AliasForm(forms.ModelForm):
    class Meta:
        model = AssesseeAlias
        fields = ["name", "kind", "valid_to"]
        widgets = {"valid_to": forms.DateInput(format="%d-%m-%Y", attrs={"placeholder": "dd-mm-yyyy"})}


class EmailForm(forms.ModelForm):
    class Meta:
        model = AssesseeEmail
        fields = ["email"]


class MembershipForm(forms.ModelForm):
    class Meta:
        model = AssesseeGroup
        fields = ["group"]
