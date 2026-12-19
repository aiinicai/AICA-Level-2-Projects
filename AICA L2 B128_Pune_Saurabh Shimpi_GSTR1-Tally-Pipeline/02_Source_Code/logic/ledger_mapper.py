"""Smart Ledger & GSTIN Auto-Mapper (Logical Layer).

Combines saved client-specific mapping rules (from Database Layer),
fuzzy string matching (difflib), dominant GST rate resolution, and
optional LLM semantic mapping (Gemini/Ollama) using 01_Prompts/ledger_mapping_prompt.txt.
"""

from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from functools import lru_cache
from typing import Any

import requests

from config import DEFAULT_GEMINI_MODEL, get_prompt_text
from database.repositories import LedgerMappingRepository
from .models import InvoiceRecord, LedgerSuggestion


def _format_rate(rate: float) -> str:
    return str(int(rate)) if float(rate).is_integer() else f"{rate:g}"


def _dominant_gst_rate(invoice: InvoiceRecord) -> float:
    if invoice.line_items:
        # Pick the GST rate contributing highest taxable value
        totals_by_rate: dict[float, float] = {}
        for item in invoice.line_items:
            r = float(item.gst_rate)
            totals_by_rate[r] = totals_by_rate.get(r, 0.0) + float(item.taxable_value)
        return max(totals_by_rate.items(), key=lambda kv: kv[1])[0]

    if invoice.taxable_value > 0:
        total_tax = invoice.cgst_amount + invoice.sgst_amount + invoice.igst_amount
        inferred = round((total_tax / invoice.taxable_value) * 100, 1)
        return inferred
    return 18.0


FUZZY_ENTITY_THRESHOLD: float = 0.90

_ENTITY_NOISE_RE = re.compile(
    r"\b(?:m/s|private\s+limited|pvt\.?\s*ltd\.?|limited|ltd\.?|llp|inc\.?|trustee\s+co\.?|"
    r"mutual\s+fund|asset\s+management|amc|\(unregistered\)|unregistered|a/c)\b",
    re.IGNORECASE,
)


@lru_cache(maxsize=2048)
def _normalize_entity_name(name: str) -> str:
    s = (name or "").lower().strip()
    s = _ENTITY_NOISE_RE.sub(" ", s)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _similarity_parts(
    raw_a: str,
    na: str,
    ta: frozenset[str],
    raw_b: str,
    nb: str,
    tb: frozenset[str],
) -> float:
    if not raw_a or not raw_b:
        return 0.0
    if raw_a == raw_b:
        return 1.0
    if not na or not nb:
        return SequenceMatcher(None, raw_a, raw_b).ratio()
    if na == nb:
        return 0.98
    shared = len(ta & tb)
    overlap = shared / max(len(ta), len(tb)) if (ta and tb) else 0.0
    # Upper bound on SequenceMatcher ratio is 2*min/(len1+len2); skip expensive diff if impossible
    la, lb = len(na), len(nb)
    if overlap <= FUZZY_ENTITY_THRESHOLD and (2 * min(la, lb)) / (la + lb) <= FUZZY_ENTITY_THRESHOLD:
        return overlap
    r_norm = SequenceMatcher(None, na, nb).ratio()
    return max(r_norm, overlap)


def _similarity(a: str, b: str) -> float:
    raw_a = (a or "").lower().strip()
    raw_b = (b or "").lower().strip()
    if not raw_a or not raw_b:
        return 0.0
    if raw_a == raw_b:
        return 1.0
    na = _normalize_entity_name(raw_a)
    nb = _normalize_entity_name(raw_b)
    return _similarity_parts(
        raw_a,
        na,
        frozenset(na.split()) if na else frozenset(),
        raw_b,
        nb,
        frozenset(nb.split()) if nb else frozenset(),
    )


def build_tally_fuzzy_index(
    tally_ledgers: list[dict[str, Any]],
) -> list[tuple[str, str, str, frozenset[str]]]:
    """Precompute normalized strings & tokens once per Tally ledger batch."""
    out: list[tuple[str, str, str, frozenset[str]]] = []
    for entry in tally_ledgers:
        lname = (entry.get("ledger_name") or "").strip()
        if not lname:
            continue
        raw_b = lname.lower()
        nb = _normalize_entity_name(raw_b)
        tb = frozenset(nb.split()) if nb else frozenset()
        out.append((lname, raw_b, nb, tb))
    return out


