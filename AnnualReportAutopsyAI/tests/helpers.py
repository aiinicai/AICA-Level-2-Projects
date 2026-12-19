"""A fake NSE that answers with the same JSON/XBRL shapes the live site used on 13 Dec 2026."""
NSE = "https://nsearchives.nseindia.in/"


def xbrl(end=2026, revenue=1000.0, profit=100.0, cons="Consolidated", receivables=150.0, quarter_only=False,
         old_style=None):
    """old_style: 'wrong_dates' (FY2023-24 files) or 'undefined' (FY2022 and earlier), as NSE files them."""
    cr = lambda v: str(int(round(v * 1e7)))
    start = f"{end - 1}-04-01" if not quarter_only else f"{end}-01-01"
    facts = {"FourD": {"RevenueFromOperations": revenue, "OtherIncome": 10, "ProfitBeforeTax": profit * 1.34,
                       "TaxExpense": profit * 0.34, "ProfitLossForPeriod": profit, "FinanceCosts": 5,
                       "DepreciationDepletionAndAmortisationExpense": 20,
                       "CashFlowsFromUsedInOperatingActivities": profit * 0.4},
             "OneI": {"Assets": 2000, "Equity": 900, "Liabilities": 1100, "CurrentAssets": 800,
                      "CurrentLiabilities": 500, "TradeReceivablesCurrent": receivables}}
    body = "".join(f'<f:{k} contextRef="{c}">{cr(v)}</f:{k}>' for c, d in facts.items() for k, v in d.items())
    ctx = lambda i, p: f'<context id="{i}"><entity><identifier scheme="x">1</identifier></entity><period>{p}</period></context>'
    declared = ""
    if old_style:
        declared = (f'<f:DateOfStartOfReportingPeriod contextRef="FourD">{end - 1}-04-01</f:DateOfStartOfReportingPeriod>'
                    f'<f:DateOfEndOfReportingPeriod contextRef="FourD">{end}-03-31</f:DateOfEndOfReportingPeriod>')
        start = f"{end}-01-01"  # the context claims a single quarter
    contexts = (ctx("FourD", f"<startDate>{start}</startDate><endDate>{end}-03-31</endDate>")
                + ctx("OneI", f"<instant>{end}-03-31</instant>"))
    if old_style == "undefined":
        contexts = ctx("Other", f"<instant>{end}-03-31</instant>")
    return (f'<?xml version="1.0"?><xbrl xmlns="http://www.xbrl.org/2003/instance" xmlns:f="urn:test">'
            + contexts + declared
            + f'<f:NameOfTheCompany contextRef="FourD">Demo Widgets Limited</f:NameOfTheCompany>'
            + f'<f:Symbol contextRef="FourD">DEMO</f:Symbol>'
            + f'<f:NatureOfReportStandaloneConsolidated contextRef="FourD">{cons}</f:NatureOfReportStandaloneConsolidated>'
            + body + "</xbrl>").encode()


