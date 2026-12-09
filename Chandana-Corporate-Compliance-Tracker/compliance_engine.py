"""
compliance_engine.py - Deterministic statutory applicability engine.

The engine contains NO legal thresholds. All thresholds, conditions, exemptions,
effective financial years and due-date formulas live in compliance_rules/rules.json,
so the law can be updated without changing this code.

Inputs: the CA-approved company profile + facts entered by the CA.
Output for every rule: one of four outcomes
    "Applicable" | "Not applicable" | "Requires further verification" | "Insufficient information"
with the reasons, the information used, and the information missing.

Conditions are evaluated with three-valued logic (True / False / None = unknown),
so a missing fact can never silently become "Not applicable".
Nothing here is a final legal conclusion: every result needs CA approval.
"""
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path

RULES_PATH = Path(__file__).parent / "compliance_rules" / "rules.json"

APPLICABLE = "Applicable"
NOT_APPLICABLE = "Not applicable"
VERIFY = "Requires further verification"
INSUFFICIENT = "Insufficient information"
OUTCOMES = (APPLICABLE, NOT_APPLICABLE, VERIFY, INSUFFICIENT)

_COMPARE = {
    "<=": lambda a, b: a <= b,
    "<": lambda a, b: a < b,
    ">=": lambda a, b: a >= b,
    ">": lambda a, b: a > b,
    "==": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
}


# ------------------------------------------------------------ loading rules
def load_rules(path=RULES_PATH) -> dict:
    """Read rules.json and check its basic structure. Raises ValueError if invalid."""
    try:
        with open(path, encoding="utf-8") as handle:
            doc = json.load(handle)
    except FileNotFoundError:
        raise ValueError(f"Rules file not found: {path}")
    except json.JSONDecodeError as error:
        raise ValueError(f"rules.json is not valid JSON (line {error.lineno}).")
    for key in ("inputs", "facts", "definitions", "rules"):
        if key not in doc:
            raise ValueError(f"rules.json is missing the '{key}' section.")
    required = {"rule_id", "rule_version", "name", "legislation", "section",
                "fy_from", "ca_verification_status", "sources"}
    for rule in doc["rules"]:
        missing = required - rule.keys()
        if missing:
            raise ValueError(f"Rule {rule.get('rule_id', '?')} is missing: {', '.join(sorted(missing))}")
    return doc


def fy_start_year(text):
    """'FY 2025-26' -> 2025. Returns None if the text cannot be read."""
    match = re.search(r"(\d{4})\s*[-–/]\s*(\d{2,4})", str(text or ""))
    return int(match.group(1)) if match else None


# ------------------------------------------------------------- build inputs
def _to_number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def build_inputs(profile: dict, facts: dict, rules_doc: dict) -> dict:
    """Combine approved profile fields, derived values and CA-entered facts."""
    inputs = {}
    for key, field in profile["fields"].items():
        inputs[key] = field["value"]

    company_type = str(inputs.get("company_type") or "").lower()
    if company_type:
        is_opc = "one person" in company_type
        inputs["is_one_person_company"] = is_opc
        inputs["is_private_company"] = ("private" in company_type) and not is_opc
        inputs["is_company"] = ("company" in company_type) or ("limited" in company_type)
    else:
        inputs["is_one_person_company"] = None
        inputs["is_private_company"] = None
        inputs["is_company"] = None

    for definition in rules_doc["facts"]:
        raw = facts.get(definition["key"])
        value = None
        if raw not in (None, ""):
            if definition["type"] == "boolean":
                value = {"true": True, "false": False}.get(str(raw).lower())
            elif definition["type"] == "number":
                value = _to_number(raw)
            else:
                value = str(raw)
        inputs[definition["key"]] = value
    return inputs


