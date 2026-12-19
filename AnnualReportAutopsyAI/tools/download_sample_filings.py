"""Download the original NSE filings behind the sample datasets (XBRL + latest annual report).

    python tools/download_sample_filings.py            # all four companies
    python tools/download_sample_filings.py TCS        # one company
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ar_autopsy import pipeline  # noqa: E402
from ar_autopsy.nse import NSEClient, NSEError  # noqa: E402


def main(wanted: list[str]) -> int:
    failed = 0
    for s in pipeline.samples():
        if wanted and s["symbol"] not in wanted:
            continue
        client = NSEClient(cache_dir=ROOT / "downloads" / s["symbol"])
        latest = s["annual_report_urls"][max(s["annual_report_urls"])]
        for url in s["xbrl_urls"] + [latest]:
            try:
                print("saved", client.download(url))
            except NSEError as e:
                failed += 1
                print("FAILED", e)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main([a.upper() for a in sys.argv[1:]]))
