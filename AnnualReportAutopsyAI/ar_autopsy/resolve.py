"""Turn what the user typed (name, symbol, ISIN or CIN) into an NSE company."""
import difflib
import re

import requests

from . import config

CIN_RE = re.compile(r"^[LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}$")
ISIN_RE = re.compile(r"^IN[A-Z0-9]{9}\d$")


class ResolveError(RuntimeError):
    pass


def decode_cin(cin: str) -> dict:
    cin = cin.strip().upper()
    if not CIN_RE.match(cin):
        raise ResolveError(f"'{cin}' is not a valid 21-character CIN.")
    return {"listed": cin[0] == "L", "industry_code": cin[1:6], "state": cin[6:8],
            "incorporated": int(cin[8:12]), "company_type": cin[12:15], "number": cin[15:]}


def gleif_name_for_cin(cin: str, session=None) -> str | None:
    """Legal name registered against this CIN in the public GLEIF LEI register."""
    try:
        r = (session or requests).get(
            config.GLEIF_API, params={"filter[entity.registeredAs]": cin},
            headers={"Accept": "application/vnd.api+json"}, timeout=30)
        r.raise_for_status()
        for rec in r.json().get("data", []):
            entity = rec["attributes"]["entity"]
            if str(entity.get("registeredAs", "")).upper() == cin:
                return entity["legalName"]["name"]
    except (requests.RequestException, ValueError, KeyError) as e:
        raise ResolveError("The CIN lookup service (GLEIF) could not be reached. "
                           "Search by company name instead.") from e
    return None


def normalise(name: str) -> str:
    name = re.sub(r"[^a-z0-9 ]+", " ", name.lower().replace("&", " and "))
    words = [w for w in name.split() if w not in ("limited", "ltd", "the")]
    return " ".join(words)


def search_name(query: str, companies: list[dict], limit: int = 10) -> list[dict]:
    q = normalise(query)
    if not q:
        return []
    scored = []
    for c in companies:
        n = normalise(c["name"])
        if c["symbol"].lower() == query.strip().lower() or n == q:
            score = 1.0
        elif n.startswith(q + " "):
            score = 0.9
        elif set(q.split()) <= set(n.split()):
            score = 0.8
        elif q in n:
            score = 0.7
        else:
            ratio = difflib.SequenceMatcher(None, q, n).ratio()
            score = ratio * 0.69 if ratio >= 0.75 else 0
        if score:
            scored.append((score, len(n), c))
    scored.sort(key=lambda t: (-t[0], t[1]))
    return [dict(c, score=round(s, 2)) for s, _, c in scored[:limit]]


def resolve(query: str, companies: list[dict], cin_lookup=gleif_name_for_cin,
            known: list[dict] = ()) -> list[dict]:
    """Return candidate companies, best first. A single item means a confident match."""
    q = query.strip()
    up = q.upper().replace(" ", "")
    if not q:
        raise ResolveError("Enter a company name, NSE symbol, ISIN or CIN.")
    if CIN_RE.match(up):
        info = decode_cin(up)
        for c in known:
            if c.get("cin") == up:
                return [dict(c)]
        if not info["listed"]:
            raise ResolveError("This CIN starts with 'U' (unlisted company). NSE only has "
                               "filings for listed companies.")
        name = cin_lookup(up)
        if not name:
            raise ResolveError("No company name found for this CIN in the public LEI register. "
                               "Search by company name instead.")
        hits = search_name(name, companies)
        if not hits:
            raise ResolveError(f"CIN belongs to '{name}', which is not in the NSE equity list.")
        best = [h for h in hits if h["score"] == 1.0]
        return [dict(h, cin=up) for h in (best[:1] or hits)]
    if ISIN_RE.match(up):
        hits = [c for c in companies if c.get("isin") == up]
    else:
        hits = [c for c in companies if c["symbol"].upper() == q.upper()]
        if not hits:
            hits = search_name(q, companies)
            exact = [h for h in hits if h["score"] == 1.0]
            hits = exact[:1] or hits
    if not hits:
        raise ResolveError(f"No NSE-listed company matches '{q}'.")
    return [dict(h) for h in hits]
