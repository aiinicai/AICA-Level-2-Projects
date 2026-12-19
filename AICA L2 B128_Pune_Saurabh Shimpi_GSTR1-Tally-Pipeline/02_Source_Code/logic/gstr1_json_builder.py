"""GST Offline Tool Compatible GSTR-1 JSON Builder.

Generates statutory GSTR-1 JSON payloads covering:
- Table 4A (b2b): Grouped by recipient GSTIN (ctin) -> invoices -> rate buckets
- Table 5 (b2cl): Unregistered inter-state invoices > Rs. 2,50,000 grouped by POS
- Table 7 (b2cs): Auto-aggregated by (supply_type, pos, gst_rate)
- Table 12 (hsn): Aggregated HSN summary by (hsn_sc, uqc, rt)
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime
from typing import Any, Iterable

from .models import InvoiceRecord


def infer_filing_period(invoices: list[InvoiceRecord]) -> str:
    """Infer MMYYYY filing period from the first valid invoice date."""
    for inv in invoices:
        try:
            dt = datetime.strptime(inv.invoice_date, "%d-%m-%Y")
            return dt.strftime("%m%Y")
        except ValueError:
            continue
    return datetime.now().strftime("%m%Y")


def _build_rate_buckets(inv: InvoiceRecord) -> list[dict[str, Any]]:
    """Aggregate an invoice's line items by GST rate for GST Portal JSON format."""
    if not inv.line_items:
        total_tax = inv.cgst_amount + inv.sgst_amount + inv.igst_amount
        rt = round((total_tax / inv.taxable_value) * 100, 1) if inv.taxable_value > 0 else 18.0
        det: dict[str, Any] = {
            "txval": round(inv.taxable_value, 2),
            "rt": rt,
            "csamt": round(inv.cess_amount, 2),
        }
        if inv.supply_type == "INTER":
            det["iamt"] = round(inv.igst_amount, 2)
        else:
            det["camt"] = round(inv.cgst_amount, 2)
            det["samt"] = round(inv.sgst_amount, 2)
        return [{"num": int(rt * 100) + 1, "itm_det": det}]

    by_rate: dict[float, dict[str, float]] = defaultdict(
        lambda: {"txval": 0.0, "camt": 0.0, "samt": 0.0, "iamt": 0.0, "csamt": 0.0}
    )
    for item in inv.line_items:
        r = float(item.gst_rate)
        by_rate[r]["txval"] += float(item.taxable_value)
        by_rate[r]["camt"] += float(item.cgst_amount)
        by_rate[r]["samt"] += float(item.sgst_amount)
        by_rate[r]["iamt"] += float(item.igst_amount)
        by_rate[r]["csamt"] += float(item.cess_amount)

    items_out: list[dict[str, Any]] = []
    for idx, (rt, vals) in enumerate(sorted(by_rate.items()), start=1):
        det = {
            "txval": round(vals["txval"], 2),
            "rt": rt,
            "csamt": round(vals["csamt"], 2),
        }
        if inv.supply_type == "INTER":
            det["iamt"] = round(vals["iamt"], 2)
        else:
            det["camt"] = round(vals["camt"], 2)
            det["samt"] = round(vals["samt"], 2)
        items_out.append({"num": int(rt * 100) + idx, "itm_det": det})
    return items_out


