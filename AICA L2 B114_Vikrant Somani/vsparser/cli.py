"""Batch mode:  python -m vsparser.cli --client "ABC Traders" --folder D:\\docs\\oct --excel out.xlsx"""
import argparse
import sys

from . import config
from .session import Session


def main(argv=None):
    ap = argparse.ArgumentParser(description="VS Invoice & Bank Parser - batch mode")
    ap.add_argument("--client", required=True)
    ap.add_argument("--folder", action="append", default=[], help="folder or file to ingest (repeatable)")
    ap.add_argument("--excel", help="write an Excel file with everything read (not only approved)")
    ap.add_argument("--approve-clean", action="store_true", help="auto-approve documents whose checks are all clean (status ok)")
    a = ap.parse_args(argv)
    ses = Session(a.client)
    ids = ses.add_files(a.folder)
    for i in ids:
        d = ses.process(i)
        print(f"{d['status']:<6} {d['kind']:<8} {d['name']}")
        for it in d["issues"]:
            if it["level"] != "info":
                print(f"         {it['level']:<5} {it['msg']}")
        if a.approve_clean and d["status"] == "ok":
            ses.approve(i)
    if a.excel:
        ses.export_excel(a.excel, only_approved=False)
        print("Excel written:", a.excel)
    return 0


if __name__ == "__main__":
    sys.exit(main())
