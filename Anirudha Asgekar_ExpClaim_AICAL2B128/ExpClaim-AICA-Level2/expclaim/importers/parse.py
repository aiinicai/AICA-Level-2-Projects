"""Read statement files (CSV, Excel, PDF) into standard rows.

A standard row is a dict: date (ISO), narration, reference, amount (paise), direction ('debit'/'credit').
Column headers are matched against common Indian bank / card / FASTag statement wording.
The header row is searched for in the first 40 rows, so preamble lines (name, address) are skipped.
"""
import csv
import io
import re

from ..util import parse_date, to_paise

SYNONYMS = {
    "date": ["txn date", "transaction date", "tran date", "date", "posting date", "trans date",
             "transaction date & time", "date & time"],
    "narration": ["narration", "description", "particulars", "transaction details", "details",
                  "transaction description", "remarks", "merchant name", "plaza name", "transaction remarks"],
    "reference": ["chq/ref no", "chq./ref.no.", "ref no", "reference no", "reference", "ref no./cheque no.",
                  "cheque no", "utr", "transaction id", "txn id", "ref", "reference number"],
    "debit": ["withdrawal amt", "withdrawal amount", "withdrawals", "withdrawal", "debit amount", "debit", "dr amount",
              "dr"],
    "credit": ["deposit amt", "deposit amount", "deposits", "deposit", "credit amount", "credit", "cr amount", "cr"],
    "amount": ["amount", "transaction amount", "amount (inr)", "amount(rs)", "amt", "amount in rs"],
    "drcr": ["dr/cr", "cr/dr", "type", "debit/credit", "transaction type", "txn type"],
}


def _norm(h) -> str:
    return re.sub(r"\s+", " ", str(h or "").strip().lower().replace("\n", " "))


def _letters(h) -> str:
    return re.sub(r"[^a-z]", "", _norm(h))


def _match_header(cells) -> dict | None:
    """Map field -> column index if this row looks like a header row.

    Pass 1: exact (normalised) match. Pass 2: tolerant match for PDF headers that the extractor split or
    merged across cells ('Withdrawal Am' | 'tDeposit Am'): letters-only containment, synonyms of 5+ letters
    only (so 'cr' never matches 'description'), and 'value date' is never taken as the transaction date.
    """
    mapping = {}
    normed = [_norm(c) for c in cells]
    letters = [_letters(c) for c in cells]
    for field, words in SYNONYMS.items():
        for w in words:                                  # earlier synonyms have priority
            if w in normed and normed.index(w) not in mapping.values():
                mapping[field] = normed.index(w)
                break
    for field, words in SYNONYMS.items():
        if field in mapping:
            continue
        for w in (_letters(x) for x in words):
            if len(w) < 5:
                continue
            hit = next((i for i, c in enumerate(letters) if w in c and i not in mapping.values()
                        and not (field == "date" and "value" in c)), None)
            if hit is not None:
                mapping[field] = hit
                break
    if "date" in mapping and "narration" in mapping and ("debit" in mapping or "amount" in mapping):
        return mapping
    return None


def _cell(row, idx):
    return row[idx] if idx is not None and idx < len(row) else None


def rows_from_table(table: list[list]) -> list[dict]:
    """Convert a 2-D table (list of rows) into standard rows."""
    mapping, start = None, 0
    for i, row in enumerate(table[:40]):
        mapping = _match_header(row)
        if mapping:
            start = i + 1
            break
    if not mapping:
        raise ValueError("Could not find a header row with Date, Narration and Debit/Amount columns.")
    out = []
    for row in table[start:]:
        if not row or all(c in (None, "") for c in row):
            continue
        try:
            d = parse_date(_cell(row, mapping["date"]))
        except ValueError:
            continue                                     # totals, page footers, repeated headers
        narration = str(_cell(row, mapping["narration"]) or "").replace("\n", " ").strip()
        ref = str(_cell(row, mapping.get("reference")) or "").strip()
        if re.fullmatch(r"0*", ref):
            ref = ""
        amount, direction = _amount(row, mapping)
        if amount is None or amount == 0:
            continue
        out.append({"date": d, "narration": narration, "reference": ref,
                    "amount": amount, "direction": direction})
    return out


