from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.core.money import D, amount_in_words, format_inr, money_str, round2
from app.paths import templates_dir

TEMPLATES = templates_dir()


def _format_amt(value: Any) -> str:
    """Thermal-friendly amount: no ₹, no float junk (e.g. 95.60 → 95.6, 40.00 → 40)."""
    n = round2(value)
    s = f"{n:.2f}"
    if s.endswith(".00"):
        return s[:-3]
    if s.endswith("0"):
        return s[:-1]
    return s


def _format_qty(value: Any) -> str:
    n = D(value)
    if n == n.to_integral_value():
        return str(int(n))
    return _format_amt(n)


env = Environment(
    loader=FileSystemLoader(str(TEMPLATES)),
    autoescape=select_autoescape(["html", "xml"]),
)
env.filters["inr"] = format_inr
env.filters["amt"] = _format_amt
env.filters["qty"] = _format_qty
env.filters["words"] = amount_in_words


def _render(name: str, ctx: dict[str, Any]) -> str:
    return env.get_template(name).render(**ctx)


def html_to_pdf(html: str) -> bytes:
    try:
        from weasyprint import HTML
        return HTML(string=html, base_url=str(TEMPLATES)).write_pdf()
    except Exception as exc:
        raise RuntimeError(
            f"PDF generation failed ({exc}). Install WeasyPrint system deps or use Docker."
        ) from exc


def _invoice_ctx(data: dict[str, Any]) -> dict[str, Any]:
    inv = data.get("invoice") or {}
    settings = data.get("settings") or {}
    items = data.get("items") or []
    if not inv.get("Mobile") and data.get("guest_mobile"):
        inv = {**inv, "Mobile": data["guest_mobile"]}

    cgst = D(inv.get("CGST") or 0)
    sgst = D(inv.get("SGST") or 0)
    disc = D(inv.get("Discount Amt") or 0)
    round_off = round2(inv.get("Round Off") or 0)
    mrp_sub = D(inv.get("Sub Total (MRP Items)") or 0)
    gst_sub = D(inv.get("Sub Total (GST Items)") or inv.get("Food Sub") or 0)
    taxable = D(inv.get("Taxable Value") or inv.get("Taxable") or 0)
    grand = D(inv.get("Grand Total") or 0)
    balance = D(inv.get("Balance") or 0)
    total_qty = D(inv.get("Total Qty") or 0)
    if total_qty == 0 and items:
        total_qty = sum((D(it.get("Qty") or 0) for it in items), D(0))

    # After discount, before GST (thermal "Net Cost")
    net_cost = taxable if taxable > 0 else round2(grand - round_off)

    cgst_pct = settings.get("CGST %") or "2.5"
    sgst_pct = settings.get("SGST %") or "2.5"

    return {
        **data,
        "invoice": inv,
        "cgst": money_str(cgst),
        "sgst": money_str(sgst),
        "cgst_pct": cgst_pct,
        "sgst_pct": sgst_pct,
        "gst_total": money_str(cgst + sgst),
        "mrp_sub": money_str(mrp_sub),
        "gst_sub": money_str(gst_sub),
        "round_off": money_str(round_off),
        "net_cost": money_str(net_cost),
        "total_qty": money_str(total_qty),
        "show_discount": disc > 0,
        "show_round_off": round_off != 0,
        "show_mrp_sub": mrp_sub > 0,
        "show_balance": balance > 0 and balance != grand,
    }


def invoice_pdf(data: dict[str, Any], *, thermal: bool = True) -> bytes:
    tpl = "invoice_thermal.html" if thermal else "invoice_a4.html"
    return html_to_pdf(_render(tpl, _invoice_ctx(data)))


def receipt_pdf(data: dict[str, Any], *, thermal: bool = True) -> bytes:
    tpl = "receipt_thermal.html" if thermal else "receipt_a4.html"
    return html_to_pdf(_render(tpl, data))


def statement_pdf(data: dict[str, Any]) -> bytes:
    return html_to_pdf(_render("statement_a4.html", data))
