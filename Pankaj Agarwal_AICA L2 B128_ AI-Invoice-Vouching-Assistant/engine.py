"""AI Invoice Vouching Assistant - the checking engine (no screens here).

AI is used for two jobs only, and both run on this computer (no API key, no internet):
  1. OCR  - a neural network (RapidOCR) reads scanned invoices
  2. Ledger review - a machine-learning text model suggests the ledger from the item description
Everything else (matching, GST arithmetic, duplicates, QR comparison) is fixed, explainable rules.
"""
import datetime as dt, re
from dataclasses import dataclass
from pathlib import Path
import numpy as np, pandas as pd
from rapidfuzz import fuzz
from gst_utils import gstin_is_valid, indian_format as money, normalise_invoice_no
from reader import IMAGES, Field, Invoice, read_invoice, to_date

HERE = Path(__file__).parent
REQUIRED = ["Voucher No", "Voucher Date", "Vendor Code", "Vendor Name", "Vendor GSTIN", "Invoice No", "Invoice Date",
            "Ledger", "Taxable Value", "CGST", "SGST", "IGST", "Total"]


@dataclass
class Settings:
    buyer_gstin: str = "27ZZZCZ0001Z1Z0"
    buyer_name: str = "Demo Manufacturing Private Limited"
    fy_start: dt.date = dt.date(2025, 4, 1)
    fy_end: dt.date = dt.date(2026, 3, 31)
    tolerance: float = 1.0            # rupees
    review_below: float = 0.80        # confidence below this goes to manual review
    sample_mode: bool = False
    pct_a: int = 100; pct_b: int = 50; pct_c: int = 25


# ------------------------------------------------------------------ ledger AI
class LedgerAI:
    """Learns from ledger_training.csv. Add your own rows there to teach it."""
    def __init__(self, csv_path=HERE / "ledger_training.csv"):
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline, make_union
        d = pd.read_csv(csv_path)
        self.model = make_pipeline(make_union(TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True),
                                              TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)),
                                   LogisticRegression(C=20, max_iter=2000, class_weight="balanced"))
        self.model.fit(d["Description"], d["Ledger"])

    def suggest(self, text):
        p = self.model.predict_proba([text])[0]
        return dict(zip(self.model.classes_, p))


# ------------------------------------------------------------------ register, sample, matching
def load_register(path):
    df = pd.read_excel(path, dtype={"Invoice No": str, "HSN/SAC": str})
    df.columns = [str(c).strip() for c in df.columns]
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing: raise ValueError("These columns are missing from the register: " + ", ".join(missing))
    df = df.dropna(subset=["Voucher No"]).reset_index(drop=True)
    for c in ("Voucher Date", "Invoice Date"): df[c] = pd.to_datetime(df[c], dayfirst=True).dt.date
    for c in ("Taxable Value", "CGST", "SGST", "IGST", "Total"): df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)
    for c in ("Vendor GSTIN", "Invoice No", "Vendor Name", "Ledger", "Vendor Code"): df[c] = df[c].fillna("").astype(str).str.strip()
    return df


def classify_and_sample(df, s):
    """A = first 70% of value, B = next 20%, C = last 10%. Picks at a regular interval inside each class."""
    d = df.sort_values("Total", ascending=False)
    before = (d["Total"].cumsum() - d["Total"]) / d["Total"].sum()
    cls = pd.Series(np.where(before < .70, "A", np.where(before < .90, "B", "C")), index=d.index)
    df["Class"] = cls; df["Selected"] = not s.sample_mode
    if s.sample_mode:
        for c, pct in (("A", s.pct_a), ("B", s.pct_b), ("C", s.pct_c)):
            idx = list(cls[cls == c].index); n = int(np.ceil(len(idx) * pct / 100))
            if n: df.loc[[idx[int(k * len(idx) / n)] for k in range(n)], "Selected"] = True
    return df


def match(df, invoices):
    """Scores every register entry against every invoice and pairs the best ones."""
    scores = []
    for i, r in df.iterrows():
        for j, v in enumerate(invoices):
            no, total, name, date = v.get("invoice_no"), v.get("total"), v.get("supplier"), v.get("date")
            sc = 0
            if no:
                if no == r["Invoice No"].upper(): sc += 50
                elif normalise_invoice_no(no) == normalise_invoice_no(r["Invoice No"]): sc += 45
                elif fuzz.ratio(no, r["Invoice No"].upper()) > 85: sc += 15
            if v.get("gstin") and v.get("gstin") == r["Vendor GSTIN"]: sc += 20
            if total is not None and abs(total - r["Total"]) <= 1: sc += 20
            if name: sc += fuzz.token_sort_ratio(name.upper(), r["Vendor Name"].upper()) / 10
            if date and date == r["Invoice Date"]: sc += 8
            if sc >= 50: scores.append((sc, -i, -j))
    pairs, used = {}, set()
    for sc, i, j in sorted(scores, reverse=True):
        if -i not in pairs and -j not in used: pairs[-i] = -j; used.add(-j)
    return pairs, [j for j in range(len(invoices)) if j not in used]


