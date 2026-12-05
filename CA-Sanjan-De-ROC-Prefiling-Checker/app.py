"""
ROC Form Pre-filing Checker - AICA Level 2 capstone project
CA Sanjan De (M.No. 312796)

Run:  streamlit run app.py      (or double-click run.bat on Windows)
"""
from __future__ import annotations

import io
import os
from pathlib import Path

import pandas as pd
import streamlit as st

from core import report
from core.ai_client import DEFAULT_GEMINI_MODEL, AIConfig, save_cache
from core.normalise import amount_in_words, fmt_date, fmt_inr, parse_amount
from core.ocr import available_backend, read_document, read_image
from core.tabular import read_table
from forms import registry

APP_DIR = Path(__file__).resolve().parent
DEMO_DIR = APP_DIR / "demo" / "cases"
HELP_DIR = APP_DIR / "assets" / "help"

st.set_page_config(page_title="ROC Form Pre-filing Checker", page_icon="📋", layout="wide")

SEV_COLOUR = {"Error": "#fde2e1", "Warning": "#fff4d6", "Info": "#e7f0fb", "Pass": "#e6f4ea", "Not checked": "#f1f1f1"}
SEV_ICON = {"Error": "⛔", "Warning": "⚠️", "Info": "ℹ️", "Pass": "✅", "Not checked": "➖"}
REVIEW_OPTIONS = ["", "Accepted", "Overridden", "Query raised", "Corrected"]

DEMO_CASES = {
    "CHG-1": {
        "id": "chg1_meridian",
        "folder": "CHG-1 Meridian Agro Foods",
        "form": "Form_CHG-1_Meridian.pdf",
        "docs": {"instrument": "Meridian Hypothecation Deed (scanned).pdf",
                 "sanction": "Coastal Union Sanction Letter.pdf"},
        "settings": {"nominal_capital": 20000000, "small_or_opc": False},
        "story": "Fictional company. The form has five planted problems: amount secured (₹5.50 Cr) higher "
                 "than the limits in the deed and sanction letter (₹5 Cr), 'Others' ticked without details, filed "
                 "14 days late, a rate of interest that differs from the sanction letter, and item 13(a) calling it "
                 "a second charge while the deed creates a first charge (found only with AI on). The deed is a "
                 "scanned copy, read by local OCR.",
    },
    "CHG-4": {
        "id": "chg4_meridian", "folder": "CHG-4 Meridian Agro Foods", "form": "Form_CHG-4_Meridian.pdf",
        "docs": {"noc": "Eastern Progress NOC (scanned).pdf", "original": "Certificate of Registration of Charge.pdf"},
        "settings": {"nominal_capital": 20000000},
        "story": "Fictional case. Planted problems: filed 43 days after satisfaction but item 4(a)(i) answered 'No'; "
                 "the bank's NOC (a scanned copy) shows the account closed on 05/10/2026, not 10/10/2026; and the "
                 "amount secured (₹3.50 Cr) differs from the original charge registered for ₹3 Cr. With AI on, the "
                 "NOC wording is read to confirm the repayment date and that nothing is pending.",
    },
    "PAS-6": {
        "id": "pas6_kestrel", "folder": "PAS-6 Kestrel Infra Projects", "form": "Form_PAS-6_Kestrel.pdf",
        "docs": {"rta": "Alpha Registry RTA Certificate.pdf"},
        "settings": {"nominal_capital": 60000000},
        "story": "Fictional unlisted public company. Planted problems: CDSL holding keyed as 1,20,000 instead of "
                 "1,00,000 (so CDSL + NSDL + physical no longer equals the total, and the RTA certificate disagrees), "
                 "physical shares with 'Not Applicable' as the reason, and filing 6 days after the due date.",
    },
    "MSME-1": {
        "id": "msme1_meridian", "folder": "MSME-1 Meridian Agro Foods", "form": "Form_MSME-1_Meridian.pdf",
        "docs": {"vendors": "MSE vendor ledger Apr-Sep 2026.xlsx"},
        "settings": {},
        "story": "Fictional case with an invoice-level vendor ledger in Excel. Planted problems: an amount typed into "
                 "the 'No.' column, a missing reason for delay, a supplier whose overdue amount differs from the "
                 "ledger ageing, an MSE supplier with overdue dues left out of the form, and an invalid Udyam number.",
    },
    "DPT-3": {
        "id": "dpt3_meridian", "folder": "DPT-3 Meridian Agro Foods", "form": "Form_DPT-3_Meridian.pdf",
        "docs": {"schedule": "Borrowings schedule FY 2025-26.xlsx"},
        "settings": {"nominal_capital": 20000000},
        "story": "Fictional case. Planted problems: the director-loan row does not add up (₹40 L + ₹10 L - ₹5 L shown "
                 "as ₹50 L, while the borrowings schedule says ₹45 L), customer advances older than one year, and "
                 "filing 14 days after 30 June. With AI on, each line of the borrowings schedule is classified into "
                 "its Rule 2(1)(c) category and compared with item 15.",
    },
}