def build_gstr1_json(
    invoices: Iterable[InvoiceRecord],
    supplier_gstin: str,
    filing_period: str | None = None,
    gross_turnover: float = 0.0,
) -> dict[str, Any]:
    """Compile approved invoices into a GSTR-1 JSON payload."""
    inv_list = list(invoices)
    fp = filing_period or infer_filing_period(inv_list)

    b2b_grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    b2cl_grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    b2cs_grouped: dict[tuple[str, str, float], dict[str, float]] = defaultdict(
        lambda: {"txval": 0.0, "camt": 0.0, "samt": 0.0, "iamt": 0.0, "csamt": 0.0}
    )
    hsn_grouped: dict[tuple[str, str, float], dict[str, Any]] = {}

    total_taxable = 0.0

    for inv in inv_list:
        total_taxable += float(inv.taxable_value)

        # Table 4A: B2B
        if inv.gstr1_table == "4A_B2B" and inv.recipient_gstin:
            b2b_grouped[inv.recipient_gstin].append(
                {
                    "inum": inv.invoice_number,
                    "idt": inv.invoice_date,
                    "val": round(inv.invoice_total, 2),
                    "pos": inv.place_of_supply_code,
                    "rchrg": "Y" if inv.reverse_charge else "N",
                    "inv_typ": inv.invoice_type or "R",
                    "itms": _build_rate_buckets(inv),
                }
            )

        # Table 5: B2CL (Unregistered, Inter-state, > 2.5L)
        elif inv.gstr1_table == "5_B2CL":
            b2cl_grouped[inv.place_of_supply_code].append(
                {
                    "inum": inv.invoice_number,
                    "idt": inv.invoice_date,
                    "val": round(inv.invoice_total, 2),
                    "itms": _build_rate_buckets(inv),
                }
            )

        # Table 7: B2CS (Aggregated by supply_type, POS, rate)
        elif inv.gstr1_table == "7_B2CS":
            for bucket in _build_rate_buckets(inv):
                det = bucket["itm_det"]
                key = (inv.supply_type, inv.place_of_supply_code, float(det["rt"]))
                b2cs_grouped[key]["txval"] += float(det["txval"])
                b2cs_grouped[key]["camt"] += float(det.get("camt", 0.0))
                b2cs_grouped[key]["samt"] += float(det.get("samt", 0.0))
                b2cs_grouped[key]["iamt"] += float(det.get("iamt", 0.0))
                b2cs_grouped[key]["csamt"] += float(det.get("csamt", 0.0))

        # Table 12: HSN Summary across all exported invoices (with header fallback if line_items empty)
        if inv.line_items:
            hsn_entries = [
                (
                    item.hsn_sac or "9983",
                    item.description[:30] if item.description else "Goods/Services",
                    item.uqc or "NOS",
                    float(item.quantity),
                    float(item.gst_rate),
                    float(item.taxable_value),
                    float(item.igst_amount),
                    float(item.cgst_amount),
                    float(item.sgst_amount),
                    float(item.cess_amount),
                )
                for item in inv.line_items
            ]
        else:
            tot_tax = inv.cgst_amount + inv.sgst_amount + inv.igst_amount
            inferred_rt = round((tot_tax / inv.taxable_value) * 100, 1) if inv.taxable_value > 0 else 18.0
            hsn_entries = [
                (
                    "9983",
                    "Taxable Supplies",
                    "OTH",
                    1.0,
                    inferred_rt,
                    float(inv.taxable_value),
                    float(inv.igst_amount),
                    float(inv.cgst_amount),
                    float(inv.sgst_amount),
                    float(inv.cess_amount),
                )
            ]

        for hsn_code, hsn_desc, uqc, qty, rt, txval, iamt, camt, samt, csamt in hsn_entries:
            hkey = (hsn_code, uqc, rt)
            if hkey not in hsn_grouped:
                hsn_grouped[hkey] = {
                    "hsn_sc": hsn_code,
                    "desc": hsn_desc,
                    "uqc": uqc,
                    "qty": 0.0,
                    "rt": rt,
                    "txval": 0.0,
                    "iamt": 0.0,
                    "camt": 0.0,
                    "samt": 0.0,
                    "csamt": 0.0,
                    "val": 0.0,
                }
            rec = hsn_grouped[hkey]
            rec["qty"] += qty
            rec["txval"] += txval
            rec["iamt"] += iamt
            rec["camt"] += camt
            rec["samt"] += samt
            rec["csamt"] += csamt
            rec["val"] += txval + iamt + camt + samt + csamt

    b2b_list = [{"ctin": ctin, "inv": invs} for ctin, invs in sorted(b2b_grouped.items())]
    b2cl_list = [{"pos": pos, "inv": invs} for pos, invs in sorted(b2cl_grouped.items())]

    b2cs_list: list[dict[str, Any]] = []
    for (sply_ty, pos, rt), vals in sorted(b2cs_grouped.items()):
        entry: dict[str, Any] = {
            "sply_ty": sply_ty,
            "rt": rt,
            "typ": "OE",
            "pos": pos,
            "txval": round(vals["txval"], 2),
            "csamt": round(vals["csamt"], 2),
        }
        if sply_ty == "INTER":
            entry["iamt"] = round(vals["iamt"], 2)
        else:
            entry["camt"] = round(vals["camt"], 2)
            entry["samt"] = round(vals["samt"], 2)
        b2cs_list.append(entry)

    hsn_data: list[dict[str, Any]] = []
    for idx, (_, rec) in enumerate(sorted(hsn_grouped.items()), start=1):
        hsn_data.append(
            {
                "num": idx,
                "hsn_sc": rec["hsn_sc"],
                "desc": rec["desc"],
                "uqc": rec["uqc"],
                "qty": round(rec["qty"], 2),
                "rt": rec["rt"],
                "txval": round(rec["txval"], 2),
                "iamt": round(rec["iamt"], 2),
                "camt": round(rec["camt"], 2),
                "samt": round(rec["samt"], 2),
                "csamt": round(rec["csamt"], 2),
                "val": round(rec["val"], 2),
            }
        )

    payload: dict[str, Any] = {
        "gstin": supplier_gstin,
        "fp": fp,
        "gt": round(gross_turnover or total_taxable, 2),
        "cur_gt": round(total_taxable, 2),
        "b2b": b2b_list,
        "b2cl": b2cl_list,
        "b2cs": b2cs_list,
        "hsn": {"data": hsn_data},
    }
    return payload


def build_gstr1_json_string(
    invoices: Iterable[InvoiceRecord],
    supplier_gstin: str,
    filing_period: str | None = None,
    gross_turnover: float = 0.0,
) -> str:
    payload = build_gstr1_json(invoices, supplier_gstin, filing_period, gross_turnover=gross_turnover)
    return json.dumps(payload, indent=2, ensure_ascii=False)
