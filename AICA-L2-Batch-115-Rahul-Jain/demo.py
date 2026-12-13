"""
Demo runner - GSTR-2B to Tally purchase vouchers (no Tally needed).

    python demo.py                       # runs on the bundled sample data
    python demo.py --input my_2b.json --masters my_masters.json
"""
import argparse
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "src"))

import pipeline  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", nargs="+", default=[os.path.join(HERE, "samples", "gstr2b_sample.json")])
    ap.add_argument("--masters", default=os.path.join(HERE, "samples", "mock_tally_masters.json"))
    ap.add_argument("--settings", default=os.path.join(HERE, "settings.example.json"))
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    a = ap.parse_args()

    import json
    cfg = pipeline.load_settings(a.settings)
    masters = json.load(open(a.masters, encoding="utf-8"))
    os.makedirs(a.out, exist_ok=True)

    docs, msgs = pipeline.load_files(a.input, cfg)
    pipeline.check_against_masters(docs, cfg, masters)

    print(f"\nCompany: {cfg['company_name']} ({cfg['company_gstin']})   documents read: {len(docs)}\n")
    print(f"{'Type':<26}{'Supplier':<26}{'Number':<14}{'Value':>12}  {'Status':<18}Party ledger")
    print("-" * 118)
    for d in docs:
        print(f"{pipeline.KIND_LABEL[d['kind']]:<26}{d['name'][:24]:<26}{d['number']:<14}{d['value']:>12,.2f}  "
              f"{d['status']:<18}{d['party']}{'  (NEW)' if d['party_new'] else ''}")
        for e in d["errors"]:
            print(f"{'':<24}  ! {e}")
    for m in msgs:
        print("note:", m)

    xlsx = os.path.join(a.out, "preview.xlsx")
    pipeline.export_excel(docs, xlsx)
    n = pipeline.write_vouchers(docs, cfg, os.path.join(a.out, "vouchers"))
    c = Counter(d["status"] for d in docs)
    print("\nSummary:", ", ".join(f"{k}: {v}" for k, v in sorted(c.items())))
    print(f"Excel preview  -> {xlsx}")
    print(f"Voucher XML    -> {os.path.join(a.out, 'vouchers')}  ({n} files, NOT sent to Tally in this edition)")


if __name__ == "__main__":
    main()