def _env_key() -> str:
    """GEMINI_API_KEY from the environment or a local .env file (never committed)."""
    if os.getenv("GEMINI_API_KEY"):
        return os.getenv("GEMINI_API_KEY", "")
    envf = APP_DIR / ".env"
    if envf.exists():
        for ln in envf.read_text(encoding="utf-8").splitlines():
            if ln.strip().startswith("GEMINI_API_KEY="):
                return ln.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


# ------------------------------------------------------------------ sidebar
def sidebar() -> tuple[str, str]:
    st.sidebar.title("📋 ROC Pre-filing Checker")
    st.sidebar.caption("Check MCA forms against their supporting documents before filing.")
    page = st.sidebar.radio("Go to", ["Check a form", "Upcoming forms", "Help & about"], label_visibility="collapsed")
    st.sidebar.divider()
    form_ids = [f for f in registry.ACTIVE if registry.is_built(f)]
    form_id = st.sidebar.selectbox("Form", form_ids or ["CHG-1"])
    not_built = [f for f in registry.ACTIVE if not registry.is_built(f)]
    if not_built:
        st.sidebar.caption("In progress: " + ", ".join(not_built))
    st.sidebar.divider()
    st.sidebar.subheader("AI assistance")
    ai = st.sidebar.radio("AI mode", ["Off (rule-based only)", "Gemini (your API key)", "Ollama (local model)"],
                          help="All rule-based checks always run. AI only adds language-understanding checks, "
                               "on masked text, after you consent.")
    cfg = AIConfig()
    if ai.startswith("Gemini"):
        env_key = _env_key()
        key = st.sidebar.text_input("Gemini API key", type="password", value="",
                                    placeholder="loaded from .env" if env_key else "paste key",
                                    help="Used for this session only and never saved. Free key: aistudio.google.com")
        cfg = AIConfig("gemini", api_key=key or env_key,
                       model=st.sidebar.text_input("Model", value=DEFAULT_GEMINI_MODEL,
                                                   help="'auto' picks the newest Flash model your key can use. "
                                                        "You can also type a model name, e.g. gemini-3.8-flash."))
        if not cfg.api_key:
            st.sidebar.caption("No key yet - Demo mode will use the saved demo response.")
    elif ai.startswith("Ollama"):
        cfg = AIConfig("ollama", model=st.sidebar.text_input("Ollama model", value="qwen2.5:3b"),
                       ollama_url=st.sidebar.text_input("Ollama URL", value="http://localhost:11434"))
        st.sidebar.caption("Fully offline. Install from ollama.com, then run `ollama pull qwen2.5:3b`.")
    st.session_state["ai_cfg"] = cfg
    st.sidebar.divider()
    st.sidebar.text_input("Prepared by (for reports)", value="CA Sanjan De", key="prepared_by")
    ocr = available_backend()
    st.sidebar.caption("AI adds language checks to: " + ", ".join(f for f in registry.ACTIVE if registry.ai_checker(f)))
    st.sidebar.caption(f"OCR engine: **{ocr or 'not installed'}** · all reading happens on this computer")
    return page, form_id


# --------------------------------------------------------------- documents
def read_upload(data: bytes, name: str):
    if name.lower().endswith((".xlsx", ".xls", ".csv")):
        return read_table(data, name)
    if name.lower().endswith((".png", ".jpg", ".jpeg")):
        return read_image(data, name)
    return read_document(data, name)


