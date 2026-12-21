import re
from django import forms
from django.core.exceptions import ValidationError

from apps.accounts.models import User
from apps.cases.models import NoticeLink
from apps.masters.models import Assessee, Authority, DocumentType, ProceedingType, Section

from .gate import validate_source_folder, validate_zone
from .models import NoReadZone, Source

DATE = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")  # HTML date inputs need ISO values
CATEGORIES = ["Notices", "Orders", "Replies", "Correspondence", "Other"]


class ApproveForm(forms.Form):
    # who / which case
    pan = forms.CharField(label="Assessee PAN", max_length=10)
    case = forms.IntegerField(label="Existing case", required=False, widget=forms.Select)
    proceeding_type = forms.ModelChoiceField(ProceedingType.objects.filter(is_active=True), required=False,
                                             help_text="For a new case")
    assessment_year = forms.CharField(label="AY", max_length=7, required=False)
    tax_year = forms.CharField(max_length=7, required=False)
    block_period = forms.CharField(max_length=40, required=False)
    search_date = forms.DateField(required=False, widget=DATE)
    accountable_partner = forms.ModelChoiceField(User.objects.filter(role=User.PARTNER, is_active=True),
                                                 required=False, help_text="For a new case")
    # the notice
    act = forms.ChoiceField(choices=Section.ACTS)
    section = forms.CharField(max_length=30, required=False, help_text="As printed, e.g. 148A(b)")
    din = forms.CharField(label="DIN", max_length=80, required=False)
    notice_date = forms.DateField(required=False, widget=DATE)
    service_date = forms.DateField(required=False, widget=DATE)
    receipt_date = forms.DateField(required=False, widget=DATE)
    stated_deadline = forms.DateField(label="Response deadline stated in notice", required=False, widget=DATE,
                                      help_text="A suggestion only. A partner confirms limitation dates.")
    hearing_at = forms.DateTimeField(required=False, widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"))
    authority = forms.ModelChoiceField(Authority.objects.filter(is_active=True), required=False)
    demand_amount = forms.DecimalField(max_digits=18, decimal_places=2, required=False)
    penalty_amount = forms.DecimalField(max_digits=18, decimal_places=2, required=False)
    description = forms.CharField(widget=forms.Textarea(attrs={"rows": 2}), required=False)
    earlier_notice = forms.IntegerField(required=False, widget=forms.Select,
                                        help_text="If this revises, corrects or adjourns an earlier notice")
    relation = forms.ChoiceField(choices=NoticeLink.RELATIONS, required=False)
    # filing
    category = forms.ChoiceField(label="Vault folder", choices=[(c, c) for c in CATEGORIES], initial="Notices")
    document_type = forms.ModelChoiceField(DocumentType.objects.filter(is_active=True), required=False)
    create_tasks = forms.BooleanField(required=False, initial=True, label="Create suggested tasks from templates")
    questions = forms.CharField(
        label="Questionnaire items", required=False, widget=forms.Textarea(attrs={"rows": 4}),
        help_text="One item per line, starting with its number (e.g. \"1. Furnish bank statements\"). "
                  "Copy the notice's words. Each item is tracked on the notice until answered.")

    def __init__(self, *args, case_choices=(), notice_choices=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["case"].widget.choices = [("", "— create a new case —")] + list(case_choices)
        self.fields["earlier_notice"].widget.choices = [("", "— none —")] + list(notice_choices)

    def clean_pan(self):
        pan = self.cleaned_data["pan"].strip().upper()
        a = Assessee.objects.filter(pan=pan, is_active=True).first()
        if not a:
            raise ValidationError("No active assessee with this PAN. Add the assessee to the master first "
                                  "(the app never creates one automatically).")
        self.assessee = a
        return pan

    def clean(self):
        d = super().clean()
        if d.get("earlier_notice") and not d.get("relation"):
            self.add_error("relation", "Say how this notice relates to the earlier one.")
        if not d.get("case") and "pan" in d:
            if not d.get("proceeding_type"):
                self.add_error("proceeding_type", "Choose an existing case or the proceeding for a new case.")
            if not d.get("accountable_partner"):
                self.add_error("accountable_partner", "Needed for a new case.")
        return d


class DecisionForm(forms.Form):
    reason = forms.CharField(widget=forms.Textarea(attrs={"rows": 2}), required=False)
    defer_until = forms.DateField(required=False, widget=DATE)


class PasswordForm(forms.Form):
    password = forms.CharField(widget=forms.PasswordInput(render_value=False), strip=False,
                               help_text="Used once to read the file. It is not saved.")


class UploadForm(forms.Form):
    file = forms.FileField()
    case = forms.IntegerField(required=False, widget=forms.HiddenInput)


class SourceForm(forms.ModelForm):
    create_folder = forms.BooleanField(required=False, initial=True, label="Create the folder if it does not exist")

    class Meta:
        model = Source
        fields = ["name", "folder_path", "recursive", "enabled"]

    def clean(self):
        d = super().clean()
        path = (d.get("folder_path") or "").strip()
        if not path:
            self.add_error("folder_path", "Enter the full folder path, e.g. D:\\Incoming Notices")
            return d
        problem = validate_source_folder(path, d.get("recursive"))
        if problem:
            self.add_error("folder_path", problem)
        return d


class ZoneForm(forms.ModelForm):
    class Meta:
        model = NoReadZone
        fields = ["kind", "value", "allow_hash", "note"]

    def clean(self):
        d = super().clean()
        if d.get("kind") == NoReadZone.FOLDER and d.get("value"):
            problem = validate_zone(d["value"])
            if problem:
                self.add_error("value", problem)
        return d


class VaultSearchForm(forms.Form):
    q = forms.CharField(required=False, label="PAN, name, DIN, section, AY or file name")
    text = forms.CharField(required=False, label="Words in the notice text")


class SetupForm(forms.Form):
    incoming_path = forms.CharField(label="Incoming Notices folder", max_length=400,
                                    help_text="Staff save notices here (or the mail download puts them here).")
    vault_path = forms.CharField(label="Filed notices (vault) folder", max_length=400,
                                 help_text="Approved notices are filed here as Group / Client / AY / Proceeding.")
    staging_path = forms.CharField(label="Working copies folder", max_length=400,
                                   help_text="Copies being read and checked. Cleared after 30 days once decided.")

    def __init__(self, *args, current=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.current = current or {}

    def clean(self):
        import os

        from apps.vault.models import Document, DocumentVersion

        d = super().clean()
        paths = {k: (d.get(k) or "").strip().strip('"') for k in ("incoming_path", "vault_path", "staging_path")}
        for k, v in paths.items():
            if v and not os.path.isabs(v):
                self.add_error(k, "Give the full path, e.g. D:\\CA_Office_Notice_Intake\\Incoming Notices")
        if self.errors:
            return d
        from .gate import is_inside
        names = list(paths)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                if is_inside(paths[a], paths[b]) or is_inside(paths[b], paths[a]):
                    self.add_error(b, f"Must be separate from the {self.fields[a].label}.")
        problem = validate_source_folder(paths["incoming_path"], False)
        if problem:
            self.add_error("incoming_path", problem)
        from .gate import norm
        if self.current.get("vault_path") and norm(paths["vault_path"]) != norm(self.current["vault_path"]):
            missing = _missing_in_new_root(paths["vault_path"], (f"{v.folder.rel_path}/{v.file_name}" for v in
                                           DocumentVersion.objects.select_related("folder")))
            if missing:
                self.add_error("vault_path", f"{missing} filed notice(s) are not in the new folder yet. Copy the whole "
                                             f"vault folder ({self.current['vault_path']}) to the new place first, "
                                             "then save again.")
        if self.current.get("staging_path") and norm(paths["staging_path"]) != norm(self.current["staging_path"]):
            missing = _missing_in_new_root(paths["staging_path"], Document.objects.exclude(staging_path="")
                                           .values_list("staging_path", flat=True))
            if missing:
                self.add_error("staging_path", f"{missing} working file(s) are not in the new folder yet. Copy the "
                                               f"whole working folder ({self.current['staging_path']}) to the new "
                                               "place first, then save again.")
        d.update(paths)
        return d


def _missing_in_new_root(root, rel_paths):
    """How many already-stored files are not present under the new folder (after a move)."""
    import os

    return sum(1 for rel in rel_paths if not os.path.isfile(os.path.join(root, *rel.split("/"))))


class MailAccountForm(forms.ModelForm):
    password = forms.CharField(label="App Password", required=False, strip=True,
                               widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "new-password"}),
                               help_text="16-letter Google App Password. Stored encrypted and never shown again. "
                                         "Leave blank to keep the saved one.")

    class Meta:
        from .models import MailAccount
        model = MailAccount
        fields = ["address", "password", "enabled", "mailbox", "label_filter", "since_date", "interval_minutes",
                  "no_read_labels"]
        widgets = {"since_date": DATE}

    def clean_interval_minutes(self):
        v = self.cleaned_data["interval_minutes"]
        if v < 5 or v > 240:
            raise ValidationError("Between 5 and 240 minutes.")
        return v

    def clean(self):
        from django.conf import settings

        from .models import MailAccount
        d = super().clean()
        if not self.instance.pk and MailAccount.objects.count() >= settings.CA_MAIL_MAX_ACCOUNTS:
            raise ValidationError(f"At most {settings.CA_MAIL_MAX_ACCOUNTS} Gmail IDs.")
        if not self.instance.secret and not d.get("password"):
            self.add_error("password", "Enter the App Password.")
        if d.get("password"):
            d["password"] = d["password"].replace(" ", "")
        return d


class SenderRuleForm(forms.ModelForm):
    class Meta:
        from .models import SenderRule
        model = SenderRule
        fields = ["pattern", "note"]

    def clean_pattern(self):
        p = self.cleaned_data["pattern"].strip().lower()
        if p.startswith("@"):
            if "." not in p[1:] or " " in p:
                raise ValidationError("Write a domain like @incometax.gov.in")
        else:
            from django.core.validators import validate_email
            validate_email(p)
        return p


class MailSettingsForm(forms.ModelForm):
    class Meta:
        from .models import MailSettings
        model = MailSettings
        fields = ["allow_client_emails", "subject_keywords"]


def parse_questions(text):
    """'1. Furnish ...' lines -> [{'number': '1', 'text': 'Furnish ...'}]. Lines without a number
    continue the item above."""
    out = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        m = re.match(r"^\(?(\d{1,3}|[a-z]|[ivx]{1,4})[.)]\s+(.+)$", line)
        if m:
            out.append({"number": m.group(1), "text": m.group(2).strip()[:2000]})
        elif out:
            out[-1]["text"] = (out[-1]["text"] + " " + line)[:2000]
        else:
            out.append({"number": "1", "text": line[:2000]})
    return out[:200]


class AISettingsForm(forms.ModelForm):
    api_key = forms.CharField(label="Cloud API key", required=False, strip=True,
                              widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "new-password"}),
                              help_text="Stored encrypted and never shown again. Leave blank to keep the saved key.")

    class Meta:
        from .models import AISettings
        model = AISettings
        fields = ["cloud_provider", "cloud_model", "api_key", "local_url", "local_model", "timeout_seconds",
                  "max_pages"]

    def __init__(self, *args, **kwargs):
        from .models import AISettings
        super().__init__(*args, **kwargs)
        modes = self.instance.modes or {}
        for cat in AISettings.CATEGORY_KEYS:
            self.fields[f"mode_{cat}"] = forms.ChoiceField(
                label=cat.title() + " notices", choices=AISettings.MODES, initial=modes.get(cat, AISettings.OFF))

    def clean_timeout_seconds(self):
        v = self.cleaned_data["timeout_seconds"]
        if not 5 <= v <= 300:
            raise ValidationError("Between 5 and 300 seconds.")
        return v

    def clean_max_pages(self):
        v = self.cleaned_data["max_pages"]
        if not 1 <= v <= 50:
            raise ValidationError("Between 1 and 50 pages.")
        return v

    def clean_local_url(self):
        v = self.cleaned_data["local_url"].strip()
        if v and not re.match(r"^https?://[\w.-]+(:\d+)?/?$", v):
            raise ValidationError("Like http://localhost:11434")
        return v

    def clean(self):
        from .models import AISettings
        d = super().clean()
        modes = {c: d.get(f"mode_{c}") or AISettings.OFF for c in AISettings.CATEGORY_KEYS}
        if AISettings.CLOUD in modes.values() and not (self.instance.cloud_api_key or d.get("api_key")):
            self.add_error("api_key", "Enter the API key to use Cloud.")
        if AISettings.LOCAL in modes.values() and not d.get("local_model"):
            self.add_error("local_model", "Enter the local model name to use Local.")
        self.instance.modes = modes
        return d
