"""Web extraction: list UGC notices/circulars that mention NEP or curriculum topics.

Only reads public UGC pages. No curriculum data is ever sent.
"""
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

PAGES = ["https://www.ugc.gov.in/Notices", "https://www.ugc.gov.in/Circulars"]
KEYWORDS = ("nep", "national education policy", "curriculum", "credit", "undergraduate",
            "four year", "internship", "learning outcome")


def extract_links(html, base):
    found, seen = [], set()
    for a in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        text = " ".join(a.get_text(" ").split())
        url = urljoin(base, a["href"])
        if not url.startswith("http"):
            continue
        low = f" {text.lower()} "
        if any(f" {k}" in low for k in KEYWORDS) and len(text) > 15 and url not in seen:
            seen.add(url)
            found.append({"Title": text, "Link": url})
    return found


def fetch_latest():
    """Return (items, errors)."""
    items, errors = [], []
    for page in PAGES:
        try:
            r = requests.get(page, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            items += [i for i in extract_links(r.text, page) if i not in items]
        except requests.RequestException as exc:
            errors.append(f"{page}: {type(exc).__name__}")
    return items, errors