# ------------------------------------------------------------------ the checks
def run(register_path, invoice_folder, settings, progress=lambda pct, msg: None):
    df = classify_and_sample(load_register(register_path), settings)
    folder = Path(invoice_folder); files = sorted(p for p in folder.iterdir() if p.suffix.lower() == ".pdf" or p.suffix.lower() in IMAGES)
    if not files: raise ValueError("No PDF files or photos were found in the invoice folder.")
    key = folder.parent / "test_qr_public_key.pem"
    progress(1, "Training the ledger AI model..."); ai = LedgerAI()
    invoices = []
    for k, f in enumerate(files):
        progress(3 + int(90 * k / len(files)), f"Reading {f.name}  ({k + 1} of {len(files)})")
        invoices.append(read_invoice(f, settings, key))
    progress(94, "Matching and checking...")
    res = check(df, invoices, settings, ai)
    progress(100, "Done")
    return res


NAMES = {"invoice_no": "invoice number", "date": "date", "gstin": "supplier GSTIN", "taxable": "taxable value", "total": "total", "cgst": "CGST", "sgst": "SGST", "igst": "IGST", "description": "description"}
AMOUNTS = ("taxable", "cgst", "sgst", "igst", "total")


def show_value(name, v):
    return "nothing" if v is None else money(v) if name in AMOUNTS else f"{v:%d-%m-%Y}" if name == "date" else str(v)


def parse_value(name, text):
    """Turns what the auditor typed into the right kind of value. Raises ValueError with a clear message."""
    text = text.strip()
    if not text: raise ValueError("Please type the value printed on the invoice.")
    if name in AMOUNTS:
        try: v = float(re.sub(r"(?i)rs\.?|[₹,\s]", "", text))
        except ValueError: raise ValueError("Please type an amount, for example 14,242.60.")
        if not 0 <= v < 1e13: raise ValueError("Please type a positive amount.")
        return v
    if name == "date":
        v = to_date(text)
        if not v: raise ValueError("Please type the date as DD-MM-YYYY.")
        return v
    if name == "gstin":
        v = re.sub(r"\s", "", text.upper())
        if not re.fullmatch(r"[0-9A-Z]{15}", v): raise ValueError("A GSTIN has 15 letters and digits.")
        return v
    return text.upper() if name == "invoice_no" else text


def correct(res, file, name, value):
    """Replaces a misread value with what the auditor saw, then repeats the checks. The register and PDF are not changed."""
    inv = next(i for i in res["invoices"] if i.file == file); old = inv.fields.get(name) or Field()
    inv.corrections.setdefault(name, (old.value, old.confidence)); inv.fields[name] = Field(value, 1.0, old.box)
    nums = [inv.get(n) for n in AMOUNTS]
    if name in AMOUNTS and None not in nums and abs(sum(nums[:4]) - nums[4]) <= 1:      # the figures now add up
        for n in AMOUNTS: inv.fields[n].confidence = max(inv.fields[n].confidence, .90)
    new = check(res["register"], res["invoices"], res["settings"], res["ai"])
    before = {(e["Voucher No"], e["Exception"], e["Field"], e["File"]): e for e in res["exceptions"]}
    for e in new["exceptions"]:
        o = before.get((e["Voucher No"], e["Exception"], e["Field"], e["File"]))
        if not o: continue
        e["Auditor remarks"] = o["Auditor remarks"]
        if o["Reason"] == e["Reason"]: e["Decision"] = o["Decision"]                  # if the facts changed, decide again
    return new


