"""TallyPrime Sales Voucher XML Generator, Live Company Pull & HTTP Push Client.

Features:
- Live TallyPrime XML Server query to pull currently open companies & detect the active company
- Valid <ENVELOPE> XML payloads with VOUCHER VCHTYPE="Sales" and balanced ALLLEDGERENTRIES.LIST
- Pre-push live company verification before sending vouchers to localhost:9000
"""

from __future__ import annotations

import hashlib
import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any, Iterable
from xml.dom import minidom

import requests

from config import DEFAULT_TALLY_URL, INDIAN_STATE_CODES
from .models import InvoiceRecord


_INVALID_NUMERIC_CHARREF_RE = re.compile(r"&#(x?[0-9a-fA-F]+);")
_RAW_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_BARE_AMP_RE = re.compile(r"&(?!amp;|lt;|gt;|quot;|apos;|#[0-9]+;|#x[0-9a-fA-F]+;)")


def sanitize_tally_xml(xml_text: str) -> str:
    """Strip TallyPrime invalid XML 1.0 control chars & char references (e.g. &#4;)."""
    if not xml_text:
        return ""

    def _replace_ref(match: re.Match[str]) -> str:
        raw_num = match.group(1)
        try:
            code = int(raw_num[1:], 16) if raw_num.lower().startswith("x") else int(raw_num, 10)
        except ValueError:
            return ""
        # Valid XML 1.0 character ranges: #x9 | #xA | #xD | [#x20-#xD7FF] | [#xE000-#xFFFD] | [#x10000-#x10FFFF]
        if code in (0x9, 0xA, 0xD) or (0x20 <= code <= 0xD7FF) or (0xE000 <= code <= 0xFFFD) or (0x10000 <= code <= 0x10FFFF):
            return match.group(0)
        return ""

    cleaned = _INVALID_NUMERIC_CHARREF_RE.sub(_replace_ref, xml_text)
    cleaned = _RAW_CTRL_RE.sub("", cleaned)
    cleaned = _BARE_AMP_RE.sub("&amp;", cleaned)
    return cleaned


def _clean_tally_value(text: str | None) -> str:
    if not text:
        return ""
    return _RAW_CTRL_RE.sub("", text).strip()


def _to_tally_date(ddmmyyyy: str) -> str:
    """Convert DD-MM-YYYY to Tally's YYYYMMDD format."""
    try:
        return datetime.strptime(ddmmyyyy.strip(), "%d-%m-%Y").strftime("%Y%m%d")
    except ValueError:
        return ddmmyyyy.replace("-", "")


def _add_sub(parent: ET.Element, tag: str, text: str) -> ET.Element:
    el = ET.SubElement(parent, tag)
    el.text = text
    return el


