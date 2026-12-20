"""rbi.py - v2: RBI purpose groups (portal list) and payment sub-codes (S-codes) for items 24 and 25.
Sub-codes come from rbi_subcodes.json; the portal writes them as "S0803 - Data base, data processing charges"."""
import json
import os

from . import jsongen

_HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(_HERE, "rbi_subcodes.json"), encoding="utf-8") as _fh:
    SUBCODES = json.load(_fh)["groups"]


def groups():
    """Purpose groups exactly as the portal lists them."""
    return jsongen.labels("form19bf8Purposecode")


def subcodes(group):
    """['S0803 - Data base, data processing charges', ...] for a purpose group (label or code)."""
    code = jsongen.code_for("form19bf8Purposecode", group)
    label = next((lab for c, lab in jsongen.values("form19bf8Purposecode") if c == code), group)
    return [f"{c} - {d}" for c, d in SUBCODES.get(label, [])]


def group_of(subcode):
    """The purpose group a sub-code belongs to, e.g. 'S0803 ...' -> 'Telecommunication, Computer & Information Services'."""
    c = str(subcode or "").strip().upper()[:5]
    for g, rows in SUBCODES.items():
        if any(code == c for code, _ in rows):
            return g
    return ""
