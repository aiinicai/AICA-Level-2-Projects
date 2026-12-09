"""Small template helpers."""
from django import template
from django.utils.html import format_html

register = template.Library()


@register.filter
def initials(user):
    name = (user.get_full_name() or user.username or "?").split()
    return "".join(p[0] for p in name[:2]).upper()


@register.filter
def get(d, key):
    try:
        return d.get(key, "")
    except AttributeError:
        return ""


@register.filter
def show(value):
    """Display any value; dates as DD-MM-YYYY."""
    if value is None or value == "":
        return ""
    if hasattr(value, "strftime"):
        return value.strftime("%d-%m-%Y")
    return value


@register.filter
def filesize(n):
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


@register.simple_tag(takes_context=True)
def nav(context, url_prefix, label, exact=False, soon=False):
    path = context["request"].path
    active = path == url_prefix if exact else path.startswith(url_prefix)
    cls = "active" if active and not soon else ""
    if soon:
        cls = "soon"
    return format_html('<a href="{}" class="{}"><span class="dot"></span>{}</a>', url_prefix, cls, label)


@register.inclusion_tag("core/_field.html")
def field(f, css=""):
    return {"f": f, "css": css}
