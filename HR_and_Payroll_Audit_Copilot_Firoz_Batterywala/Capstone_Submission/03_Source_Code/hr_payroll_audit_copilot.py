# HR and Payroll Audit Copilot — Privacy-by-Design AI payroll audit (Kuwait Labor Law, KWD)
# ======================= Bootstrap: auto-install on first run =======================
import sys, os, subprocess, importlib, importlib.util

APP_NAME = "HR and Payroll Audit Copilot"
REQUIRED = {"PyQt5": "PyQt5", "pandas": "pandas", "openpyxl": "openpyxl", "cryptography": "cryptography", "docx": "python-docx"}
OPTIONAL = {"xlrd": "xlrd", "pdfplumber": "pdfplumber", "PIL": "Pillow", "pytesseract": "pytesseract", "anthropic": "anthropic", "qtawesome": "qtawesome",
            **({"winocr": "winocr"} if sys.platform == "win32" else {})}


def bootstrap():
    missing = [(m, p) for m, p in {**REQUIRED, **OPTIONAL}.items() if importlib.util.find_spec(m) is None]
    if not missing:
        return
    print(f"[{APP_NAME}] First run: installing {', '.join(p for _, p in missing)} ...")
    for mod, pkg in missing:
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", pkg])
        except Exception as e:
            print(f"  ! could not install {pkg}: {e}")
    importlib.invalidate_caches()
    still = [p for m, p in REQUIRED.items() if importlib.util.find_spec(m) is None]
    if still:
        print(f"Required packages missing: {still}. Run: {sys.executable} -m pip install {' '.join(still)}")
        input("Press Enter to exit...") if sys.stdin and sys.stdin.isatty() else None
        sys.exit(1)


bootstrap()

# ======================= Imports =======================
import re, json, hmac, base64, hashlib, secrets, logging, traceback, warnings, functools
from dataclasses import dataclass, asdict
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import random
import pandas as pd
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QDate
from PyQt5.QtGui import QColor, QFont, QGuiApplication, QIcon
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
                             QPushButton, QTabWidget, QTableWidget, QTableWidgetItem, QFileDialog, QMessageBox,
                             QTextEdit, QPlainTextEdit, QLineEdit, QComboBox, QDateEdit, QDoubleSpinBox, QSpinBox,
                             QGroupBox, QFrame, QInputDialog, QCheckBox, QHeaderView, QFormLayout, QAbstractItemView,
                             QStackedWidget, QTextBrowser, QSplitter, QProgressBar, QGraphicsDropShadowEffect)

sys.path.insert(0, str(Path(__file__).resolve().parent))
import copilot_reports as R