def _add_ledger_entry(
    voucher_el: ET.Element,
    ledger_name: str,
    amount: float,
    is_deemed_positive: bool,
    is_party_ledger: bool = False,
    bill_ref: str = "",
    tax_head_rate: float | None = None,
    sales_gst_info: dict[str, Any] | None = None,
) -> None:
    entry = ET.SubElement(voucher_el, "ALLLEDGERENTRIES.LIST")
    _add_sub(entry, "LEDGERNAME", ledger_name)
    _add_sub(entry, "GSTCLASS", "Not Applicable")
    _add_sub(entry, "ISDEEMEDPOSITIVE", "Yes" if is_deemed_positive else "No")
    _add_sub(entry, "LEDGERFROMITEM", "No")
    _add_sub(entry, "REMOVEZEROENTRIES", "No")
    _add_sub(entry, "ISPARTYLEDGER", "Yes" if is_party_ledger else "No")
    _add_sub(entry, "ISLASTDEEMEDPOSITIVE", "Yes" if is_deemed_positive else "No")
    if tax_head_rate is not None and tax_head_rate > 0:
        rt_list = ET.SubElement(entry, "RATEOFINVOICETAX.LIST", {"TYPE": "Number"})
        _add_sub(rt_list, "RATEOFINVOICETAX", f"{tax_head_rate:g}")
    if sales_gst_info:
        supply_kind = sales_gst_info.get("supply_kind", "Services")
        _add_sub(entry, "GSTAPPROPRIATETO", supply_kind)
        _add_sub(entry, "GSTOVRDNTAXABILITY", "Taxable")
        _add_sub(entry, "GSTOVRDNTYPEOFSUPPLY", supply_kind)
        if sales_gst_info.get("hsn"):
            _add_sub(entry, "GSTHSNNAME", str(sales_gst_info["hsn"]))
        if sales_gst_info.get("hsn_desc"):
            _add_sub(entry, "GSTHSNDESCRIPTION", str(sales_gst_info["hsn_desc"])[:120])
        gst_rate = float(sales_gst_info.get("gst_rate", 18.0))
        half_rate = round(gst_rate / 2.0, 2)
        for head, val_type, rval in (
            ("CGST", "Based on Value", f"{half_rate:g}"),
            ("SGST/UTGST", "Based on Value", f"{half_rate:g}"),
            ("IGST", "Based on Value", f"{gst_rate:g}"),
            ("Cess", "Not Applicable", "0"),
        ):
            rd = ET.SubElement(entry, "RATEDETAILS.LIST")
            _add_sub(rd, "GSTRATEDUTYHEAD", head)
            _add_sub(rd, "GSTRATEVALUATIONTYPE", val_type)
            _add_sub(rd, "GSTRATE", rval)
            _add_sub(rd, "GSTRATEPERUNIT", "0")
    _add_sub(entry, "AMOUNT", f"{amount:.2f}")
    if bill_ref:
        ba = ET.SubElement(entry, "BILLALLOCATIONS.LIST")
        _add_sub(ba, "NAME", bill_ref)
        _add_sub(ba, "BILLTYPE", "New Ref")
        _add_sub(ba, "AMOUNT", f"{amount:.2f}")


def parse_tally_companies_xml(xml_text: str) -> list[dict[str, Any]]:
    """Parse TallyPrime company collection or List of Companies XML response."""
    companies: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    root = ET.fromstring(sanitize_tally_xml(xml_text))

    # Pattern 1: TDL Collection <COMPANY NAME="..."> with optional <NAME>, <GSTIN>, <STARTINGFROM>
    for comp in root.findall(".//COMPANY"):
        name = _clean_tally_value(comp.attrib.get("NAME"))
        if not name:
            name_el = comp.find("NAME")
            if name_el is not None and name_el.text:
                name = _clean_tally_value(name_el.text)
        if not name:
            continue
        gstin_el = comp.find("GSTIN")
        if gstin_el is None:
            gstin_el = comp.find("PARTYGSTIN")
        start_el = comp.find("STARTINGFROM")
        key = name.lower()
        if key not in seen_names:
            seen_names.add(key)
            companies.append(
                {
                    "name": name,
                    "gstin": _clean_tally_value(gstin_el.text) if gstin_el is not None else "",
                    "starting_from": _clean_tally_value(start_el.text) if start_el is not None else "",
                }
            )

    # Pattern 2: Standard Tally 'List of Companies' -> <COMPANYNAME>...</COMPANYNAME>
    for el in root.findall(".//COMPANYNAME"):
        if el.text and _clean_tally_value(el.text):
            name = _clean_tally_value(el.text)
            key = name.lower()
            if key not in seen_names:
                seen_names.add(key)
                companies.append({"name": name, "gstin": "", "starting_from": ""})

    return companies


def parse_tally_active_company_xml(xml_text: str) -> str:
    """Extract currently active company name from a TDL SVCurrentCompany response."""
    root = ET.fromstring(sanitize_tally_xml(xml_text))
    for tag in ("CURRENTCOMPANY", "SVCURRENTCOMPANY", "CURCOMPANY"):
        el = root.find(f".//{tag}")
        if el is not None and el.text and _clean_tally_value(el.text):
            return _clean_tally_value(el.text)
    return ""