AI_HELP = {
    "CHG-1": "reads the masked deed wording (type of charge, assets, ranking)",
    "CHG-4": "reads the masked NOC wording (repayment date, nothing pending)",
    "DPT-3": "sorts the masked schedule lines into the DPT-3 exempted categories",
}


def help_clip(form_id: str):
    """Short 'how this works' clip per form (assets/help/<form>.mp4 or .gif), else text."""
    has_ai = registry.ai_checker(form_id) is not None
    with st.expander("▶ How this check works", expanded=False):
        for ext in ("mp4", "webm", "gif"):
            p = HELP_DIR / f"{form_id}.{ext}"
            if p.exists():
                (st.video if ext != "gif" else st.image)(str(p))
                break
        st.markdown(
            "1. **Upload** the form PDF and its supporting documents (scans are fine).\n"
            "2. The app **reads everything locally** - text layer first, OCR for scanned pages.\n"
            "3. **Rule-based checks** re-compute totals and compare names, amounts and dates, and estimate the fee.\n"
            + (f"4. **Optional AI** {AI_HELP.get(form_id, 'reads the masked document wording')}.\n" if has_ai else
               "4. This form is fully checked by rules and arithmetic - no AI is needed.\n")
            + "5. **Review** each finding, add notes, and **export** the report.")


def check_page(form_id: str):
    spec = registry.spec(form_id)
    st.header(spec["title"])
    st.caption(spec["law"])
    st.write(spec["summary"])
    help_clip(form_id)

    demo = form_id in DEMO_CASES
    mode = st.radio("Mode", ["Demo (fictional sample case)", "Live (upload your documents)"] if demo
                    else ["Live (upload your documents)"], horizontal=True, key=f"mode_{form_id}")
    is_demo = mode.startswith("Demo")

    uploads, settings = {}, {}
    if is_demo:
        case = DEMO_CASES[form_id]
        st.info("🎬 " + case["story"])
        base = DEMO_DIR / case["folder"]
        if not base.exists():
            st.error("Demo files not found. Run `python demo/make_demo.py` once.")
            return
        uploads["form"] = ((base / case["form"]).read_bytes(), case["form"])
        for k, fn in case["docs"].items():
            uploads[k] = ((base / fn).read_bytes(), fn)
        settings = dict(case["settings"])
        with st.expander("Documents in this demo case"):
            for k, (_, fn) in uploads.items():
                st.write(f"• **{k}**: {fn}")
    else:
        st.subheader("1. Upload documents")
        cols = st.columns(2)
        for i, d in enumerate(spec["documents"]):
            with cols[i % 2]:
                lab = d["label"] + (" *" if d["required"] else " (optional)")
                up = st.file_uploader(lab, type=d["types"], key=f"up_{form_id}_{d['key']}", help=d.get("hint"))
                if up:
                    uploads[d["key"]] = (up.getvalue(), up.name)
        with cols[len(spec["documents"]) % 2]:
            others = st.file_uploader("Other documents (optional) - MRL, clarifications, working papers ...",
                                      type=["pdf", "png", "jpg", "jpeg", "xlsx", "csv"], accept_multiple_files=True,
                                      key=f"up_{form_id}_other",
                                      help="Read and listed in the report for reference; names in them are searched "
                                           "for the company and amounts where relevant.")
            for i, o in enumerate(others or []):
                uploads[f"other_{i + 1}"] = (o.getvalue(), o.name)
        st.subheader("2. Company details for the fee estimate")
        c1, c2 = st.columns(2)
        for s in spec.get("settings", []):
            if s["type"] == "number":
                raw = c1.text_input(s["label"], key=f"set_{form_id}_{s['key']}", placeholder="e.g. 10,00,00,000 or 10 crore",
                                    help="Type the figure with or without commas, or in words such as '10 crore' / '50 lakh'.")
                v = parse_amount(raw) if raw.strip() else None
                settings[s["key"]] = v
                if raw.strip():
                    if v is None:
                        c1.error("Could not read this amount.")
                    else:
                        c1.caption(f"**{fmt_inr(v)}** · {amount_in_words(v)}")
            elif s["type"] == "bool":
                settings[s["key"]] = c2.checkbox(s["label"], key=f"set_{form_id}_{s['key']}")

    # ---- AI consent
    cfg: AIConfig = st.session_state["ai_cfg"]
    if is_demo and cfg.provider == "gemini" and not cfg.api_key:
        cfg = AIConfig("cached", cache_key=DEMO_CASES[form_id]["id"])
    if is_demo and cfg.provider != "off" and cfg.provider != "cached":
        cfg.cache_key = DEMO_CASES[form_id]["id"]
    consent = True
    has_ai = registry.ai_checker(form_id) is not None
    if not has_ai:
        st.caption("ℹ️ This form is checked entirely by rules and arithmetic on this computer; no AI step is needed.")
    if cfg.enabled and has_ai:
        with st.container(border=True):
            st.markdown(f"**AI step: {cfg.label}**")
            if cfg.provider == "gemini":
                st.caption("Before anything is sent, company names, CIN/PAN, addresses, people, account numbers and "
                           "amounts are replaced with tokens, and a leak check blocks the request if anything "
                           "identifying remains. Only the masked text of the supporting documents is sent to Google.")
                consent = st.checkbox("I confirm I am authorised to process these documents and consent to sending "
                                      "the masked text to the Gemini API.", value=is_demo, key=f"consent_{form_id}")
            elif cfg.provider == "ollama":
                st.caption("The model runs on this computer; nothing leaves it. Masking still applies.")
            else:
                st.caption("Demo: uses a saved AI response for this fictional case, so no key is needed.")
            names = st.text_input("Other names to mask (optional, comma separated)", key=f"mask_{form_id}",
                                  placeholder="e.g. directors, guarantors, group companies",
                                  help="Company, charge holder and address are masked automatically. Add any other "
                                       "names that appear in the documents.")
            cfg.extra_names = [n.strip() for n in names.split(",") if len(n.strip()) > 2]

    missing = [d["label"] for d in spec["documents"] if d["required"] and d["key"] not in uploads]
    if missing:
        st.warning("Required: " + "; ".join(missing))
    if not consent:
        st.caption("Tick the consent box, or switch AI off, to run the checks.")
    if st.button("▶ Run checks", type="primary", disabled=bool(missing) or not consent):
        run_checks(form_id, uploads, settings, cfg, is_demo)

    if st.session_state.get("result") and st.session_state.get("result_form") == form_id:
        show_result(st.session_state["result"])


