"""GSTIN / PAN validation and state helpers."""
import re

STATES = {
    "01": "Jammu & Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh",
    "05": "Uttarakhand", "06": "Haryana", "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh",
    "10": "Bihar", "11": "Sikkim", "12": "Arunachal Pradesh", "13": "Nagaland", "14": "Manipur",
    "15": "Mizoram", "16": "Tripura", "17": "Meghalaya", "18": "Assam", "19": "West Bengal",
    "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh", "24": "Gujarat",
    "25": "Daman & Diu", "26": "Dadra & Nagar Haveli and Daman & Diu", "27": "Maharashtra",
    "29": "Karnataka", "30": "Goa", "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu",
    "34": "Puducherry", "35": "Andaman & Nicobar Islands", "36": "Telangana", "37": "Andhra Pradesh",
    "38": "Ladakh", "97": "Other Territory", "99": "Centre Jurisdiction",
}
_NAME2CODE = {v.lower(): k for k, v in STATES.items()}
_NAME2CODE.update({"orissa": "21", "pondicherry": "34", "uttaranchal": "05", "j&k": "01",
                   "jammu and kashmir": "01", "andaman and nicobar islands": "35",
                   "dadra and nagar haveli": "26", "daman and diu": "25", "odisha": "21"})

GSTIN_RE = re.compile(r"\b(\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b")
PAN_RE = re.compile(r"^[A-Z]{5}\d{4}[A-Z]$")
_CH = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gstin_check_digit(first14):
    total = 0
    for i, c in enumerate(first14):
        p = _CH.index(c) * (1 if i % 2 == 0 else 2)
        total += p // 36 + p % 36
    return _CH[(36 - total % 36) % 36]


def check_gstin(g):
    """Return (ok, reason)."""
    g = (g or "").strip().upper()
    if len(g) != 15:
        return False, "GSTIN must be 15 characters"
    if not GSTIN_RE.fullmatch(g):
        return False, "GSTIN format is invalid"
    if g[:2] not in STATES:
        return False, f"state code {g[:2]} is not valid"
    if gstin_check_digit(g[:14]) != g[14]:
        return False, "GSTIN check digit does not match (likely a mis-read character)"
    return True, ""


def valid_pan(p):
    return bool(PAN_RE.fullmatch((p or "").strip().upper()))


def pan_of(gstin):
    g = (gstin or "").upper()
    return g[2:12] if len(g) == 15 else ""


def state_code(gstin):
    g = (gstin or "")
    return g[:2] if len(g) >= 2 and g[:2] in STATES else ""


def state_name(code):
    return STATES.get(code, "")


def code_from_state_text(txt):
    """'27-Maharashtra', 'Maharashtra', '27' -> '27'."""
    if not txt:
        return ""
    t = txt.strip().lower()
    m = re.match(r"(\d{2})\b", t)
    if m and m.group(1) in STATES:
        return m.group(1)
    t = re.sub(r"[^a-z& ]", " ", t).strip()
    t = re.sub(r"\s+", " ", t)
    for name, code in sorted(_NAME2CODE.items(), key=lambda x: -len(x[0])):
        if name in t:
            return code
    return ""