class Response:
    def __init__(self, status=200, payload=None, content=b"", url=""):
        self.status_code, self._payload, self.content, self.url = status, payload, content, url

    def json(self):
        if self._payload is None:
            raise ValueError("not json")
        return self._payload

    def raise_for_status(self):
        assert self.status_code == 200

    def iter_content(self, n):
        for i in range(0, len(self.content), n):
            yield self.content[i:i + n]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeNSE:
    def __init__(self, pdf: bytes = b"", block: bool = False):
        self.headers, self.calls, self.block, self.pdf = {}, [], block, pdf

    def get(self, url, params=None, **kw):
        self.calls.append(url)
        if self.block:
            return Response(403)
        if url.endswith("/EQUITY_L.csv"):
            return Response(content=b"SYMBOL,NAME OF COMPANY, SERIES, ISIN NUMBER\n"
                                    b"DEMO,Demo Widgets Limited,EQ,INE000A00001\n"
                                    b"DEMOFIN,Demo Widgets Finance Limited,EQ,INE000A00002\n")
        if url.endswith("SME_EQUITY_L.csv"):
            return Response(404)
        if url.endswith("/api/corporates-financial-results"):
            return Response(payload=[
                {"toDate": "31-Mar-2024", "consolidated": "Consolidated", "xbrl": NSE + "x/c2024.xml",
                 "broadCastDate": "12-Apr-2024 21:04:39"},
                {"toDate": "31-Mar-2024", "consolidated": "Non-Consolidated", "xbrl": NSE + "x/s2024.xml",
                 "broadCastDate": "12-Apr-2024 21:04:39"}] + [
                {"toDate": f"31-Mar-{y}", "consolidated": "Consolidated", "xbrl": NSE + f"x/c{y}.xml",
                 "broadCastDate": f"12-Apr-{y} 21:04:39"} for y in (2023, 2022)])
        if url.endswith("/api/integrated-filing-results"):
            row = lambda qe, f, when: {"qe_Date": qe, "consolidated": "Consolidated", "xbrl": NSE + "x/" + f,
                                       "type": "Integrated Filing- Financials", "broadcast_Date": when}
            return Response(payload={"data": [
                row("30-SEP-2026", "q2.xml", "08-Oct-2026 10:00:00"),
                row("31-MAR-2026", "c2026.xml", "09-Apr-2026 10:00:00"),
                row("31-MAR-2025", "c2025old.xml", "11-Apr-2025 10:00:00"),
                row("31-MAR-2025", "c2025.xml", "20-Apr-2025 10:00:00")]})
        if url.endswith("/api/marketStatus"):
            return Response(payload={"marketState": [{"market": "Capital Market", "marketStatus": "Open"}]})
        if url.endswith("/GetQuoteApi") and params["functionName"] == "getSymbolChartData":
            assert params["symbol"].endswith("EQN")
            start = 1796979659000  # 09:00 IST, encoded the way NSE sends it
            return Response(payload={"grapthData": [[start, 99.0, "PO", "0", "0"]] + [
                [start + 60000 * k, 100.0 + k % 7, "NM", "0", "0"] for k in range(16, 76)]})
        if url.endswith("/GetQuoteApi") and params["functionName"] == "getSymbolData":
            return Response(payload={"equityResponse": [{"orderBook": {"lastPrice": "105.5"},
                "metaData": {"open": "100", "dayHigh": "107", "dayLow": "99", "previousClose": "101"},
                "tradeInfo": {"totalTradedVolume": "12,345"}}]})
        if url.endswith("/GetQuoteApi"):
            day = params["toDate"].split("-")
            months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
            return Response(payload=[] if params["series"] != "EQ" else [
                {"mtimestamp": f"{day[0]}-{months[int(day[1]) - 1]}-{day[2]}", "chClosingPrice": 100.0}])
        if url.endswith("/api/corporates-corporateActions"):
            return Response(payload=[{"exDate": "01-Jan-2026", "subject": "Bonus 1:1"}])
        if url.endswith("/api/annual-reports"):
            return Response(payload={"data": [
                {"fromYr": "2025", "toYr": "2026", "fileName": NSE + "annual_reports/AR_DEMO.pdf",
                 "broadcast_dttm": "15-MAY-2026 23:48:30"}]})
        files = {"c2026.xml": xbrl(2026, 1100, 110, receivables=220), "c2025.xml": xbrl(2025, 1000, 100),
                 "c2024.xml": xbrl(2024, 900, 90, old_style="wrong_dates"),
                 "c2023.xml": xbrl(2023, 800, 80, old_style="wrong_dates"),
                 "c2022.xml": xbrl(2022, 700, 70, old_style="undefined"), "AR_DEMO.pdf": self.pdf}
        name = url.rsplit("/", 1)[-1]
        if name in files:
            return Response(content=files[name], url=url)
        if "nseindia" in url:
            return Response(content=b"<html></html>")
        return Response(404)