def _amount(row, m):
    def val(key):
        v = _cell(row, m.get(key))
        if v in (None, ""):
            return None
        try:
            return to_paise(v)
        except ValueError:
            return None
    if "debit" in m and "credit" in m:
        dr, cr = val("debit"), val("credit")
        if dr:
            return abs(dr), "debit"
        if cr:
            return abs(cr), "credit"
        return None, None
    raw = _cell(row, m.get("amount", m.get("debit")))
    amt = val("amount") if "amount" in m else val("debit")
    if amt is None:
        return None, None
    marker = str(_cell(row, m.get("drcr")) or raw or "").upper()
    if re.search(r"CR\b|CREDIT", marker):
        return abs(amt), "credit"
    if amt < 0 and "drcr" not in m:                     # single signed column: negative = credit
        return abs(amt), "credit"
    return abs(amt), "debit"


def read_csv(data: bytes) -> list[dict]:
    text = data.decode("utf-8-sig", errors="replace")
    return rows_from_table(list(csv.reader(io.StringIO(text))))


def read_excel(data: bytes) -> list[dict]:
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    errors = []
    for ws in wb.worksheets:
        table = [list(r) for r in ws.iter_rows(values_only=True)]
        try:
            return rows_from_table(table)
        except ValueError as exc:
            errors.append(str(exc))
    raise ValueError(errors[0] if errors else "Empty workbook.")


_LINE_RE = re.compile(r"^(\d{1,2}[/-][A-Za-z0-9]{2,3}[/-]\d{2,4})\s+(.+?)((?:\s+-?[\d,]+\.\d{2}(?:\s*(?:Dr|Cr|DR|CR))?){1,3})\s*$")
_MONEY_RE = re.compile(r"(-?[\d,]+\.\d{2})(?:\s*(Dr|Cr|DR|CR))?")


def _rows_from_text_lines(lines) -> list[dict]:
    """Fallback for PDFs without detectable tables: 'date narration amount [balance]' lines.

    With two or more amounts on a line the last is the running balance and the one before it the
    transaction amount. Direction comes from the balance movement when the previous balance is known,
    else from a Dr/Cr marker, else debit. The balance is never taken as the amount.
    """
    out, prev_bal = [], None
    for line in lines:
        m = _LINE_RE.match(line.strip())
        if not m:
            continue
        try:
            d = parse_date(m.group(1))
        except ValueError:
            continue
        money = _MONEY_RE.findall(m.group(3))
        amt_txt, marker = money[-2] if len(money) >= 2 else money[-1]
        amount = abs(to_paise(amt_txt))
        bal = to_paise(money[-1][0]) if len(money) >= 2 else None
        if bal is not None and prev_bal is not None and abs(abs(prev_bal - bal) - amount) <= 1:
            direction = "credit" if bal > prev_bal else "debit"
        else:
            direction = "credit" if (marker or "").upper() == "CR" else "debit"
        prev_bal = bal if bal is not None else prev_bal
        out.append({"date": d, "narration": m.group(2).strip(), "reference": "", "amount": amount,
                    "direction": direction})
    return out


def read_pdf(data: bytes, password: str | None = None) -> list[dict]:
    """Tables first; if none, fall back to 'date ... amount [Dr|Cr]' text lines.

    The password is used in memory only and never stored or logged.
    """
    import pdfplumber
    try:
        pdf = pdfplumber.open(io.BytesIO(data), password=password or "")
        pages = list(pdf.pages)
    except Exception as exc:                            # pdfplumber wraps pdfminer's PDFPasswordIncorrect
        chain = " ".join([type(exc).__name__, repr(exc.args), type(exc.__context__).__name__]).lower()
        if "password" in chain or "decrypt" in chain:
            raise ValueError("The PDF is password protected and the password is missing or wrong.") from exc
        raise ValueError(f"Could not open PDF: {exc}") from exc
    with pdf:
        table = []
        for page in pages:
            for t in page.extract_tables():
                table.extend(t)
        if table:
            try:
                return rows_from_table(table)
            except ValueError:
                pass
        lines = [ln for page in pages for ln in (page.extract_text() or "").splitlines()]
        out = _rows_from_text_lines(lines)
        if not out:
            raise ValueError("No transactions recognised in the PDF. Export the statement as Excel/CSV instead.")
        return out


def read_statement(data: bytes, filename: str, password: str | None = None) -> list[dict]:
    name = (filename or "").lower()
    if name.endswith(".csv"):
        return read_csv(data)
    if name.endswith((".xlsx", ".xlsm")):
        return read_excel(data)
    if name.endswith(".pdf"):
        return read_pdf(data, password)
    raise ValueError("Unsupported file type. Use PDF, XLSX or CSV (legacy .xls: save as .xlsx first).")
