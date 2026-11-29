"""OCR-based financial document extraction."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from cfo_system.ocr import available_engines, extract_text, parse_invoice, validate_invoice
from cfo_system.ocr.bank import parse_bank_statement, reconcile
from ui import theme
from ui.common import show_table, M


def _bank_balance(world):
    fm, p = world.fm, world.period
    t = fm.tb[fm.tb["Period"] == p].merge(fm.mapping[["Code", "FS Line"]], on="Code")
    t = t[(t["FS Line"] == "Cash & bank") & ~t["Name"].str.contains("petty|in hand", case=False, na=False)]
    return float(t["Balance"].sum())


def render(world, review):
    eng = available_engines()
    theme.hero("Document Intelligence (OCR)", "Read invoices and bank statements, extract fields, run payment controls", [k for k, v in eng.items() if v] or ["no engine"])
    up = st.file_uploader("Upload invoices (PDF, PNG, JPG) or a bank statement", type=["pdf", "png", "jpg", "jpeg"], accept_multiple_files=True, key="ocr_up")
    docs = {u.name: u.getvalue() for u in up} if up else {}
    src = st.radio("Documents to process", ["Sample documents (6 invoices + bank statement)", "My uploads"], horizontal=True, key="ocr_src", index=0 if not docs else 1)
    use = world.docs if src.startswith("Sample") else docs
    if not use:
        st.info("Upload documents or use the sample set." if src.startswith("My") else "No sample documents are loaded.")
        return
    prefer = st.selectbox("OCR engine (scanned documents)", ["auto", "rapidocr", "tesseract"], key="ocr_eng")
    known, regs, store = set(), [], {}
    for name, data in use.items():
        if "bank" in name.lower() and "statement" in name.lower():
            continue
        r = extract_text(name, data, prefer)
        inv = parse_invoice(r.text, name, r.engine, r.confidence)
        v = validate_invoice(inv, world.vendor_master, known, world.kb)
        known.add(("".join(c for c in inv.vendor.lower() if c.isalnum()), "".join(c for c in inv.number.lower() if c.isalnum())))
        nh = int((v["Severity"] == "High").sum())
        status = "BLOCK" if nh else "Review" if (v["Severity"] == "Medium").any() else "Clear"
        regs.append({"File": name, "Engine": r.engine, "OCR confidence": r.confidence or 0.0, "Vendor": inv.vendor, "Invoice no": inv.number, "Total": inv.total, "Status": status, "High": nh})
        store[name] = (r, inv, v)
    reg = pd.DataFrame(regs)
    c = st.columns(4)
    with c[0]: theme.kpi("Documents read", str(len(reg)), "")
    with c[1]: theme.kpi("Blocked", str((reg["Status"] == "BLOCK").sum()), "do not pay", "bad" if (reg["Status"] == "BLOCK").any() else "good")
    with c[2]: theme.kpi("Amount held", f"OMR {reg.loc[reg['Status']=='BLOCK','Total'].sum():,.0f}", "invoice value on hold")
    with c[3]: theme.kpi("Clear to pay", str((reg["Status"] == "Clear").sum()), "", "good")
    theme.section("Document register")
    show_table(reg.set_index("File"), scale=False, raw_cols=("Total", "High"), dec2=("OCR confidence",), status_col="Status", height="auto")
    theme.section("Inspect a document")
    sel = st.selectbox("Document", list(store), key="ocr_sel")
    r, inv, v = store[sel]
    a, b = st.columns([1, 1.1])
    with a:
        if sel.lower().endswith((".png", ".jpg", ".jpeg")):
            st.image(use[sel], caption="Scanned image (as uploaded)", width="stretch")
        st.markdown(f"**Engine:** {r.engine}" + (f" | confidence {r.confidence:.0%}" if r.confidence else "") + f" | pages {r.pages}")
        for n in r.notes:
            st.caption(n)
        with st.expander("Raw OCR text"):
            st.code(r.text)
    with b:
        st.markdown("**Extracted fields**")
        show_table(pd.DataFrame({"Value": {k: ("-" if x is None else str(x)) for k, x in inv.fields().items()}}), scale=False, height="auto")
        if inv.items:
            st.markdown("**Line items**")
            show_table(pd.DataFrame(inv.items).set_index("Description"), scale=False, raw_cols=("Qty", "Unit price", "Amount"), dec2=("Unit price", "Amount"), height="auto")
    st.markdown("**Payment controls**")
    show_table(v.set_index("Check"), scale=False, status_col="Severity", height="auto")
    bank = [n for n in use if "bank" in n.lower() and "statement" in n.lower()]
    if bank:
        theme.section("Bank statement reconciliation")
        rr = extract_text(bank[0], use[bank[0]], prefer)
        st_ = parse_bank_statement(rr.text)
        rc = reconcile(st_, _bank_balance(world))
        c = st.columns(3)
        with c[0]: theme.kpi("Statement closing balance", f"{rc['statement_closing']:,.3f}")
        with c[1]: theme.kpi("Ledger (bank accounts)", f"{rc['ledger_cash']:,.3f}")
        with c[2]: theme.kpi("Difference", f"{rc['difference']:,.3f}", "Reconciled" if rc["reconciled"] else "Investigate", "good" if rc["reconciled"] else "bad")
        if len(st_["transactions"]):
            show_table(st_["transactions"].set_index("Date"), scale=False, raw_cols=("Amount",), height="auto")
