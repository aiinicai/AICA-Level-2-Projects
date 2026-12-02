"""Tally Prime / Tally.ERP 9 ODBC & XML/HTTP Connector for direct Trial Balance import."""
from decimal import Decimal
from pathlib import Path
import re
from typing import Any
import urllib.request
import xml.etree.ElementTree as ET
from app.utils.decimal_utils import ZERO, to_decimal


def _parse_tally_xml(xml_text: str) -> ET.Element:
    """Parse Tally XML safely, stripping invalid XML 1.0 control character references (e.g. &#4;)."""
    def _clean_num_ref(m: re.Match) -> str:
        val = int(m.group(1), 16 if m.group(0).lower().startswith("&#x") else 10)
        if val in (0x9, 0xA, 0xD) or val >= 0x20:
            return m.group(0)
        return ""

    cleaned = re.sub(r"&#x([0-9a-fA-F]+);", _clean_num_ref, xml_text)
    cleaned = re.sub(r"&#([0-9]+);", _clean_num_ref, cleaned)
    cleaned = re.sub(r"[\x00-\x08\x0B\x0C\x0E-\x1F]", "", cleaned)
    return ET.fromstring(cleaned)

DEFAULT_TALLY_ODBC_SETTINGS: dict[str, Any] = {
    "dsn": "TallyODBC_9000",
    "host": "localhost",
    "port": "9000",
    "driver": "Tally ODBC Driver",
    "company_name": "",
    "custom_conn_str": "",
    "debit_is_negative": True,
}


def _import_pyodbc():
    try:
        import pyodbc  # type: ignore
        return pyodbc
    except ImportError as exc:
        raise RuntimeError(
            "pyodbc is not installed. Install it with 'pip install pyodbc' and ensure Tally ODBC Driver is enabled."
        ) from exc


def list_odbc_drivers() -> list[str]:
    """Return installed Windows ODBC drivers."""
    try:
        pyodbc = _import_pyodbc()
        return list(pyodbc.drivers())
    except RuntimeError:
        return []


def list_odbc_dsns() -> list[dict[str, str]]:
    """Return available ODBC Data Sources on Windows, flagging Tally DSNs."""
    try:
        pyodbc = _import_pyodbc()
    except RuntimeError:
        return []
    sources = pyodbc.dataSources()
    result = []
    for dsn, driver in sorted(sources.items()):
        result.append({
            "dsn": dsn,
            "driver": driver,
            "is_tally": "tally" in dsn.lower() or "tally" in driver.lower(),
        })
    return result


def get_tally_odbc_diagnostics() -> dict[str, Any]:
    """Inspect pyodbc availability, Tally ODBC drivers/DSNs, and local TallyPrime folders."""
    drivers = list_odbc_drivers()
    dsns = list_odbc_dsns()
    tally_drivers = [d for d in drivers if "tally" in d.lower()]
    tally_dsns = [d["dsn"] for d in dsns if d.get("is_tally")]

    tally_dirs: list[str] = []
    for root in (Path(r"C:\Program Files"), Path(r"C:\Program Files (x86)")):
        if root.exists():
            for p in root.glob("*Tally*"):
                if p.is_dir():
                    tally_dirs.append(str(p))

    http_9000 = _probe_tally_http("localhost", "9000")
    return {
        "pyodbc_installed": True if drivers or dsns or _has_pyodbc() else False,
        "tally_drivers": tally_drivers,
        "tally_dsns": tally_dsns,
        "tally_installations": sorted(tally_dirs),
        "tally_http_9000": http_9000,
        "ready": bool(tally_drivers or tally_dsns or http_9000),
    }


def _probe_tally_http(host: str = "localhost", port: str = "9000") -> bool:
    try:
        with urllib.request.urlopen(f"http://{host}:{port}", timeout=1.5) as resp:
            return resp.status == 200
    except Exception:
        return False


def _has_pyodbc() -> bool:
    try:
        _import_pyodbc()
        return True
    except RuntimeError:
        return False


def build_tally_connection_string(
    dsn: str = "TallyODBC_9000",
    custom_conn_str: str = "",
    host: str = "localhost",
    port: str = "9000",
    driver: str = "Tally ODBC Driver",
) -> str:
    custom = custom_conn_str.strip()
    # Ignore accidental folder/file paths pasted into Custom Conn String (must have key=value)
    if custom and "=" in custom:
        return custom

    # Check registered DSNs and auto-resolve TallyODBC64_* / Tally ODBC Driver64
    dsns = list_odbc_dsns()
    dsn_names = {d["dsn"] for d in dsns}
    tally_dsns = [d["dsn"] for d in dsns if d.get("is_tally")]

    chosen_dsn = dsn.strip()
    if chosen_dsn and (not dsn_names or chosen_dsn in dsn_names):
        return f"DSN={chosen_dsn};"
    if tally_dsns:
        return f"DSN={tally_dsns[0]};"

    drivers = list_odbc_drivers()
    tally_drivers = [d for d in drivers if "tally" in d.lower()]
    chosen_driver = driver.strip()
    if chosen_driver not in drivers and tally_drivers:
        chosen_driver = tally_drivers[0]
    return f"Driver={{{chosen_driver}}};Server={host.strip() or 'localhost'};Port={port.strip() or '9000'};"


