"""Notice Reply Assistant v2 - Streamlit app.

Run with:   streamlit run app.py
"""

from __future__ import annotations

import html
import io
import os
import re
import zipfile
from dataclasses import asdict
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from notice_assistant import __version__
from notice_assistant.deadlines import compute_deadline
from notice_assistant.drafter import (OFFLINE, EngineSettings, Position, analyse, audit_json, draft,
                                      placeholders_in, review_checklist)
from notice_assistant.drafts import DraftStore, diff_html, list_cases, load_case, save_case, similarity
from notice_assistant.exporter import markdown_to_docx
from notice_assistant.extractor import extract_facts, format_inr, read_notice
from notice_assistant.llm import AI_ENGINES, PROVIDERS, LLMError, load_env_file
from notice_assistant.paperbook import Annexure, CoverDetails, annexures_from_draft, build_paper_book
from notice_assistant.redactor import MANUAL_KINDS, MaskBook
from notice_assistant.rules import identify_notice, load_rules
from notice_assistant.skills import load_skills, parse_skill, suggest

BASE = Path(__file__).resolve().parent
SAMPLES = BASE / "sample_data"
load_env_file(BASE / ".env")
RULES = load_rules()
STANCES = ["Dispute", "Partly accept", "Accept", "Not decided"]

st.set_page_config(page_title="Notice Reply Assistant", page_icon="📄", layout="wide")

# ---------------------------------------------------------------- look and feel (DPR light blue / white)