def find_best_tally_fuzzy_match(
    query_name: str,
    tally_ledgers: list[dict[str, Any]],
    min_threshold: float = FUZZY_ENTITY_THRESHOLD,
    precomputed_index: list[tuple[str, str, str, frozenset[str]]] | None = None,
) -> tuple[str | None, float]:
    """Find best matching pulled Tally ledger using fuzzy logic strictly > min_threshold (0.90)."""
    q = (query_name or "").strip()
    if not q or (not tally_ledgers and not precomputed_index):
        return None, 0.0
    raw_a = q.lower()
    na = _normalize_entity_name(raw_a)
    ta = frozenset(na.split()) if na else frozenset()
    idx_entries = precomputed_index if precomputed_index is not None else build_tally_fuzzy_index(tally_ledgers)

    best_name: str | None = None
    best_score = 0.0
    for lname, raw_b, nb, tb in idx_entries:
        score = _similarity_parts(raw_a, na, ta, raw_b, nb, tb)
        if score > best_score:
            best_score = score
            best_name = lname
            if best_score >= 1.0:
                break
    if best_name and best_score > min_threshold:
        return best_name, round(best_score, 4)
    return None, round(best_score, 4)


def _match_tally_ledger_name(
    tally_ledgers: list[dict[str, Any]],
    keywords: tuple[str, ...],
    rate_str: str = "",
    prefer_groups: tuple[str, ...] = (),
    exclude_keywords: tuple[str, ...] = (),
    exclude_groups: tuple[str, ...] = (),
) -> str | None:
    """Match best pulled Tally ledger name for sales/tax/round-off."""
    best: tuple[float, str] | None = None
    for entry in tally_ledgers:
        lname = (entry.get("ledger_name") or "").strip()
        pgroup = (entry.get("parent_group") or "").lower().strip()
        if not lname:
            continue
        low = lname.lower()
        if exclude_keywords and any(ex in low for ex in exclude_keywords):
            continue
        if exclude_groups and any(eg in pgroup for eg in exclude_groups):
            continue
        score = 0.0
        for kw in keywords:
            if kw in low:
                score += 0.45
        if rate_str and re.search(rf"(?<!\d){re.escape(rate_str)}(?:\.0+)?\s*%?", low):
            score += 0.40
        if "sales accounts" in pgroup:
            score += 0.30
        elif prefer_groups and any(g in pgroup for g in prefer_groups):
            score += 0.15
        if score >= 0.45 and (best is None or score > best[0]):
            best = (score, lname)
    return best[1] if best else None


def reconcile_ledger_with_tally(
    current_name: str | None,
    role: str,
    tally_ledgers: list[dict[str, Any]],
    col_default: str = "",
    gst_rate: float = 18.0,
    supply_type: str = "INTRA",
) -> str | None:
    """Resolve current_name to an actual pulled Tally ledger if missing or differently cased."""
    if not tally_ledgers:
        return current_name
    by_low = {
        (e.get("ledger_name") or "").strip().lower(): (e.get("ledger_name") or "").strip()
        for e in tally_ledgers
        if (e.get("ledger_name") or "").strip()
    }
    group_by_low = {
        (e.get("ledger_name") or "").strip().lower(): (e.get("parent_group") or "").strip().lower()
        for e in tally_ledgers
        if (e.get("ledger_name") or "").strip()
    }
    r = role.upper().strip()
    cur = (current_name or "").strip()
    if cur and cur.lower() in by_low:
        cur_grp = group_by_low.get(cur.lower(), "")
        wrong_sales_grp = r == "SALES" and any(x in cur_grp for x in ("expense", "purchase"))
        if not wrong_sales_grp:
            return by_low[cur.lower()]
    cd = (col_default or "").strip()
    if cd and cd.lower() in by_low:
        cd_grp = group_by_low.get(cd.lower(), "")
        if not (r == "SALES" and any(x in cd_grp for x in ("expense", "purchase"))):
            return by_low[cd.lower()]

    rate_str = _format_rate(gst_rate)
    half_str = _format_rate(gst_rate / 2.0)
    resolved: str | None = None
    if r == "PARTY":
        resolved, _ = find_best_tally_fuzzy_match(cur, tally_ledgers, min_threshold=FUZZY_ENTITY_THRESHOLD)
    elif r == "SALES":
        kws = ("local", "intra", "sales", "brokerage", "commission", "service", "income") if supply_type == "INTRA" else ("inter", "igst", "sales", "brokerage", "commission", "service", "income")
        resolved = _match_tally_ledger_name(
            tally_ledgers, kws, rate_str, ("sales", "income"), exclude_keywords=("input", "gst", "tax", "payable"), exclude_groups=("expense", "purchase", "duties", "liability")
        )
    elif r == "CGST":
        resolved = _match_tally_ledger_name(
            tally_ledgers, ("output cgst", "cgst", "central tax"), half_str, ("duties", "tax"), exclude_keywords=("input", "paid", "credit")
        )
    elif r == "SGST":
        resolved = _match_tally_ledger_name(
            tally_ledgers, ("output sgst", "sgst", "utgst", "state tax"), half_str, ("duties", "tax"), exclude_keywords=("input", "paid", "credit")
        )
    elif r == "IGST":
        resolved = _match_tally_ledger_name(
            tally_ledgers, ("output igst", "igst", "integrated tax"), rate_str, ("duties", "tax"), exclude_keywords=("input", "paid", "credit")
        )
    elif r == "ROUNDOFF":
        resolved = _match_tally_ledger_name(tally_ledgers, ("round off", "roundoff", "rounding"))
    return resolved if resolved else current_name