def _post_tally_xml(host: str, port: str, xml_body: str, timeout: int = 15) -> str:
    url = f"http://{host.strip() or 'localhost'}:{port.strip() or '9000'}"
    req = urllib.request.Request(
        url,
        data=xml_body.encode("utf-8"),
        headers={"Content-Type": "application/xml"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def test_tally_http_connection(host: str = "localhost", port: str = "9000") -> dict[str, Any]:
    xml_req = (
        '<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST>'
        '<TYPE>Collection</TYPE><ID>CompanyList</ID></HEADER>'
        '<BODY><DESC><STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT></STATICVARIABLES>'
        '<TDL><TDLMESSAGE><COLLECTION NAME="CompanyList"><TYPE>Company</TYPE><FETCH>Name</FETCH>'
        '</COLLECTION></TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>'
    )
    data = _post_tally_xml(host, port, xml_req, timeout=8)
    root = _parse_tally_xml(data)
    companies = []
    for c in root.findall(".//COMPANY"):
        nm = (c.attrib.get("NAME") or c.findtext("NAME") or "").strip()
        if nm:
            companies.append(nm)
    return {"connected": True, "companies": companies, "connection_string": f"http://{host}:{port} (Tally XML)"}


def fetch_trial_balance_via_tally_http(
    host: str = "localhost",
    port: str = "9000",
    company_name: str = "",
    debit_is_negative: bool = True,
) -> dict[str, Any]:
    xml_req = (
        '<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST>'
        '<TYPE>Collection</TYPE><ID>LedgerList</ID></HEADER>'
        '<BODY><DESC><STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT></STATICVARIABLES>'
        '<TDL><TDLMESSAGE><COLLECTION NAME="LedgerList"><TYPE>Ledger</TYPE>'
        '<FETCH>Name, Parent, OpeningBalance, ClosingBalance</FETCH>'
        '</COLLECTION></TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>'
    )
    data = _post_tally_xml(host, port, xml_req, timeout=20)
    root = _parse_tally_xml(data)
    raw_rows: list[tuple[Any, ...]] = []
    for l in root.findall(".//LEDGER"):
        name = (l.attrib.get("NAME") or l.findtext("NAME") or "").strip()
        parent = (l.findtext("PARENT") or "").strip()
        op = (l.findtext("OPENINGBALANCE") or "0").strip()
        cl = (l.findtext("CLOSINGBALANCE") or "0").strip()
        if name:
            raw_rows.append((name, parent, op, cl))
    return normalize_tally_odbc_rows(
        raw_rows,
        debit_is_negative=debit_is_negative,
        company_name=company_name,
    )


def test_tally_odbc_connection(
    dsn: str = "TallyODBC_9000",
    custom_conn_str: str = "",
    host: str = "localhost",
    port: str = "9000",
    driver: str = "Tally ODBC Driver",
) -> dict[str, Any]:
    """Test connectivity to Tally ODBC Server (with automatic Tally XML/HTTP fallback)."""
    try:
        pyodbc = _import_pyodbc()
        conn_str = build_tally_connection_string(dsn, custom_conn_str, host=host, port=port, driver=driver)
        conn = pyodbc.connect(conn_str, timeout=5)
        try:
            cur = conn.cursor()
            cur.execute("SELECT $Name FROM Company")
            companies = [str(r[0]).strip() for r in cur.fetchall() if r and r[0]]
            return {"connected": True, "companies": companies, "connection_string": conn_str}
        finally:
            conn.close()
    except Exception as odbc_exc:
        try:
            return test_tally_http_connection(host=host, port=port)
        except Exception as http_exc:
            raise RuntimeError(
                f"Could not connect to Tally via ODBC ({odbc_exc}) or Tally XML/HTTP at {host}:{port} ({http_exc}).\n\n"
                "Please ensure:\n"
                "1. TallyPrime is open with a company loaded (at Gateway of Tally).\n"
                "2. In TallyPrime: F1 (Help) → Settings → Connectivity → Client/Server → Enable ODBC = Yes, Port = 9000.\n"
                "3. If 'TallyODBC64_9000' is missing from Refresh DSNs, run regodbc64.exe as Administrator in your TallyPrime folder."
            ) from odbc_exc


def fetch_trial_balance_from_tally_odbc(
    dsn: str = "TallyODBC_9000",
    custom_conn_str: str = "",
    company_name: str = "",
    debit_is_negative: bool = True,
    host: str = "localhost",
    port: str = "9000",
    driver: str = "Tally ODBC Driver",
) -> dict[str, Any]:
    """
    Query Tally's Ledger table via ODBC (with automatic Tally XML/HTTP fallback if
    ODBC driver is not registered) and return normalized Trial Balance rows.
    """
    try:
        pyodbc = _import_pyodbc()
        conn_str = build_tally_connection_string(dsn, custom_conn_str, host=host, port=port, driver=driver)
        conn = pyodbc.connect(conn_str, timeout=10)
        try:
            cur = conn.cursor()
            sql = "SELECT $Name, $Parent, $OpeningBalance, $ClosingBalance FROM Ledger"
            cur.execute(sql)
            raw_rows = cur.fetchall()
        finally:
            conn.close()

        return normalize_tally_odbc_rows(
            raw_rows,
            debit_is_negative=debit_is_negative,
            company_name=company_name,
        )
    except Exception as odbc_exc:
        try:
            return fetch_trial_balance_via_tally_http(
                host=host,
                port=port,
                company_name=company_name,
                debit_is_negative=debit_is_negative,
            )
        except Exception as http_exc:
            raise RuntimeError(
                f"Could not fetch Trial Balance from Tally via ODBC ({odbc_exc}) or Tally XML/HTTP at {host}:{port} ({http_exc}).\n\n"
                "Please ensure:\n"
                "1. TallyPrime is open with a company loaded (at Gateway of Tally).\n"
                "2. In TallyPrime: F1 (Help) → Settings → Connectivity → Client/Server → Enable ODBC = Yes, Port = 9000.\n"
                "3. If 'TallyODBC64_9000' is missing from Refresh DSNs, run regodbc64.exe as Administrator in your TallyPrime folder."
            ) from odbc_exc


def normalize_tally_odbc_rows(
    raw_rows: list[tuple[Any, ...]],
    debit_is_negative: bool = True,
    company_name: str = "",
) -> dict[str, Any]:
    """
    Convert raw Tally ODBC tuples (Name, Parent, OpeningBalance, ClosingBalance)
    into validated Trial Balance rows for Genius FS Utility.
    """
    rows: list[dict[str, Any]] = []
    errors: list[str] = []
    warnings: list[str] = []
    cy_dr_total = ZERO
    cy_cr_total = ZERO

    for idx, rec in enumerate(raw_rows, start=1):
        name = str(rec[0]).strip() if len(rec) > 0 and rec[0] is not None else ""
        parent = str(rec[1]).strip() if len(rec) > 1 and rec[1] is not None else ""
        opening = to_decimal(rec[2] if len(rec) > 2 else 0)
        closing = to_decimal(rec[3] if len(rec) > 3 else 0)

        if not name:
            continue
        if closing == ZERO and opening == ZERO:
            continue

        if debit_is_negative:
            # Tally ODBC convention: negative = Debit, positive = Credit
            cy_dr = abs(closing) if closing < ZERO else ZERO
            cy_cr = closing if closing > ZERO else ZERO
        else:
            cy_dr = closing if closing > ZERO else ZERO
            cy_cr = abs(closing) if closing < ZERO else ZERO

        cy_dr_total += cy_dr
        cy_cr_total += cy_cr

        rows.append({
            "ledger_code": f"TLY-{idx:04d}",
            "ledger_name": name,
            "imported_group": parent,
            "sub_group": "",
            "cy_debit": str(cy_dr),
            "cy_credit": str(cy_cr),
            "py_debit": "0.00",
            "py_credit": "0.00",
            "opening_balance": str(opening),
            "closing_balance": str(closing),
            "current_non_current": "",
            "secured_unsecured": "",
            "related_party": "No",
            "msme_classification": "Non-MSME",
            "remarks": f"Imported via Tally ODBC ({company_name})" if company_name else "Imported via Tally ODBC",
        })

    cy_diff = cy_dr_total - cy_cr_total
    if not rows:
        errors.append("No non-zero ledgers returned from Tally ODBC.")
    elif cy_diff != ZERO:
        errors.append(f"Tally Trial Balance does not tally. Difference: Rs. {cy_diff:,.2f}")

    return {
        "rows": rows,
        "errors": errors,
        "warnings": warnings,
        "cy_debit_total": cy_dr_total,
        "cy_credit_total": cy_cr_total,
        "py_debit_total": ZERO,
        "py_credit_total": ZERO,
        "cy_diff": cy_diff,
        "py_diff": ZERO,
    }
