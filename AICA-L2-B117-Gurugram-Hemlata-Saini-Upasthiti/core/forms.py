from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.models import User

from masters.models import Company

from .models import AppSetting


class UserForm(forms.ModelForm):
    ROLE_CHOICES = [("keep", "Keep current rights"), ("viewer", "Viewer (view only)"),
                    ("operator", "Operator (view, import, mark attendance)"), ("none", "No rights")]
    is_superuser = forms.BooleanField(required=False, label="Admin (full rights, all companies)")
    password1 = forms.CharField(required=False, label="Password", widget=forms.PasswordInput(render_value=False),
                                help_text="At least 8 characters, not all numbers. Leave blank to keep the current password.")
    password2 = forms.CharField(required=False, label="Repeat password", widget=forms.PasswordInput(render_value=False))
    companies = forms.ModelMultipleChoiceField(queryset=Company.objects.all(), required=False,
                                               widget=forms.CheckboxSelectMultiple, label="Companies this user can open")
    role = forms.ChoiceField(choices=ROLE_CHOICES, required=False, label="Apply a preset set of rights")

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email", "is_active"]
        labels = {"username": "Login name", "is_active": "Can log in"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].help_text = "Letters, digits and . _ - only."
        if not self.instance.pk:
            self.fields["password1"].required = True
            self.fields["password1"].help_text = "At least 8 characters, not all numbers."
            self.fields["role"].initial = "operator"
            self.fields["role"].choices = self.ROLE_CHOICES[1:]
        else:
            self.fields["is_superuser"].initial = self.instance.is_superuser
            self.fields["companies"].initial = list(Company.objects.filter(user_access__user=self.instance))
            self.fields["role"].initial = "keep"

    def clean(self):
        data = super().clean()
        p1, p2 = data.get("password1"), data.get("password2")
        if p1 or p2:
            if p1 != p2:
                self.add_error("password2", "The two passwords do not match.")
            else:
                try:
                    password_validation.validate_password(p1, self.instance)
                except forms.ValidationError as e:
                    self.add_error("password1", e)
        return data


class SettingsForm(forms.ModelForm):
    class Meta:
        model = AppSetting
        fields = ["backup_folder", "backup_keep", "backup_hour"]

    def clean_backup_folder(self):
        from pathlib import Path
        folder = self.cleaned_data["backup_folder"].strip()
        if folder:
            p = Path(folder)
            if not p.is_absolute():
                raise forms.ValidationError(r"Give a full folder path, e.g. D:\Upasthiti Backups")
            try:
                p.mkdir(parents=True, exist_ok=True)
                test = p / ".upasthiti_write_test"
                test.write_text("ok")
                test.unlink()
            except OSError as e:
                raise forms.ValidationError(f"Upasthiti cannot write to this folder: {e}")
        return folder

    def clean_backup_hour(self):
        h = self.cleaned_data["backup_hour"]
        if not 0 <= h <= 23:
            raise forms.ValidationError("Hour must be 0 to 23.")
        return h