def auto_map_tally_column_defaults(
    tally_ledgers: list[dict[str, Any]],
    current_mappings: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """Fill blank or nonexistent TallyColumnMapping defaults from pulled Tally ledgers."""
    if not tally_ledgers:
        return []
    by_low = {
        (e.get("ledger_name") or "").strip().lower(): (e.get("ledger_name") or "").strip()
        for e in tally_ledgers
        if (e.get("ledger_name") or "").strip()
    }
    out: list[dict[str, str]] = []
    for m in current_mappings:
        tf = m.get("tally_field", "")
        cur_default = (m.get("default_tally_ledger") or "").strip()
        if cur_default and cur_default.lower() not in by_low:
            cur_default = ""
        elif cur_default:
            cur_default = by_low[cur_default.lower()]
        src_col = (m.get("invoice_source_col") or "").strip()
        notes = (m.get("notes") or "").strip()
        new_default = cur_default
        if not new_default:
            if tf == "SALES_LEDGER":
                new_default = _match_tally_ledger_name(
                    tally_ledgers, ("sales", "brokerage", "commission", "service", "income"), "18", ("sales", "income"), exclude_keywords=("input", "gst", "tax", "payable"), exclude_groups=("expense", "purchase", "duties", "liability")
                ) or ""
            elif tf == "CGST_LEDGER":
                new_default = _match_tally_ledger_name(
                    tally_ledgers, ("output cgst", "cgst", "central tax"), "9", ("duties", "tax"), exclude_keywords=("input", "paid", "credit")
                ) or ""
            elif tf == "SGST_LEDGER":
                new_default = _match_tally_ledger_name(
                    tally_ledgers, ("output sgst", "sgst", "utgst", "state tax"), "9", ("duties", "tax"), exclude_keywords=("input", "paid", "credit")
                ) or ""
            elif tf == "IGST_LEDGER":
                new_default = _match_tally_ledger_name(
                    tally_ledgers, ("output igst", "igst", "integrated tax"), "18", ("duties", "tax"), exclude_keywords=("input", "paid", "credit")
                ) or ""
            elif tf == "ROUNDOFF_LEDGER":
                new_default = _match_tally_ledger_name(
                    tally_ledgers, ("round off", "roundoff", "rounding"), "", ()
                ) or ""
        out.append(
            {
                "tally_field": tf,
                "invoice_source_col": src_col,
                "default_tally_ledger": new_default,
                "notes": notes,
            }
        )
    return out


class SmartLedgerMapper:
    """Suggests and persists TallyPrime ledger mappings per client GSTIN."""

    def __init__(self, mapping_repo: LedgerMappingRepository) -> None:
        self.mapping_repo = mapping_repo

    def suggest_ledgers(
        self,
        client_id: int,
        invoice: InvoiceRecord,
        gemini_api_key: str = "",
        tally_ledgers: list[dict[str, Any]] | None = None,
        preloaded_rules: list[dict[str, Any]] | None = None,
        tally_fuzzy_index: list[tuple[str, str, str, frozenset[str]]] | None = None,
    ) -> LedgerSuggestion:
        rules = preloaded_rules if preloaded_rules is not None else self.mapping_repo.list_for_client(client_id)
        rate = _dominant_gst_rate(invoice)
        rate_str = _format_rate(rate)
        half_str = _format_rate(rate / 2.0)
        supply_type = invoice.supply_type or "INTRA"
        rec_gstin = (invoice.recipient_gstin or "").upper().strip()
        rec_name = (invoice.recipient_name or "").strip()
        pulled = tally_ledgers or []

        # Helper to auto-resolve sales/tax ledgers from pulled Tally ledgers if available
        def _auto_tax_and_sales() -> tuple[str | None, str | None, str | None, str | None, str | None]:
            if not pulled:
                return None, None, None, None, None
            supply_kw = ("local", "intra", "sales", "brokerage", "commission", "service", "income") if supply_type == "INTRA" else ("inter", "igst", "sales", "brokerage", "commission", "service", "income")
            sales_m = _match_tally_ledger_name(
                pulled, supply_kw, rate_str, ("sales", "income"), exclude_keywords=("input", "gst", "tax", "payable"), exclude_groups=("expense", "purchase", "duties", "liability")
            )
            ro_m = _match_tally_ledger_name(pulled, ("round off", "roundoff", "rounding"))
            if supply_type == "INTRA":
                cg_m = _match_tally_ledger_name(pulled, ("output cgst", "cgst", "central tax"), half_str, ("duties", "tax"), exclude_keywords=("input", "paid", "credit"))
                sg_m = _match_tally_ledger_name(pulled, ("output sgst", "sgst", "utgst", "state tax"), half_str, ("duties", "tax"), exclude_keywords=("input", "paid", "credit"))
                return sales_m, cg_m, sg_m, None, ro_m
            ig_m = _match_tally_ledger_name(pulled, ("output igst", "igst", "integrated tax"), rate_str, ("duties", "tax"), exclude_keywords=("input", "paid", "credit"))
            return sales_m, None, None, ig_m, ro_m

        def _finalize_sug(sug: LedgerSuggestion) -> LedgerSuggestion:
            if not pulled:
                return sug
            sug.party_ledger = reconcile_ledger_with_tally(sug.party_ledger, "PARTY", pulled, gst_rate=rate, supply_type=supply_type) or sug.party_ledger
            sug.sales_ledger = reconcile_ledger_with_tally(sug.sales_ledger, "SALES", pulled, gst_rate=rate, supply_type=supply_type) or sug.sales_ledger
            if sug.cgst_ledger:
                sug.cgst_ledger = reconcile_ledger_with_tally(sug.cgst_ledger, "CGST", pulled, gst_rate=rate, supply_type=supply_type)
            if sug.sgst_ledger:
                sug.sgst_ledger = reconcile_ledger_with_tally(sug.sgst_ledger, "SGST", pulled, gst_rate=rate, supply_type=supply_type)
            if sug.igst_ledger:
                sug.igst_ledger = reconcile_ledger_with_tally(sug.igst_ledger, "IGST", pulled, gst_rate=rate, supply_type=supply_type)
            if sug.round_off_ledger:
                sug.round_off_ledger = reconcile_ledger_with_tally(sug.round_off_ledger, "ROUNDOFF", pulled, gst_rate=rate, supply_type=supply_type) or sug.round_off_ledger
            return sug

        # 1. Exact Party GSTIN + Rate + Supply Type rule match
        if rec_gstin:
            for r in rules:
                if (
                    (r.get("party_gstin") or "").upper() == rec_gstin
                    and r["supply_type"] == supply_type
                    and abs(float(r["gst_rate"]) - rate) < 0.01
                ):
                    return _finalize_sug(
                        LedgerSuggestion(
                            party_ledger=r["party_ledger"],
                            sales_ledger=r["sales_ledger"],
                            cgst_ledger=r.get("cgst_ledger"),
                            sgst_ledger=r.get("sgst_ledger"),
                            igst_ledger=r.get("igst_ledger"),
                            round_off_ledger=r.get("round_off_ledger") or "Round Off",
                            confidence=0.99,
                            source="SAVED_GSTIN_RULE",
                            reasoning=f"Exact GSTIN rule '{r['rule_key']}' matched.",
                        )
                    )

        # 2. Fuzzy Party Name + Rate + Supply Type match (>90% criteria)
        best_fuzzy: tuple[float, dict[str, Any]] | None = None
        for r in rules:
            pat = r.get("party_name_pattern") or ""
            if pat and r["supply_type"] == supply_type and abs(float(r["gst_rate"]) - rate) < 0.01:
                score = _similarity(rec_name, pat)
                if score > FUZZY_ENTITY_THRESHOLD and (best_fuzzy is None or score > best_fuzzy[0]):
                    best_fuzzy = (score, r)

        if best_fuzzy is not None:
            score, r = best_fuzzy
            return _finalize_sug(
                LedgerSuggestion(
                    party_ledger=r["party_ledger"],
                    sales_ledger=r["sales_ledger"],
                    cgst_ledger=r.get("cgst_ledger"),
                    sgst_ledger=r.get("sgst_ledger"),
                    igst_ledger=r.get("igst_ledger"),
                    round_off_ledger=r.get("round_off_ledger") or "Round Off",
                    confidence=round(score, 2),
                    source="FUZZY_PARTY_90",
                    reasoning=f"Fuzzy party match ({score:.0%}, >90%) against '{r.get('party_name_pattern')}'.",
                )
            )

        # 3. Autonomous Fuzzy Match (>90%) directly against Pulled Tally Ledgers
        if pulled and rec_name:
            matched_party_ledger, p_score = find_best_tally_fuzzy_match(
                rec_name,
                pulled,
                min_threshold=FUZZY_ENTITY_THRESHOLD,
                precomputed_index=tally_fuzzy_index,
            )
            if matched_party_ledger is not None:
                t_sales, t_cgst, t_sgst, t_igst, t_ro = _auto_tax_and_sales()
                default_rule = next(
                    (
                        r
                        for r in rules
                        if not r.get("party_gstin")
                        and not r.get("party_name_pattern")
                        and r["supply_type"] == supply_type
                        and abs(float(r["gst_rate"]) - rate) < 0.01
                    ),
                    None,
                )
                return LedgerSuggestion(
                    party_ledger=matched_party_ledger,
                    sales_ledger=t_sales or (default_rule or {}).get("sales_ledger") or (
                        f"Local GST Sales @ {rate_str}%" if supply_type == "INTRA" else f"Interstate GST Sales @ {rate_str}%"
                    ),
                    cgst_ledger=t_cgst or ((default_rule or {}).get("cgst_ledger") if supply_type == "INTRA" else None),
                    sgst_ledger=t_sgst or ((default_rule or {}).get("sgst_ledger") if supply_type == "INTRA" else None),
                    igst_ledger=t_igst or ((default_rule or {}).get("igst_ledger") if supply_type == "INTER" else None),
                    round_off_ledger=t_ro or (default_rule or {}).get("round_off_ledger") or "Round Off",
                    confidence=round(p_score, 2),
                    source="AUTO_TALLY_FUZZY_90",
                    reasoning=f"Auto-matched Tally ledger '{matched_party_ledger}' ({p_score:.0%}, >90%).",
                )

        # 4. Optional LLM Semantic Classification if Gemini API Key is supplied
        if gemini_api_key.strip() and rules:
            try:
                llm_sug = self._suggest_via_gemini(invoice, rules, rate, gemini_api_key.strip())
                if llm_sug is not None:
                    return llm_sug
            except Exception:
                pass

        # 5. Client Rate + Supply Type Default Rule (enriched with pulled Tally ledgers automatically)
        t_sales, t_cgst, t_sgst, t_igst, t_ro = _auto_tax_and_sales()
        for r in rules:
            if (
                not r.get("party_gstin")
                and not r.get("party_name_pattern")
                and r["supply_type"] == supply_type
                and abs(float(r["gst_rate"]) - rate) < 0.01
            ):
                party_name = rec_name if (rec_name and rec_name != "Walk-in / Cash Customer") else r["party_ledger"]
                return LedgerSuggestion(
                    party_ledger=party_name,
                    sales_ledger=t_sales or r["sales_ledger"],
                    cgst_ledger=t_cgst or r.get("cgst_ledger"),
                    sgst_ledger=t_sgst or r.get("sgst_ledger"),
                    igst_ledger=t_igst or r.get("igst_ledger"),
                    round_off_ledger=t_ro or r.get("round_off_ledger") or "Round Off",
                    confidence=0.92,
                    source="CLIENT_RATE_AUTO",
                    reasoning=f"Auto-mapped {supply_type} @ {rate_str}% ledger profile without manual input.",
                )

        # 6. Deterministic Synthetic Fallback (zero manual help needed)
        if supply_type == "INTRA":
            return LedgerSuggestion(
                party_ledger=rec_name or "Sundry Debtors - Local",
                sales_ledger=t_sales or f"Local GST Sales @ {rate_str}%",
                cgst_ledger=t_cgst or f"Output CGST @ {half_str}%",
                sgst_ledger=t_sgst or f"Output SGST @ {half_str}%",
                igst_ledger=None,
                round_off_ledger=t_ro or "Round Off",
                confidence=0.91 if t_sales else 0.80,
                source="DETERMINISTIC_AUTO",
                reasoning=f"Auto-generated intra-state ledgers for {rate_str}% GST.",
            )
        return LedgerSuggestion(
            party_ledger=rec_name or "Sundry Debtors - Interstate",
            sales_ledger=t_sales or f"Interstate GST Sales @ {rate_str}%",
            cgst_ledger=None,
            sgst_ledger=None,
            igst_ledger=t_igst or f"Output IGST @ {rate_str}%",
            round_off_ledger=t_ro or "Round Off",
            confidence=0.91 if t_sales else 0.80,
            source="DETERMINISTIC_AUTO",
            reasoning=f"Auto-generated inter-state ledgers for {rate_str}% IGST.",
        )

    def _suggest_via_gemini(
        self,
        invoice: InvoiceRecord,
        rules: list[dict[str, Any]],
        rate: float,
        api_key: str,
    ) -> LedgerSuggestion | None:
        prompt_tpl = get_prompt_text("ledger_mapping_prompt.txt")
        available_sales = sorted({r["sales_ledger"] for r in rules if r.get("sales_ledger")})
        available_taxes = sorted(
            {
                x
                for r in rules
                for x in (r.get("cgst_ledger"), r.get("sgst_ledger"), r.get("igst_ledger"))
                if x
            }
        )
        context = {
            "available_sales_ledgers": available_sales,
            "available_tax_ledgers": available_taxes,
            "invoice_summary": {
                "recipient_name": invoice.recipient_name,
                "recipient_gstin": invoice.recipient_gstin,
                "supply_type": invoice.supply_type,
                "dominant_gst_rate": rate,
                "items": [i.description for i in invoice.line_items[:5]],
            },
        }
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{DEFAULT_GEMINI_MODEL}:generateContent?key={api_key}"
        )
        resp = requests.post(
            url,
            json={
                "contents": [{"parts": [{"text": f"{prompt_tpl}\n\n{json.dumps(context, indent=2)}"}]}],
                "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
            },
            timeout=25,
        )
        resp.raise_for_status()
        text_out = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        text_out = re.sub(r"^```(?:json)?\s*|\s*```$", "", text_out.strip(), flags=re.IGNORECASE)
        parsed = json.loads(text_out)
        return LedgerSuggestion(
            party_ledger=parsed.get("party_ledger") or invoice.recipient_name or "Sundry Debtors",
            sales_ledger=parsed.get("sales_ledger") or f"GST Sales @ {_format_rate(rate)}%",
            cgst_ledger=parsed.get("cgst_ledger"),
            sgst_ledger=parsed.get("sgst_ledger"),
            igst_ledger=parsed.get("igst_ledger"),
            round_off_ledger=parsed.get("round_off_ledger") or "Round Off",
            confidence=float(parsed.get("confidence", 0.88)),
            source="GEMINI_SEMANTIC",
            reasoning=str(parsed.get("reasoning", "Mapped via Gemini semantic classifier.")),
        )

    def save_confirmed_mapping(self, client_id: int, invoice: InvoiceRecord) -> int:
        """Persist a CA-confirmed ledger mapping rule for future invoice runs."""
        rate = _dominant_gst_rate(invoice)
        rec_gstin = (invoice.recipient_gstin or "").upper().strip() or None
        rec_name = (invoice.recipient_name or "").strip() or None
        if rec_gstin:
            rule_key = f"GSTIN_{rec_gstin}_{invoice.supply_type}_{_format_rate(rate)}"
        elif rec_name:
            slug = re.sub(r"[^A-Z0-9]+", "_", rec_name.upper()).strip("_")[:24]
            rule_key = f"PARTY_{slug}_{invoice.supply_type}_{_format_rate(rate)}"
        else:
            rule_key = f"DEFAULT_{invoice.supply_type}_{_format_rate(rate)}"

        return self.mapping_repo.upsert_rule(
            client_id=client_id,
            rule_key=rule_key,
            supply_type=invoice.supply_type,
            gst_rate=rate,
            party_ledger=invoice.party_ledger,
            sales_ledger=invoice.sales_ledger,
            cgst_ledger=invoice.cgst_ledger,
            sgst_ledger=invoice.sgst_ledger,
            igst_ledger=invoice.igst_ledger,
            round_off_ledger=invoice.round_off_ledger or "Round Off",
            party_gstin=rec_gstin,
            party_name_pattern=rec_name,
            confidence=1.0,
            source="USER_CONFIRMED",
        )