def fetch_live_tally_companies(tally_url: str = DEFAULT_TALLY_URL, timeout: float = 5.0) -> dict[str, Any]:
    """Query TallyPrime XML server to pull open companies and detect which company is live.

    Returns a dictionary containing:
      - online: bool
      - tally_url: str
      - active_company: str
      - open_companies: list[str]
      - company_details: list[dict]
      - message: str
    """
    url = (tally_url or DEFAULT_TALLY_URL).strip()
    headers = {"Content-Type": "application/xml; charset=utf-8"}

    collection_req = """<?xml version="1.0" encoding="utf-8"?>
<ENVELOPE>
  <HEADER>
    <VERSION>1</VERSION>
    <TALLYREQUEST>Export</TALLYREQUEST>
    <TYPE>Collection</TYPE>
    <ID>LiveOpenCompanies</ID>
  </HEADER>
  <BODY>
    <DESC>
      <STATICVARIABLES>
        <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
      </STATICVARIABLES>
      <TDL>
        <TDLMESSAGE>
          <COLLECTION NAME="LiveOpenCompanies" ISINITIALIZE="Yes">
            <TYPE>Company</TYPE>
            <FETCH>NAME, STARTINGFROM, GSTIN</FETCH>
          </COLLECTION>
        </TDLMESSAGE>
      </TDL>
    </DESC>
  </BODY>
</ENVELOPE>"""

    list_companies_req = """<?xml version="1.0" encoding="utf-8"?>
<ENVELOPE>
  <HEADER>
    <TALLYREQUEST>Export Data</TALLYREQUEST>
  </HEADER>
  <BODY>
    <EXPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>List of Companies</REPORTNAME>
        <STATICVARIABLES>
          <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
        </STATICVARIABLES>
      </REQUESTDESC>
    </EXPORTDATA>
  </BODY>
</ENVELOPE>"""

    active_company_req = """<?xml version="1.0" encoding="utf-8"?>
<ENVELOPE>
  <HEADER>
    <VERSION>1</VERSION>
    <TALLYREQUEST>Export</TALLYREQUEST>
    <TYPE>Data</TYPE>
    <ID>LiveCurrentCompanyReport</ID>
  </HEADER>
  <BODY>
    <DESC>
      <STATICVARIABLES>
        <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
      </STATICVARIABLES>
      <TDL>
        <TDLMESSAGE>
          <REPORT NAME="LiveCurrentCompanyReport">
            <FORMS>LiveCurrentCompanyForm</FORMS>
          </REPORT>
          <FORM NAME="LiveCurrentCompanyForm">
            <PARTS>LiveCurrentCompanyPart</PARTS>
          </FORM>
          <PART NAME="LiveCurrentCompanyPart">
            <LINES>LiveCurrentCompanyLine</LINES>
          </PART>
          <LINE NAME="LiveCurrentCompanyLine">
            <FIELDS>CurrentCompany</FIELDS>
          </LINE>
          <FIELD NAME="CurrentCompany">
            <SET>##SVCurrentCompany</SET>
            <XMLTAG>CURRENTCOMPANY</XMLTAG>
          </FIELD>
        </TDLMESSAGE>
      </TDL>
    </DESC>
  </BODY>
</ENVELOPE>"""

    try:
        resp = requests.post(url, data=collection_req.encode("utf-8"), headers=headers, timeout=timeout)
        resp.raise_for_status()
        companies = parse_tally_companies_xml(resp.text)

        # Fallback to List of Companies if Collection returned empty
        if not companies:
            resp2 = requests.post(url, data=list_companies_req.encode("utf-8"), headers=headers, timeout=timeout)
            resp2.raise_for_status()
            companies = parse_tally_companies_xml(resp2.text)

        active_company = ""
        try:
            resp_act = requests.post(url, data=active_company_req.encode("utf-8"), headers=headers, timeout=timeout)
            if resp_act.ok:
                active_company = parse_tally_active_company_xml(resp_act.text)
        except Exception:
            pass

        if not active_company and len(companies) == 1:
            active_company = companies[0]["name"]

        for comp in companies:
            comp["is_active"] = bool(active_company and comp["name"].lower() == active_company.lower())

        open_names = [c["name"] for c in companies]
        if not open_names:
            return {
                "online": True,
                "tally_url": url,
                "active_company": active_company,
                "open_companies": [],
                "company_details": [],
                "message": "TallyPrime responded, but no company is currently open/loaded in Tally.",
            }

        return {
            "online": True,
            "tally_url": url,
            "active_company": active_company,
            "open_companies": open_names,
            "company_details": companies,
            "message": (
                f"TallyPrime is LIVE at {url}. Open companies: {len(open_names)} | "
                f"Active company: {active_company or open_names[0]}"
            ),
        }
    except requests.exceptions.ConnectionError:
        return {
            "online": False,
            "tally_url": url,
            "active_company": "",
            "open_companies": [],
            "company_details": [],
            "message": (
                f"TallyPrime is not reachable at {url}. "
                "Open TallyPrime and enable XML Server (F1 -> Settings -> Connectivity -> Client/Server: Port 9000)."
            ),
        }
    except Exception as exc:
        return {
            "online": False,
            "tally_url": url,
            "active_company": "",
            "open_companies": [],
            "company_details": [],
            "message": f"Failed to query TallyPrime at {url}: {exc}",
        }


