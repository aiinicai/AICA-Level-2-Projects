"""Supervisor agent: routes work, runs specialists in parallel, passes peer context to the risk agent, resolves cross-agent
insights and writes the final briefing / answer with policy citations."""
from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import pandas as pd

from .agents import (DocumentIntelligenceAgent, ForecastScenarioAgent, LiquidityAgent, PerformanceAgent, RiskComplianceAgent)
from .base import Bus, AgentReport, Finding, SEV_RANK

SUP_PROMPT = ("You are the Supervisor Agent of an AI CFO office. Five specialist agents (Performance, Liquidity, Forecast & Scenario, Risk & Compliance, "
              "Document Intelligence) have analysed the company and sent you structured findings. Combine them into a decisive briefing for the CFO. "
              "Use ONLY the supplied findings, figures and policy excerpts; never invent numbers. Keep policy citations in square brackets exactly as given. "
              "Resolve overlaps, point out where agents' findings reinforce each other, and prioritise.")

FULL_WORDS = ("overall", "full review", "board", "everything", "summary", "summarise", "summarize", "briefing", "health", "where do we stand", "management report", "key risks", "investigate")


@dataclass
class SupervisorResult:
    question: str
    plan: list
    reports: dict
    cross: list
    synthesis: str
    synthesis_source: str
    policy_hits: list
    bus: Bus
    seconds: float
    priorities: pd.DataFrame
    error: str | None = None

    def all_findings(self):
        return [f for r in self.reports.values() for f in r.findings]

    def register(self) -> pd.DataFrame:
        r = self.reports.get("Risk & Compliance Agent")
        return r.tables.get("Risk register", pd.DataFrame()) if r else pd.DataFrame()