def check(df, invoices, settings, ai):
    pairs, spare = match(df, invoices)
    ex = []

    def add(i, kind, risk, why, query, inv=None, fld=None, reg="", doc=""):
        ex.append({"No": len(ex) + 1, "Voucher No": df.at[i, "Voucher No"] if i is not None else "-",
                   "Vendor": df.at[i, "Vendor Name"] if i is not None else (inv.get("supplier") or "-"),
                   "Exception": kind, "Risk": risk, "Reason": why, "Register shows": reg, "Invoice shows": doc, "Suggested query": query,
                   "File": inv.file if inv else "", "Page": (inv.fields[fld].page + 1 if fld in inv.fields else 1) if inv else "", "Field": fld or "", "Decision": "Pending", "Auditor remarks": ""})

    def corrected(i, v):
        """Keeps a record of every correction, already marked as cleared."""
        for n, (was, conf) in v.corrections.items():
            now = v.get(n); same = was == now
            add(i, "Manual review", "Medium", f"{NAMES[n].capitalize()} {'confirmed' if same else 'corrected'} by the auditor: AI read {show_value(n, was)} ({conf:.0%} confidence)" + ("." if same else f", invoice shows {show_value(n, now)}."),
                "No action needed. Kept as a record.", v, n, "", show_value(n, now)); ex[-1]["Decision"] = "Cleared"

    for i, r in df.iterrows():
        if not r["Selected"]: continue
        if i not in pairs:
            add(i, "Missing invoice", "High", "No invoice in the folder matches this entry.", "Please provide the original invoice and proof of receipt.", reg=f"{r['Invoice No']}, {money(r['Total'])}")
            continue
        v = invoices[pairs[i]]; g = v.get("gstin"); tol = settings.tolerance
        unsure = {n for n, f in v.fields.items() if f.value is None or f.confidence < settings.review_below}
        if not g and not r["Vendor GSTIN"]: unsure.discard("gstin")        # unregistered supplier, nothing to compare
        ok = lambda *n: not unsure.intersection(n)
        need = [n for n in NAMES if n in unsure]
        if need: add(i, "Manual review", "Medium", "Could not read with confidence: " + ", ".join(NAMES[n] for n in need) + ".", "Look at the invoice and use Correct AI reading to type the printed value.", v, need[0],
                      {"invoice_no": r["Invoice No"], "gstin": r["Vendor GSTIN"], "total": money(r["Total"]), "taxable": money(r["Taxable Value"])}.get(need[0], ""), f"read by AI as {show_value(need[0], v.get(need[0]))}")
        corrected(i, v)
        # amounts
        diffs = [(lab, r[col], v.get(n), n) for n, col, lab in (("taxable", "Taxable Value", "Taxable"), ("cgst", "CGST", "CGST"), ("sgst", "SGST", "SGST"), ("igst", "IGST", "IGST"), ("total", "Total", "Total"))
                 if ok(n) and abs(r[col] - v.get(n)) > tol]
        if diffs:
            main = diffs[-1]
            add(i, "Amount mismatch", "High", f"{', '.join(d[0] for d in diffs)} differ. {main[0]} in the register is {money(abs(main[1] - main[2]))} {'higher' if main[1] > main[2] else 'lower'} than the invoice.",
                "Please explain the difference and provide the debit/credit note, if any.", v, main[3], "; ".join(f"{d[0]} {money(d[1])}" for d in diffs), "; ".join(f"{d[0]} {money(d[2])}" for d in diffs))
        if ok("date") and v.get("date") != r["Invoice Date"]:
            add(i, "Date mismatch", "Medium", "Invoice date differs from the register.", "Please confirm the correct invoice date.", v, "date", f"{r['Invoice Date']:%d-%m-%Y}", f"{v.get('date'):%d-%m-%Y}")
        if ok("invoice_no") and normalise_invoice_no(v.get("invoice_no")) != normalise_invoice_no(r["Invoice No"]):
            add(i, "Invoice no. mismatch", "Medium", "Invoice number differs from the register.", "Please confirm the correct invoice number.", v, "invoice_no", r["Invoice No"], v.get("invoice_no"))
        # GSTIN
        if ok("gstin") and g:
            if not gstin_is_valid(g):
                if v.scanned and "gstin" not in v.corrections: add(i, "Manual review", "Medium", "GSTIN read from a scan fails the check-digit test; this may be a reading error.", "Check the GSTIN by eye.", v, "gstin", r["Vendor GSTIN"], g)
                else: add(i, "Invalid GSTIN", "High", "The supplier GSTIN on the invoice fails the check-digit test.", "Please verify the supplier on the GST portal and review the ITC claimed.", v, "gstin", r["Vendor GSTIN"], g)
            elif g != r["Vendor GSTIN"]:
                add(i, "GSTIN mismatch", "High", "Supplier GSTIN on the invoice differs from the register.", "Please correct the vendor master and confirm ITC was claimed against the right GSTIN.", v, "gstin", r["Vendor GSTIN"], g)
            # tax type, assuming the place of supply is the client's state
            same = g[:2] == settings.buyer_gstin[:2]
            if ok("cgst", "sgst", "igst") and ((same and v.get("igst") > 0) or (not same and v.get("cgst") + v.get("sgst") > 0)):
                add(i, "Wrong GST type", "High", f"Supplier state code {g[:2]}, client state code {settings.buyer_gstin[:2]}: {'CGST+SGST' if same else 'IGST'} was expected, if the place of supply is the client's state.",
                    "Please confirm the place of supply and obtain a corrected invoice if needed.", v, "igst" if same else "cgst", "", "IGST" if same else "CGST + SGST")
        # GST arithmetic
        for t, rate in v.rates.items():
            if ok("taxable", t) and abs(v.get("taxable") * rate / 100 - v.get(t)) > tol:
                add(i, "GST calculation error", "High", f"{t.upper()} at {rate:g}% on {money(v.get('taxable'))} should be {money(v.get('taxable') * rate / 100)}, but the invoice shows {money(v.get(t))}.",
                    "Please obtain a corrected invoice; excess tax may not be eligible as ITC.", v, t, "", money(v.get(t))); break
        # period
        if ok("date") and not settings.fy_start <= v.get("date") <= settings.fy_end:
            add(i, "Wrong period", "High", f"Invoice date {v.get('date'):%d-%m-%Y} is outside the year under audit.", "Please confirm when the goods or services were received and whether a provision was made.", v, "date", f"Booked {r['Voucher Date']:%d-%m-%Y}", f"{v.get('date'):%d-%m-%Y}")
        # QR
        if v.qr:
            q, bad = v.qr, []
            if ok("total") and abs(float(q["TotInvVal"]) - v.get("total")) > tol: bad.append(("total", "value", money(float(q["TotInvVal"])), money(v.get("total"))))
            if ok("date") and q["DocDt"] != v.get("date").strftime("%d/%m/%Y"): bad.append(("date", "date", q["DocDt"], v.get("date").strftime("%d/%m/%Y")))
            if ok("invoice_no") and q["DocNo"].upper() != v.get("invoice_no"): bad.append(("invoice_no", "invoice number", q["DocNo"], v.get("invoice_no")))
            if ok("gstin") and g and q["SellerGstin"] != g: bad.append(("gstin", "supplier GSTIN", q["SellerGstin"], g))
            if q.get("BuyerGstin") != settings.buyer_gstin: bad.append((None, "buyer GSTIN", q.get("BuyerGstin"), settings.buyer_gstin))
            if bad: add(i, "QR mismatch", "High", "Printed invoice does not agree with its signed QR code: " + "; ".join(f"{b[1]} in QR {b[2]}, printed {b[3]}" for b in bad) + ". The PDF may have been changed after the QR was issued.",
                        "Please obtain the invoice directly from the supplier and verify the IRN on the e-invoice portal.", v, bad[0][0], "", bad[0][3])
            if "INVALID" in v.qr_status: add(i, "QR signature invalid", "High", "The QR code was not signed by the expected key.", "Verify the IRN on the e-invoice portal.", v)
        # ledger AI
        if ok("description"):
            p = ai.suggest(v.get("description")); best = max(p, key=p.get); booked = p.get(r["Ledger"])
            if booked is not None and best != r["Ledger"] and p[best] >= .30 and p[best] >= 2 * booked:
                add(i, "Ledger review", "Medium", f"AI suggests '{best}' ({p[best]:.0%}) rather than '{r['Ledger']}' ({booked:.0%}) for \"{v.get('description')}\".",
                    "Please confirm the nature of this expense and pass a rectification entry if needed.", v, "description", r["Ledger"], best)
    # duplicates: always tested on the whole register
    norm = df["Invoice No"].map(normalise_invoice_no)
    order = df.sort_values(["Voucher Date", "Voucher No"]).index
    for a, i in enumerate(order):
        for k in order[:a]:
            party = (df.at[i, "Vendor GSTIN"] and df.at[i, "Vendor GSTIN"] == df.at[k, "Vendor GSTIN"]) or fuzz.token_sort_ratio(df.at[i, "Vendor Name"], df.at[k, "Vendor Name"]) >= 90
            amt = abs(df.at[i, "Total"] - df.at[k, "Total"]) <= settings.tolerance
            if party and (norm[i] == norm[k] or (amt and df.at[i, "Invoice Date"] == df.at[k, "Invoice Date"])):
                codes = "" if df.at[i, "Vendor Code"] == df.at[k, "Vendor Code"] else f" It is under a different vendor code ({df.at[k, 'Vendor Code']} and {df.at[i, 'Vendor Code']})."
                add(i, "Possible duplicate", "High", f"Looks like the same bill as {df.at[k, 'Voucher No']} ({df.at[k, 'Invoice No']}, {money(df.at[k, 'Total'])}).{codes}",
                    "Please confirm whether the bill was booked twice, and reverse the entry and any excess payment or ITC.", invoices[pairs[i]] if i in pairs else None, "invoice_no", df.at[i, "Invoice No"], df.at[k, "Invoice No"]); break
    for j in spare:
        v = invoices[j]
        add(None, "Invoice not in register", "Medium", v.error or "This invoice does not match any register entry.", "Please confirm whether this purchase was recorded.", v, "invoice_no", "", f"{v.get('invoice_no')}, {money(v.get('total') or 0)}"); corrected(None, v)
    df["File"] = [invoices[pairs[i]].file if i in pairs else "" for i in df.index]
    return dict(register=df, invoices=invoices, pairs=pairs, exceptions=ex, settings=settings, ai=ai)
