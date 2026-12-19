"""Compares the app's results with the answer keys. The app itself never opens the answer keys.
Run:  python evaluate.py            (both sample sets)
"""
import sys, time
from pathlib import Path
import pandas as pd
from rapidfuzz import fuzz
import engine

HERE = Path(__file__).parent
SETS = {"": ("50 standard invoices", "sample_data"), "mixed": ("16 mixed-format invoices with 2 phone photos", "sample_data_mixed")}
FIELDS = ("supplier", "gstin", "invoice_no", "date", "description", "hsn", "taxable", "cgst", "sgst", "igst", "total")


def evaluate(data, key_folder):
    t = time.time(); data, key_folder = Path(data), Path(key_folder)
    res = engine.run(data / "Purchase_Register.xlsx", data / "invoices", engine.Settings()); secs = time.time() - t
    key = pd.read_csv(key_folder / "answer_key.csv"); truth = pd.read_csv(key_folder / "invoice_truth.csv", dtype={"invoice_no": str, "hsn": str}, keep_default_na=False).set_index("file")
    planted = set(zip(key["Voucher No"], key["Error type"])); found = {(e["Voucher No"], e["Exception"]) for e in res["exceptions"]}; rows = []
    got = {v.file: v for v in res["invoices"]}
    for file, tr in truth.iterrows():
        v = got.get(file)
        for f in FIELDS:
            a, b = v.get(f) if v else None, tr[f]
            if b == "" and a is None: continue
            if a is None: good = False
            elif isinstance(b, float): good = abs(a - b) < .01
            elif f in ("description", "supplier"): good = fuzz.token_sort_ratio(str(a).upper(), str(b).upper()) >= 92
            else: good = str(a).upper() == str(b).upper()
            unsure = not v or a is None or v.fields[f].confidence < .8
            rows.append((file, str(tr["scanned"]) == "True", f, good, unsure, a, b))
    r = pd.DataFrame(rows, columns=["file", "scanned", "field", "correct", "flagged_unsure", "read", "actual"]); wrong = r[~r.correct]; extra = found - planted
    out = [f"Planted errors caught : {len(planted & found)} of {len(planted)}", f"Missed                : {sorted(planted - found) or 'none'}", f"Extra flags           : {len(extra)} {sorted(extra) or ''}",
           f"Fields read correctly, digital PDFs      : {r[~r.scanned].correct.sum()} of {(~r.scanned).sum()}", f"Fields read correctly, scans and photos  : {r[r.scanned].correct.sum()} of {r.scanned.sum()}",
           f"Time taken            : {secs:.0f} seconds for {len(res['invoices'])} invoices"]
    return "\n".join(out), wrong, res


if __name__ == "__main__":
    text = ""
    if len(sys.argv) == 3: jobs = [(sys.argv[1], sys.argv[1], sys.argv[2])]
    else: jobs = [(n, HERE / d, HERE / "answer_key" / k) for k, (n, d) in SETS.items()]
    for name, d, k in jobs:
        s, wrong, _ = evaluate(d, k); text += f"{name}\n{s}\n\n"; print(f"{name}\n{s}")
        if len(wrong): print("Fields read wrongly:\n" + wrong.to_string(index=False))
        print()
    if len(sys.argv) != 3: (HERE / "accuracy_result.txt").write_text(text, encoding="utf-8")