# --------------------------------------------------------------- evaluation
class _Evaluator:
    """Evaluates a condition tree with True / False / None logic and records why."""

    def __init__(self, inputs, definitions, registry):
        self.inputs = inputs
        self.definitions = definitions
        self.registry = registry  # key -> {"label":..., "unit":...}
        self.used = {}            # label -> displayed value

    def _label(self, key):
        return self.registry.get(key, {}).get("label", key)

    def _unit(self, key):
        return self.registry.get(key, {}).get("unit", "")

    def _show(self, key, value):
        if value is None:
            return "not available"
        if isinstance(value, bool):
            return "Yes" if value else "No"
        if isinstance(value, (int, float)):
            text = f"{value:,.2f}".rstrip("0").rstrip(".")
            return f"{text} {self._unit(key)}".strip()
        return str(value)

    def _record(self, key):
        value = self.inputs.get(key)
        self.used[self._label(key)] = self._show(key, value)
        return value

    def run(self, node, depth=0):
        """Returns (value, lines, missing) where missing is a set of input keys."""
        pad = "    " * depth
        if "all" in node or "any" in node:
            is_all = "all" in node
            children = node["all"] if is_all else node["any"]
            results = [self.run(child, depth + 1) for child in children]
            values = [r[0] for r in results]
            lines = [f"{pad}{'ALL' if is_all else 'ANY'} of the following:"]
            for r in results:
                lines.extend(r[1])
            decisive, other = (False, True) if is_all else (True, False)
            if decisive in values:
                value, missing = decisive, set()
            elif None in values:
                value, missing = None, set().union(*[r[2] for r in results])
            else:
                value, missing = other, set()
            lines.append(f"{pad}=> {self._word(value)}")
            return value, lines, missing
        if "not" in node:
            value, lines, missing = self.run(node["not"], depth + 1)
            result = None if value is None else (not value)
            return result, [f"{pad}NOT of:"] + lines + [f"{pad}=> {self._word(result)}"], missing
        if "ref" in node:
            definition = self.definitions[node["ref"]]
            value, lines, missing = self.run(definition["condition"], depth + 1)
            return value, [f"{pad}Definition '{node['ref']}':"] + lines, missing
        if "sum" in node:
            return self._sum(node, pad)
        return self._leaf(node, pad)

    @staticmethod
    def _word(value):
        return {True: "met", False: "not met", None: "unknown"}[value]

    def _sum(self, node, pad):
        keys = node["sum"]
        values = [self._record(k) for k in keys]
        label = " + ".join(self._label(k) for k in keys)
        if any(v is None for v in values):
            missing = {k for k, v in zip(keys, values) if v is None}
            return None, [f"{pad}- {label}: cannot be computed (missing input) -> unknown"], missing
        total = sum(values)
        value = _COMPARE[node["op"]](total, node["value"])
        line = (f"{pad}- {label} = {total:,.2f} {node['op']} {node['value']:,} lakh "
                f"-> {self._word(value)}")
        return value, [line], set()

    def _leaf(self, node, pad):
        key, op = node["input"], node["op"]
        value = self._record(key)
        label = self._label(key)
        if value is None or value == "":
            return None, [f"{pad}- {label}: not available -> unknown"], {key}
        if op == "is_true":
            result = value is True
            return result, [f"{pad}- {label} is Yes? ({self._show(key, value)}) -> {self._word(result)}"], set()
        if op == "is_false":
            result = value is False
            return result, [f"{pad}- {label} is No? ({self._show(key, value)}) -> {self._word(result)}"], set()
        if op == "equals_ci":
            result = str(value).strip().lower() == str(node["value"]).lower()
            return result, [f"{pad}- {label} is '{node['value']}'? ({value}) -> {self._word(result)}"], set()
        number = _to_number(value)
        if number is None:
            return None, [f"{pad}- {label}: value '{value}' is not numeric -> unknown"], {key}
        result = _COMPARE[op](number, node["value"])
        unit = f" {self._unit(key)}" if self._unit(key) else ""
        line = (f"{pad}- {label} ({self._show(key, number)}) {op} "
                f"{node['value']:,}{unit} -> {self._word(result)}")
        return result, [line], set()


# ---------------------------------------------------------------- due dates
def compute_due_date(spec, fy_start, inputs):
    """Returns (date or None, text explaining it, missing fact key or None)."""
    if not spec:
        return None, "", None
    kind = spec["type"]
    if kind == "fy_relative" and fy_start:
        year = fy_start + 1 + spec.get("year_offset", 0)
        try:
            return date(year, spec["month"], spec["day"]), "", None
        except ValueError:
            return None, "Invalid date in rule.", None
    if kind == "days_after_fact":
        raw = inputs.get(spec["fact"])
        if not raw:
            return None, "Cannot be computed until the missing date is entered.", spec["fact"]
        try:
            base = datetime.strptime(str(raw)[:10], "%Y-%m-%d").date()
        except ValueError:
            return None, "The date entered is not valid.", spec["fact"]
        return base + timedelta(days=spec["days"]), "", None
    if kind == "recurring":
        return None, spec.get("text", ""), None
    return None, "", None


