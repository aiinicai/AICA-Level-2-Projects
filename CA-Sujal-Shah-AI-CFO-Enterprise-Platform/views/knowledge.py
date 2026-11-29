"""RAG: policy knowledge base search with citations."""
from __future__ import annotations

import html

import pandas as pd
import streamlit as st

from cfo_system.ai_engine import _post
from ui import theme
from ui.common import ai_cfg, show_table


def render(world, review):
    kb = world.kb
    theme.hero("Policy Knowledge Base (RAG)", "Retrieval-augmented answers grounded in the company's financial policies", [f"{len(kb.docs)} documents", f"{len(kb.chunks)} passages", f"{len(kb.thresholds)} policy thresholds"])
    t1, t2, t3 = st.tabs(["Ask the policy base", "Documents", "Machine-readable thresholds"])
    with t1:
        q = st.text_input("Ask a policy question", placeholder="e.g. When must a customer be put on credit hold?  Who approves unbudgeted capex?", key="kb_q")
        k = st.slider("Passages to retrieve", 1, 8, 4, key="kb_k")
        if q:
            hits = kb.search(q, k)
            if not hits:
                st.warning("No matching policy passage found.")
            else:
                cfg = ai_cfg()
                if cfg.mode != "offline" and st.toggle("Compose an answer with the AI (uses only the retrieved passages)", value=False, key="kb_ai"):
                    ctx = "\n".join(f"{h.chunk.citation}: {h.chunk.text}" for h in hits)
                    txt, err = _post(cfg, [{"role": "system", "content": "Answer ONLY from the policy excerpts. Cite clauses in square brackets exactly as given. If the excerpts do not answer, say so."},
                                           {"role": "user", "content": f"Question: {q}\n\nExcerpts:\n{ctx}"}])
                    st.markdown(txt if txt else f"_AI unavailable ({err}); showing retrieved passages._")
                st.markdown("**Retrieved passages**")
                for h in hits:
                    st.markdown(f'<div class="finding Info"><span class="cite">{html.escape(h.chunk.citation)}</span> <span class="badge b-Low">score {h.score}</span>'
                                f'<div style="margin-top:6px">{html.escape(h.chunk.text)}</div><div class="meta">{html.escape(h.chunk.title)}</div></div>', unsafe_allow_html=True)
        st.caption("Retrieval uses BM25 ranking over policy sections. Every passage carries a citation (document - section) that agents and the AI CFO reuse in their findings.")
    with t2:
        show_table(kb.doc_table().set_index("Doc ID"), scale=False, raw_cols=("Chunks",), height="auto")
        d = st.selectbox("Read a document", list(kb.docs), key="kb_doc")
        for c in [c for c in kb.chunks if c.doc_id == d]:
            st.markdown(f"**{c.section or c.title}**")
            st.write(c.text)
        st.info("Add your own policies (PDF, Word, text, markdown) on the Data & Settings page - they are indexed instantly and become searchable and citable.")
    with t3:
        rows = [{"Key": t.key, "Value": t.value, "Unit": t.unit, "Description": t.description, "Source": t.citation} for t in kb.thresholds.values()]
        show_table(pd.DataFrame(rows).set_index("Key"), scale=False, raw_cols=("Value",), dec2=("Value",), height=520)
        st.caption("These thresholds are parsed from the policy text and drive the agents' tests (covenants, DSO targets, DoA limits, variance triggers ...). Change the policy -> change the test.")