warnings.filterwarnings("ignore")
LOG_DIR = Path.home() / ".hr_payroll_audit_copilot"
LOG_DIR.mkdir(exist_ok=True)
logging.basicConfig(filename=LOG_DIR / "app.log", level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(APP_NAME)

# ======================= Utilities =======================
Q3 = Decimal("0.001")


def kwd(x):
    try:
        if x is None or pd.isna(x):
            return None
        return float(Decimal(str(float(x))).quantize(Q3, ROUND_HALF_UP))
    except Exception:
        return None


def fmt_kwd(x):
    v = kwd(x)
    return "" if v is None else f"{v:,.3f}"


def is_yes(v):
    return str(v).strip().lower() in {"y", "yes", "true", "1", "1.0", "approved", "ok"}


def month_end(d):
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


# ======================= Column schema & mapping =======================
CANON = {
    "emp_id": ["employee id", "emp id", "employee no", "emp no", "employee number", "staff id", "staff no", "empid", "id"],
    "name": ["employee name", "full name", "emp name", "name", "staff name"],
    "civil_id": ["civil id", "civilid", "civil id no", "national id", "cid"],
    "iban": ["iban", "bank iban", "account iban", "iban no", "bank account", "account no"],
    "dept": ["department", "dept", "division", "cost center"],
    "status": ["status", "employment status", "emp status", "hr status"],
    "hire_date": ["hire date", "joining date", "date of joining", "doj", "start date", "join date"],
    "term_date": ["termination date", "term date", "end date", "last working day", "exit date", "separation date"],
    "basic": ["basic salary", "basic", "base salary", "basic pay"],
    "allow": ["allowances", "allowance", "total allowances", "fixed allowances"],
    "prev_gross": ["previous gross", "prior month gross", "last month gross", "prev gross", "previous month gross"],
    "gross": ["gross pay", "gross salary", "current gross", "gross", "total earnings"],
    "approved": ["salary change approved", "change approved", "increment approved", "approved", "approval"],
    "fri_hours": ["friday ot hours", "friday overtime hours", "rest day ot hours", "fri ot hrs", "friday ot hrs"],
    "fri_paid": ["friday ot paid", "friday overtime paid", "rest day ot paid", "fri ot amount", "friday ot amount"],
    "eosi_booked": ["eosi accrued", "eosi balance", "eosi provision", "indemnity accrued", "eos accrual", "eosi booked"],
    "net": ["net pay", "net salary", "net", "net amount"],
}
EXACT_ONLY = {"approved"}
MONEY = ["basic", "allow", "prev_gross", "gross", "fri_paid", "eosi_booked", "net"]
DISPLAY = {"alias": "Alias", "dept": "Department", "status": "Status", "hire_date": "Hire Date",
           "term_date": "Termination Date", "civil_hash": "Civil ID (SHA-256)", "iban_masked": "IBAN (masked)",
           "basic": "Basic (KWD)", "allow": "Allowances (KWD)", "prev_gross": "Prev Gross (KWD)",
           "gross": "Gross (KWD)", "approved": "Change Approved", "fri_hours": "Fri OT Hrs",
           "fri_paid": "Fri OT Paid (KWD)", "eosi_booked": "EOSI Booked (KWD)", "net": "Net Pay (KWD)"}


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[_\-./#:()]", " ", str(s).lower())).strip()


def map_columns(cols):
    out, used = {}, set()
    for exact in (True, False):
        for c in cols:
            if c in out:
                continue
            n = norm(c)
            for key, syns in CANON.items():
                if key in used:
                    continue
                if (exact and n in syns) or (not exact and key not in EXACT_ONLY and any(len(s) >= 5 and s in n for s in syns)):
                    out[c] = key
                    used.add(key)
                    break
    return out


def header_score(cells):
    return len(map_columns([str(c) for c in cells]))


def promote_header(df):
    if header_score(df.columns) >= 3:
        return df
    best, score = None, 2
    for i in range(min(20, len(df))):
        s = header_score(df.iloc[i].tolist())
        if s > score:
            best, score = i, s
    if best is None:
        return df
    new = df.iloc[best + 1:].copy()
    new.columns = [str(c) for c in df.iloc[best].tolist()]
    return new


def to_num(s):
    return pd.to_numeric(s.astype(str).str.replace(",", "").str.extract(r"(-?\d+(?:\.\d+)?)")[0], errors="coerce")


def to_hours(s):
    txt = s.astype(str).str.strip()
    hm = txt.str.extract(r"^(\d{1,3}):(\d{2})")
    return to_num(txt).where(hm[0].isna(), pd.to_numeric(hm[0]) + pd.to_numeric(hm[1]) / 60)


def to_dt(s):
    if pd.api.types.is_datetime64_any_dtype(s):
        out = s.dt.tz_convert(None) if getattr(s.dt, "tz", None) is not None else s
    else:
        txt = s.astype(str).str.strip()
        num = pd.to_numeric(txt, errors="coerce")
        iso = txt.str.match(r"^\d{4}-\d{1,2}-\d{1,2}")
        out = pd.Series(pd.NaT, index=s.index, dtype="datetime64[ns]")
        rest = ~iso & num.isna()
        if rest.any():
            out[rest] = pd.to_datetime(txt[rest], errors="coerce", dayfirst=True, format="mixed", utc=True).dt.tz_convert(None)
        out[iso] = pd.to_datetime(txt[iso].str[:10], errors="coerce", format="%Y-%m-%d")
        xl = num.between(20000, 80000)
        out[xl] = pd.to_datetime(num[xl], unit="D", origin="1899-12-30")
        ms = num > 1e11
        out[ms] = pd.to_datetime(num[ms], unit="ms", errors="coerce")
    return out.where(out >= pd.Timestamp("1950-01-01"))


def clean_id(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    s = str(v).strip()
    if re.fullmatch(r"\d+\.0", s):
        s = s[:-2]
    return "" if s.lower() in {"nan", "none", "nat"} else re.sub(r"\s+", "", s)


def standardize(df, payroll=True):
    df = df.dropna(how="all").dropna(axis=1, how="all")
    df = promote_header(df)
    df = df.loc[:, ~pd.Index([str(c) for c in df.columns]).duplicated()]
    m = map_columns(df.columns)
    df = df[list(m)].rename(columns=m).reset_index(drop=True)
    if "emp_id" not in df and "name" not in df and "civil_id" not in df:
        raise ValueError("No employee identifier column found (Employee ID / Name / Civil ID).")
    if payroll and "basic" not in df:
        raise ValueError("Payroll register must contain a 'Basic Salary' column.")
    if "emp_id" not in df:
        df["emp_id"] = [f"ROW{i + 1:04d}" for i in range(len(df))]
    for c in ["emp_id", "civil_id", "iban"]:
        df[c] = df[c].map(clean_id) if c in df else ""
    df["iban"] = df["iban"].str.upper()
    for c in ["name", "dept", "status", "approved"]:
        df[c] = df[c].map(lambda v: "" if pd.isna(v) else str(v)).astype(str).str.strip() if c in df else ""
    if payroll:
        df["status"] = df["status"].replace("", "Active")
        for c in MONEY:
            df[c] = to_num(df[c]) if c in df else float("nan")
        df["fri_hours"] = to_hours(df["fri_hours"]) if "fri_hours" in df else float("nan")
        present = {c for c in ["fri_paid", "eosi_booked"] if c in m.values()}
        for c in ["basic", "allow", "fri_hours"] + list(present):
            df[c] = df[c].fillna(0.0)
        df["gross"] = df["gross"].fillna(df["basic"] + df["allow"] + df["fri_paid"].fillna(0))
        df["net"] = df["net"].fillna(df["gross"])
        df = df[(df["emp_id"] != "") & ~df["emp_id"].str.lower().str.contains(r"^(?:grand\s*)?(?:sub-?\s*)?total", regex=True)]
        df = df[~df["name"].str.lower().str.fullmatch(r"(?:grand\s*|sub-?\s*)?totals?")]
    for c in ["hire_date", "term_date"]:
        df[c] = to_dt(df[c]) if c in df else pd.NaT
    df["term_date"] = df["term_date"].where(~(df["term_date"] < df["hire_date"]))
    return df.reset_index(drop=True)


# ======================= File ingestion (Excel, CSV, JSON, PDF, images) =======================
def text_to_df(text):
    return rows_to_df([[c.strip() for c in re.split(r"\t|\s{2,}|\s*\|\s*|;", ln.strip()) if c.strip()]
                       for ln in text.splitlines() if ln.strip()])


def rows_to_df(rows):
    rows = [r for r in rows if len(r) >= 3]
    if not rows:
        raise ValueError("No tabular data could be recognised in the document.")
    hi = max(range(min(20, len(rows))), key=lambda i: header_score(rows[i]))
    hdr = rows[hi]
    body = [r for r in rows[hi + 1:] if len(r) == len(hdr)]
    if not body:
        raise ValueError("A header row was found but no aligned data rows; please supply Excel/CSV.")
    return pd.DataFrame(body, columns=hdr)


# ---------- OCR: Windows built-in engine (no install) → Tesseract fallback ----------
DIGIT_FIX = str.maketrans({"O": "0", "o": "0", "D": "0", "Q": "0", "I": "1", "l": "1", "|": "1", "i": "1", "Z": "2",
                           "S": "5", "s": "5", "B": "8", "e": "0", "g": "9"})


def ocr_fix(cell):
    c = cell.strip().replace("—", "-").replace("–", "-")
    squashed = c.replace(" ", "")
    if sum(ch.isdigit() for ch in squashed) >= 3 and re.fullmatch(r"[A-Za-z0-9.,\-/|]+", squashed):
        c = squashed
    m = re.fullmatch(r"(KW)(\w{2})([A-Z]{4})(\w{20,24})", c.upper())
    if m:
        return m[1] + m[2].translate(DIGIT_FIX) + m[3] + m[4].translate(DIGIT_FIX)
    m = re.fullmatch(r"([A-Z]{1,3}?)([0-9OoIl|DQSZ]{3,})", c)
    if m and (any(ch.isdigit() for ch in m[2]) or len(m[2]) >= 4):
        return m[1] + m[2].translate(DIGIT_FIX)
    if re.fullmatch(r"[0-9OoIl|DQSZBegi.,\-/]+", c) and any(ch.isdigit() for ch in c):
        fixed = c.translate(DIGIT_FIX)
        if sum(ch.isdigit() for ch in c) >= len(c) / 2 or re.fullmatch(r"-?\d[\d,]*(\.\d+)?|\d{1,4}[-/]\d{1,2}[-/]\d{1,4}", fixed):
            return fixed
    return c


def _winocr_words(img):
    import asyncio
    import winocr
    res = asyncio.run(winocr.recognize_pil(img, "en"))
    return [(w.bounding_rect.x, w.bounding_rect.y, w.bounding_rect.width, w.bounding_rect.height, w.text)
            for ln in res.lines for w in ln.words]


def _tesseract_words(img):
    import pytesseract
    exe = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
    if exe.exists():
        pytesseract.pytesseract.tesseract_cmd = str(exe)
    d = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT, config="--psm 6")
    return [(d["left"][i], d["top"][i], d["width"][i], d["height"][i], t) for i, t in enumerate(d["text"]) if t.strip()]


def ocr_rows(img):
    from PIL import Image, ImageOps
    img = ImageOps.exif_transpose(img).convert("RGB")
    scale = 2 if max(img.size) < 3000 else 1
    img = ImageOps.autocontrast(ImageOps.grayscale(img)).resize((img.width * scale, img.height * scale), Image.LANCZOS).convert("RGB")
    words, errors = None, []
    for engine in ([_winocr_words] if sys.platform == "win32" else []) + [_tesseract_words]:
        try:
            words = engine(img)
            break
        except Exception as e:
            errors.append(f"{engine.__name__.strip('_').split('_')[0]}: {type(e).__name__}")
    if words is None:
        raise RuntimeError("No OCR engine is available to read images. On Windows 10/11 the built-in engine is used via the "
                           "'winocr' package (auto-installed on first run; restart the app). Otherwise install Tesseract OCR. "
                           f"Details: {'; '.join(errors)}")
    if not words:
        raise ValueError("No text was recognised in the image. Use a sharper scan (300 dpi) or load Excel/CSV.")
    h = sorted(w[3] for w in words)[len(words) // 2]
    words.sort(key=lambda w: w[1] + w[3] / 2)
    lines, cur = [], []
    for w in words:
        if cur and abs((w[1] + w[3] / 2) - (cur[-1][1] + cur[-1][3] / 2)) > h * 0.6:
            lines.append(cur)
            cur = []
        cur.append(w)
    lines.append(cur)
    rows = []
    for ln in lines:
        cells, last = [], None
        for x, y, wd, ht, t in sorted(ln, key=lambda w: w[0]):
            if last is not None and x - last < h * 0.9:
                cells[-1] += " " + t
            else:
                cells.append(t)
            last = x + wd
        rows.append([ocr_fix(c) for c in cells])
    return rows


def load_any(path):
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"File not found: {p}")
    ext = p.suffix.lower()
    if ext in (".xlsx", ".xlsm", ".xls", ".ods"):
        try:
            sheets = pd.read_excel(p, sheet_name=None, header=0)
        except ImportError as e:
            raise RuntimeError(f"Excel reader missing ({e}). Install xlrd for .xls files.")
        return max(sheets.values(), key=lambda d: (header_score(d.columns) >= 3, len(d)))
    if ext in (".csv", ".txt", ".tsv"):
        return pd.read_csv(p, sep=None, engine="python", dtype=str, encoding_errors="replace")
    if ext == ".json":
        return pd.read_json(p, dtype=False)
    if ext == ".pdf":
        try:
            import pdfplumber
        except ImportError:
            raise RuntimeError("PDF support needs 'pdfplumber' (pip install pdfplumber).")
        frames, text = [], []
        with pdfplumber.open(p) as pdf:
            for page in pdf.pages:
                for t in page.extract_tables() or []:
                    if t and len(t) > 1:
                        frames.append(pd.DataFrame(t[1:], columns=[str(c) for c in t[0]]))
                text.append(page.extract_text() or "")
        if frames:
            base = max(frames, key=lambda d: header_score(d.columns))
            same = []
            for f in frames:
                if list(f.columns) == list(base.columns):
                    same.append(f)
                elif f.shape[1] == base.shape[1]:
                    same.append(pd.DataFrame([list(f.columns)] + f.values.tolist(), columns=base.columns))
            return pd.concat(same, ignore_index=True)
        if not "".join(text).strip():
            with pdfplumber.open(p) as pdf:
                rows = [row for page in pdf.pages for row in ocr_rows(page.to_image(resolution=200).original)]
            return rows_to_df(rows)
        return text_to_df("\n".join(text))
    if ext in (".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"):
        try:
            from PIL import Image
        except ImportError:
            raise RuntimeError("Image OCR needs 'Pillow' (pip install Pillow).")
        with Image.open(p) as im:
            return rows_to_df(ocr_rows(im))
    raise ValueError(f"Unsupported file type '{ext}'. Use Excel, CSV, JSON, PDF, or JPEG/PNG.")


def merge_hr(pay, hr):
    real = lambda d: (d["emp_id"] != "").any() and not d["emp_id"].str.startswith("ROW").all()
    key = "emp_id" if real(hr) and real(pay) else "civil_id"
    k = lambda s: s.astype(str).str.upper().str.lstrip("0")
    hr = hr[hr[key] != ""].assign(_k=lambda d: k(d[key])).sort_values("hire_date", na_position="first")
    hr = hr.drop_duplicates("_k", keep="last").set_index("_k")
    pay = pay.copy()
    pk = k(pay[key])
    pay["in_hr"] = pk.isin(hr.index)
    rate = pay["in_hr"].mean() if len(pay) else 0
    if rate < 0.5:
        raise ValueError(f"Only {rate:.0%} of payroll rows matched the HR master on '{key}'. Check that both files share "
                         "the same Employee ID or Civil ID format before auditing (results would be unreliable).")
    for c in ["status", "term_date", "hire_date", "approved", "dept"]:
        if c in hr.columns and hr[c].replace("", pd.NA).notna().any():
            mapped = pk.map(hr[c].replace("", pd.NA))
            pay[c] = mapped.where(mapped.notna(), pay[c])
    return pay


# ======================= Agent 1: Privacy / PII anonymization (100% local) =======================
class PrivacyAgent:
    IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{10,30}\b")
    CID_RE = re.compile(r"\b\d{12}\b")

    def __init__(self):
        self.salt = secrets.token_hex(16)
        self.vault, self.fp = {}, {}

    def hash_cid(self, cid):
        return hashlib.sha256((self.salt + cid).encode()).hexdigest() if cid else "MISSING"

    @staticmethod
    def mask_iban(iban):
        return f"{iban[:2]}********{iban[-4:]}" if len(iban) >= 8 else "MISSING"

    def anonymize(self, df):
        self.vault, self.fp, rows = {}, {}, []
        for i, r in df.iterrows():
            alias = f"EMP-{i + 1:04d}"
            self.vault[alias] = {"emp_id": r["emp_id"], "name": r["name"], "civil_id": r["civil_id"], "iban": r["iban"]}
            self.fp[alias] = hmac.new(self.salt.encode(), r["iban"].encode(), hashlib.sha256).hexdigest() if r["iban"] else ""
            row = {"alias": alias, "civil_hash": self.hash_cid(r["civil_id"]), "iban_masked": self.mask_iban(r["iban"]),
                   "iban_last4": r["iban"][-4:] if len(r["iban"]) >= 8 else ""}
            for c in ["dept", "status", "hire_date", "term_date", "approved", "fri_hours", *MONEY]:
                row[c] = r.get(c)
            row["in_hr"] = bool(r.get("in_hr", True))
            rows.append(row)
        return pd.DataFrame(rows)

    def key_matches(self, vault, masked, aliases):
        cid = masked.set_index("alias")["civil_hash"].to_dict()
        for a in aliases:
            v = vault.get(a)
            if not v:
                return False
            if cid.get(a, "MISSING") != self.hash_cid(v.get("civil_id", "")):
                return False
            fp = hmac.new(self.salt.encode(), v.get("iban", "").encode(), hashlib.sha256).hexdigest() if v.get("iban") else ""
            if self.fp.get(a, "") != fp:
                return False
        return True

    def guard(self, text):
        hits = [f"IBAN-like string '{m[:4]}…'" for m in self.IBAN_RE.findall(text.upper())]
        hits += ["12-digit Civil ID-like number" for _ in self.CID_RE.findall(text)]
        low = text.lower()
        for a, v in self.vault.items():
            if len(v["name"]) >= 4 and v["name"].lower() in low:
                hits.append(f"real employee name ({a})")
            eid = v["emp_id"].lower()
            if len(eid) >= 3 and not eid.isdigit() and not eid.startswith("row") and re.search(rf"(?<![\w.,-]){re.escape(eid)}(?![\w.,])", low):
                hits.append(f"real employee ID ({a})")
        return sorted(set(hits))


# ======================= Offline re-identification key vault =======================
class KeyVault:
    @staticmethod
    def _fernet(pw, salt):
        kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=390_000)
        return Fernet(base64.urlsafe_b64encode(kdf.derive(pw.encode())))

    @classmethod
    def save(cls, path, vault, pw):
        salt = os.urandom(16)
        token = cls._fernet(pw, salt).encrypt(json.dumps(vault).encode())
        Path(path).write_text(json.dumps({"app": APP_NAME, "v": 1, "salt": base64.b64encode(salt).decode(),
                                          "created": datetime.now().isoformat(timespec="seconds"),
                                          "token": token.decode()}), encoding="utf-8")

    @classmethod
    def load(cls, path, pw):
        try:
            d = json.loads(Path(path).read_text(encoding="utf-8"))
            return json.loads(cls._fernet(pw, base64.b64decode(d["salt"])).decrypt(d["token"].encode()))
        except InvalidToken:
            raise ValueError("Wrong password or tampered key file.")
        except (KeyError, json.JSONDecodeError):
            raise ValueError("Not a valid offline key file (.hrkey).")


# ======================= Agent 2: Deterministic audit engine (Kuwait Labor Law, KWD) =======================
@dataclass
class Rules:
    period_end: date
    spike_pct: float = 10.0
    work_days: int = 26
    hours_per_day: int = 8
    rest_day_rate: float = 1.5
    eosi_tol: float = 1.0
    ot_tol: float = 0.010
    eosi_incl_allow: bool = True


EXC_COLS = ["Ref", "Alias", "Department", "Rule", "Severity", "Finding", "Expected (KWD)", "Actual (KWD)",
            "Variance (KWD)", "Reference"]
TERMINATED = ("terminat", "resign", "inactive", "exit", "left", "dismiss", "separat", "deceased")


def eosi_required(basic, years, work_days=26):
    daily = basic / work_days
    req = min(years, 5) * 15 * daily + max(years - 5, 0) * basic
    return min(req, 18 * basic)


class AuditAgent:
    def run(self, m, fp, rules):
        out, pe = [], pd.Timestamp(rules.period_end)
        ps = pe.replace(day=1)

        def add(r, rule, sev, finding, exp, act, var, ref):
            out.append([None, r["alias"], r["dept"], rule, sev, finding, kwd(exp), kwd(act), kwd(var), ref])

        for _, r in m.iterrows():
            st, net = str(r["status"]).lower(), r["net"] or 0
            # Rule 1: Ghost employee
            if net > 0:
                why = None
                if not r["in_hr"]:
                    why = "Paid in payroll register but not found in HR master records"
                elif any(t in st for t in TERMINATED) and (pd.isna(r["term_date"]) or r["term_date"] < ps):
                    why = f"HR status '{r['status']}'" + (f", terminated {r['term_date']:%d-%b-%Y}" if pd.notna(r["term_date"]) else "") + " but salary still paid"
                elif pd.notna(r["term_date"]) and r["term_date"] < ps:
                    why = f"Termination date {r['term_date']:%d-%b-%Y} precedes payroll period"
                if why:
                    add(r, "Ghost Employee", "High", why, 0, net, net, "Payroll control: pay only active HR-validated staff")
            # Rule 3: Unapproved salary spike
            pg, g = r["prev_gross"], r["gross"]
            if pd.notna(pg) and pg > 0 and pd.notna(g):
                pct = (g - pg) / pg * 100
                if pct > rules.spike_pct and not is_yes(r["approved"]):
                    add(r, "Unapproved Salary Spike", "High" if pct > 25 else "Medium",
                        f"Gross up {pct:.1f}% vs prior month (threshold {rules.spike_pct:.1f}%) with no approval on file",
                        pg, g, g - pg, "Delegation of authority: salary changes require documented approval")
            # Rule 4: Friday rest-day overtime 1.5x (Art. 67)
            hrs = r["fri_hours"] or 0
            if hrs > 0 and r["basic"] > 0 and pd.notna(r["fri_paid"]):
                hourly = r["basic"] / rules.work_days / rules.hours_per_day
                exp = kwd(hrs * hourly * rules.rest_day_rate)
                if (r["fri_paid"] or 0) < exp - rules.ot_tol:
                    add(r, "Friday OT Underpayment", "Medium",
                        f"{hrs:g} Friday hrs × hourly {hourly:.3f} × {rules.rest_day_rate}x = {exp:,.3f}; paid {r['fri_paid']:,.3f}",
                        exp, r["fri_paid"], exp - r["fri_paid"],
                        "Kuwait Labour Law 6/2010 Art. 67: rest-day work paid +50% (1.5x) plus compensatory day off")
            # Rule 5: EOSI accrual gap (Art. 51)
            rem = r["basic"] + (r["allow"] if rules.eosi_incl_allow else 0)
            if r["basic"] > 0 and pd.notna(r["eosi_booked"]):
                if pd.isna(r["hire_date"]):
                    add(r, "EOSI Data Gap", "Low", "Hire date missing – EOSI liability cannot be verified", None, r["eosi_booked"], None,
                        "Kuwait Labour Law 6/2010 Art. 51")
                else:
                    end = min(pe, r["term_date"]) if pd.notna(r["term_date"]) else pe
                    yrs = max((end - r["hire_date"]).days, 0) / 365.25
                    req = kwd(eosi_required(rem, yrs, rules.work_days))
                    gap = req - r["eosi_booked"]
                    if gap > rules.eosi_tol:
                        add(r, "EOSI Accrual Gap", "High" if gap > rem else "Medium",
                            f"{yrs:.2f} yrs service: required {req:,.3f} vs booked {r['eosi_booked']:,.3f}",
                            req, r["eosi_booked"], gap,
                            "Kuwait Labour Law 6/2010 Art. 51: 15 days/yr (first 5 yrs), 1 month/yr thereafter, cap 18 months")
        # Rule 2: Duplicate bank IBAN (last-4 match, confirmed with local fingerprint)
        mm = m[m["iban_last4"] != ""]
        for last4, grp in mm.groupby("iban_last4"):
            if len(grp) < 2:
                continue
            fps = {a: fp.get(a, "") for a in grp["alias"]}
            for _, r in grp.iterrows():
                peers = [a for a in grp["alias"] if a != r["alias"]]
                conf = [a for a in peers if fps[a] and fps[a] == fps[r["alias"]]]
                if conf:
                    first = min([r["alias"]] + conf) == r["alias"]
                    add(r, "Duplicate Bank IBAN", "High", f"IBAN ****{last4} shared with {', '.join(conf)} (CONFIRMED same account)",
                        None, r["net"], None if first else r["net"], "Fraud control: one salary account per employee")
                else:
                    add(r, "Duplicate Bank IBAN", "Low", f"IBAN ****{last4} last-4 also used by {', '.join(peers)} (possible collision – verify)",
                        None, r["net"], None, "Fraud control: one salary account per employee")
        df = pd.DataFrame(out, columns=EXC_COLS)
        order = {"High": 0, "Medium": 1, "Low": 2}
        df = df.sort_values(["Severity", "Rule", "Alias"], key=lambda s: s.map(order) if s.name == "Severity" else s).reset_index(drop=True)
        df["Ref"] = [f"AQ-{i + 1:03d}" for i in range(len(df))]
        return df


# ======================= AI credentials (key field, env, `ant` profile, DPAPI-encrypted local store) =======================
class NoCredentials(RuntimeError):
    pass


KEY_FILE = LOG_DIR / "api_key.dpapi"


def has_credentials(api_key=""):
    return bool(api_key or os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
                or os.environ.get("ANTHROPIC_PROFILE") or (Path.home() / ".config" / "anthropic").exists())


def _dpapi(data, protect):
    import ctypes
    import ctypes.wintypes as wt

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(data, len(data))
    inp, out = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), BLOB()
    fn = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    if not fn(ctypes.byref(inp), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("Windows DPAPI call failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def save_api_key(key):
    if sys.platform != "win32":
        raise RuntimeError("Encrypted key storage is available on Windows only; set ANTHROPIC_API_KEY instead.")
    KEY_FILE.write_bytes(_dpapi(key.encode(), True))


def load_api_key():
    try:
        return _dpapi(KEY_FILE.read_bytes(), False).decode() if sys.platform == "win32" and KEY_FILE.exists() else ""
    except Exception as e:
        log.warning("Stored API key unreadable: %s", e)
        return ""


def forget_api_key():
    KEY_FILE.unlink(missing_ok=True)


NO_KEY_MSG = ("No Anthropic API key was found.\n\nTo use Claude drafting, do one of the following:\n"
              "  • Paste your API key (starts with 'sk-ant-') into the key box on this tab, or\n"
              "  • Set the ANTHROPIC_API_KEY environment variable, or\n"
              "  • Sign in once with the Anthropic CLI:  ant auth login\n\n"
              "Keys are created at console.anthropic.com → API Keys.")


# ======================= Agent 3: AI query drafting (anonymized data only) =======================
SYSTEM_PROMPT = (
    "You are a Chief Internal Auditor (CIA, CPA) with 20 years of payroll and labour-law audit experience in Kuwait. "
    "Draft FORMAL AUDIT QUERIES addressed to HR and Finance, in the professional register of a Big-4 internal audit report.\n"
    "Rules:\n"
    "1. Use only the anonymized aliases given (e.g. EMP-0005); never attempt to identify individuals.\n"
    "2. Amounts are Kuwaiti Dinars with exactly 3 decimals (KWD 1,234.567). Do not change any figure supplied.\n"
    "3. Cite ONLY the laws, standards and policies in the REFERENCE LIBRARY below, with the article/paragraph exactly as "
    "written there. Never invent an article number, resolution number or regulation.\n"
    "4. For each exception produce, under the heading 'AUDIT QUERY <Ref> | RATING | RESPONSE DUE <date>': To/Cc, "
    "Subject, 1. Observation (Condition), 2. Criteria (laws & policy), 3. Risk and Potential Impact (Effect), "
    "4. Possible Root Causes (Cause), 5. Information and Evidence Requested (lettered list), 6. Recommended Action.\n"
    "5. Be specific: restate the computation, quantify exposure (including annualised impact where relevant), and state "
    "whether payment should be held before payroll release.\n"
    "6. Finish with an EXECUTIVE SUMMARY (overall assessment: Satisfactory / Needs Improvement / Unsatisfactory; "
    "total KWD under query; release recommendation) and sign off as 'Internal Audit'.\n"
    "Plain text only, no markdown tables.")


class DraftingAgent:
    @staticmethod
    def build_prompt(exc, rules, masked=None):
        F = R.build_findings(exc, None if masked is None else masked.assign(dept=""), rules)
        rows = [{"ref": f["ref"], "alias": f["alias"], "test": f["rule"], "rating": f["severity"],
                 "response_due": f"{f['due']:%d %b %Y}", "condition": f["condition"],
                 "expected_kwd": R.k3(f["expected"]) or None, "actual_kwd": R.k3(f["actual"]) or None,
                 "variance_kwd": R.k3(f["variance"]) or None, "applicable_criteria": [c[0] for c in f["criteria"]],
                 "evidence_hint": f["evidence"]} for f in F]
        lib = "\n".join(f"- {a}: {b}" for a, b in R.CITES.values())
        return (f"{SYSTEM_PROMPT}\n\nREFERENCE LIBRARY (cite only these):\n{lib}\n\n"
                f"Payroll period ended {rules.period_end:%d %B %Y}. {len(rows)} anonymized exceptions from the "
                f"deterministic rule engine follow (JSON):\n\n" + json.dumps(rows, indent=1, default=str))

    @staticmethod
    def offline(exc, rules, officer="Internal Audit", masked=None, org=""):
        F = R.build_findings(exc, masked, rules)
        return R.queries_text(F, dict(period_end=rules.period_end, prepared_by=officer, org=org, issued=date.today()))

    @staticmethod
    def claude(prompt, api_key, model):
        try:
            import anthropic
        except ImportError:
            raise RuntimeError("The 'anthropic' package is not installed. Use offline drafting or pip install anthropic.")
        if not has_credentials(api_key):
            raise NoCredentials(NO_KEY_MSG)
        client = anthropic.Anthropic(api_key=api_key, timeout=180) if api_key else anthropic.Anthropic(timeout=180)
        kw = dict(model=model, max_tokens=16000, messages=[{"role": "user", "content": prompt}])
        try:
            try:
                r = client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                                                output_config={"effort": "medium"}, **kw)
            except anthropic.BadRequestError:
                r = client.messages.create(**kw)
            except TypeError as e:
                if "authentication" in str(e).lower():
                    raise
                r = client.messages.create(**kw)
        except anthropic.AuthenticationError:
            raise NoCredentials("The Anthropic API key was rejected (invalid, revoked or mistyped).\n\n"
                                "Check the key in console.anthropic.com → API Keys and paste it again.")
        except anthropic.PermissionDeniedError:
            raise RuntimeError("API key lacks permission for this model.")
        except anthropic.NotFoundError:
            raise RuntimeError(f"Model '{model}' not found.")
        except anthropic.RateLimitError:
            raise RuntimeError("Rate limited by the API. Try again shortly or use offline drafting.")
        except anthropic.APIConnectionError:
            raise RuntimeError("No connection to the AI service. Use offline drafting (works without internet).")
        except anthropic.APIStatusError as e:
            raise RuntimeError(f"AI service error {e.status_code}: {e.message}")
        except TypeError as e:
            if "authentication" in str(e).lower():
                raise NoCredentials(NO_KEY_MSG)
            raise RuntimeError(f"Unexpected AI client error: {e}")
        if r.stop_reason == "refusal":
            raise RuntimeError("The model declined this request. Use offline drafting.")
        text = "".join(getattr(b, "text", "") for b in r.content if getattr(b, "type", "") == "text").strip()
        if not text:
            raise RuntimeError("Empty response from the AI service.")
        return text


# ======================= Agent 4: Workpaper export =======================
class ExportAgent:
    @staticmethod
    def export(path, masked, exc, queries, signoff, meta):
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
        hdr_fill, hdr_font = PatternFill("solid", fgColor="4F46E5"), Font(bold=True, color="FFFFFF")
        sev_fill = {"High": "FEE2E2", "Medium": "FEF3C7", "Low": "E0F2FE"}
        thin = Border(*(Side(style="thin", color="E5E7EB"),) * 4)

        def txt(cell, v):
            cell.value = v
            if isinstance(v, str) and v[:1] in "=+-@":
                cell.data_type = "s"
            return cell
        disp = masked.drop(columns=["iban_last4", "in_hr"], errors="ignore").rename(columns=DISPLAY)
        for c in ["Hire Date", "Termination Date"]:
            disp[c] = pd.to_datetime(disp[c]).dt.strftime("%d-%b-%Y").fillna("")
        with pd.ExcelWriter(path, engine="openpyxl") as xw:
            disp.to_excel(xw, sheet_name="1_Masked_Payroll", index=False)
            exc.to_excel(xw, sheet_name="2_Audit_Exceptions", index=False)
            wb = xw.book
            for ws in (wb["1_Masked_Payroll"], wb["2_Audit_Exceptions"]):
                for row in ws.iter_rows(min_row=2):
                    for c in row:
                        if isinstance(c.value, str) and c.value[:1] in "=+-@":
                            c.data_type = "s"
                ws.freeze_panes = "B2"
                for j, cell in enumerate(ws[1], 1):
                    cell.fill, cell.font = hdr_fill, hdr_font
                    cell.alignment = Alignment(wrap_text=True, vertical="center")
                    money = "KWD" in str(cell.value)
                    width = 14
                    for row in ws.iter_rows(min_row=2, min_col=j, max_col=j):
                        c = row[0]
                        c.border = thin
                        if money:
                            c.number_format = "#,##0.000"
                        width = max(width, min(len(str(c.value or "")) + 2, 60))
                    ws.column_dimensions[get_column_letter(j)].width = width
                ws.auto_filter.ref = ws.dimensions
            ws = wb["2_Audit_Exceptions"]
            for row in ws.iter_rows(min_row=2):
                f = sev_fill.get(row[4].value)
                if f:
                    for c in row:
                        c.fill = PatternFill("solid", fgColor=f)
                row[5].alignment = Alignment(wrap_text=True, vertical="top")
            ws = wb.create_sheet("3_AI_Queries_SignOff")
            ws["A1"] = f"{APP_NAME} — Audit Queries & Human Sign-Off"
            ws["A1"].font = Font(bold=True, size=14, color="4F46E5")
            r = 3
            for k, v in meta.items():
                ws.cell(r, 1, k).font = Font(bold=True)
                txt(ws.cell(r, 2), str(v))
                r += 1
            r += 1
            ws.cell(r, 1, "HUMAN-IN-THE-LOOP SIGN-OFF").font = Font(bold=True, size=12, color="0EA5A4")
            r += 1
            for j, h in enumerate(signoff.columns, 1):
                c = ws.cell(r, j, h)
                c.fill, c.font = hdr_fill, hdr_font
            for vals in signoff.itertuples(index=False):
                r += 1
                for j, v in enumerate(vals, 1):
                    txt(ws.cell(r, j), v).border = thin
            r += 2
            ws.cell(r, 1, "AI-DRAFTED AUDIT QUERIES (anonymized)").font = Font(bold=True, size=12, color="0EA5A4")
            for line in (queries or "(No queries drafted)").splitlines():
                r += 1
                txt(ws.cell(r, 1), line)
            for col, w in zip("ABCDEF", (28, 18, 26, 12, 18, 50)):
                ws.column_dimensions[col].width = w


# ======================= Demo data (fictional) =======================
FIRST = ["Ahmad", "Fatima", "Yousef", "Noura", "Khalid", "Mariam", "Faisal", "Huda", "Omar", "Sara", "Bader", "Dana",
         "Hamad", "Lulwa", "Saad", "Reem", "Nasser", "Aisha", "Talal", "Shaikha", "Jassim", "Hessa", "Mishal", "Ghadeer"]
LAST = ["Al-Sabah", "Al-Mutairi", "Al-Enezi", "Al-Rashidi", "Al-Ajmi", "Al-Kandari", "Al-Hajri", "Al-Shammari",
        "Al-Azmi", "Al-Otaibi", "Al-Dosari", "Al-Fadhli"]


def demo_data(period_end, n=24, seed=7):
    rnd = random.Random(seed)
    pe = pd.Timestamp(period_end)
    pay, hr = [], []
    for i in range(n):
        basic = float(rnd.choice([650, 780, 900, 1100, 1250, 1500, 1800, 2200]))
        allow = float(rnd.choice([75, 100, 150, 250]))
        hire = pe - pd.Timedelta(days=rnd.randint(200, 4500))
        yrs = (pe - hire).days / 365.25
        iban = "KW" + str(rnd.randint(10, 99)) + rnd.choice(["NBOK", "CBKU", "GULB", "BBYN"]) + "".join(str(rnd.randint(0, 9)) for _ in range(22))
        fri_h = float(rnd.choice([0, 0, 0, 4, 8]))
        fri_p = round(fri_h * basic / 26 / 8 * 1.5, 3)
        gross = basic + allow + fri_p
        rec = {"Employee ID": f"E{1001 + i}", "Employee Name": f"{FIRST[i % 24]} {LAST[(i * 5) % 12]}",
               "Civil ID": str(2_8000_0000_000 + rnd.randint(10_000_000, 99_999_999) * 10 + i % 10)[:12],
               "IBAN": iban, "Department": rnd.choice(["Finance", "Operations", "Sales", "IT", "HR", "Logistics"]),
               "Status": "Active", "Hire Date": hire.strftime("%Y-%m-%d"), "Basic Salary": basic, "Allowances": allow,
               "Previous Gross": round(gross, 3), "Gross Pay": round(gross, 3), "Salary Change Approved": "N/A",
               "Friday OT Hours": fri_h, "Friday OT Paid": fri_p,
               "EOSI Accrued": round(eosi_required(basic + allow, yrs), 3), "Net Pay": round(gross, 3)}
        pay.append(rec)
        hr.append({"Employee ID": rec["Employee ID"], "Employee Name": rec["Employee Name"], "Civil ID": rec["Civil ID"],
                   "Status": "Active", "Hire Date": rec["Hire Date"], "Termination Date": "", "Salary Change Approved": ""})
    # Seeded anomalies
    hr[4].update({"Status": "Terminated", "Termination Date": (pe - pd.Timedelta(days=75)).strftime("%Y-%m-%d")})
    pay[9]["IBAN"] = pay[2]["IBAN"]
    p = pay[13]
    p.update({"Previous Gross": 1200.0, "Basic Salary": 1500.0, "Allowances": 150.0, "Friday OT Hours": 0.0,
              "Friday OT Paid": 0.0, "Gross Pay": 1650.0, "Net Pay": 1650.0, "Salary Change Approved": "N"})
    p["EOSI Accrued"] = round(eosi_required(1650, (pe - pd.Timestamp(p["Hire Date"])).days / 365.25), 3)
    p = pay[17]
    p.update({"Basic Salary": 780.0, "Allowances": 100.0, "Friday OT Hours": 8.0, "Friday OT Paid": 30.0})
    p["Gross Pay"] = p["Net Pay"] = p["Previous Gross"] = 910.0
    p["EOSI Accrued"] = round(eosi_required(880, (pe - pd.Timestamp(p["Hire Date"])).days / 365.25), 3)
    p = pay[21]
    hire = pe - pd.Timedelta(days=int(9 * 365.25))
    p.update({"Hire Date": hire.strftime("%Y-%m-%d"), "Basic Salary": 1500.0, "Allowances": 150.0, "Friday OT Hours": 0.0,
              "Friday OT Paid": 0.0, "Gross Pay": 1650.0, "Net Pay": 1650.0, "Previous Gross": 1650.0, "EOSI Accrued": 6000.0})
    hr[21]["Hire Date"] = p["Hire Date"]
    return pd.DataFrame(pay), pd.DataFrame(hr)


# ======================= UI: theme =======================
QSS = """
* { font-family: 'Segoe UI'; font-size: 10pt; color: #1F2937; }
QMainWindow, QWidget#root, QWidget#page, QStackedWidget { background: #F4F6FB; }
QFrame#sidebar { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #111936, stop:1 #1E1B4B); }
QLabel#brand { color: white; font-size: 13.5pt; font-weight: 700; }
QLabel#brandSub { color: #A5B4FC; font-size: 8.5pt; }
QLabel#navHead { color: #818CF8; font-size: 8pt; font-weight: 700; letter-spacing: 1px; }
QPushButton#nav { background: transparent; color: #C7D2FE; text-align: left; padding: 10px 14px; border-radius: 10px;
  font-weight: 600; border: none; }
QPushButton#nav:hover { background: rgba(255,255,255,0.08); color: white; }
QPushButton#nav:checked { background: #4F46E5; color: white; }
QLabel#shield { background: rgba(14,165,164,0.16); color: #5EEAD4; border: 1px solid rgba(94,234,212,0.35);
  border-radius: 10px; padding: 9px 10px; font-weight: 700; font-size: 8.5pt; }
QLabel#sideNote { color: #8B93C9; font-size: 8pt; }
QProgressBar { background: rgba(255,255,255,0.10); border: none; border-radius: 4px; height: 8px; }
QProgressBar::chunk { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #0EA5A4, stop:1 #22D3EE); border-radius: 4px; }
QLabel#pageTitle { font-size: 18pt; font-weight: 700; color: #111936; }
QLabel#pageSub { color: #6B7280; font-size: 10pt; }
QLabel#ctxChip { background: white; border: 1px solid #E0E4EE; border-radius: 14px; padding: 6px 12px; color: #374151; font-weight: 600; }
QFrame#card { background: white; border: 1px solid #E6E9F2; border-radius: 14px; }
QLabel#cardTitle { color: #111936; font-size: 11pt; font-weight: 700; }
QLabel#kpi { font-size: 20pt; font-weight: 700; }
QLabel#kpiTitle { color: #6B7280; font-size: 8.5pt; font-weight: 600; }
QLabel#note { color: #6B7280; }
QLabel#chip { background: #EEF2FF; color: #3730A3; border-radius: 11px; padding: 5px 11px; font-weight: 600; }
QLabel#warn { background: #FFF7ED; color: #9A3412; border: 1px solid #FED7AA; border-radius: 8px; padding: 7px 10px; font-weight: 600; }
QPushButton { background: #4F46E5; color: white; border: none; border-radius: 8px; padding: 9px 16px; font-weight: 600; }
QPushButton:hover { background: #4338CA; }
QPushButton:pressed { background: #3730A3; }
QPushButton:disabled { background: #C7D2FE; color: #EEF2FF; }
QPushButton[kind="teal"] { background: #0D9488; } QPushButton[kind="teal"]:hover { background: #0F766E; }
QPushButton[kind="coral"] { background: #EA580C; } QPushButton[kind="coral"]:hover { background: #C2410C; }
QPushButton[kind="navy"] { background: #1E1B4B; } QPushButton[kind="navy"]:hover { background: #111936; }
QPushButton[kind="word"] { background: #2B579A; } QPushButton[kind="word"]:hover { background: #1E3F73; }
QPushButton[kind="excel"] { background: #217346; } QPushButton[kind="excel"]:hover { background: #185C37; }
QPushButton[kind="ghost"] { background: #EEF2FF; color: #4338CA; } QPushButton[kind="ghost"]:hover { background: #E0E7FF; }
QTableWidget { background: white; gridline-color: #EEF1F7; border: none; selection-background-color: #E0E7FF;
  selection-color: #111936; alternate-background-color: #FAFBFE; }
QHeaderView::section { background: #F1F3FA; color: #374151; padding: 7px 6px; border: none; border-bottom: 1px solid #E0E4EE;
  font-weight: 700; font-size: 9pt; }
QLineEdit, QComboBox, QDateEdit, QSpinBox, QDoubleSpinBox { background: white; border: 1px solid #D5DAE6; border-radius: 7px;
  padding: 6px 8px; min-height: 18px; }
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus { border: 1px solid #4F46E5; }
QPlainTextEdit, QTextEdit, QTextBrowser { background: white; border: 1px solid #E0E4EE; border-radius: 10px; padding: 8px; }
QPlainTextEdit { font-family: 'Consolas'; font-size: 9pt; color: #374151; }
QCheckBox { color: #374151; }
QSplitter::handle { background: transparent; width: 10px; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #CBD2E1; border-radius: 4px; min-height: 30px; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: #CBD2E1; border-radius: 4px; min-width: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QStatusBar { background: white; color: #4B5563; border-top: 1px solid #E6E9F2; }
QToolTip { background: #111936; color: white; border: none; padding: 6px; }
"""
SEV_BG = {"High": "#FEE2E2", "Medium": "#FEF3C7", "Low": "#E0F2FE"}
STEPS = [("Load Data", "fa5s.folder-open", "Load the payroll register and HR master, and set audit parameters"),
         ("Anonymize", "fa5s.user-shield", "Strip names, hash Civil IDs and mask IBANs — 100% on this PC"),
         ("Audit Engine", "fa5s.balance-scale", "Five deterministic Kuwait Labour Law and fraud tests in KWD"),
         ("Query Drafting", "fa5s.pen-nib", "Expert audit queries citing law — offline templates or Claude AI"),
         ("Sign-Off", "fa5s.clipboard-check", "Authorized HR officer reviews each exception and decides"),
         ("Reports & Export", "fa5s.file-contract", "Word draft and final reports, and the Excel workpaper")]


def icon(name, color="#FFFFFF"):
    try:
        import qtawesome as qta
        return qta.icon(name, color=color)
    except Exception:
        return QIcon()


def shadow(w, blur=22, alpha=26):
    e = QGraphicsDropShadowEffect(w)
    e.setBlurRadius(blur)
    e.setOffset(0, 3)
    e.setColor(QColor(17, 25, 54, alpha))
    w.setGraphicsEffect(e)
    return w


def safe(fn):
    @functools.wraps(fn)
    def w(self, *a):
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            return fn(self)
        except Exception as e:
            log.error("%s failed: %s\n%s", fn.__name__, e, traceback.format_exc())
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, APP_NAME, f"{fn.__name__.replace('_', ' ').strip().title()} failed:\n\n{e}")
            self.status(f"Error: {e}")
        finally:
            while QApplication.overrideCursor():
                QApplication.restoreOverrideCursor()
    return w