class Supervisor:
    name = "Supervisor"

    def __init__(self, world, cfg=None, mc_runs: int = 800, narrate_agents: bool = True):
        self.w, self.cfg, self.mc_runs, self.narrate_agents = world, cfg, mc_runs, narrate_agents

    # ---------------------------------------------------------------- routing
    def route(self, question: str) -> list[str]:
        q = (question or "").lower()
        classes = [PerformanceAgent, LiquidityAgent, ForecastScenarioAgent, DocumentIntelligenceAgent, RiskComplianceAgent]
        if not q.strip() or any(k in q for k in FULL_WORDS):
            return [c.name for c in classes]
        scores = {c.name: sum(1 for t in c.topics if t in q) for c in classes}
        picked = [n for n, s in scores.items() if s > 0]
        if not picked:
            picked = ["Performance Agent", "Liquidity Agent"]
        if any(n in picked for n in ("Liquidity Agent", "Performance Agent", "Forecast & Scenario Agent")) and "Risk & Compliance Agent" not in picked and "risk" in q:
            picked.append("Risk & Compliance Agent")
        return picked

    def _make(self, cls, bus):
        return cls(self.w, bus, self.mc_runs) if cls is ForecastScenarioAgent else cls(self.w, bus)

    # ------------------------------------------------------------------- run
    def run(self, question: str = "") -> SupervisorResult:
        t0 = time.time()
        bus = Bus()
        want = self.route(question)
        classes = {c.name: c for c in (PerformanceAgent, LiquidityAgent, ForecastScenarioAgent, DocumentIntelligenceAgent, RiskComplianceAgent)}
        task = question.strip() or "Full financial review for the Board"
        bus.send("User", self.name, "assign", task)
        plan = [{"Agent": n, "Role": classes[n].role, "Phase": 2 if n == "Risk & Compliance Agent" else 1} for n in want]
        bus.send(self.name, "All", "assign", f"Plan: {', '.join(want)}. Phase 1 runs in parallel; the Risk & Compliance Agent runs in phase 2 with the other agents' reports as peer context.")
        cfg = self.cfg if self.narrate_agents else None
        reports: dict[str, AgentReport] = {}
        p1 = [n for n in want if n != "Risk & Compliance Agent"]
        with ThreadPoolExecutor(max_workers=max(len(p1), 1)) as ex:
            futs = {n: ex.submit(self._make(classes[n], bus).run, task, cfg) for n in p1}
            for n, f in futs.items():
                reports[n] = f.result()
        if "Risk & Compliance Agent" in want:
            bus.send(self.name, "Risk & Compliance Agent", "peer_context", f"Attached reports from: {', '.join(reports) or 'none'}")
            reports["Risk & Compliance Agent"] = self._make(RiskComplianceAgent, bus).run(task, cfg, peers=dict(reports))
        # ---- policy retrieval (RAG) for the question
        hits = []
        if question.strip():
            hits = self.w.kb.search(question, 3)
            bus.send(self.name, "Knowledge base", "tool_call", f"RAG search -> {len(hits)} clauses: " + ", ".join(h.chunk.citation for h in hits))
        cross = self.cross_checks(reports)
        for c in cross:
            bus.send(self.name, "Supervisor", "synthesis", c["insight"])
        prio = self.priorities(reports)
        syn, src = self.synthesise(question, reports, cross, hits, prio)
        bus.send(self.name, "User", "synthesis", f"Briefing ready ({src})")
        return SupervisorResult(question, plan, reports, cross, syn, src, hits, bus, round(time.time() - t0, 2), prio)

    # ----------------------------------------------------------- cross-checks
    def cross_checks(self, reps: dict) -> list[dict]:
        out = []
        has = lambda n, tag, sev=("High", "Medium"): any(tag in f.tags and f.severity in sev for f in reps.get(n, AgentReport("", "", "")).findings)
        if has("Performance Agent", "ebitda") or has("Performance Agent", "margin"):
            if has("Liquidity Agent", "dso") or has("Liquidity Agent", "inventory"):
                out.append({"agents": ["Performance", "Liquidity"], "insight": "Profit and cash are under pressure at the same time: margin erosion (Performance) coincides with slow collections and ageing stock (Liquidity) - the weakest unit is also the one absorbing the most working capital."})
        if has("Liquidity Agent", "covenant") and has("Forecast & Scenario Agent", "scenario"):
            out.append({"agents": ["Liquidity", "Forecast"], "insight": "Covenant headroom is limited today and the stress scenario consumes the credit facility - there is no cushion for a severe downturn; contingency funding should be arranged in advance."})
        if has("Risk & Compliance Agent", "provision") and has("Liquidity Agent", "ar"):
            out.append({"agents": ["Risk", "Liquidity"], "insight": "Receivables are both slow-paying and under-provided: the ECL shortfall is likely to hit profit as overdue balances age further."})
        if has("Document Intelligence Agent", "invoice", ("High",)):
            out.append({"agents": ["Document", "Risk"], "insight": "Invoice controls caught exceptions before payment (duplicate, VAT, unapproved vendor, authority limit) - these must be cleared or rejected before the next payment run."})
        if has("Forecast & Scenario Agent", "delay") and has("Liquidity Agent", "credit"):
            out.append({"agents": ["Forecast", "Liquidity"], "insight": "The same customers that exceed their credit limits are the ones the delay model expects to pay late - collection effort and credit holds should target them first."})
        return out

    def priorities(self, reps: dict) -> pd.DataFrame:
        rows = []
        for r in reps.values():
            for f in r.findings:
                if f.severity in ("High", "Medium") and f.action:
                    rows.append({"Severity": f.severity, "Area": f.area, "Issue": f.title, "Action": f.action, "Owner": f.owner, "Raised by": f.agent.replace(" Agent", ""),
                                 "Exposure": float(f.evidence.get("impact_omr", 0) or 0), "Policy": ", ".join(f.citations), "_s": f.score()})
        if not rows:
            return pd.DataFrame(columns=["Severity", "Area", "Issue", "Action", "Owner", "Raised by", "Exposure", "Policy"])
        df = pd.DataFrame(rows).sort_values("_s", ascending=False).drop_duplicates("Issue").drop(columns="_s").reset_index(drop=True)
        df.index += 1
        return df

    # -------------------------------------------------------------- synthesis
    def _policy_text(self, hits):
        return "\n".join(f"{h.chunk.citation}: {h.chunk.text[:420]}" for h in hits)

    def synthesise(self, question, reps, cross, hits, prio):
        offline = self.offline_text(question, reps, cross, hits, prio)
        if self.cfg is None or getattr(self.cfg, "mode", "offline") == "offline":
            return offline, "offline"
        from ..ai_engine import _post
        payload = {"question": question or "Full financial review for the Board", "agent_reports": [r.compact(6) for r in reps.values()],
                   "cross_agent_insights": [c["insight"] for c in cross], "policy_excerpts": self._policy_text(hits)}
        ask = (question.strip() or "Give the CFO a board-ready briefing")
        user = (f"{ask}\n\nSTRUCTURED INPUT (JSON):\n{json.dumps(payload, default=str, separators=(',', ':'))}\n\n"
                "Respond in markdown: a one-sentence headline, then the answer / key findings (bullets), then 'Recommended actions' (numbered, with owner). "
                "Cite policy clauses where relevant.")
        text, err = _post(self.cfg, [{"role": "system", "content": SUP_PROMPT}, {"role": "user", "content": user}])
        return (text, "online") if text else (offline, "offline")


    # -------------------------------------------- deterministic direct answers
    def _direct(self, question, reps) -> str:
        q, w = (question or "").lower(), self.w
        kb = w.kb
        th = kb.threshold
        lines = []
        m = re.search(r"(?:omr\s*)?(\d[\d,]*(?:\.\d+)?)", q)
        if m and any(k in q for k in ("approve", "approval", "authority", "sign", "authoris", "authoriz")):
            amt = float(m.group(1).replace(",", ""))
            ladder = [("a Department Head", th("doa_department_head_limit", 5000), "doa_department_head_limit"), ("the Finance Manager", th("doa_finance_manager_limit", 15000), "doa_finance_manager_limit"),
                      ("the CFO", th("doa_cfo_limit", 50000), "doa_cfo_limit"), ("the CEO", th("doa_ceo_limit", 150000), "doa_ceo_limit")]
            who, key = next(((n, k) for n, l, k in ladder if amt <= l), ("the Board of Directors", "doa_ceo_limit"))
            lines.append(f"**Answer:** a payment of {w.fmt(amt)} must be approved by **{who}** {kb.cite(key)}. Limits: Department Head {th('doa_department_head_limit',5000):,.0f}, Finance Manager {th('doa_finance_manager_limit',15000):,.0f}, CFO {th('doa_cfo_limit',50000):,.0f}, CEO {th('doa_ceo_limit',150000):,.0f}; above that, the Board. Splitting a transaction to stay under a limit is prohibited.")
        if "covenant" in q and "Liquidity Agent" in reps:
            t = reps["Liquidity Agent"].tables.get("Covenant tests")
            if t is not None and len(t):
                lines.append("**Covenant position:**")
                for r in t.itertuples():
                    lines.append(f"- {r.Covenant}: {r.Actual:.2f}x vs {r.Type} {r.Limit:.2f}x - headroom {r._5:.0f}% - **{r.Status}** {r.Policy}")
                fa = reps.get("Forecast & Scenario Agent")
                if fa and "Scenario summary" in fa.tables:
                    st = fa.tables["Scenario summary"]
                    lines.append(f"- Under the Stress scenario cash falls to {w.fmt(st.loc['Stress','Lowest cash'])} (funding need {w.fmt(st.loc['Stress','Peak funding need'])}), so headroom would not hold.")
        if any(k in q for k in ("pay late", "late", "delay", "slow pay")) and "Forecast & Scenario Agent" in reps:
            t = reps["Forecast & Scenario Agent"].tables.get("Customer payment behaviour")
            if t is not None and len(t):
                lines.append("**Customers the payment-delay model expects to pay late (recent average days late, trend):**")
                for nm, r in t.head(5).iterrows():
                    lines.append(f"- {nm}: {r['Recent days late (EWMA)']:.0f} days late on average, {r['% paid >30d late']:.0f}% of invoices >30 days late, trend {r['Slope (days/mth)']:+.1f} days/month")
        if "bank" in q and "Document Intelligence Agent" in reps:
            ok = reps["Document Intelligence Agent"].metrics.get("bank_reconciled")
            if ok is not None:
                lines.append("**Answer:** the uploaded bank statement " + ("**agrees** to the bank accounts in the trial balance." if ok else "**does not agree** to the ledger - a reconciliation is required."))
        if "credit limit" in q and "Liquidity Agent" in reps:
            t = reps["Liquidity Agent"].tables.get("Credit-limit utilisation")
            if t is not None:
                over = t[t["Utilisation %"] > 100]
                lines.append("**Customers above their credit limit:** " + (", ".join(f"{n} ({r['Utilisation %']:.0f}%)" for n, r in over.iterrows()) or "none"))
        return "\n".join(lines)

    def offline_text(self, question, reps, cross, hits, prio) -> str:
        w = self.w
        allf = [f for r in reps.values() for f in r.findings]
        c = {k: sum(1 for f in allf if f.severity == k) for k in SEV_RANK}
        L = []
        q = (question or "").lower()
        if question.strip():
            L.append(f"**Question:** {question}\n")
        dr = self._direct(question, reps) if question.strip() else ""
        if dr:
            L.append(dr + "\n")
        L.append(f"**Headline:** the agents raised {c['High']} high and {c['Medium']} medium findings across {len(reps)} specialist review(s).")
        # question-specific: BU scorecard
        perf = reps.get("Performance Agent")
        if perf and "BU scorecard" in perf.tables and any(k in q for k in ("business unit", "least", "most profit", "profitab", "loss", "which unit", "which bu", "heavy", "rental", "spare", "service")):
            sc = perf.tables["BU scorecard"].sort_values("EBIT after allocation")
            L.append("\n**Business-unit scorecard (YTD, EBIT after shared-cost allocation):**")
            for r in sc.itertuples():
                L.append(f"- {r._1}: revenue {w.fmt(r.Revenue)}, gross margin {r._4:.1f}%, EBIT {w.fmt(r._8)}")
        rel = []
        if question.strip():
            words = [x for x in re.findall(r"[a-z]{4,}", q)]
            for f in allf:
                blob = (f.title + " " + f.detail + " " + " ".join(f.tags) + " " + f.area).lower()
                if f.severity != "Info" and any(x in blob for x in words):
                    rel.append(f)
        show = sorted(rel or [f for f in allf if f.severity in ("High", "Medium")], key=lambda f: -f.score())[:(3 if dr else 7)]
        if show:
            L.append("\n**Key findings:**")
            for f in show:
                cit = f" {' '.join(f.citations)}" if f.citations else ""
                L.append(f"- **{f.title}** ({f.agent.replace(' Agent','')}, {f.severity}) - {f.detail}{cit}")
        if cross:
            L.append("\n**Cross-agent insights:**")
            L += [f"- {x['insight']}" for x in cross]
        if hits:
            L.append("\n**Relevant policy:**")
            L += [f"- {h.chunk.citation} {h.chunk.text[:300]}" for h in hits[:2]]
        if len(prio):
            L.append("\n**Recommended actions:**")
            for i, r in enumerate(prio.head(5).itertuples(), 1):
                L.append(f"{i}. {r.Action} - *{r.Issue}* (owner: {r.Owner or 'CFO'})")
        return "\n".join(L)