def run_checks(form_id, uploads, settings, cfg: AIConfig, is_demo: bool):
    checker = registry.checker(form_id)
    docs = {}
    prog = st.progress(0.0, text="Reading documents…")
    keys = [k for k in uploads if k != "form"]
    for i, k in enumerate(keys):
        data, name = uploads[k]
        prog.progress((i + 0.5) / max(len(keys), 1), text=f"Reading {name} (local OCR if scanned)…")
        docs[k] = read_upload(data, name)
    prog.progress(1.0, text="Running rule-based checks…")
    others = {k: docs.pop(k) for k in [k for k in docs if k.startswith("other_")]}
    result = checker.run(io.BytesIO(uploads["form"][0]), docs, settings)
    ai_mod = registry.ai_checker(form_id)
    for k, d in others.items():                     # listed for reference only
        result.documents.append({"key": k, "name": d.name, "label": "Other document (reference)", "pages": len(d.pages),
                                 "ocr_pages": d.scanned_pages, "review_pages": d.review_pages})
    if ai_mod:
        with st.spinner(f"AI step ({cfg.label}) on masked text…" if cfg.enabled else "…"):
            cfg.log = []
            ai_mod.run(result, docs, cfg)
        if is_demo and cfg.provider == "gemini" and os.getenv("ROC_SAVE_DEMO_AI") and result.ai_log:
            last = result.ai_log[-1]
            if last.get("status") == "OK":
                save_cache(DEMO_CASES[form_id]["id"], last["task"], last["received"])
    prog.empty()
    st.session_state["result"] = result
    st.session_state["result_form"] = form_id