def btn(text, slot, kind=None, tip="", ico=None):
    b = QPushButton(text)
    if kind:
        b.setProperty("kind", kind)
    if ico:
        b.setIcon(icon(ico, "#4338CA" if kind == "ghost" else "#FFFFFF"))
    b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(slot)
    return b


def card(title=None, ico=None, color="#4F46E5"):
    f = shadow(QFrame(objectName="card"))
    v = QVBoxLayout(f)
    v.setContentsMargins(18, 14, 18, 16)
    v.setSpacing(10)
    if title:
        h = QHBoxLayout()
        h.setSpacing(8)
        if ico:
            i = QLabel()
            i.setPixmap(icon(ico, color).pixmap(18, 18))
            h.addWidget(i)
        h.addWidget(QLabel(title, objectName="cardTitle"))
        h.addStretch()
        v.addLayout(h)
    return f, v


def fill_table(t, df, sev_col=None, max_rows=5000):
    t.clear()
    t.setRowCount(0)
    if df is None or df.empty:
        t.setColumnCount(0)
        return
    df = df.head(max_rows)
    t.setColumnCount(len(df.columns))
    t.setHorizontalHeaderLabels([str(c) for c in df.columns])
    t.setRowCount(len(df))
    for i, row in enumerate(df.itertuples(index=False)):
        bg = QColor(SEV_BG[row[sev_col]]) if sev_col is not None and row[sev_col] in SEV_BG else None
        for j, v in enumerate(row):
            col = str(df.columns[j])
            if isinstance(v, pd.Timestamp):
                s = v.strftime("%d-%b-%Y")
            elif v is None or (isinstance(v, float) and pd.isna(v)) or v is pd.NaT:
                s = ""
            elif isinstance(v, float) and ("KWD" in col or col in MONEY):
                s = fmt_kwd(v)
            else:
                s = str(v)
            it = QTableWidgetItem(s)
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if bg:
                it.setBackground(bg)
            t.setItem(i, j, it)
    t.resizeColumnsToContents()
    for j in range(t.columnCount()):
        t.setColumnWidth(j, min(t.columnWidth(j) + 12, 420))


