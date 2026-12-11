from __future__ import annotations

import logging
from typing import Any

import httpx
from tax_core.config import get_settings

from tax_gst.retrieval import retrieve_statute_chunks

logger = logging.getLogger(__name__)


def _llm_reply(allegation: dict[str, Any], citations: list[dict[str, Any]]) -> str:
    settings = get_settings()
    cite_lines = "\n".join(
        f"- {c['act']} §{c['section']}: {c.get('title', '')} (chunk_id: {c.get('id', c['section'])})"
        for c in citations
    )
    prompt = (
        "Draft a professional point-wise reply paragraph for a GST show-cause notice. "
        "Use only the provided citations. Mark as draft—not legal advice.\n\n"
        f"Allegation: {allegation.get('text', '')[:2000]}\n\nCitations:\n{cite_lines}"
    )
    if settings.allow_external_llm and settings.llm_api_key and settings.llm_api_base:
        try:
            resp = httpx.post(
                f"{settings.llm_api_base.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {settings.llm_api_key}"},
                json={
                    "model": settings.llm_model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.2,
                },
                timeout=60,
            )
            resp.raise_for_status()
            reply = resp.json()["choices"][0]["message"]["content"]
            if not isinstance(reply, str) or not reply.strip():
                raise ValueError("LLM response did not contain reply text")
            return reply
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as error:
            logger.warning("LLM request failed (%s); using template fallback", type(error).__name__)
    elif settings.llm_api_key and settings.llm_api_base:
        logger.info("External LLM is configured but disabled; using template fallback")
    return _template_reply(allegation, citations)


def _template_reply(allegation: dict[str, Any], citations: list[dict[str, Any]]) -> str:
    cites = ", ".join(f"{c['act']} §{c['section']}" for c in citations) or "relevant CGST provisions"
    return (
        f"With respect to allegation {allegation.get('seq')}, we submit that the ITC claimed is supported by "
        f"valid tax invoices and reconciliation with GSTR-2B/3B. Without prejudice, we rely on {cites}. "
        "Detailed reconciliation is annexed. [DRAFT — not legal advice.]"
    )


def build_reply_draft(
    matter: dict[str, Any],
    allegations: list[dict[str, Any]],
    corpus: list[dict[str, Any]],
    case_chunks: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    sections: list[dict[str, Any]] = []
    for alg in allegations:
        citations = retrieve_statute_chunks(alg, corpus)
        for c in citations:
            c["id"] = c.get("id") or c["section"]
        reply_text = _llm_reply(alg, citations)
        sections.append(
            {
                "allegation_seq": alg.get("seq"),
                "allegation_summary": alg.get("text", "")[:500],
                "reply": reply_text,
                "citations": [
                    {"section": c["section"], "act": c["act"], "chunk_id": str(c.get("id")), "confidence": 0.85}
                    for c in citations
                ],
            }
        )

    intro = (
        f"Sub: Reply to {matter.get('notice_type', 'show-cause notice')} "
        f"Ref: {matter.get('reference_no', '—')} Period: {matter.get('tax_period', '—')}\n\n"
        "Madam/Sir,\n\nWe refer to the above notice and submit our reply point-wise below. "
        "This response is a draft prepared with document assistance only and does not constitute legal advice.\n"
    )
    prayer = (
        "\n\nPRAYER\nWe request that the proceedings be dropped/clarified after considering our submissions "
        "and annexed reconciliations.\n\nThanking you,\nAuthorised Signatory"
    )
    body_md_parts = [intro]
    for s in sections:
        body_md_parts.append(f"\n### Point {s['allegation_seq']}\n\n{s['reply']}\n")
    body_md_parts.append(prayer)
    body_markdown = "\n".join(body_md_parts)

    return {
        "introduction": intro,
        "point_wise": sections,
        "prayer": prayer.strip(),
        "body_markdown": body_markdown,
        "disclaimer": "DRAFT ONLY — NOT LEGAL ADVICE. Requires qualified professional review before filing.",
        "case_chunk_count": len(case_chunks or []),
    }