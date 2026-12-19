"""End-to-end: find the company, fetch filings, parse, analyse."""
import gzip
import json
from pathlib import Path

from . import analysis, config, pdftext, prices, resolve, valuation, xbrl
from .nse import NSEClient, NSEError


def samples() -> list[dict]:
    out = []
    for f in sorted(config.SAMPLE_DIR.glob("*.json")):
        out.append(json.loads(f.read_text("utf-8")))
    return out


def find_companies(query: str, client: NSEClient) -> list[dict]:
    known = [{k: s.get(k) for k in ("symbol", "name", "cin", "isin")} for s in samples()]
    for c in known:  # exact hits on bundled companies need no download
        if query.strip().upper() in (c["symbol"], c["cin"], c["isin"]):
            return [c]
    return resolve.resolve(query, client.equity_list(), known=known)


def assemble(filings: list[dict], base: dict) -> dict:
    """filings = parsed XBRL dicts, newest filing first. Never mixes standalone and consolidated."""
    if not filings:
        return dict(base, years={}, consolidated=False, bank_format=False)
    cons = [f for f in filings if f["consolidated"]]
    chosen = cons or filings
    years = {}
    for f in chosen:
        years.setdefault(str(f["year"]), f["values"])
    return dict(base, years=years, consolidated=bool(cons),
                bank_format=any(f["bank_format"] for f in chosen),
                name=base.get("name") or chosen[0]["company"])


def last_years(data: dict, years: int | None) -> dict:
    """Keep only the most recent N financial years."""
    if not years:
        return data
    keep = sorted(data.get("years", {}), key=int)[-years:]
    return dict(data, years={y: data["years"][y] for y in keep})


def year_note(result: dict, wanted: int | None) -> None:
    got = len(result["years"])
    if not wanted or not got:
        return
    if got < wanted:
        result["notes"].insert(0, f"You asked for {wanted} years; {got} could be read "
                                  f"(FY{result['years'][0]}-FY{result['years'][-1]}).")
    old = [y for y in result["years"] if result["data"][y].get("Assets") is None]
    if old and result["metrics"]:
        result["notes"].insert(0, "No balance sheet was filed in XBRL for "
                               + ", ".join(f"FY{y}" for y in old)
                               + ", so balance-sheet ratios are blank for those years.")


def load_prices(result: dict, client: NSEClient, years: int = 5, progress=print) -> None:
    symbol = result["company"]["symbol"]
    try:
        closes = client.price_history(symbol, max(years, 5), progress=progress)
        if not closes:
            raise NSEError("NSE returned no price history.")
    except NSEError as e:
        result["notes"].append(f"Share price not loaded: {e}")
        return
    actions_ok = True
    try:
        actions = client.corporate_actions(symbol)
    except NSEError:
        actions, actions_ok = [], False
        result["notes"].append("Corporate actions not loaded: prices are not adjusted for splits or bonuses, "
                               "so no valuation or signal is calculated.")
    result["prices"] = dict(prices.build(closes, actions, "daily"), actions_ok=actions_ok)


def fetch_company(company: dict, client: NSEClient, years: int = 5, progress=print) -> tuple[dict, list]:
    symbol = company["symbol"]
    progress(f"Asking NSE for {symbol} result filings...")
    listed = client.result_filings(symbol)
    basis = any(f["consolidated"] for f in listed)
    parsed, seen, problems = [], set(), []
    newest = {}
    for f in listed:
        if f["consolidated"] == basis:
            newest.setdefault(f["end"], f["url"])
    progress("Downloading result filings...")
    client.prefetch(list(newest.values())[:years])
    for f in (x for x in listed if x["consolidated"] == basis):
        if f["end"] in seen or len(parsed) >= years:
            continue
        progress(f"Downloading results for year ended {f['end']}...")
        try:
            d = xbrl.parse(client.download(f["url"]).read_bytes())
        except (NSEError, xbrl.XBRLError) as e:
            problems.append(f"Year ended {f['end']} skipped: {e}")
            continue
        seen.add(f["end"])
        parsed.append(d)
    return assemble(parsed, company), problems


