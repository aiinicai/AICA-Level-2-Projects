"""Command line: handy for scripting and for checking a build."""
import argparse
import os

from . import APP_NAME, CREDIT, __version__, ai, config, pipeline, report
from .nse import NSEClient


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="ar_autopsy", description=f"{APP_NAME}. {CREDIT}.")
    ap.add_argument("query", nargs="?", help="company name, NSE symbol, CIN or ISIN (live NSE)")
    ap.add_argument("--sample", help="analyse a bundled sample dataset, e.g. TCS")
    ap.add_argument("--files", nargs="+", help="XBRL .xml and annual report .pdf/.zip files")
    ap.add_argument("--years", type=int, default=5)
    ap.add_argument("--ai", choices=sorted(ai.PROVIDERS), default="claude", help="AI provider if its API key is set")
    ap.add_argument("--no-pdf", action="store_true", help="skip the annual report download")
    ap.add_argument("--out", default=str(config.REPORT_DIR), help="report folder")
    ap.add_argument("--version", action="version", version=__version__)
    a = ap.parse_args(argv)
    key = next((os.environ[v] for v in ai.PROVIDERS[a.ai][3] if os.environ.get(v)), "")
    try:
        if a.sample:
            result, pages = pipeline.run_sample(a.sample, a.years)
        elif a.files:
            result, pages = pipeline.run_files(a.files, years=a.years)
        elif a.query:
            client = NSEClient()
            hits = pipeline.find_companies(a.query, client)
            if len(hits) > 1 or hits[0].get("score", 1.0) < 0.9:
                print("Several companies match; run again with the symbol:")
                for h in hits:
                    print(f"  {h['symbol']:<14}{h['name']}")
                return 2
            result, pages = pipeline.run(hits[0], client, a.years, not a.no_pdf)
        else:
            ap.print_help()
            return 1
        summary, engine = ai.summarise(result, pages, key, a.ai)
        print(summary)
        for n in result["notes"]:
            print("note:", n)
        for f in report.export_all(result, summary, a.out):
            print("saved:", f)
        print("engine:", engine)
        return 0
    except Exception as e:
        print(f"Error: {e}")
        return 1