st.markdown(
    """
<style>
:root{--blue:#0B5CAD;--blue2:#1F78D1;--head:#0F2942;--page:#F2F7FD;--tint:#E6F0FB;--line:#D6E3F3;
      --ink:#2F3A47;--ink2:#5D6774;--ok:#2F6B4F;--okT:#EAF4EE;--warn:#8A6321;--warnT:#FDF5E6;--no:#8C3A34;--noT:#FBEEED}
.stApp{background:var(--page)}
.block-container{max-width:1240px;padding-top:1.2rem}
h1,h2,h3,h4{color:var(--head)!important}
section[data-testid="stSidebar"]{background:#FFFFFF;border-right:1px solid var(--line)}
.hero{background:#FFFFFF;border:1px solid var(--line);border-left:6px solid var(--blue);border-radius:10px;
      padding:18px 24px;margin-bottom:14px;display:flex;justify-content:space-between;align-items:center}
.hero h1{font-size:30px;margin:0;color:var(--head)}
.hero p{margin:4px 0 0;color:var(--ink2);font-size:15px}
.hero .ver{background:var(--tint);color:var(--blue);font-weight:700;border-radius:20px;padding:5px 14px;font-size:13px}
.chips{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 14px}
.chip{border-radius:20px;padding:6px 14px;font-size:13px;font-weight:600;border:1px solid var(--line);background:#FFFFFF;color:var(--ink2)}
.chip.done{background:var(--okT);color:var(--ok);border-color:#C9E2D3}
.chip.now{background:var(--blue);color:#FFFFFF;border-color:var(--blue)}
.badge{display:inline-block;padding:2px 11px;border-radius:11px;font-size:13px;font-weight:700}
.OK{background:var(--okT);color:var(--ok)} .URGENT{background:var(--warnT);color:var(--warn)}
.CRITICAL,.OVERDUE{background:var(--noT);color:var(--no)} .UNKNOWN{background:var(--tint);color:var(--blue)}
.note{border-left:3px solid var(--blue);background:#FFFFFF;padding:9px 13px;font-size:14px;color:var(--ink2);border-radius:0 6px 6px 0}
.mono{font-family:"JetBrains Mono",Consolas,monospace;font-size:13.5px}
.small{font-size:13px;color:#66707C}
.tile{background:#FFFFFF;border:1px solid var(--line);border-radius:8px;padding:10px 14px}
.tile .l{font-size:12.5px;color:#66707C} .tile .v{font-family:Consolas,monospace;font-size:16px;white-space:nowrap;color:var(--head);font-weight:700}
.preview{background:#FFFFFF;border:1px solid var(--line);border-radius:8px;padding:14px 16px;max-height:420px;overflow:auto;
         white-space:pre-wrap;font-size:13.5px;line-height:1.55;color:var(--ink)}
.tok{background:#FFE9B8;color:#7A4B00;border-radius:4px;padding:0 3px;font-weight:700}
.doc{background:#FFFFFF;border:1px solid var(--line);border-radius:8px;padding:16px 20px;max-height:620px;overflow:auto;font-size:14px}
.doc del{background:var(--noT);color:var(--no)} .doc ins{background:var(--okT);color:var(--ok);text-decoration:none}
div[data-testid="stTabs"] button[role="tab"]{font-weight:600;font-size:15px}
div[data-testid="stTabs"] button[aria-selected="true"]{color:var(--blue)}
div.stButton>button[kind="primary"],div.stDownloadButton>button[kind="primary"]{background:var(--blue);border-color:var(--blue)}
div[data-testid="stVerticalBlockBorderWrapper"]{background:#FFFFFF}
</style>
""",
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------- state

DEFAULTS = {
    "files": list, "book": MaskBook, "mask_off": lambda: False, "analysis": lambda: None, "positions": list,
    "store": DraftStore, "annexures": list, "cover": dict, "audit": list, "case_name": str, "pb": lambda: None,
}
for k, make in DEFAULTS.items():
    if k not in st.session_state:
        st.session_state[k] = make()
S = st.session_state


def combined_text() -> str:
    if len(S.files) == 1:
        return S.files[0]["text"]
    return "\n\n".join(f"===== FILE {i}: {f['name']} =====\n{f['text']}" for i, f in enumerate(S.files, 1))


def all_confirmed() -> bool:
    return bool(S.files) and all(f["confirmed"] for f in S.files)


def ai_unlocked() -> bool:
    return S.mask_off or all_confirmed()


def reset_downstream():
    S.analysis, S.positions, S.store, S.annexures, S.pb = None, [], DraftStore(), [], None


def highlight_tokens(text: str) -> str:
    esc = html.escape(text)
    return re.sub(r"\[(?:GSTIN|PAN|AADHAAR|EMAIL|MOBILE|NAME|ADDRESS|BANK|OTHER)_\d+\]",
                  lambda m: f"<span class='tok'>{m.group(0)}</span>", esc)


# ---------------------------------------------------------------- sidebar: case and AI connections

with st.sidebar:
    st.markdown("### 🗂️ Case")
    S.case_name = st.text_input("Case name", S.case_name, placeholder="e.g. Sunrise Hardware - ASMT-10 FY 23-24")
    c1, c2 = st.columns(2)
    if c1.button("💾 Save case", use_container_width=True, disabled=not S.files):
        payload = {
            "case_name": S.case_name, "files": S.files, "book": S.book.to_list(), "mask_off": S.mask_off,
            "analysis": S.analysis, "positions": [asdict(p) for p in S.positions],
            "drafts": S.store.to_list(), "cover": S.cover,
            "annexures": [{k: a[k] for k in ("number", "title", "file_name")} for a in S.annexures],
        }
        path = save_case(S.case_name or "Untitled case", payload)
        st.success(f"Saved to {path.name}")
    saved = list_cases()
    pick = c2.selectbox("Open", ["—"] + saved, label_visibility="collapsed")
    if pick != "—" and st.button(f"📂 Open “{pick}”", use_container_width=True):
        data = load_case(pick)
        S.case_name, S.files, S.mask_off = data["case_name"], data["files"], data.get("mask_off", False)
        S.book = MaskBook.from_list(data["book"])
        S.analysis = data.get("analysis")
        S.positions = [Position(**p) for p in data.get("positions", [])]
        S.store = DraftStore.from_list(data.get("drafts", []))
        S.cover = data.get("cover", {})
        S.annexures = [{**a, "data": b""} for a in data.get("annexures", [])]
        st.rerun()

    st.markdown("### 🤖 AI connections")
    st.caption("Keys stay on this computer. Masking is applied before any call.")
    conn = {}
    for eng in AI_ENGINES:
        cfg = PROVIDERS[eng]
        env_key = os.environ.get(cfg["env_key"], "")
        with st.expander(eng, expanded=False):
            key = st.text_input("API key", type="password", key=f"k_{eng}",
                                placeholder="Loaded from .env" if env_key else "Paste key") or env_key
            model = st.text_input("Model", os.environ.get(cfg["env_key"].replace("API_KEY", "MODEL"), cfg["default_model"]),
                                  key=f"m_{eng}")
            base = ""
            if eng == "OpenAI-compatible":
                base = st.text_input("Base URL", os.environ.get("OPENAI_BASE_URL", cfg["default_base"]), key="b_oai",
                                     help="OpenAI, Groq, OpenRouter, a local Ollama server (http://localhost:11434/v1) etc.")
        ready = bool(key) or (eng == "OpenAI-compatible" and "openai.com" not in base)
        conn[eng] = {"key": key, "model": model, "base": base, "ready": ready}
        st.markdown(f"{'🟢' if ready else '⚪'} {eng}: {'ready' if ready else 'no key'}")
    st.divider()
    st.caption(f"Notice Reply Assistant v{__version__} · AICA Level 2 Capstone")


def engines_available() -> list[str]:
    return [OFFLINE] + [e for e in AI_ENGINES if conn[e]["ready"]]


def settings_for(engine: str) -> EngineSettings:
    if engine == OFFLINE:
        return EngineSettings()
    c = conn[engine]
    return EngineSettings(provider=engine, api_key=c["key"], model=c["model"], base_url=c["base"],
                          book=None if S.mask_off else S.book)


# ---------------------------------------------------------------- header and progress

st.markdown(
    f"""<div class="hero"><div><h1>📄 Notice Reply Assistant</h1>
    <p>GST &amp; Income-tax notices → masked AI analysis → compared drafts → final Paper Book</p></div>
    <span class="ver">v{__version__}</span></div>""",
    unsafe_allow_html=True,
)
final = S.store.final
steps = [
    ("Notice", bool(S.files)),
    (f"Masking {sum(f['confirmed'] for f in S.files)}/{len(S.files)}" if S.files else "Masking", all_confirmed() or (S.mask_off and bool(S.files))),
    ("Issues", S.analysis is not None),
    ("Client's stand", any(p.explanation.strip() for p in S.positions)),
    (f"Drafts ({len(S.store.versions)})", bool(S.store.versions)),
    ("Final reply", final is not None),
    ("Paper Book", S.pb is not None),
]
first_open = next((i for i, (_, d) in enumerate(steps) if not d), len(steps))
st.markdown("<div class='chips'>" + "".join(
    f"<span class='chip {'done' if d else ('now' if i == first_open else '')}'>{'✓ ' if d else ''}{n}</span>"
    for i, (n, d) in enumerate(steps)) + "</div>", unsafe_allow_html=True)

t1, t2, t3, t4, t5, t6 = st.tabs(["① Notice & Masking", "② Snapshot & Issues", "③ Client's Stand",
                                  "④ Drafts & Compare", "⑤ Annexures & Paper Book", "🧾 Audit log"])

# ================================================================= ① NOTICE & MASKING
with t1:
    with st.container(border=True):
        st.subheader("Load the notice")
        st.caption("Upload the notice and any attachments to it (several files allowed). Each file is masked and confirmed one by one.")
        mode = st.radio("Source", ["Upload files", "Paste text", "Sample notices"], horizontal=True, label_visibility="collapsed")
        incoming: list[tuple[str, str]] = []
        if mode == "Upload files":
            ups = st.file_uploader("Notice files (PDF with selectable text, DOCX, TXT)", type=["pdf", "docx", "txt"],
                                   accept_multiple_files=True)
            incoming = [(u.name, read_notice(u.name, u.getvalue())) for u in ups or []]
        elif mode == "Paste text":
            txt = st.text_area("Paste the notice text", height=200)
            incoming = [("Pasted text", txt)] if txt.strip() else []
        else:
            names = sorted(p.name for p in SAMPLES.glob("*.txt"))
            chosen = st.multiselect("Dummy sample notices", names, default=names[:1])
            incoming = [(n, (SAMPLES / n).read_text(encoding="utf-8")) for n in chosen]
        if st.button("Read notice(s)", type="primary", disabled=not incoming):
            S.files, S.book = [], MaskBook()
            for name, text in incoming:
                S.book.scan(text)  # one file at a time, tokens stay consistent
                S.files.append({"name": name, "text": text, "confirmed": False})
                if len(text.strip()) < 200:
                    st.warning(f"{name}: very little text found. If it is a scanned PDF, run OCR first or paste the text.")
            reset_downstream()
            st.rerun()

    if S.files:
        with st.container(border=True):
            st.subheader("Review masking, file by file")
            S.mask_off = st.toggle("Switch masking off for this case (not recommended)", S.mask_off)
            if not S.mask_off:
                st.markdown("<div class='note'>Tick <b>Mask</b> to hide an item from the AI, untick to send it as it is. "
                            "An item has one token across all files, so a change applies wherever it appears. "
                            "Add anything the system missed (names, addresses, account numbers) under <b>Manual masking</b>.</div>",
                            unsafe_allow_html=True)
                ftabs = st.tabs([f"{'✅' if f['confirmed'] else '⏳'} {i}. {f['name'][:38]}" for i, f in enumerate(S.files, 1)])
                for i, (ft, f) in enumerate(zip(ftabs, S.files)):
                    with ft:
                        ents = S.book.present_in(f["text"])
                        left, right = st.columns([3, 2])
                        with left:
                            st.markdown(f"**Items found in this file: {len(ents)}**")
                            if ents:
                                df = pd.DataFrame([{"Mask": e.enabled, "Type": e.kind, "Value": e.value, "Token": e.token,
                                                    "Source": e.source} for e in ents])
                                edited = st.data_editor(
                                    df, key=f"ed_{i}", hide_index=True, use_container_width=True,
                                    disabled=["Type", "Value", "Token", "Source"],
                                    column_config={"Mask": st.column_config.CheckboxColumn("Mask", help="Untick to unmask")})
                                changed = False
                                for _, row in edited.iterrows():
                                    ent = S.book.find(row["Value"])
                                    if ent and ent.enabled != bool(row["Mask"]):
                                        ent.enabled = bool(row["Mask"])
                                        changed = True
                                if changed:
                                    for g in S.files:
                                        if S.book.present_in(g["text"]):
                                            g["confirmed"] = False
                                    st.rerun()
                            else:
                                st.caption("No identifiers detected automatically.")
                        with right:
                            st.markdown("**Manual masking**")
                            mv = st.text_input("Text to mask", key=f"mv_{i}", placeholder="e.g. Sunrise Hardware Traders")
                            mk = st.selectbox("Type", MANUAL_KINDS, key=f"mk_{i}")
                            if st.button("➕ Add to mask", key=f"ma_{i}", disabled=len(mv.strip()) < 2):
                                S.book.add(mk, mv, source="manual")
                                for g in S.files:
                                    g["confirmed"] = False if mv.lower() in g["text"].lower() else g["confirmed"]
                                st.rerun()
                            manual = [e for e in S.book.entities if e.source == "manual"]
                            if manual:
                                rm = st.selectbox("Remove a manual item", ["—"] + [f"{e.token} {e.value}" for e in manual], key=f"rm_{i}")
                                if rm != "—" and st.button("🗑 Remove", key=f"rb_{i}"):
                                    S.book.remove(rm.split(" ", 1)[1])
                                    st.rerun()
                        masked = S.book.mask(f["text"])
                        st.markdown(f"**Preview after masking** · {S.book.count_in(masked)} item(s) masked · "
                                    f"<span class='small'>this is exactly what an AI engine will receive</span>",
                                    unsafe_allow_html=True)
                        st.markdown(f"<div class='preview'>{highlight_tokens(masked)}</div>", unsafe_allow_html=True)
                        b1, b2 = st.columns([1, 3])
                        if f["confirmed"]:
                            b1.success("Masking confirmed")
                            if b2.button("Re-open for changes", key=f"ro_{i}"):
                                f["confirmed"] = False
                                st.rerun()
                        elif b1.button("✅ Confirm masking for this file", key=f"cf_{i}", type="primary"):
                            f["confirmed"] = True
                            st.rerun()
            done = sum(x["confirmed"] for x in S.files)
            if S.mask_off:
                st.warning("Masking is off. Full text, including identifiers, will be sent to the AI engine you choose.")
            elif done < len(S.files):
                st.info(f"Masking confirmed for {done} of {len(S.files)} file(s). AI engines unlock once every file is confirmed. "
                        "Offline drafting works meanwhile.")
            else:
                st.success("All files confirmed. AI engines are unlocked.")

if not S.files:
    for tab in (t2, t3, t4, t5):
        with tab:
            st.info("Load a notice in tab ① first.")
    st.stop()

notice_text = combined_text()
facts = extract_facts(notice_text)
detected_rule = identify_notice(notice_text, facts.law, RULES)

# ================================================================= ② SNAPSHOT & ISSUES
with t2:
    with st.container(border=True):
        st.subheader("Notice snapshot")
        titles = ["(Not identified)"] + [r["title"] for r in RULES]
        chosen = st.selectbox("Notice type (change if the detection is wrong)", titles,
                              index=titles.index(detected_rule["title"]) if detected_rule else 0)
        rule = next((r for r in RULES if r["title"] == chosen), None)
        c1, c2 = st.columns([2, 1])
        manual_due = c2.date_input("Override due date", value=None, format="DD.MM.YYYY",
                                   help="Use when the notice was served later than its date, or no date was found.")
        deadline = compute_deadline(facts, rule, today=date.today(), manual_due=manual_due)
        due = deadline.due_date.strftime("%d.%m.%Y") if deadline.due_date else "Not found"
        left = "" if deadline.days_left is None else (
            f"{abs(deadline.days_left)} day(s) overdue" if deadline.days_left < 0 else f"{deadline.days_left} day(s) left")
        c1.markdown(f"**Reply due by:** <span class='mono'>{due}</span> &nbsp;<span class='badge {deadline.status}'>"
                    f"{deadline.status}{' · ' + left if left else ''}</span><br><span class='small'>Basis: {deadline.basis}</span>",
                    unsafe_allow_html=True)
        tiles = [("Law", facts.law), ("Notice date", facts.notice_date.strftime("%d.%m.%Y") if facts.notice_date else "-"),
                 ("Period", ", ".join(facts.financial_years or facts.assessment_years) or "-"),
                 ("Highest amount in notice", format_inr(facts.largest_amount))]
        for col, (l, v) in zip(st.columns(4), tiles):
            col.markdown(f"<div class='tile'><div class='l'>{l}</div><div class='v'>{v}</div></div>", unsafe_allow_html=True)
        rows = {"Reply to be filed in": rule["reply_form"] if rule else "Not found",
                "Legal basis": rule["legal_basis"] if rule else "Not found",
                "Reference no.": facts.reference_no or "Not found", "DIN": facts.din or "Not found",
                "GSTIN(s)": ", ".join(facts.gstins) or "Not found", "PAN(s)": ", ".join(facts.pans) or "Not found",
                "Sections cited": ", ".join(facts.sections) or "Not found", "Rules cited": ", ".join(facts.rules) or "Not found"}
        st.table(pd.DataFrame({"Particular": list(rows), "Detail": list(rows.values())}).set_index("Particular"))
        if rule:
            st.markdown(f"<div class='note'>{rule['notes']}</div>", unsafe_allow_html=True)
        if deadline.verify:
            st.caption("⚠ Check this deadline against the notice and the date of service before relying on it.")
        if facts.mentions_it_act_2025:
            st.caption("⚠ The notice refers to the Income-tax Act, 2025. The knowledge base maps 1961 Act sections - verify the provisions.")

    with st.container(border=True):
        st.subheader("Issues raised")
        engs = engines_available()
        a1, a2 = st.columns([2, 1])
        eng = a1.selectbox("Analyse with", engs, key="an_eng")
        locked = eng != OFFLINE and not ai_unlocked()
        if locked:
            a1.caption("🔒 Confirm masking for every file in tab ① to use an AI engine.")
        if a2.button("🔍 Analyse issues", type="primary", disabled=locked, use_container_width=True):
            with st.spinner("Reading the issues..."):
                try:
                    result, entry = analyse(notice_text, facts, rule, deadline, settings_for(eng))
                    S.analysis = result
                    S.audit.append(entry)
                    S.positions = [Position(issue=i.get("issue", "")) for i in result["issues"]]
                    for key in [k for k in S if re.match(r"^(iss|st|ex|doc)\d+$", str(k))]:
                        del S[key]
                except LLMError as exc:
                    st.error(str(exc))
        if S.analysis:
            st.markdown(f"**Summary:** {S.analysis.get('summary', '')}")
            for issue in S.analysis["issues"]:
                with st.expander(f"Issue {issue.get('no')}: {issue.get('issue', '')[:110]}"):
                    st.write(issue.get("issue", ""))
                    for lab, key in (("Amount", "amount"), ("Provision", "provision")):
                        if issue.get(key):
                            st.markdown(f"**{lab}:** {issue[key]}")
                    if issue.get("documents_needed"):
                        st.markdown("**Documents to collect:**\n" + "\n".join(f"- {d}" for d in issue["documents_needed"]))
                    if issue.get("possible_lines_of_reply"):
                        st.markdown("**Points to examine:**\n" + "\n".join(f"- {d}" for d in issue["possible_lines_of_reply"]))
            if S.analysis.get("missing_information"):
                st.markdown("**Information still needed:**\n" + "\n".join(f"- {m}" for m in S.analysis["missing_information"]))
            if S.analysis.get("red_flags"):
                st.warning("**Points to check:**\n" + "\n".join(f"- {x}" for x in S.analysis["red_flags"]))

# ================================================================= ③ CLIENT'S STAND
with t3:
    if not S.analysis:
        st.info("Analyse the issues in tab ② first.")
    else:
        with st.container(border=True):
            st.subheader("Client's stand on each issue")
            st.caption("The drafts are only as good as these facts. A blank box becomes a placeholder in the draft.")
            for idx, pos in enumerate(S.positions):
                st.markdown(f"**Issue {idx + 1}**")
                pos.issue = st.text_area("Issue", pos.issue, key=f"iss{idx}", height=80, label_visibility="collapsed")
                a, b = st.columns([1, 3])
                pos.stance = a.selectbox("Stand", STANCES, index=STANCES.index(pos.stance) if pos.stance in STANCES else 3,
                                         key=f"st{idx}")
                pos.explanation = b.text_area("Explanation / facts", pos.explanation, key=f"ex{idx}", height=90,
                                              placeholder="e.g. Difference is due to credit notes of Rs. 5,51,800 issued in March 2024 ...")
                pos.documents = b.text_input("Documents enclosed (separate with ;)", pos.documents, key=f"doc{idx}",
                                             placeholder="Reconciliation of GSTR-1 and GSTR-3B; Copies of credit notes")
                st.divider()
            if st.button("➕ Add another issue"):
                S.positions.append(Position(issue="[DESCRIBE THE ISSUE]"))
                st.rerun()

# ================================================================= ④ DRAFTS & COMPARE
with t4:
    skills = load_skills()
    if not S.positions:
        st.info("Analyse the issues (tab ②) and record the client's stand (tab ③) first.")
    else:
        with st.container(border=True):
            st.subheader("Generate a draft")
            g1, g2, g3 = st.columns([1.2, 1.6, 1])
            eng = g1.selectbox("Engine", engines_available(), key="dr_eng")
            names = ["None"] + [s.name for s in skills] + ["Upload a skill (.md)"]
            sug = suggest(skills, rule["id"] if rule else None)
            default = names.index(sug.name) if (sug and eng != OFFLINE) else 0
            skill_pick = g2.selectbox("Skill", names, index=default, key=f"sk_{eng}",
                                      help="A practitioner playbook the AI follows. Works with any AI engine.",
                                      disabled=eng == OFFLINE)
            tone = g3.selectbox("Tone", ["Polite and formal", "Firm", "Brief"])
            instructions = st.text_input("Any other instruction for the draft", placeholder="e.g. Mention that the supplier was active on the date of invoice")
            skill_text, skill_name = "", ""
            if eng != OFFLINE and skill_pick == "Upload a skill (.md)":
                up = st.file_uploader("Skill file", type=["md", "txt"], key="skill_up")
                if up:
                    sk = parse_skill(up.getvalue().decode("utf-8", "ignore"), up.name)
                    skill_text, skill_name = sk.body, sk.name
            elif eng != OFFLINE and skill_pick != "None":
                sk = next(s for s in skills if s.name == skill_pick)
                skill_text, skill_name = sk.body, sk.name
            if skill_text:
                with st.expander(f"📘 Skill: {skill_name}"):
                    st.markdown(skill_text)
            locked = eng != OFFLINE and not ai_unlocked()
            if locked:
                st.caption("🔒 Confirm masking for every file in tab ① to use an AI engine.")
            b1, b2 = st.columns([1, 1])

            def run(engine: str, sk_text: str, sk_name: str):
                text_out, entry = draft(notice_text, facts, rule, deadline, S.positions, tone, instructions,
                                        settings_for(engine), skill=sk_text)
                S.audit.append(entry)
                return S.store.add(engine, settings_for(engine).model, sk_name, text_out)

            if b1.button("✍️ Generate draft", type="primary", disabled=locked, use_container_width=True):
                with st.spinner(f"Drafting with {eng}..."):
                    try:
                        v = run(eng, skill_text, skill_name)
                        S.view_vid = v.vid
                        st.success(f"Saved as {v.vid}.")
                    except LLMError as exc:
                        st.error(str(exc))
            ready_ai = [e for e in AI_ENGINES if conn[e]["ready"]]
            if b2.button(f"⚡ Generate with all engines ({1 + len(ready_ai)})", use_container_width=True,
                         disabled=bool(ready_ai) and not ai_unlocked(),
                         help="Offline plus every AI engine that has a key, each with the suggested skill."):
                for e in [OFFLINE] + ready_ai:
                    with st.spinner(f"Drafting with {e}..."):
                        try:
                            sk = sug if (e != OFFLINE and sug) else None
                            run(e, sk.body if sk else "", sk.name if sk else "")
                        except LLMError as exc:
                            st.error(f"{e}: {exc}")
                st.rerun()

        if S.store.versions:
            with st.container(border=True):
                st.subheader("Draft versions")
                st.dataframe(pd.DataFrame([{"Version": v.vid, "Engine": v.engine, "Skill": v.skill or "-", "Model": v.model,
                                            "Created": v.created, "Words": v.words, "Final": "★ Final" if v.final else ""}
                                           for v in S.store.versions]), hide_index=True, use_container_width=True)
                view = st.radio("View", ["📖 Read & edit", "🪟 Side by side", "🔁 Track changes"], horizontal=True)
                vids = [v.vid for v in S.store.versions]
                labels = {v.vid: v.label for v in S.store.versions}

                if view == "📖 Read & edit":
                    cur = S.get("view_vid", vids[-1])
                    vid = st.selectbox("Version", vids, index=vids.index(cur) if cur in vids else len(vids) - 1,
                                       format_func=lambda x: labels[x])
                    v = S.store.get(vid)
                    e1, e2 = st.columns([3, 2])
                    with e1:
                        edited = st.text_area("Edit (Markdown)", v.text, height=520, key=f"edit_{vid}")
                        s1, s2, s3 = st.columns(3)
                        if s1.button("💾 Update this version", disabled=edited == v.text):
                            v.text = edited
                            st.rerun()
                        if s2.button("➕ Save as new version", disabled=edited == v.text):
                            nv = S.store.add(v.engine, v.model, (v.skill + " (edited)") if v.skill else "edited", edited)
                            S.view_vid = nv.vid
                            st.rerun()
                        if s3.button("★ Mark as final", type="primary"):
                            S.store.mark_final(vid)
                            S.pb = None
                            st.rerun()
                    with e2:
                        st.markdown("**Before you finalise**")
                        for lab, ok in review_checklist(v.text, facts, deadline):
                            st.markdown(f"{'✅' if ok else '⬜'} {lab}")
                        ph = placeholders_in(v.text)
                        if ph:
                            st.caption("Still to fill: " + ", ".join(ph[:12]) + (" ..." if len(ph) > 12 else ""))
                        stem = f"{(rule['id'] if rule else 'Notice')}_Reply_{v.vid}_{re.sub(r'[^A-Za-z0-9]+', '_', v.engine)}"
                        st.download_button("⬇ Word (.docx)", markdown_to_docx(v.text, stem), f"{stem}.docx",
                                           "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                           type="primary", use_container_width=True)
                        st.download_button("⬇ Markdown (.md)", v.text, f"{stem}.md", "text/markdown", use_container_width=True)
                        with st.expander("Preview"):
                            st.markdown(v.text)
                else:
                    a_default = vids[-2] if len(vids) > 1 else vids[0]
                    c1, c2 = st.columns(2)
                    va = S.store.get(c1.selectbox("Draft A", vids, index=vids.index(a_default), format_func=lambda x: labels[x]))
                    vb = S.store.get(c2.selectbox("Draft B", vids, index=len(vids) - 1, format_func=lambda x: labels[x]))
                    st.caption(f"Similarity {similarity(va.text, vb.text) * 100:.0f}% · A: {va.words} words · B: {vb.words} words")
                    if view == "🪟 Side by side":
                        x, y = st.columns(2)
                        for n, (col, v) in enumerate(((x, va), (y, vb))):
                            with col:
                                st.markdown(f"**{v.vid} · {v.engine}{' + ' + v.skill if v.skill else ''}**")
                                with st.container(height=620, border=True):
                                    st.markdown(v.text)
                                if st.button(f"★ Mark {v.vid} as final", key=f"fin_{n}_{v.vid}"):
                                    S.store.mark_final(v.vid)
                                    S.pb = None
                                    st.rerun()
                    else:
                        st.markdown("<span class='small'>Red struck-through = only in A · Green = only in B</span>", unsafe_allow_html=True)
                        st.markdown(f"<div class='doc'>{diff_html(va.text, vb.text)}</div>", unsafe_allow_html=True)

                buf = io.BytesIO()
                with zipfile.ZipFile(buf, "w") as z:
                    for v in S.store.versions:
                        z.writestr(f"{v.vid}_{re.sub(r'[^A-Za-z0-9]+', '_', v.engine)}.md", v.text)
                        z.writestr(f"{v.vid}_{re.sub(r'[^A-Za-z0-9]+', '_', v.engine)}.docx", markdown_to_docx(v.text, v.vid))
                st.download_button("⬇ All versions (.zip)", buf.getvalue(), "Draft_versions.zip", "application/zip")
                st.caption("Use 💾 Save case in the sidebar to keep these versions on this computer and reopen them later.")

# ================================================================= ⑤ ANNEXURES & PAPER BOOK
with t5:
    final = S.store.final
    if not final:
        st.info("Mark one draft as ★ final in tab ④ to build the Paper Book.")
    else:
        with st.container(border=True):
            st.subheader("Annexures")
            st.caption(f"Final reply: {final.label}")
            if st.button("📋 Load list from the reply's 'Documents enclosed'") or (not S.annexures and annexures_from_draft(final.text) and S.get("ann_loaded_for") != final.vid):
                S.annexures = [{"number": n, "title": t, "file_name": "", "data": b""} for n, t in annexures_from_draft(final.text)]
                S.ann_loaded_for = final.vid
                st.rerun()
            df = pd.DataFrame([{"Annexure No.": a["number"], "Description": a["title"]} for a in S.annexures]
                              or [{"Annexure No.": "A-1", "Description": ""}])
            ed = st.data_editor(df, num_rows="dynamic", hide_index=True, use_container_width=True, key="ann_ed")
            new = []
            for _, r in ed.iterrows():
                if str(r["Description"]).strip() or str(r["Annexure No."]).strip():
                    old = next((a for a in S.annexures if a["number"] == r["Annexure No."]), {})
                    new.append({"number": str(r["Annexure No."]).strip(), "title": str(r["Description"]).strip(),
                                "file_name": old.get("file_name", ""), "data": old.get("data", b"")})
            S.annexures = new
            st.markdown("**Upload each annexure** (PDF, JPG or PNG; save Word files as PDF first)")
            for i, a in enumerate(S.annexures):
                c1, c2 = st.columns([2, 3])
                c1.markdown(f"**{a['number']}** · {a['title'] or '(no description)'}<br>"
                            f"<span class='small'>{'📎 ' + a['file_name'] if a['data'] else '⏳ not uploaded'}</span>",
                            unsafe_allow_html=True)
                up = c2.file_uploader(f"File for {a['number']}", type=["pdf", "jpg", "jpeg", "png"], key=f"af_{i}_{a['number']}",
                                      label_visibility="collapsed")
                if up and up.name != a["file_name"]:
                    a["file_name"], a["data"] = up.name, up.getvalue()
                    S.pb = None
                    st.rerun()

        with st.container(border=True):
            st.subheader("Cover page details")
            d = S.cover or {}
            reg = (f"GSTIN {facts.gstins[0]}" if facts.gstins else (f"PAN {facts.pans[0]}" if facts.pans else "[GSTIN / PAN]"))
            names = [e.value for e in S.book.entities if e.kind == "NAME"]
            c1, c2 = st.columns(2)
            cover = CoverDetails(
                authority=c1.text_input("Before (authority / officer)", d.get("authority", "[DESIGNATION AND OFFICE OF THE OFFICER]")),
                taxpayer=c2.text_input("In the matter of (taxpayer)", d.get("taxpayer", ("M/s " + names[0]) if names else "[TAXPAYER NAME]")),
                registration=c1.text_input("GSTIN / PAN", d.get("registration", reg)),
                notice_title=c2.text_input("Notice", d.get("notice_title", rule["title"] if rule else "[NATURE OF NOTICE]")),
                reference=c1.text_input("Reference no.", d.get("reference", facts.reference_no or "[REFERENCE NO.]")),
                din=c2.text_input("DIN", d.get("din", facts.din or "")),
                notice_date=c1.text_input("Notice date", d.get("notice_date", facts.notice_date.strftime("%d.%m.%Y") if facts.notice_date else "[DATE OF NOTICE]")),
                period=c2.text_input("Period", d.get("period", ("F.Y. " + ", ".join(facts.financial_years)) if facts.financial_years else (("A.Y. " + ", ".join(facts.assessment_years)) if facts.assessment_years else ""))),
                filed_by=c1.text_input("Submitted by", d.get("filed_by", "[NAME OF AUTHORISED REPRESENTATIVE]")),
                firm=c2.text_input("Firm / designation", d.get("firm", "")),
                filing_date=c1.text_input("Date of filing", d.get("filing_date", date.today().strftime("%d.%m.%Y"))),
                place=c2.text_input("Place", d.get("place", "[PLACE]")),
            )
            S.cover = asdict(cover)

        with st.container(border=True):
            st.subheader("Paper Book")
            missing = [a["number"] for a in S.annexures if not a["data"]]
            if missing:
                st.caption(f"⏳ Not uploaded yet: {', '.join(missing)}. Their divider pages will still be included.")
            if st.button("📚 Generate Paper Book", type="primary"):
                try:
                    anns = [Annexure(a["number"], a["title"], a["file_name"], a["data"]) for a in S.annexures if a["number"]]
                    S.pb = build_paper_book(cover, final.text, anns)
                except Exception as exc:  # a damaged or protected PDF
                    st.error(str(exc))
            if S.pb:
                for w in S.pb.warnings:
                    st.warning(w)
                st.success(f"Paper Book ready: {S.pb.total_pages} pages (cover, index, reply and {len(S.annexures)} annexure(s)).")
                st.table(pd.DataFrame(S.pb.index_rows, columns=["S. No.", "Particulars", "Page No(s)."]).set_index("S. No."))
                fname = re.sub(r"[^A-Za-z0-9 _.-]", "", f"Paper Book - {cover.taxpayer}")[:80] + ".pdf"
                st.download_button("⬇ Download Paper Book (PDF)", S.pb.pdf, fname, "application/pdf", type="primary")

# ================================================================= AUDIT LOG
with t6:
    st.subheader("AI audit log")
    st.caption("What was sent, when, to which engine, and how many items were masked. API keys are never recorded.")
    if S.audit:
        st.dataframe(pd.DataFrame([{k: v for k, v in e.as_dict().items() if k != "masked_prompt_preview"} for e in S.audit]),
                     hide_index=True, use_container_width=True)
        st.download_button("⬇ Audit log (.json)", audit_json(S.audit), "AI_Audit_Log.json", "application/json")
    else:
        st.caption("Nothing sent yet.")

st.divider()
st.caption("This tool prepares first drafts for review by a Chartered Accountant. It does not give legal advice. "
           "Dates, sections and amounts must be checked against the original notice, and no reply should be filed without professional review.")
