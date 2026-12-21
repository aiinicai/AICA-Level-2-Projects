from decimal import Decimal, InvalidOperation

from django import template
from django.utils.html import format_html

register = template.Library()


def indian_group(int_part: str) -> str:
    if len(int_part) <= 3:
        return int_part
    head, tail = int_part[:-3], int_part[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups + [tail])


@register.filter
def inr(value, places=2):
    """12345678.5 -> 1,23,45,678.50"""
    if value in (None, ""):
        return ""
    try:
        d = Decimal(str(value))
    except InvalidOperation:
        return value
    places = int(places)
    q = Decimal(1).scaleb(-places) if places else Decimal(1)
    d = d.quantize(q)
    sign = "-" if d < 0 else ""
    s = f"{abs(d):.{places}f}"
    int_part, _, frac = s.partition(".")
    out = indian_group(int_part)
    return f"{sign}{out}.{frac}" if places else f"{sign}{out}"


@register.filter
def dmy(value):
    if not value:
        return ""
    return value.strftime("%d-%m-%Y")


@register.simple_tag
def state_badge(state):
    """Status shown as colour plus text (never colour alone)."""
    if not state:
        return ""
    return format_html('<span class="badge text-bg-{}">{}</span>', state.colour or "secondary", state.label)


@register.filter
def get_item(d, key):
    try:
        return d.get(key)
    except AttributeError:
        return None


@register.filter
def bs(field):
    """Render a form field with Bootstrap classes."""
    w = field.field.widget
    kind = w.__class__.__name__
    if kind in ("CheckboxInput",):
        cls = "form-check-input"
    elif kind in ("Select", "SelectMultiple", "NullBooleanSelect"):
        cls = "form-select"
    elif kind in ("CheckboxSelectMultiple", "RadioSelect", "HiddenInput"):
        cls = ""
    else:
        cls = "form-control"
    if field.errors:
        cls += " is-invalid"
    return field.as_widget(attrs={"class": cls.strip()} if cls else {})


@register.filter
def is_checkbox(field):
    return field.field.widget.__class__.__name__ == "CheckboxInput"


@register.simple_tag(takes_context=True)
def page_params(context):
    params = context["request"].GET.copy()
    params.pop("page", None)
    s = params.urlencode()
    return s + "&" if s else ""


@register.filter
def isodate(value):
    """'2026-12-18' or '2026-12-18T10:30' (from extraction JSON) -> date/datetime for the |date filter."""
    import datetime as _dt

    if not value or not isinstance(value, str):
        return value
    try:
        return _dt.datetime.fromisoformat(value) if "T" in value else _dt.date.fromisoformat(value)
    except ValueError:
        return value


FIELD_LABELS = {
    "pan": "PAN", "other_pans": "Other PANs", "din": "DIN", "section": "Section", "act": "Act",
    "assessment_year": "AY", "tax_year": "Tax year", "block_period": "Block period", "notice_date": "Notice date",
    "service_date": "Service date", "stated_deadline": "Stated deadline", "hearing_at": "Hearing",
    "authority_text": "Authority", "ward": "Ward / Circle", "demand_amount": "Demand", "penalty_amount": "Penalty",
    "name": "Addressed to",
}


@register.filter
def field_label(key):
    return FIELD_LABELS.get(key, key.replace("_", " ").title())


@register.filter
def pval(proposal, key):
    """Extracted value of a Verification Inbox item ('' if the rules did not find it)."""
    v = proposal.value(key)
    return "" if v is None else v


@register.filter
def split(value, sep=" "):
    return str(value).split(sep)


@register.filter
def getfield(form, name):
    """Bound field of a form by name: {{ form|getfield:'api_key' }}."""
    return form[name]