# ------------------------------------------------------------ rule evaluate
def evaluate_rule(rule, inputs, rules_doc, fy_start):
    registry = {i["key"]: i for i in rules_doc["inputs"]}
    registry.update({f["key"]: f for f in rules_doc["facts"]})
    ev = _Evaluator(inputs, rules_doc["definitions"], registry)

    result = {
        "rule_id": rule["rule_id"], "rule_version": rule["rule_version"],
        "name": rule["name"], "legislation": rule["legislation"], "section": rule["section"],
        "threshold_text": rule.get("threshold_text", ""), "sources": rule["sources"],
        "notes": rule.get("notes", ""), "flags": [], "annotations": [],
        "missing_info": [], "statutory_due_date": None,
        "due_date_note": rule.get("due_date_note", ""),
        "financial_year": inputs.get("financial_year"),
    }

    fy_to = rule.get("fy_to")
    in_range = fy_start is not None and fy_start >= rule["fy_from"] and (fy_to is None or fy_start <= fy_to)
    if fy_start is None:
        result.update(outcome=INSUFFICIENT, reason_lines=["The financial year of the approved profile could not be read."],
                      missing_info=[registry["financial_year"]["label"]], inputs_used={})
        return result
    if not in_range:
        if rule.get("show_only_in_range"):
            return None
        result.update(outcome=VERIFY, inputs_used={},
                      reason_lines=[f"This rule is verified only for financial years {rule['fy_from']}"
                                    f"{'-' + str(fy_to) if fy_to else ' onwards'} (by starting year). "
                                    "The law for the financial year under assessment must be checked manually; "
                                    "current provisions are not applied retrospectively."])
        return result

    lines, missing_keys = [], set()
    app, ex = True, False
    if rule.get("applicable_when"):
        app, app_lines, app_missing = ev.run(rule["applicable_when"])
        lines += ["Applicability conditions:"] + app_lines
        missing_keys |= app_missing if app is None else set()
    else:
        lines.append("Applicability: applies to every company; no condition to test.")
    if rule.get("exempt_when"):
        ex, ex_lines, ex_missing = ev.run(rule["exempt_when"])
        lines += ["Exemption / exclusion conditions:"] + ex_lines
        if app is not False and ex is None:
            missing_keys |= ex_missing

    if app is False:
        outcome = NOT_APPLICABLE
        lines.append("Result: the applicability conditions are not met.")
    elif app is None:
        outcome = INSUFFICIENT
        lines.append("Result: applicability cannot be decided with the information available.")
    elif ex is True:
        outcome = NOT_APPLICABLE
        lines.append("Result: an exemption or exclusion applies.")
    elif ex is None:
        outcome = INSUFFICIENT
        lines.append("Result: whether an exemption applies cannot be decided with the information available.")
    else:
        outcome = APPLICABLE
        lines.append("Result: the applicability conditions are met and no exemption was found.")

    for flag in rule.get("verification_flags", []):
        if outcome in flag["on"]:
            outcome = VERIFY
            result["flags"].append(flag["text"])
            lines.append("Verification required: " + flag["text"])

    for note in rule.get("annotations", []):
        value, _, miss = ev.run(note["condition"])
        key = {True: "if_true", False: "if_false", None: "if_unknown"}[value]
        if note.get(key):
            result["annotations"].append(note[key])
            if value is None:
                missing_keys |= miss

    if outcome in (APPLICABLE, VERIFY):
        due, note, missing_fact = compute_due_date(rule.get("due_date"), fy_start, inputs)
        result["statutory_due_date"] = due.isoformat() if due else None
        if note and rule.get("due_date", {}).get("type") == "recurring":
            result["due_date_note"] = note + (" " + rule["due_date_note"] if rule.get("due_date_note") else "")
        elif note:
            result["due_date_note"] = (rule.get("due_date_note", "") + " " + note).strip()
        if missing_fact:
            missing_keys.add(missing_fact)

    result["outcome"] = outcome
    result["reason_lines"] = lines
    result["inputs_used"] = ev.used
    result["missing_info"] = sorted({registry.get(k, {}).get("label", k) for k in missing_keys})
    return result


def evaluate_all(profile: dict, facts: dict, rules_doc: dict = None) -> dict:
    """Assess every rule against an approved profile. Returns {"results": [...], "meta": {...}}."""
    rules_doc = rules_doc or load_rules()
    inputs = build_inputs(profile, facts, rules_doc)
    fy_start = fy_start_year(inputs.get("financial_year"))
    results = []
    for rule in rules_doc["rules"]:
        outcome = evaluate_rule(rule, inputs, rules_doc, fy_start)
        if outcome is not None:
            results.append(outcome)
    return {
        "results": results,
        "meta": {
            "rule_set_name": rules_doc.get("rule_set_name"),
            "rule_set_version": rules_doc.get("rule_set_version"),
            "evaluated_at": datetime.now().strftime("%d-%m-%Y %H:%M"),
            "financial_year": inputs.get("financial_year"),
        },
    }