def parse_tally_ledger_names_xml(xml_text: str) -> list[dict[str, str]]:
    """Parse ONLY ledger names and parent groups from Tally XML (no balances/transactions)."""
    root = ET.fromstring(sanitize_tally_xml(xml_text))
    ledgers: list[dict[str, str]] = []
    seen: set[str] = set()

    for el in root.findall(".//LEDGER"):
        name = _clean_tally_value(el.attrib.get("NAME"))
        if not name:
            n_el = el.find("NAME")
            if n_el is not None and n_el.text:
                name = _clean_tally_value(n_el.text)
        if not name:
            continue
        p_el = el.find("PARENT")
        parent = _clean_tally_value(p_el.text) if p_el is not None and p_el.text else ""
        key = name.lower()
        if key not in seen:
            seen.add(key)
            ledgers.append({"ledger_name": name, "parent_group": parent})

    # Fallback if Tally returns <LEDGERNAME> tags
    for el in root.findall(".//LEDGERNAME"):
        cleaned = _clean_tally_value(el.text)
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            ledgers.append({"ledger_name": cleaned, "parent_group": ""})

    return ledgers


def fetch_tally_ledger_names_only(
    tally_url: str = DEFAULT_TALLY_URL,
    tally_company_name: str = "",
    timeout: float = 8.0,
) -> dict[str, Any]:
    """Pull ONLY ledger names (and parent group) from TallyPrime—NO balances or transactions."""
    url = (tally_url or DEFAULT_TALLY_URL).strip()
    safe_company = html.escape(tally_company_name.strip(), quote=False)
    company_var = f"<SVCURRENTCOMPANY>{safe_company}</SVCURRENTCOMPANY>" if safe_company else ""
    req_xml = f"""<?xml version="1.0" encoding="utf-8"?>
<ENVELOPE>
  <HEADER>
    <VERSION>1</VERSION>
    <TALLYREQUEST>Export</TALLYREQUEST>
    <TYPE>Collection</TYPE>
    <ID>TallyLedgerNamesOnly</ID>
  </HEADER>
  <BODY>
    <DESC>
      <STATICVARIABLES>
        <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
        {company_var}
      </STATICVARIABLES>
      <TDL>
        <TDLMESSAGE>
          <COLLECTION NAME="TallyLedgerNamesOnly" ISINITIALIZE="Yes">
            <TYPE>Ledger</TYPE>
            <FETCH>NAME, PARENT</FETCH>
          </COLLECTION>
        </TDLMESSAGE>
      </TDL>
    </DESC>
  </BODY>
</ENVELOPE>"""
    try:
        resp = requests.post(
            url,
            data=req_xml.encode("utf-8"),
            headers={"Content-Type": "application/xml; charset=utf-8"},
            timeout=timeout,
        )
        resp.raise_for_status()
        ledgers = parse_tally_ledger_names_xml(resp.text)
        return {
            "online": True,
            "count": len(ledgers),
            "ledgers": ledgers,
            "message": f"Pulled {len(ledgers)} ledger name(s) from TallyPrime (names only, no balances/transactions).",
        }
    except requests.exceptions.ConnectionError:
        return {
            "online": False,
            "count": 0,
            "ledgers": [],
            "message": f"TallyPrime is offline at {url}. Open TallyPrime (Port 9000) to pull ledger names.",
        }
    except Exception as exc:
        return {
            "online": False,
            "count": 0,
            "ledgers": [],
            "message": f"Failed to pull Tally ledger names: {exc}",
        }


