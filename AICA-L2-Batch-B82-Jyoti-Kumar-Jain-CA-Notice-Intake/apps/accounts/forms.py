from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.password_validation import validate_password
from django.utils import timezone

from apps.core.permissions import CAPABILITIES, default_capabilities

from .models import Substitute, User, VisibilityGrant


class LockoutAuthenticationForm(AuthenticationForm):
    def clean(self):
        username = self.cleaned_data.get("username")
        if username:
            user = User.objects.filter(username__iexact=username).first()
            if user and user.is_locked():
                local = timezone.localtime(user.locked_until)
                raise forms.ValidationError(
                    f"This account is locked until {local:%d-%m-%Y %H:%M}. Ask the admin to unlock it.",
                    code="locked",
                )
        return super().clean()


class UserForm(forms.ModelForm):
    password = forms.CharField(widget=forms.PasswordInput, required=False,
                               help_text="Set for a new user, or to reset. At least 12 characters.")

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email", "designation", "mobile", "role",
                  "is_admin", "is_verifier", "all_groups_visibility", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        user = self.instance
        defaults = default_capabilities(user) if user.pk else set()
        overrides = user.perm_overrides or {}
        for code, label in CAPABILITIES.items():
            initial = overrides.get(code, code in defaults)
            self.fields[f"cap_{code}"] = forms.BooleanField(label=label, required=False, initial=initial)

    def cap_fields(self):
        return [self[f"cap_{c}"] for c in CAPABILITIES]

    def clean(self):
        data = super().clean()
        if data.get("is_admin") and data.get("role") != User.PARTNER:
            self.add_error("is_admin", "Only a partner can be the admin.")
        if data.get("is_verifier") and data.get("role") == User.JUNIOR:
            self.add_error("is_verifier", "Verifier flag is for seniors (partners always verify).")
        pw = data.get("password")
        if not self.instance.pk and not pw:
            self.add_error("password", "Set an initial password.")
        if pw:
            validate_password(pw, self.instance)
        return data

    def save(self, commit=True):
        user = super().save(commit=False)
        if self.cleaned_data.get("password"):
            user.set_password(self.cleaned_data["password"])
        defaults = default_capabilities(user)
        overrides = {}
        for code in CAPABILITIES:
            val = self.cleaned_data.get(f"cap_{code}", False)
            if val != (code in defaults):
                overrides[code] = val
        user.perm_overrides = overrides
        if not self.instance.pk and user.role == User.PARTNER:
            user.all_groups_visibility = True  # all partners see all groups (decided 15-12-2026)
        if commit:
            user.save()
        return user


class SubstituteForm(forms.ModelForm):
    class Meta:
        model = Substitute
        fields = ["principal", "substitute", "from_date", "to_date", "group", "note"]
        widgets = {"from_date": forms.DateInput(attrs={"placeholder": "dd-mm-yyyy"}),
                   "to_date": forms.DateInput(attrs={"placeholder": "dd-mm-yyyy"})}


class VisibilityGrantForm(forms.ModelForm):
    class Meta:
        model = VisibilityGrant
        fields = ["group", "assessee"]

    def clean(self):
        d = super().clean()
        if bool(d.get("group")) == bool(d.get("assessee")):
            raise forms.ValidationError("Choose either a group or an assessee.")
        return d