def make_table():
    t = QTableWidget()
    t.setAlternatingRowColors(True)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setDefaultSectionSize(30)
    t.setShowGrid(False)
    t.horizontalHeader().setHighlightSections(False)
    return t


ORPHANS = []


class AIWorker(QThread):
    done = pyqtSignal(str)
    failed = pyqtSignal(str, bool)

    def __init__(self, prompt, key, model):
        super().__init__()
        self.args = (prompt, key, model)

    def run(self):
        try:
            self.done.emit(DraftingAgent.claude(*self.args))
        except Exception as e:
            log.error("AI drafting failed: %s", type(e).__name__)
            self.failed.emit(str(e), isinstance(e, NoCredentials))


# ======================= UI: main window =======================
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(icon("fa5s.shield-alt", "#4F46E5"))
        self.resize(1480, 900)
        self.privacy, self.auditor = PrivacyAgent(), AuditAgent()
        self.raw = self.hr = self.pay = self.masked = self.exc = None
        self.queries, self.key_saved, self.revealed, self.released, self.worker = "", False, None, None, None
        self.ai_used, self.signed_on, self.run_id, self.key_path, self.key_lbls = False, "", 0, "", []
        root = QWidget(objectName="root")
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self._sidebar())
        main = QVBoxLayout()
        main.setContentsMargins(26, 20, 26, 12)
        main.setSpacing(14)
        main.addLayout(self._page_header())
        self.pages = QStackedWidget()
        for build in (self._tab_load, self._tab_anon, self._tab_audit, self._tab_ai, self._tab_sign, self._tab_reports):
            p = QWidget(objectName="page")
            v = QVBoxLayout(p)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(14)
            build(v)
            self.pages.addWidget(p)
        main.addWidget(self.pages, 1)
        lay.addLayout(main, 1)
        self.setCentralWidget(root)
        self.set_step(0)
        self._key_info()
        self.go(0)
        self.status("Ready — 100% local processing. Load a payroll register or click 'Load Demo Data'.")

    # ---------- layout builders ----------
    def _sidebar(self):
        f = QFrame(objectName="sidebar")
        f.setFixedWidth(258)
        v = QVBoxLayout(f)
        v.setContentsMargins(16, 22, 16, 16)
        v.setSpacing(6)
        h = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(icon("fa5s.shield-alt", "#818CF8").pixmap(30, 30))
        h.addWidget(logo)
        t = QVBoxLayout()
        t.setSpacing(0)
        t.addWidget(QLabel("HR & Payroll", objectName="brand"))
        t.addWidget(QLabel("Audit Copilot", objectName="brandSub"))
        h.addLayout(t)
        h.addStretch()
        v.addLayout(h)
        v.addSpacing(18)
        v.addWidget(QLabel("AUDIT WORKFLOW", objectName="navHead"))
        v.addSpacing(4)
        self.nav = []
        for i, (name, ico, _) in enumerate(STEPS):
            b = QPushButton(f"  {i + 1}.  {name.replace('&', '&&')}", objectName="nav")
            b.setCheckable(True)
            b.setIcon(icon(ico, "#C7D2FE"))
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(functools.partial(self.go, i))
            self.nav.append(b)
            v.addWidget(b)
        v.addStretch()
        self.progress_lbl = QLabel("", objectName="sideNote")
        v.addWidget(self.progress_lbl)
        self.progress = QProgressBar(textVisible=False, maximum=len(STEPS))
        self.progress.setFixedHeight(8)
        v.addWidget(self.progress)
        v.addSpacing(12)
        s = QLabel("ZERO PII LEAVES THIS PC", objectName="shield")
        s.setAlignment(Qt.AlignCenter)
        v.addWidget(s)
        n = QLabel("Kuwait Labour Law No. 6/2010 · KWD 0.000\nOffline-capable · Human-in-the-loop", objectName="sideNote")
        n.setAlignment(Qt.AlignCenter)
        v.addWidget(n)
        return f

    def _page_header(self):
        h = QHBoxLayout()
        t = QVBoxLayout()
        t.setSpacing(2)
        self.page_title = QLabel("", objectName="pageTitle")
        self.page_sub = QLabel("", objectName="pageSub")
        t.addWidget(self.page_title)
        t.addWidget(self.page_sub)
        h.addLayout(t, 1)
        self.ctx_chip = QLabel("No data loaded", objectName="ctxChip")
        h.addWidget(self.ctx_chip, 0, Qt.AlignVCenter)
        return h

    def go(self, i):
        self.pages.setCurrentIndex(i)
        for j, b in enumerate(self.nav):
            b.setChecked(j == i)
        self.page_title.setText(STEPS[i][0])
        self.page_sub.setText(STEPS[i][2])

    def set_step(self, done_upto):
        self.done_upto = done_upto
        for i, b in enumerate(self.nav):
            name, ico, _ = STEPS[i]
            ok = i < done_upto
            b.setText(f"  {i + 1}.  {name.replace('&', '&&')}")
            b.setIcon(icon("fa5s.check-circle" if ok else ico, "#5EEAD4" if ok else "#C7D2FE"))
        self.progress.setValue(min(done_upto, len(STEPS)))
        self.progress_lbl.setText(f"Progress · {min(done_upto, len(STEPS))} of {len(STEPS)} steps complete")
        self._ctx_chip()

    def _ctx_chip(self):
        if self.pay is None:
            return self.ctx_chip.setText("No data loaded")
        parts = [f"{self.period.date().toString('MMM yyyy')}", f"{len(self.pay)} employees"]
        if self.exc is not None:
            parts.append(f"{len(self.exc)} exceptions")
        if self.released:
            parts.append("Released ✓")
        self.ctx_chip.setText("   ·   ".join(parts))

    def _tab_load(self, v):
        top = QHBoxLayout()
        top.setSpacing(14)
        g, gl = card("Source files", "fa5s.database")
        gl.addWidget(QLabel("Excel · CSV · JSON · PDF · JPEG/PNG scans (OCR) — read locally, never uploaded.", objectName="note"))
        r1 = QGridLayout()
        r1.setSpacing(8)
        r1.addWidget(btn("Load Payroll Register", self.load_payroll, ico="fa5s.folder-open"), 0, 0)
        r1.addWidget(btn("Load HR Master (optional)", self.load_hr, "teal", "Authoritative HR status / termination / approvals",
                         "fa5s.users"), 0, 1)
        r1.addWidget(btn("Load Demo Data", self.load_demo, "coral", "Fictional 24-employee dataset with seeded anomalies",
                         "fa5s.magic"), 1, 0)
        r1.addWidget(btn("Save Demo Templates", self.save_demo, "ghost", "", "fa5s.save"), 1, 1)
        gl.addLayout(r1)
        self.load_info = QLabel("No data loaded.", objectName="note")
        self.load_info.setWordWrap(True)
        gl.addWidget(self.load_info)
        gl.addStretch()
        top.addWidget(g, 5)
        s, sl = card("Engagement & audit parameters", "fa5s.cogs")
        fl = QFormLayout()
        fl.setHorizontalSpacing(14)
        fl.setVerticalSpacing(8)
        self.org = QLineEdit(placeholderText="e.g. Al-Noor Trading Co. W.L.L.")
        self.preparer = QLineEdit(placeholderText="Auditor name & title")
        self.period = QDateEdit(calendarPopup=True)
        self.period.setDisplayFormat("dd-MMM-yyyy")
        today = date.today()
        self.period.setDate(QDate(month_end(today.replace(day=1) - timedelta(days=1))))
        self.period.dateChanged.connect(lambda *_: self._ctx_chip())
        self.spike = QDoubleSpinBox(suffix=" %", decimals=1, minimum=0, maximum=500, value=10.0)
        self.wdays = QSpinBox(minimum=20, maximum=31, value=26)
        self.eosi_tol = QDoubleSpinBox(prefix="KWD ", decimals=3, minimum=0, maximum=10000, value=1.0)
        self.eosi_basis = QComboBox()
        self.eosi_basis.addItems(["Basic + fixed allowances (Art. 55 wage)", "Basic salary only"])
        for lbl, wdg in (("Organization", self.org), ("Prepared by", self.preparer), ("Payroll period end", self.period),
                         ("Salary spike threshold", self.spike), ("Working days / month", self.wdays),
                         ("EOSI tolerance", self.eosi_tol), ("EOSI basis", self.eosi_basis)):
            fl.addRow(lbl, wdg)
        sl.addLayout(fl)
        top.addWidget(s, 4)
        v.addLayout(top)
        c, cl = card("Raw data preview", "fa5s.eye")
        cl.addWidget(QLabel("⚠  Contains personal data — displayed on this PC only. Nothing is transmitted.", objectName="warn"))
        self.raw_table = make_table()
        cl.addWidget(self.raw_table, 1)
        v.addWidget(c, 1)

    def _tab_anon(self, v):
        c, cl = card("Local anonymization", "fa5s.user-shield", "#0D9488")
        h = QHBoxLayout()
        h.addWidget(btn("Run Local Anonymization", self.run_anon, ico="fa5s.user-shield"))
        h.addWidget(btn("Save Offline Re-ID Key…", self.save_key, "navy", "Encrypted alias→identity map for authorized HR officers",
                        "fa5s.key"))
        h.addStretch()
        cl.addLayout(h)
        chips = QHBoxLayout()
        for t in ("Names → aliases (EMP-0001)", "Civil ID → salted SHA-256", "IBAN → KW********1234",
                  "Duplicate IBANs still detectable"):
            chips.addWidget(QLabel(t, objectName="chip"))
        chips.addStretch()
        cl.addLayout(chips)
        kl = QLabel("")
        self.key_lbls.append(kl)
        cl.addWidget(kl)
        self.anon_info = QLabel("")
        self.anon_info.setStyleSheet("color:#047857; font-weight:600;")
        self.anon_info.setWordWrap(True)
        cl.addWidget(self.anon_info)
        v.addWidget(c)
        t, tl = card("Masked dataset — what the audit engine and AI can see", "fa5s.fingerprint")
        self.masked_table = make_table()
        tl.addWidget(self.masked_table, 1)
        v.addWidget(t, 1)

    def _kpi(self, title, color, ico):
        f = shadow(QFrame(objectName="card"))
        h = QHBoxLayout(f)
        h.setContentsMargins(16, 14, 16, 14)
        b = QLabel()
        b.setFixedSize(42, 42)
        b.setAlignment(Qt.AlignCenter)
        b.setPixmap(icon(ico, color).pixmap(20, 20))
        q = QColor(color)
        b.setStyleSheet(f"background: rgba({q.red()},{q.green()},{q.blue()},0.12); border-radius: 21px;")
        h.addWidget(b)
        l = QVBoxLayout()
        l.setSpacing(0)
        val = QLabel("—", objectName="kpi")
        val.setStyleSheet(f"color:{color};")
        l.addWidget(QLabel(title.upper(), objectName="kpiTitle"))
        l.addWidget(val)
        h.addLayout(l, 1)
        return f, val

    def _tab_audit(self, v):
        h = QHBoxLayout()
        h.addWidget(btn("Run Deterministic Audit Rules", self.run_audit, ico="fa5s.cogs"))
        self.rule_info = QLabel("Ghost employees · Duplicate IBANs · Unapproved salary spikes · Rest-day OT (Art. 67) · "
                                "EOSI accrual (Art. 51)", objectName="note")
        self.rule_info.setWordWrap(True)
        h.addWidget(self.rule_info, 1)
        v.addLayout(h)
        g = QGridLayout()
        g.setSpacing(14)
        self.kpis = {}
        for i, (k, t, c, ico) in enumerate([("emp", "Employees audited", "#4F46E5", "fa5s.users"),
                                            ("exc", "Exceptions", "#EA580C", "fa5s.exclamation-triangle"),
                                            ("high", "High severity", "#DC2626", "fa5s.gavel"),
                                            ("risk", "KWD at risk", "#0D9488", "fa5s.coins"),
                                            ("rules", "Rules triggered", "#7C3AED", "fa5s.layer-group")]):
            f, self.kpis[k] = self._kpi(t, c, ico)
            g.addWidget(f, 0, i)
        v.addLayout(g)
        c, cl = card("Exceptions register (anonymized)", "fa5s.list-ol")
        self.exc_table = make_table()
        cl.addWidget(self.exc_table, 1)
        v.addWidget(c, 1)

    def _tab_ai(self, v):
        g, gl = card("AI assistant — only anonymized exception rows are ever sent", "fa5s.robot", "#EA580C")
        r = QHBoxLayout()
        self.api_key = QLineEdit(placeholderText="Anthropic API key (blank = use environment / `ant auth login`)")
        self.api_key.setEchoMode(QLineEdit.Password)
        self.model = QComboBox()
        self.model.addItems(["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"])
        self.api_key.setText(load_api_key())
        self.remember = QCheckBox("Remember key (encrypted for this Windows user)")
        self.remember.setChecked(bool(self.api_key.text()))
        self.remember.setEnabled(sys.platform == "win32")
        r.addWidget(self.api_key, 3)
        r.addWidget(self.model, 1)
        r.addWidget(self.remember)
        r.addWidget(btn("Forget key", self.forget_key, "ghost", "", "fa5s.trash-alt"))
        gl.addLayout(r)
        self.key_lbl = QLabel("")
        gl.addWidget(self.key_lbl)
        self.api_key.textChanged.connect(self._key_status)
        self._key_status()
        v.addWidget(g)
        h = QHBoxLayout()
        h.addWidget(btn("Build Anonymized Prompt", self.build_prompt, "ghost", "", "fa5s.file-alt"))
        h.addWidget(btn("Copy Prompt", self.copy_prompt, "ghost", "Paste into your approved AI assistant", "fa5s.copy"))
        h.addWidget(btn("Draft Offline (Expert Templates)", self.draft_offline, "teal",
                        "Formal 5C audit queries citing Kuwait law — no internet needed", "fa5s.file-signature"))
        self.ai_btn = btn("Draft with Claude AI", self.draft_ai, "coral", "", "fa5s.robot")
        h.addWidget(self.ai_btn)
        h.addStretch()
        h.addWidget(btn("Export Draft Report (Word)", self.export_draft_docx, "word", "Detailed draft audit report for "
                        "management response", "fa5s.file-word"))
        v.addLayout(h)
        self.guard_lbl = QLabel("PII guard: waiting for prompt")
        self.guard_lbl.setStyleSheet("font-weight:600; color:#6B7280;")
        v.addWidget(self.guard_lbl)
        idc, idl = card("Real identities — local only, never sent to AI or exported", "fa5s.user-secret", "#1E1B4B")
        r = QHBoxLayout()
        r.addWidget(btn("Unlock Offline Key", self.unlock_key, "navy", "Reveal identities on this screen only", "fa5s.lock-open"))
        r.addWidget(btn("Re-lock", self.relock, "ghost", "", "fa5s.lock"))
        self.id_state = QLabel("🔒 Locked. Unlock with the offline key and password to see who each alias is.", objectName="note")
        r.addWidget(self.id_state, 1)
        kl = QLabel("")
        self.key_lbls.append(kl)
        r.addWidget(kl)
        idl.addLayout(r)
        self.id_table = make_table()
        self.id_table.setColumnCount(6)
        self.id_table.setHorizontalHeaderLabels(["Ref", "Alias", "Rule", "Real name", "Employee ID", "IBAN"])
        self.id_table.setMaximumHeight(150)
        self.id_table.horizontalHeader().setStretchLastSection(True)
        idl.addWidget(self.id_table)
        v.addWidget(idc)
        split = QSplitter(Qt.Horizontal)
        a, al = card("Outbound prompt (anonymized)", "fa5s.shield-alt", "#0D9488")
        self.prompt_edit = QPlainTextEdit(readOnly=True)
        al.addWidget(self.prompt_edit)
        b, bl = card("Formal HR & Finance audit queries (editable)", "fa5s.pen-nib")
        self.query_edit = QTextEdit()
        self.query_edit.setAcceptRichText(False)
        self.query_edit.setFont(QFont("Consolas", 9))
        bl.addWidget(self.query_edit)
        split.addWidget(a)
        split.addWidget(b)
        split.setSizes([420, 780])
        v.addWidget(split, 1)

    def _tab_sign(self, v):
        c, cl = card("Authorized HR officer", "fa5s.user-secret", "#1E1B4B")
        h = QHBoxLayout()
        self.officer = QLineEdit(placeholderText="Full name & title of the authorized HR officer")
        h.addWidget(self.officer, 2)
        h.addWidget(btn("Unlock Offline Key", self.unlock_key, "navy", "Reveal identities on this screen only", "fa5s.lock-open"))
        h.addWidget(btn("Re-lock", self.relock, "ghost", "", "fa5s.lock"))
        h.addWidget(btn("Approve Payroll Release", self.approve_release, "teal", "", "fa5s.check-circle"))
        cl.addLayout(h)
        kl = QLabel("")
        self.key_lbls.append(kl)
        cl.addWidget(kl)
        self.sign_info = QLabel("Record a decision for every exception. Identities are revealed on screen only and never exported.",
                                objectName="note")
        self.sign_info.setWordWrap(True)
        cl.addWidget(self.sign_info)
        v.addWidget(c)
        t, tl = card("Exception decisions", "fa5s.gavel")
        self.sign_table = make_table()
        tl.addWidget(self.sign_table, 1)
        v.addWidget(t, 1)

    def _action_card(self, title, desc, ico, color, button):
        c, cl = card(title, ico, color)
        d = QLabel(desc, objectName="note")
        d.setWordWrap(True)
        cl.addWidget(d)
        cl.addStretch()
        cl.addWidget(button)
        return c

    def _tab_reports(self, v):
        h = QHBoxLayout()
        h.setSpacing(14)
        h.addWidget(self._action_card(
            "Draft audit report", "Executive summary, scope, methodology, regulatory framework and a detailed finding for "
            "each exception (condition, criteria, cause, effect, recommendation, evidence) with blank management-response "
            "tables.", "fa5s.file-word", "#2B579A",
            btn("Export Draft Report (Word)", self.export_draft_docx, "word", "", "fa5s.file-word")), 1)
        h.addWidget(self._action_card(
            "Final audit report + workpaper", "Issued after sign-off: adds every HR decision, the payroll-release status, "
            "payments on hold, outstanding actions and the overall conclusion — saved together with the 3-tab Excel "
            "workpaper.", "fa5s.file-contract", "#1E1B4B",
            btn("Export Final Report (Word + Excel)", self.export_final, "navy", "", "fa5s.file-contract")), 1)
        h.addWidget(self._action_card(
            "Excel workpaper only", "Masked payroll, exceptions register and audit queries with the human sign-off log "
            "(three tabs).", "fa5s.file-excel", "#217346",
            btn("Export Excel Workpaper", self.export_wp, "excel", "", "fa5s.file-excel")), 1)
        v.addLayout(h)
        c, cl = card("Report preview", "fa5s.eye")
        r = QHBoxLayout()
        r.addWidget(btn("Preview Draft", self.preview_draft, "ghost", "", "fa5s.file-alt"))
        r.addWidget(btn("Preview Final", self.preview_final, "ghost", "", "fa5s.file-contract"))
        r.addStretch()
        cl.addLayout(r)
        self.preview = QTextBrowser()
        self.preview.setOpenExternalLinks(False)
        self.preview.setHtml("<p style='color:#6B7280'>Run the audit to preview the report.</p>")
        cl.addWidget(self.preview, 1)
        v.addWidget(c, 1)

    def status(self, msg):
        self.statusBar().showMessage(msg)

    def rules(self):
        return Rules(period_end=self.period.date().toPyDate(), spike_pct=self.spike.value(), work_days=self.wdays.value(),
                     eosi_tol=self.eosi_tol.value(), eosi_incl_allow=self.eosi_basis.currentIndex() == 0)

    # ---------- Step 1: load ----------
    def _pick(self, title):
        f, _ = QFileDialog.getOpenFileName(self, title, "", "Supported (*.xlsx *.xlsm *.xls *.ods *.csv *.txt *.tsv *.json "
                                           "*.pdf *.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp);;All files (*)")
        return f

    def _set_payroll(self, raw, src):
        pay = standardize(raw, payroll=True)
        if pay.empty:
            raise ValueError("No employee rows recognised after column mapping.")
        self.raw, self.pay = raw, pay
        self.masked = self.exc = None
        self.key_saved, self.key_path, self.revealed = False, "", None
        self.id_table.setRowCount(0)
        self._key_info()
        self.run_id += 1
        self._refresh_load(src)

    def _refresh_load(self, src=""):
        mapped = [c for c in CANON if c in self.pay.columns and (self.pay[c].astype(str).str.strip() != "").any()]
        self.load_info.setText(f"✔ Payroll: {len(self.pay)} employees from {src or 'source'}  •  "
                               f"HR master: {'%d records' % len(self.hr) if self.hr is not None else 'not loaded'}\n"
                               f"Mapped fields: {', '.join(mapped)}")
        fill_table(self.raw_table, self.raw.head(200))
        self.set_step(1)
        self.status(f"Loaded {len(self.pay)} payroll rows. Next: Local Anonymization.")

    @safe
    def load_payroll(self):
        f = self._pick("Open payroll register")
        if f:
            self.hr = None
            self._set_payroll(load_any(f), Path(f).name)

    @safe
    def load_hr(self):
        if self.pay is None:
            raise ValueError("Load the payroll register first.")
        f = self._pick("Open HR master")
        if f:
            self.hr = standardize(load_any(f), payroll=False)
            self._refresh_load("payroll file")

    @safe
    def load_demo(self):
        pay, hr = demo_data(self.period.date().toPyDate())
        self._set_payroll(pay, "built-in demo (fictional)")
        self.hr = standardize(hr, payroll=False)
        self._refresh_load("built-in demo (fictional)")

    @safe
    def save_demo(self):
        d = QFileDialog.getExistingDirectory(self, "Choose folder for demo templates")
        if d:
            pay, hr = demo_data(self.period.date().toPyDate())
            pay.to_excel(Path(d) / "Payroll_Register_DEMO.xlsx", index=False)
            hr.to_excel(Path(d) / "HR_Master_DEMO.xlsx", index=False)
            QMessageBox.information(self, APP_NAME, f"Saved Payroll_Register_DEMO.xlsx and HR_Master_DEMO.xlsx to:\n{d}")

    # ---------- Step 2: anonymize ----------
    @safe
    def run_anon(self):
        if self.pay is None:
            raise ValueError("Load payroll data first (Step 1).")
        src = merge_hr(self.pay, self.hr) if self.hr is not None else self.pay.assign(in_hr=True)
        self.privacy = PrivacyAgent()
        self.masked = self.privacy.anonymize(src)
        self.exc, self.key_saved, self.revealed = None, False, None
        self.id_table.setRowCount(0)
        self.run_id += 1
        disp = self.masked.drop(columns=["iban_last4", "in_hr"]).rename(columns=DISPLAY)
        fill_table(self.masked_table, disp)
        leaks = self.privacy.guard(disp.to_csv(index=False))
        self.anon_info.setText(f"✔ {len(self.masked)} records anonymized locally • PII self-check: "
                               f"{'PASSED – no names, Civil IDs or full IBANs present' if not leaks else 'FAILED: ' + '; '.join(leaks)}")
        self.set_step(2)
        self.key_path = ""
        self._key_info()
        self.status("Anonymization complete. Save the offline key, then run the Audit Engine.")
        QApplication.restoreOverrideCursor()
        if QMessageBox.question(self, APP_NAME, "Anonymization complete.\n\nCreate the encrypted offline re-identification "
                                "key now? It is required later to reveal real identities (Query Drafting / Sign-Off).") == QMessageBox.Yes:
            self._save_key()

    @safe
    def save_key(self):
        self._save_key()

    def _save_key(self):
        if self.masked is None or not self.privacy.vault:
            raise ValueError("Run Local Anonymization first (Step 2) — the key is created from that run.")
        pw, ok = QInputDialog.getText(self, "Offline key password", "Set a strong password (min 8 chars):", QLineEdit.Password)
        if not ok:
            return
        if len(pw) < 8:
            raise ValueError("Password must be at least 8 characters.")
        pw2, ok = QInputDialog.getText(self, "Offline key password", "Confirm password:", QLineEdit.Password)
        if not ok or pw != pw2:
            raise ValueError("Passwords do not match.")
        f, _ = QFileDialog.getSaveFileName(self, "Save offline re-identification key",
                                           f"ReID_Key_{self.period.date().toString('yyyyMM')}.hrkey", "HR Key (*.hrkey)")
        if not f:
            return False
        if not f.lower().endswith(".hrkey"):
            f += ".hrkey"
        KeyVault.save(f, self.privacy.vault, pw)
        if KeyVault.load(f, pw) != self.privacy.vault:
            raise ValueError("The key file could not be verified after saving. Choose another folder and try again.")
        self.key_saved, self.key_path = True, f
        self._key_info()
        QMessageBox.information(self, APP_NAME, f"Encrypted offline key saved:\n{f}\n\n(AES/Fernet, PBKDF2-SHA256 390k.) "
                                "Use it with the password to reveal real identities on the Query Drafting or Sign-Off page. "
                                "Store it offline; only authorized HR officers should hold the password.")
        return True

    def _key_info(self):
        t = (f"🔑 Offline key saved: {Path(self.key_path).name}" if self.key_saved else
             "🔑 Offline key not saved yet — click 'Save Offline Re-ID Key…' (needed to reveal real identities later).")
        for l in self.key_lbls:
            l.setText(t)
            l.setStyleSheet(f"color:{'#047857' if self.key_saved else '#B45309'}; font-weight:600;")

    # ---------- Step 3: audit ----------
    @safe
    def run_audit(self):
        if self.masked is None:
            raise ValueError("Run local anonymization first (Step 2). The engine only sees masked data.")
        self.exc = self.auditor.run(self.masked, self.privacy.fp, self.rules())
        fill_table(self.exc_table, self.exc, sev_col=4)
        e = self.exc
        self.kpis["emp"].setText(str(len(self.masked)))
        self.kpis["exc"].setText(str(len(e)))
        self.kpis["high"].setText(str((e["Severity"] == "High").sum()))
        self.kpis["risk"].setText(fmt_kwd(e["Variance (KWD)"].fillna(0).sum()) or "0.000")
        self.kpis["rules"].setText(f"{e['Rule'].nunique()}")
        self.rule_info.setText("  •  ".join(f"{k}: {v}" for k, v in e["Rule"].value_counts().items()) or "✔ No exceptions found.")
        self._fill_sign()
        self.queries, self.released, self.ai_used, self.signed_on = "", None, False, ""
        self.run_id += 1
        self.sign_info.setText("Record a decision for every exception. Identities are revealed on screen only and never exported.")
        self.sign_info.setStyleSheet("")
        self.prompt_edit.clear()
        self.query_edit.clear()
        self.set_step(3)
        self.preview.setHtml(R.report_html(self.findings(), self._ctx()))
        self.status(f"Audit complete: {len(e)} exceptions. Next: AI Query Drafting.")

    # ---------- Step 4: AI drafting ----------
    def _need_exc(self):
        if self.exc is None:
            raise ValueError("Run the audit engine first (Step 3).")

    @safe
    def build_prompt(self):
        self._build_prompt()

    def _build_prompt(self):
        self._need_exc()
        if self.exc.empty:
            raise ValueError("No exceptions to send — nothing to draft.")
        p = DraftingAgent.build_prompt(self.exc, self.rules(), self.masked)
        self.prompt_edit.setPlainText(p)
        self._guard(p)

    def _signatories(self, text):
        for n in {self.preparer.text().strip(), self.officer.text().strip()}:
            if len(n) >= 3:
                text = re.sub(re.escape(n), " ", text, flags=re.I)
        return text

    def _guard(self, text):
        hits = self.privacy.guard(self._signatories(text))
        if hits:
            self.guard_lbl.setText("⛔ PII guard BLOCKED: " + "; ".join(hits))
            self.guard_lbl.setStyleSheet("font-weight:700; color:#DC2626;")
            raise ValueError("PII detected in outbound text: " + "; ".join(hits))
        self.guard_lbl.setText("✅ PII guard PASSED — prompt contains aliases, hashes and masked IBANs only")
        self.guard_lbl.setStyleSheet("font-weight:700; color:#047857;")

    @safe
    def copy_prompt(self):
        if not self.prompt_edit.toPlainText():
            self._build_prompt()
        txt = self.prompt_edit.toPlainText()
        if txt:
            self._guard(txt)
            QGuiApplication.clipboard().setText(txt)
            self.status("Anonymized prompt copied to clipboard.")

    @safe
    def draft_offline(self):
        self._need_exc()
        self.queries = DraftingAgent.offline(self.exc, self.rules(), self.preparer.text().strip() or "Internal Audit",
                                             self.masked, self.org.text().strip())
        self.query_edit.setPlainText(self.queries)
        self.ai_used = False
        self.set_step(4)
        self.status("Offline audit queries drafted (no network used).")

    def _key_status(self):
        k = self.api_key.text().strip()
        if k and not k.startswith("sk-ant-"):
            t, c = "⚠ This does not look like an Anthropic API key (expected to start with 'sk-ant-').", "#B45309"
        elif k:
            t, c = "🔑 API key entered — Claude drafting is available.", "#047857"
        elif has_credentials():
            t, c = "🔑 Using credentials from the environment / Anthropic CLI sign-in.", "#047857"
        else:
            t, c = "ℹ No API key set — enter one to use Claude, or use 'Draft Offline (Expert Templates)'.", "#6B7280"
        self.key_lbl.setText(t)
        self.key_lbl.setStyleSheet(f"color:{c}; font-weight:600;")

    @safe
    def forget_key(self):
        forget_api_key()
        self.api_key.clear()
        self.remember.setChecked(False)
        self.status("Stored API key removed from this PC.")

    def _offer_offline(self, msg):
        self.api_key.setFocus()
        if QMessageBox.question(self, APP_NAME, f"{msg}\n\nDraft the audit queries offline now instead?") == QMessageBox.Yes:
            self.draft_offline()

    @safe
    def draft_ai(self):
        self._build_prompt()
        p = self.prompt_edit.toPlainText()
        if self.worker and self.worker.isRunning():
            raise ValueError("An AI request is already running.")
        key = self.api_key.text().strip()
        if not has_credentials(key):
            QApplication.restoreOverrideCursor()
            self._offer_offline(NO_KEY_MSG)
            return
        if key and self.remember.isChecked():
            save_api_key(key)
        self.ai_btn.setEnabled(False)
        self.ai_btn.setText("⏳  Drafting…")
        self.worker = AIWorker(p, self.api_key.text().strip(), self.model.currentText())
        self.worker.run_id = self.run_id
        self.worker.done.connect(self._ai_done)
        self.worker.failed.connect(self._ai_failed)
        self.worker.start()
        self.status("Sending anonymized exceptions to Claude…")

    def _ai_reset(self):
        self.ai_btn.setEnabled(True)
        self.ai_btn.setText("Draft with Claude AI")

    def _ai_done(self, text):
        self._ai_reset()
        if getattr(self.sender(), "run_id", self.run_id) != self.run_id:
            self.status("Discarded an AI draft that belonged to an earlier audit run.")
            return
        self.queries = text
        self.ai_used = True
        self.query_edit.setPlainText(text)
        self.set_step(4)
        self.status("AI-drafted audit queries received.")

    def _ai_failed(self, err, cred=False):
        self._ai_reset()
        self.status("AI drafting failed: " + err.splitlines()[0])
        if cred:
            self._offer_offline(err)
        else:
            QMessageBox.warning(self, APP_NAME, f"AI drafting failed:\n\n{err}\n\nTip: 'Draft Offline' works without internet.")

    # ---------- Step 5: sign-off ----------
    def _fill_sign(self):
        t, e = self.sign_table, self.exc
        cols = ["Ref", "Alias", "Rule", "Severity", "Variance (KWD)", "Real Identity (local only)", "Decision", "Reviewer Comment"]
        t.clear()
        t.setColumnCount(len(cols))
        t.setHorizontalHeaderLabels(cols)
        t.setRowCount(len(e))
        for i, r in e.iterrows():
            vals = [r["Ref"], r["Alias"], r["Rule"], r["Severity"], fmt_kwd(r["Variance (KWD)"]), "🔒 locked"]
            for j, s in enumerate(vals):
                it = QTableWidgetItem(str(s))
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                it.setBackground(QColor(SEV_BG.get(r["Severity"], "#FFFFFF")))
                t.setItem(i, j, it)
            cb = QComboBox()
            cb.addItems(["Pending", "Cleared – valid", "Corrected – rerun", "Hold payment", "Escalate"])
            t.setCellWidget(i, 6, cb)
            t.setItem(i, 7, QTableWidgetItem(""))
        t.resizeColumnsToContents()
        t.horizontalHeader().setSectionResizeMode(7, QHeaderView.Stretch)
        self._reveal_names()

    def _reveal_names(self):
        for i in range(self.sign_table.rowCount()):
            a = self.sign_table.item(i, 1).text()
            v = (self.revealed or {}).get(a)
            self.sign_table.item(i, 5).setText(f"{v['name']} ({v['emp_id']}) • IBAN …{v['iban'][-4:]}" if v else "🔒 locked")
        self.sign_table.resizeColumnToContents(5)
        e = self.exc if self.exc is not None else pd.DataFrame(columns=["Ref", "Alias", "Rule"])
        t = self.id_table
        t.setRowCount(len(e))
        for i, (_, r) in enumerate(e.iterrows()):
            v = (self.revealed or {}).get(r["Alias"])
            for j, val in enumerate([r["Ref"], r["Alias"], r["Rule"], v["name"] if v else "🔒 locked", v["emp_id"] if v else "",
                                     f"…{v['iban'][-4:]}" if v and v.get("iban") else ""]):
                it = QTableWidgetItem(str(val))
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                t.setItem(i, j, it)
        t.resizeColumnsToContents()
        self.id_state.setText("🔓 Identities revealed on this screen only — never sent to AI or exported." if self.revealed
                              else "🔒 Locked. Unlock with the offline key and password to see who each alias is.")

    @safe
    def unlock_key(self):
        self._need_exc()
        if not self.key_saved:
            QApplication.restoreOverrideCursor()
            r = QMessageBox.question(self, APP_NAME, "No offline key has been saved for this anonymization run.\n\n"
                                     "Create it now? (Choose 'No' to open an existing key file.)",
                                     QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel)
            if r == QMessageBox.Cancel or (r == QMessageBox.Yes and not self._save_key()):
                return
        f, _ = QFileDialog.getOpenFileName(self, "Open offline key", self.key_path or "", "HR Key (*.hrkey);;All files (*)")
        if not f:
            return
        pw, ok = QInputDialog.getText(self, "Unlock offline key", "Key password:", QLineEdit.Password)
        if ok:
            vault = KeyVault.load(f, pw)
            if not self.privacy.key_matches(vault, self.masked, self.exc["Alias"]):
                raise ValueError("This key belongs to a different anonymization run. Each run creates a new key — "
                                 "use the key saved after the latest 'Run Local Anonymization'.")
            self.revealed = vault
            self._reveal_names()
            log.info("Offline key unlocked by officer '%s'", self.officer.text() or "unnamed")
            self.status("Identities revealed on screen only (not exported).")

    def relock(self):
        self.revealed = None
        if self.exc is not None:
            self._reveal_names()
        self.status("Identities locked.")

    def signoff_df(self):
        rows = []
        for i in range(self.sign_table.rowCount()):
            g = lambda j: self.sign_table.item(i, j).text() if self.sign_table.item(i, j) else ""
            rows.append([g(0), g(1), g(2), g(3), self.sign_table.cellWidget(i, 6).currentText(), g(7)])
        return pd.DataFrame(rows, columns=["Ref", "Alias", "Rule", "Severity", "Decision", "Reviewer Comment"])

    @safe
    def approve_release(self):
        self._need_exc()
        if not self.officer.text().strip():
            raise ValueError("Enter the authorized HR officer name first.")
        s = self.signoff_df()
        pend = (s["Decision"] == "Pending").sum()
        if pend:
            raise ValueError(f"{pend} exception(s) still Pending. Every exception needs a human decision.")
        bad = s[s["Decision"].isin(["Escalate", "Corrected – rerun"]) & (s["Severity"] == "High")]
        if len(bad):
            raise ValueError(f"{len(bad)} high-severity item(s) are escalated/awaiting rerun — release blocked.")
        held = (s["Decision"] == "Hold payment").sum()
        self.signed_on = f"{datetime.now():%d-%b-%Y}"
        self.released = f"APPROVED by {self.officer.text().strip()} on {datetime.now():%d-%b-%Y %H:%M}" + (f" with {held} payment(s) on hold" if held else "")
        self.sign_info.setText("✅ " + self.released)
        self.sign_info.setStyleSheet("color:#047857; font-weight:700;")
        self.set_step(5)
        self.preview.setHtml(R.report_html(self.findings(), self._ctx(), self._signoff_map()))
        log.info("Payroll release %s", self.released)

    def _meta(self):
        r = self.rules()
        return {"Application": APP_NAME, "Organization": self.org.text().strip() or "(not specified)",
                "Payroll period end": f"{r.period_end:%d-%b-%Y}", "Generated": f"{datetime.now():%d-%b-%Y %H:%M}",
                "Employees audited": len(self.masked), "Exceptions": len(self.exc),
                "KWD at risk": fmt_kwd(self.exc["Variance (KWD)"].fillna(0).sum()) or "0.000",
                "Parameters": f"Spike>{r.spike_pct}% | {r.work_days} days/month | Rest-day OT {r.rest_day_rate}x | EOSI tol KWD {r.eosi_tol:.3f} | "
                              f"EOSI basis: {'basic+allowances' if r.eosi_incl_allow else 'basic'}",
                "Prepared by": self.preparer.text().strip() or "Internal Audit",
                "Authorized HR officer": self.officer.text().strip() or "(not signed)",
                "Payroll release": self.released or "NOT APPROVED — pending human sign-off",
                "Privacy attestation": "Workpaper contains aliases, salted SHA-256 Civil ID hashes and last-4 IBANs only. "
                                       "Re-identification requires the offline encrypted key."}

    def _current_queries(self):
        q = self.query_edit.toPlainText().strip() or self.queries
        if not q:
            q = DraftingAgent.offline(self.exc, self.rules(), self.preparer.text().strip() or "Internal Audit", self.masked,
                                      self.org.text().strip())
            self.query_edit.setPlainText(q)
            self.ai_used = False
        self.queries = q
        return q

    def _write_wp(self, f):
        self._guard(self.queries + "\n" + self.signoff_df().to_csv(index=False) + "\n" + self.masked.to_csv(index=False))
        ExportAgent.export(f, self.masked, self.exc, self.queries, self.signoff_df(), self._meta())

    @safe
    def export_wp(self):
        self._need_exc()
        self._current_queries()
        if not self.key_saved and QMessageBox.question(self, APP_NAME, "The offline re-identification key has not been saved. "
                                                       "Without it aliases cannot be mapped back. Export anyway?") != QMessageBox.Yes:
            return
        f, _ = QFileDialog.getSaveFileName(self, "Export workpaper", f"Payroll_Audit_Workpaper_{self.period.date().toString('yyyyMM')}.xlsx",
                                           "Excel (*.xlsx)")
        if not f:
            return
        self._write_wp(f)
        self.set_step(6 if self.released else max(self.done_upto, 5))
        QMessageBox.information(self, APP_NAME, f"Workpaper exported:\n{f}")
        self.status(f"Exported {Path(f).name}")

    # ---------- Reports (Word) ----------
    def findings(self):
        self._need_exc()
        return R.build_findings(self.exc, self.masked, self.rules())

    def _ctx(self):
        r = self.rules()
        return dict(org=self.org.text().strip(), period_end=r.period_end, population=len(self.masked),
                    prepared_by=self.preparer.text().strip() or "Internal Audit", officer=self.officer.text().strip(),
                    released=self.released, signed_on=self.signed_on, rules=r, hr_loaded=self.hr is not None,
                    ai_used=self.ai_used, issued=date.today(), params={
                        "Payroll period end": f"{r.period_end:%d %B %Y}", "Salary spike threshold": f"{r.spike_pct:.1f}%",
                        "Working days per month (daily-rate divisor)": str(r.work_days), "Working hours per day": str(r.hours_per_day),
                        "Rest-day premium": f"{r.rest_day_rate:g}x (Art. 67)", "EOSI tolerance": f"KWD {r.eosi_tol:,.3f}",
                        "EOSI remuneration basis": "Basic + fixed allowances (Art. 55)" if r.eosi_incl_allow else "Basic salary only",
                        "HR master reconciliation": "Yes" if self.hr is not None else "No – payroll file only",
                        "Query drafting": "Claude AI on anonymized data, reviewed by Internal Audit" if self.ai_used else "Offline expert templates"})

    def _appendix(self, q):
        std = DraftingAgent.offline(self.exc, self.rules(), self.preparer.text().strip() or "Internal Audit", self.masked,
                                    self.org.text().strip())
        return q if self.ai_used or q.strip() != std.strip() else ""

    def _signoff_map(self):
        return {r["Ref"]: (r["Decision"], r["Reviewer Comment"]) for _, r in self.signoff_df().iterrows()}

    def _guard_docx(self, f):
        from docx import Document
        d = Document(f)
        text = "\n".join(p.text for p in d.paragraphs) + "\n" + "\n".join(
            c.text for t in d.tables for row in t.rows for c in row.cells)
        hits = self.privacy.guard(self._signatories(text))
        if hits:
            Path(f).unlink(missing_ok=True)
            raise ValueError("Report blocked — personal data detected: " + "; ".join(hits))

    def _save_docx(self, title, name):
        f, _ = QFileDialog.getSaveFileName(self, title, f"{name}_{self.period.date().toString('yyyyMM')}.docx", "Word document (*.docx)")
        if f and not f.lower().endswith(".docx"):
            f += ".docx"
        return f

    @safe
    def export_draft_docx(self):
        self._need_exc()
        q = self._current_queries()
        self._guard(q)
        f = self._save_docx("Save draft audit report (Word)", "Payroll_Audit_Draft_Report")
        if not f:
            return
        R.export_docx(f, self.findings(), self._ctx(), queries=self._appendix(q))
        self._guard_docx(f)
        self.set_step(max(self.done_upto, 4))
        QMessageBox.information(self, APP_NAME, f"Draft audit report saved:\n{f}")
        self.status(f"Draft report exported: {Path(f).name}")

    @safe
    def export_final(self):
        self._need_exc()
        if not self.officer.text().strip():
            raise ValueError("Enter the authorized HR officer name on the Sign-Off page first.")
        s = self.signoff_df()
        pend = (s["Decision"] == "Pending").sum()
        if pend:
            raise ValueError(f"{pend} exception(s) still Pending. Record a decision for every exception on the Sign-Off page "
                             "before issuing the final report.")
        if not self.released and QMessageBox.question(self, APP_NAME, "Payroll release has not been approved. Issue the final "
                                                      "report showing 'NOT APPROVED'?") != QMessageBox.Yes:
            return
        q = self._current_queries()
        f = self._save_docx("Save final audit report (Word)", "Payroll_Audit_Final_Report")
        if not f:
            return
        self._guard(q + "\n" + s.to_csv(index=False))
        R.export_docx(f, self.findings(), self._ctx(), signoff=self._signoff_map(), queries=self._appendix(q))
        self._guard_docx(f)
        xl = str(Path(f).with_name(Path(f).stem + "_Workpaper.xlsx"))
        self._write_wp(xl)
        self.set_step(6 if self.released else max(self.done_upto, 5))
        self.preview.setHtml(R.report_html(self.findings(), self._ctx(), self._signoff_map()))
        QMessageBox.information(self, APP_NAME, f"Final audit report and Excel workpaper saved:\n\n{f}\n{xl}")
        self.status(f"Final report exported: {Path(f).name} + {Path(xl).name}")

    @safe
    def preview_draft(self):
        self.preview.setHtml(R.report_html(self.findings(), self._ctx()))

    @safe
    def preview_final(self):
        self.preview.setHtml(R.report_html(self.findings(), self._ctx(), self._signoff_map()))

    def closeEvent(self, e):
        if self.worker and self.worker.isRunning() and not self.worker.wait(3000):
            if QMessageBox.question(self, APP_NAME, "An AI request is still running. Close anyway? The pending draft "
                                    "will be discarded.") != QMessageBox.Yes:
                return e.ignore()
            for sig in (self.worker.done, self.worker.failed):
                try:
                    sig.disconnect()
                except TypeError:
                    pass
            self.worker.finished.connect(self.worker.deleteLater)
            ORPHANS.append(self.worker)
            self.worker.setParent(None)
        e.accept()


# ======================= Entry point =======================
def excepthook(et, ev, tb):
    log.critical("Unhandled: %s", "".join(traceback.format_exception(et, ev, tb)))
    try:
        QMessageBox.critical(None, APP_NAME, f"Unexpected error:\n\n{ev}\n\nDetails logged to {LOG_DIR / 'app.log'}")
    except Exception:
        print(f"Unexpected error: {ev}", file=sys.stderr)


def main():
    sys.excepthook = excepthook
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    w = MainWindow()
    w.show()
    code = app.exec_()
    if any(t.isRunning() for t in ORPHANS):
        os._exit(code)
    sys.exit(code)


if __name__ == "__main__":
    main()