def report_pages(path: Path, progress=lambda m: None) -> list[str]:
    """Text of each page, remembered next to the download so it is read only once."""
    path = Path(path)
    store = path.with_name(f"{path.name}.{path.stat().st_size}.pages.gz")
    try:
        pages = json.loads(gzip.decompress(store.read_bytes()))
        if isinstance(pages, list) and pages:
            return pages
    except (OSError, ValueError, EOFError):
        pass
    pages = pdftext.extract_pages(path, progress)
    try:
        store.write_bytes(gzip.compress(json.dumps(pages).encode(), 3))
    except OSError:
        pass
    return pages


def add_report(result: dict, client: NSEClient, progress=print) -> list[str]:
    """Download and read the latest annual report, then redo the score and signal."""
    pages: list[str] = []
    try:
        reports = client.annual_reports(result["company"]["symbol"])
        if not reports:
            raise NSEError("NSE lists no annual report for this company.")
        rep = reports[0]
        progress(f"Downloading annual report {rep['from']}-{rep['to']} (can be large)...")
        pages = report_pages(client.download(rep["url"]), progress)
        pdftext.add_to_result(result, pdftext.examine(pages), analysis.rescore)
        result["notes"].append(f"Annual report analysed: {rep['from']}-{rep['to']}, {rep['url']}")
    except (NSEError, pdftext.PDFError, OSError) as e:
        result["notes"].append(f"Annual report not analysed: {e}")
    valuation.evaluate(result, result.get("prices"))
    return pages


def run(company: dict, client: NSEClient, years: int = 5, with_report: bool = True,
        progress=print) -> tuple[dict, list]:
    data, problems = fetch_company(company, client, years, progress)
    result = analysis.analyse(data)
    result["notes"] += problems
    year_note(result, years)
    load_prices(result, client, years, progress)
    pages = add_report(result, client, progress) if with_report else []
    valuation.evaluate(result, result.get("prices"))
    return result, pages


def run_sample(symbol: str, years: int | None = None) -> tuple[dict, list]:
    for s in samples():
        if s["symbol"] == symbol.upper():
            monthly, actions = s.pop("prices", []), s.pop("corporate_actions", [])
            result = analysis.analyse(last_years(s, years))
            year_note(result, years)
            full = prices.build(monthly, actions, "month-end") if monthly else None
            valuation.evaluate(result, full)  # uses the whole price history for past P/E
            if monthly:
                if years:
                    monthly = monthly[-(years * 12 + 1):]
                result["prices"] = prices.build(monthly, actions, "month-end")
            result["notes"].append("Offline sample dataset: " + s.get("source", ""))
            return result, []
    raise resolve.ResolveError("No sample named " + symbol)


def run_files(paths: list[str], name: str = "", progress=print,
              years: int | None = None) -> tuple[dict, list]:
    """Analyse files the user downloaded: any mix of XBRL (.xml) and annual report (.pdf/.zip)."""
    filings, pdfs, problems = [], [], []
    for p in map(Path, paths):
        if p.suffix.lower() == ".xml":
            try:
                filings.append(xbrl.parse(p.read_bytes()))
            except xbrl.XBRLError as e:
                problems.append(f"{p.name}: {e}")
        else:
            pdfs.append(p)
    filings.sort(key=lambda f: f["year"], reverse=True)
    if len({f["isin"] or f["company"] for f in filings}) > 1:
        raise ValueError("The XBRL files belong to different companies. Import one company at a time.")
    first = filings[0] if filings else {}
    base = {"symbol": first.get("symbol") or "IMPORT", "isin": first.get("isin", ""), "cin": "",
            "name": name or first.get("company") or (pdfs[0].stem if pdfs else "Imported company")}
    result = analysis.analyse(last_years(assemble(filings, base), years))
    result["notes"] += problems
    year_note(result, years)
    pages: list[str] = []
    for p in pdfs:
        pages += pdftext.extract_pages(p, progress)
    if pages:
        pdftext.add_to_result(result, pdftext.examine(pages), analysis.rescore)
    if not filings and not pages:
        raise ValueError("Nothing usable in the selected files. " + " ".join(problems))
    valuation.evaluate(result, None)
    return result, pages