# ------------------------------------------------------------------ results
def show_result(r):
    st.divider()
    st.subheader(f"Results · {r.company}")
    c = r.counts()
    cols = st.columns(5)
    for col, k in zip(cols, ["Error", "Warning", "Info", "Pass", "Not checked"]):
        col.metric(f"{SEV_ICON[k]} {k}", c.get(k, 0))

    tabs = st.tabs(["Findings & review", "Fee estimate", "Form fields", "Documents", "AI transparency", "Export"])
    with tabs[0]:
        findings_tab(r)
    with tabs[1]:
        fee_tab(r)
    with tabs[2]:
        fields_tab(r)
    with tabs[3]:
        docs_tab(r)
    with tabs[4]:
        ai_tab(r)
    with tabs[5]:
        export_tab(r)


def findings_tab(r):
    st.caption("Add your review against each finding. Your notes are included in the exported report.")
    rows = r.sorted()
    df = pd.DataFrame([{
        "Sev": SEV_ICON.get(f.severity, ""), "Severity": f.severity, "Check": f.check, "Form says": f.form_value,
        "Document / rule says": f.doc_value, "Method": f.method, "Remark": (f.remark + (f" [{f.reference}]" if f.reference else "")).strip(),
        "Reviewer": f.reviewer_status, "Reviewer note": f.reviewer_note,
    } for f in rows])
    edited = st.data_editor(
        df, hide_index=True, use_container_width=True, key=f"editor_{id(r)}",
        disabled=["Sev", "Severity", "Check", "Form says", "Document / rule says", "Method", "Remark"],
        column_config={
            "Sev": st.column_config.TextColumn("", width="small"),
            "Reviewer": st.column_config.SelectboxColumn("Reviewer", options=REVIEW_OPTIONS, width="small"),
            "Reviewer note": st.column_config.TextColumn("Reviewer note", width="medium"),
            "Remark": st.column_config.TextColumn("Remark", width="large"),
        })
    for f, (_, row) in zip(rows, edited.iterrows()):
        f.reviewer_status = row["Reviewer"] or ""
        f.reviewer_note = row["Reviewer note"] or ""


def fee_tab(r):
    fe = r.fee
    if not fe or not fe.due_date:
        st.info("Due date could not be computed (event date not found in the form).")
        return
    a, b, c, d = st.columns(4)
    a.metric("Due date", fmt_date(fe.due_date))
    b.metric("Delay", f"{fe.delay_days} days")
    c.metric("Normal fee", fmt_inr(fe.normal_fee))
    d.metric("Estimated total", fmt_inr(fe.total))
    if fe.additional_fee or fe.ad_valorem_fee:
        st.write(f"Additional fee {fmt_inr(fe.additional_fee)}"
                 + (f" · Ad valorem fee {fmt_inr(fe.ad_valorem_fee)}" if fe.ad_valorem_fee else ""))
    for n in fe.notes:
        st.caption("• " + n)
    st.caption(f"Basis: {fe.source}. Estimate only; the MCA portal computes the final fee. "
               "Rates are kept in rules/fees.yaml and can be updated without changing code.")


def _is_table(v) -> bool:
    return isinstance(v, list) and v and isinstance(v[0], dict)


def fields_tab(r):
    labels = registry.field_labels(r.form)
    rows, tables = [], []
    for k, v in r.fields.items():
        if k.startswith("_") or k == "attachments" or v in ("", None, [], {}):
            continue
        lab = labels.get(k, k.replace("_", " ").capitalize())
        if _is_table(v):
            tables.append((lab, v))
            v = f"{len(v)} row(s) - shown below"
        elif isinstance(v, dict):
            v = ", ".join(f"{a}: {b}" for a, b in v.items() if b not in (None, ""))
        elif isinstance(v, list):
            v = ", ".join(map(str, v))
        rows.append({"Field": lab, "Value": str(v)})
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    for lab, data in tables:
        st.markdown(f"**{lab}**")
        st.dataframe(pd.DataFrame(data), use_container_width=True, hide_index=True)