def _resolve_invoice_source_value(inv: InvoiceRecord, source_col: str) -> str:
    col = (source_col or "").strip()
    if not col:
        return ""
    if col == "line_items.description":
        return "; ".join(i.description for i in inv.line_items if i.description)[:160]
    if col == "line_items.hsn_sac":
        return ", ".join(sorted({i.hsn_sac for i in inv.line_items if i.hsn_sac}))
    val = getattr(inv, col, "")
    return str(val or "")


def build_tally_sales_xml(
    invoices: Iterable[InvoiceRecord],
    tally_company_name: str,
    column_mappings: list[dict[str, Any]] | None = None,
    supplier_gstin: str = "",
    supplier_state_code: str = "",
) -> tuple[str, int]:
    """Generate formatted TallyPrime Import XML for approved invoices."""
    col_map: dict[str, dict[str, Any]] = {
        m["tally_field"]: m for m in (column_mappings or []) if m.get("tally_field")
    }
    envelope = ET.Element("ENVELOPE")
    header = ET.SubElement(envelope, "HEADER")
    _add_sub(header, "TALLYREQUEST", "Import Data")

    body = ET.SubElement(envelope, "BODY")
    import_data = ET.SubElement(body, "IMPORTDATA")
    req_desc = ET.SubElement(import_data, "REQUESTDESC")
    _add_sub(req_desc, "REPORTNAME", "Vouchers")
    static_vars = ET.SubElement(req_desc, "STATICVARIABLES")
    _add_sub(static_vars, "SVCURRENTCOMPANY", tally_company_name)

    req_data = ET.SubElement(import_data, "REQUESTDATA")

    def mapped_text(field: str, fallback: str) -> str:
        rule = col_map.get(field)
        if rule and rule.get("invoice_source_col"):
            resolved = _resolve_invoice_source_value(inv, rule["invoice_source_col"])
            if resolved:
                return resolved
        if rule and rule.get("default_tally_ledger"):
            return str(rule["default_tally_ledger"])
        return fallback

    def mapped_ledger(field: str, inv_val: str | None, fallback: str) -> str:
        if inv_val and inv_val.strip():
            return inv_val.strip()
        rule = col_map.get(field)
        if rule and rule.get("default_tally_ledger"):
            return str(rule["default_tally_ledger"]).strip()
        return fallback

    count = 0
    for inv in invoices:
        count += 1
        tally_date = _to_tally_date(inv.invoice_date)
        tally_msg = ET.SubElement(req_data, "TALLYMESSAGE", {"xmlns:UDF": "TallyUDF"})
        vch_seed = f"{tally_company_name}|{tally_date}|{inv.invoice_number}|{inv.recipient_gstin or ''}|{inv.invoice_total:.2f}"
        vch_guid = hashlib.sha1(vch_seed.encode("utf-8")).hexdigest()
        voucher = ET.SubElement(
            tally_msg,
            "VOUCHER",
            {"VCHTYPE": "Sales", "ACTION": "Create", "OBJVIEW": "Accounting Voucher View", "REMOTEID": vch_guid},
        )
        _add_sub(voucher, "GUID", vch_guid)
        _add_sub(voucher, "REMOTEID", vch_guid)
        vch_no = mapped_text("VOUCHERNUMBER", inv.invoice_number)
        ref_no = mapped_text("REFERENCE", inv.invoice_number)
        party_name = mapped_ledger(
            "PARTYLEDGERNAME", inv.party_ledger or inv.recipient_name, "Sundry Debtors"
        )
        party_gstin = mapped_text("PARTYGSTIN", inv.recipient_gstin or "")
        pos_val = mapped_text("PLACEOFSUPPLY", inv.place_of_supply_name or inv.place_of_supply_code)
        narr_extra = mapped_text("NARRATION", "")
        narration = (
            f"{narr_extra} | {inv.source_file} | GSTR-1: {inv.gstr1_table}"
            if narr_extra
            else f"Auto-imported from {inv.source_file} | GSTR-1 Table: {inv.gstr1_table}"
        )

        cmp_gstin = (inv.supplier_gstin or supplier_gstin or "").strip().upper()
        cmp_sc = (inv.supplier_state_code or supplier_state_code or (cmp_gstin[:2] if len(cmp_gstin) >= 2 else "") or "27").zfill(2)
        cmp_state = INDIAN_STATE_CODES.get(cmp_sc, "")
        pos_state_name = INDIAN_STATE_CODES.get((inv.place_of_supply_code or "").zfill(2), pos_val)

        _add_sub(voucher, "DATE", tally_date)
        _add_sub(voucher, "EFFECTIVEDATE", tally_date)
        _add_sub(voucher, "VOUCHERTYPENAME", "Sales")
        _add_sub(voucher, "VOUCHERTYPEORIGNAME", "Sales")
        _add_sub(voucher, "NUMBERINGSTYLE", "Manual")
        _add_sub(voucher, "VOUCHERNUMBER", vch_no)
        _add_sub(voucher, "REFERENCE", ref_no)
        _add_sub(voucher, "PERSISTEDVIEW", "Accounting Voucher View")
        _add_sub(voucher, "ISINVOICE", "Yes")
        _add_sub(voucher, "ISOPTIONAL", "No")
        _add_sub(voucher, "ISCANCELLED", "No")
        _add_sub(voucher, "ISDELETED", "No")
        _add_sub(voucher, "ISGSTOVERRIDDEN", "No")
        _add_sub(voucher, "COUNTRYOFRESIDENCE", "India")
        if pos_state_name:
            _add_sub(voucher, "STATENAME", pos_state_name)
        if cmp_gstin:
            _add_sub(voucher, "CMPGSTIN", cmp_gstin)
            _add_sub(voucher, "CMPGSTREGISTRATIONTYPE", "Regular")
        if cmp_state:
            _add_sub(voucher, "CMPGSTSTATE", cmp_state)
        _add_sub(voucher, "PARTYLEDGERNAME", party_name)
        _add_sub(voucher, "PARTYGSTIN", party_gstin)
        _add_sub(voucher, "PLACEOFSUPPLY", pos_val)
        _add_sub(
            voucher,
            "GSTREGISTRATIONTYPE",
            "Regular" if inv.recipient_gstin else "Unregistered/Consumer",
        )
        _add_sub(voucher, "NARRATION", narration)

        party_debit = -round(float(inv.invoice_total), 2)
        sales_credit = round(float(inv.taxable_value), 2)
        cgst_credit = round(float(inv.cgst_amount), 2)
        sgst_credit = round(float(inv.sgst_amount), 2)
        igst_credit = round(float(inv.igst_amount), 2)
        cess_credit = round(float(inv.cess_amount), 2)

        running_sum = round(
            party_debit + sales_credit + cgst_credit + sgst_credit + igst_credit + cess_credit,
            2,
        )
        residual_round_off = round(-running_sum, 2)

        li0 = inv.line_items[0] if inv.line_items else None
        hsn_code = (li0.hsn_sac if li0 else "") or "9983"
        hsn_desc = (li0.description if li0 else "") or "Services / Goods"
        uqc_val = ((li0.uqc if li0 else "") or "SER").upper()
        supply_kind = "Goods" if uqc_val not in ("SER", "OTH") and not hsn_code.startswith("99") else "Services"
        gst_rate = float(li0.gst_rate) if (li0 and li0.gst_rate > 0) else (
            round(((cgst_credit + sgst_credit + igst_credit) / sales_credit) * 100, 1) if sales_credit > 0 else 18.0
        )

        _add_ledger_entry(
            voucher,
            party_name,
            party_debit,
            is_deemed_positive=True,
            is_party_ledger=True,
            bill_ref=vch_no or ref_no or "New Ref",
        )
        _add_ledger_entry(
            voucher,
            mapped_ledger("SALES_LEDGER", inv.sales_ledger, "GST Sales"),
            sales_credit,
            is_deemed_positive=False,
            sales_gst_info={
                "supply_kind": supply_kind,
                "hsn": hsn_code,
                "hsn_desc": hsn_desc,
                "gst_rate": gst_rate,
            },
        )
        if cgst_credit > 0:
            _add_ledger_entry(
                voucher,
                mapped_ledger("CGST_LEDGER", inv.cgst_ledger, "Output CGST"),
                cgst_credit,
                is_deemed_positive=False,
                tax_head_rate=round(gst_rate / 2.0, 2),
            )
        if sgst_credit > 0:
            _add_ledger_entry(
                voucher,
                mapped_ledger("SGST_LEDGER", inv.sgst_ledger, "Output SGST"),
                sgst_credit,
                is_deemed_positive=False,
                tax_head_rate=round(gst_rate / 2.0, 2),
            )
        if igst_credit > 0:
            _add_ledger_entry(
                voucher,
                mapped_ledger("IGST_LEDGER", inv.igst_ledger, "Output IGST"),
                igst_credit,
                is_deemed_positive=False,
                tax_head_rate=gst_rate,
            )
        if cess_credit > 0:
            _add_ledger_entry(
                voucher,
                "Output GST Cess",
                cess_credit,
                is_deemed_positive=False,
            )
        if abs(residual_round_off) >= 0.01:
            _add_ledger_entry(
                voucher,
                mapped_ledger("ROUNDOFF_LEDGER", inv.round_off_ledger, "Round Off"),
                residual_round_off,
                is_deemed_positive=(residual_round_off < 0),
            )

    raw_xml = ET.tostring(envelope, encoding="utf-8")
    pretty_xml = minidom.parseString(raw_xml).toprettyxml(indent="  ", encoding="utf-8").decode("utf-8")
    return pretty_xml, count


