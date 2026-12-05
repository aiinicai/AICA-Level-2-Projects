"""Common result model shared by every form checker and the report exporters."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

SEVERITY_ORDER = {"Error": 0, "Warning": 1, "Info": 2, "Pass": 3, "Not checked": 4}


@dataclass
class Finding:
    check: str                    # what was checked, in plain words
    severity: str                 # Error | Warning | Info | Pass | Not checked
    form_value: str = ""          # what the form says
    doc_value: str = ""           # what the supporting document / rule says
    source: str = ""              # document name or rule used
    reference: str = ""           # form field no. / section / rule
    method: str = "Rule"          # Rule | OCR + Rule | AI (masked) | Calculation
    remark: str = ""
    reviewer_status: str = ""     # Accepted | Overridden (set in the UI)
    reviewer_note: str = ""

    def as_row(self) -> dict:
        return asdict(self)


@dataclass
class CheckResult:
    form: str
    company: str = ""
    cin: str = ""
    srn: str = ""
    fields: dict = field(default_factory=dict)       # parsed form fields (label -> value)
    findings: list[Finding] = field(default_factory=list)
    fee: object | None = None                          # FeeEstimate
    documents: list[dict] = field(default_factory=list)  # name, type, pages, ocr pages, review pages
    ai_log: list[dict] = field(default_factory=list)     # masked prompt / response pairs
    ai_data: dict = field(default_factory=dict)          # facts extracted by AI (unmasked locally)
    vault: object | None = None                          # CaseVault (local only, never exported)

    def add(self, *a, **kw) -> Finding:
        f = Finding(*a, **kw)
        self.findings.append(f)
        return f

    def sorted(self) -> list[Finding]:
        return sorted(self.findings, key=lambda f: SEVERITY_ORDER.get(f.severity, 9))

    def counts(self) -> dict:
        c = {k: 0 for k in SEVERITY_ORDER}
        for f in self.findings:
            c[f.severity] = c.get(f.severity, 0) + 1
        return c