def docs_tab(r):
    if not r.documents:
        st.info("No supporting documents were uploaded.")
        return
    st.dataframe(pd.DataFrame([{
        "Document": d["label"], "File": d["name"], "Pages": d["pages"],
        "Pages read by OCR": d["ocr_pages"], "Pages needing manual review": ", ".join(map(str, d["review_pages"])) or "-",
    } for d in r.documents]), use_container_width=True, hide_index=True)


def ai_tab(r):
    if not r.ai_log:
        st.info("AI was not used for this check. All findings come from rule-based checks on this computer.")
        return
    for e in r.ai_log:
        st.markdown(f"**{e['task']}** · {e['provider']} · {e['status']}"
                    + (f" · {e.get('seconds')} s" if e.get("seconds") is not None else ""))
        if e.get("blocked"):
            st.error("Blocked before sending: " + "; ".join(e["blocked"]))
        if e.get("sent"):
            with st.expander("Exactly what was sent (masked)"):
                st.code(e["sent"], language=None)
        if e.get("received"):
            with st.expander("What came back"):
                st.code(e["received"], language="json")
    if getattr(r, "vault", None):
        with st.expander("🔒 Token map (shown only on this screen; never sent, never exported)"):
            st.dataframe(pd.DataFrame(r.vault.table()), use_container_width=True, hide_index=True)


def export_tab(r):
    who = st.session_state.get("prepared_by", "")
    base = f"{r.form}_{(r.company or 'check').replace(' ', '_')[:40]}"
    st.caption("Reports include your reviewer notes. The token map is never included.")
    c1, c2, c3, c4 = st.columns(4)
    c1.download_button("⬇ PDF report", report.to_pdf(r, who), f"{base}.pdf", "application/pdf", use_container_width=True)
    c2.download_button("⬇ Word (editable)", report.to_word(r, who), f"{base}.docx",
                       "application/vnd.openxmlformats-officedocument.wordprocessingml.document", use_container_width=True)
    c3.download_button("⬇ Excel", report.to_excel(r, who), f"{base}.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True)
    c4.download_button("⬇ JSON", report.to_json(r, who), f"{base}.json", "application/json", use_container_width=True)


# --------------------------------------------------------------- other pages
def upcoming_page():
    st.header("🚀 Upcoming forms")
    st.write("Each form is a self-contained module: a `spec.yaml` listing its documents and settings, a parser, "
             "rule-based checks and optional AI checks. The core (PDF reading, OCR, masking, fee rules, reports) "
             "is shared, so adding a form does not change the rest of the app. Planned next:")
    st.dataframe(pd.DataFrame(registry.UPCOMING).rename(columns={"form": "Form", "what": "Purpose",
                                                                  "checks": "Planned checks"}),
                 use_container_width=True, hide_index=True)
    st.subheader("Also on the roadmap")
    st.markdown("- Batch checking of a folder of forms with one combined observation report\n"
                "- Direct import of company master data and index of charges\n"
                "- Learning from reviewer overrides to tune warning thresholds\n"
                "- LLP forms and GST / Income-tax return pre-checks using the same engine")


def help_page():
    st.header("Help & about")
    st.markdown("""
**What this app does** – reads an MCA form PDF and its supporting documents and lists every mismatch
before you file, with an estimated fee for delayed filing.

**How client data is protected**
1. Everything is read on this computer. Scanned documents are read by local OCR (Tesseract / RapidOCR).
2. Rule-based checks need no AI and no internet.
3. AI is optional and needs your consent. Names, CIN/PAN, addresses, people, account numbers and amounts are
   replaced with tokens (e.g. `COMPANY_1`, `AMT_2`) before anything is sent; a leak check blocks the request if
   anything identifying remains; the AI only extracts facts and Python makes every pass/fail decision.
4. The **AI transparency** tab shows exactly what was sent and received.

**Severity**: ⛔ Error – must fix before filing · ⚠️ Warning – check and confirm · ℹ️ Info – for your attention ·
✅ Pass · ➖ Not checked (document or AI not available).

*AICA Level 2 capstone project · CA Sanjan De (M.No. 312796)*
""")


def main():
    page, form_id = sidebar()
    if page == "Check a form":
        check_page(form_id)
    elif page == "Upcoming forms":
        upcoming_page()
    else:
        help_page()


if __name__ == "__main__":
    main()