_TALLY_ERR_COUNT_RE = re.compile(r"<(?:ERRORS|EXCEPTIONS)>\s*([1-9]\d*)\s*</(?:ERRORS|EXCEPTIONS)>", re.IGNORECASE)


def push_xml_to_tally(xml_payload: str, tally_url: str = DEFAULT_TALLY_URL) -> tuple[bool, str]:
    """Push Tally Import XML directly to a running TallyPrime XML server."""
    try:
        resp = requests.post(
            tally_url,
            data=xml_payload.encode("utf-8"),
            headers={"Content-Type": "application/xml; charset=utf-8"},
            timeout=10,
        )
        resp.raise_for_status()
        body = resp.text.strip()
        if "<LINEERROR>" in body or _TALLY_ERR_COUNT_RE.search(body):
            return False, f"Tally returned an error response:\n{html.unescape(body[:600])}"
        m_cr = re.search(r"<CREATED>\s*(\d+)\s*</CREATED>", body, re.IGNORECASE)
        m_al = re.search(r"<ALTERED>\s*(\d+)\s*</ALTERED>", body, re.IGNORECASE)
        m_vid = re.search(r"<LASTVCHID>\s*(\d+)\s*</LASTVCHID>", body, re.IGNORECASE)
        cr = int(m_cr.group(1)) if m_cr else 0
        al = int(m_al.group(1)) if m_al else 0
        vid = m_vid.group(1) if m_vid else "-"
        note = ""
        if cr == 0 and al > 0:
            note = "\nNote: Existing Tally voucher(s) matched & updated (check Voucher Date / Period Alt+F2 in Tally Day Book)."
        return True, (
            f"TallyPrime accepted XML (Created: {cr}, Altered: {al}, Last Voucher ID: {vid}){note}\n\n"
            f"{html.unescape(body[:600])}"
        )
    except requests.exceptions.ConnectionError:
        return (
            False,
            f"Could not connect to TallyPrime at {tally_url}. "
            "Ensure TallyPrime is running with XML Server enabled on port 9000, or use 'Export Tally XML File'.",
        )
    except Exception as exc:
        return False, f"Tally HTTP push failed: {exc}"
