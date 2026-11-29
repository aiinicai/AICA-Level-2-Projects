"""Agent framework: findings, reports, message bus and the Agent base class.

Each agent is *independent*: it has its own role prompt, its own private toolbox, its own analysis routine and its own
(optional) LLM call.  Agents never call each other directly; they exchange typed messages through the Bus, and the
Supervisor decides who runs, in what order and with which peer reports.
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field, asdict

SEV_RANK = {"High": 3, "Medium": 2, "Low": 1, "Info": 0}


@dataclass
class Finding:
    agent: str
    area: str
    severity: str                     # High | Medium | Low | Info
    title: str
    detail: str
    evidence: dict = field(default_factory=dict)
    action: str = ""
    owner: str = ""
    citations: list = field(default_factory=list)
    tags: list = field(default_factory=list)

    def score(self) -> float:
        return SEV_RANK.get(self.severity, 0) * 10 + min(float(self.evidence.get("impact_omr", 0) or 0) / 100_000, 9.0)


@dataclass
class AgentReport:
    agent: str
    role: str
    task: str
    findings: list[Finding] = field(default_factory=list)
    tables: dict = field(default_factory=dict)           # name -> DataFrame (for the UI)
    metrics: dict = field(default_factory=dict)
    narrative: str = ""
    narrative_source: str = "offline"
    tools_used: list = field(default_factory=list)
    seconds: float = 0.0
    error: str | None = None

    def top(self, n=5, min_sev="Low"):
        fs = [f for f in self.findings if SEV_RANK[f.severity] >= SEV_RANK[min_sev]]
        return sorted(fs, key=lambda f: -f.score())[:n]

    def counts(self) -> dict:
        c = {k: 0 for k in SEV_RANK}
        for f in self.findings:
            c[f.severity] += 1
        return c

    def compact(self, n=8) -> dict:
        return {"agent": self.agent, "task": self.task, "metrics": self.metrics,
                "findings": [{"severity": f.severity, "title": f.title, "detail": f.detail, "action": f.action, "citations": f.citations}
                             for f in self.top(n, "Low")]}


@dataclass
class Message:
    t: float
    sender: str
    receiver: str
    kind: str          # assign | tool_call | observation | report | peer_context | synthesis | request
    content: str


class Bus:
    """Thread-safe message log shared by supervisor and agents (this is the 'trace' shown in the UI)."""
    def __init__(self):
        self._lock = threading.Lock()
        self.messages: list[Message] = []
        self.t0 = time.time()

    def send(self, sender, receiver, kind, content):
        with self._lock:
            self.messages.append(Message(round(time.time() - self.t0, 2), sender, receiver, kind, str(content)))

    def table(self):
        import pandas as pd
        return pd.DataFrame([asdict(m) for m in self.messages]).rename(
            columns={"t": "Time (s)", "sender": "From", "receiver": "To", "kind": "Type", "content": "Message"})


class Agent:
    name = "Agent"
    role = ""
    system_prompt = ""
    topics: list[str] = []            # keywords the supervisor uses for routing

    def __init__(self, world, bus: Bus):
        self.w, self.bus = world, bus
        self._tools_used: list[str] = []

    # ---- tool wrapper: every tool use is logged on the bus
    def tool(self, name, fn, *a, **kw):
        self.bus.send(self.name, self.name, "tool_call", f"{name}")
        self._tools_used.append(name)
        try:
            out = fn(*a, **kw)
        except Exception as e:                                  # one failing tool must not kill the agent
            self.bus.send(self.name, self.name, "observation", f"{name} failed: {type(e).__name__}: {e}")
            return None
        return out

    def analyse(self, task: str, peers: dict | None = None) -> AgentReport:      # to be implemented by each agent
        raise NotImplementedError

    def run(self, task: str, cfg=None, peers: dict | None = None) -> AgentReport:
        t = time.time()
        self.bus.send("Supervisor", self.name, "assign", task)
        rep = AgentReport(self.name, self.role, task)
        try:
            rep = self.analyse(task, peers)
        except Exception as e:
            rep.error = f"{type(e).__name__}: {e}"
            self.bus.send(self.name, "Supervisor", "report", f"FAILED: {rep.error}")
        rep.tools_used = list(dict.fromkeys(self._tools_used))
        rep.narrative, rep.narrative_source = self.narrate(rep, cfg)
        rep.seconds = round(time.time() - t, 2)
        c = rep.counts()
        self.bus.send(self.name, "Supervisor", "report",
                      f"{len(rep.findings)} findings (High {c['High']}, Medium {c['Medium']}, Low {c['Low']}); narrative: {rep.narrative_source}")
        return rep

    # ---- narrative: agent-specific LLM call, falls back to deterministic text
    def narrate(self, rep: AgentReport, cfg):
        offline = self.offline_narrative(rep)
        if cfg is None or getattr(cfg, "mode", "offline") == "offline" or not rep.findings:
            return offline, "offline"
        from ..ai_engine import _post
        msgs = [{"role": "system", "content": self.system_prompt + " Use ONLY the findings JSON provided; never invent numbers. "
                 "Write a 4-6 sentence assessment for the CFO: what matters most, why, and what to do first. Keep policy citations in square brackets."},
                {"role": "user", "content": json.dumps(rep.compact(), default=str, separators=(",", ":"))}]
        text, err = _post(cfg, msgs)
        if text:
            return text, "online"
        self.bus.send(self.name, "Supervisor", "observation", f"LLM unavailable ({str(err)[:80]}) - used offline narrative")
        return offline, "offline"

    def offline_narrative(self, rep: AgentReport) -> str:
        top = rep.top(3, "Medium")
        if not top:
            return f"{self.name}: no material issues found in its area."
        c = rep.counts()
        lead = f"{self.name} reviewed its area and raised {c['High']} high and {c['Medium']} medium findings. "
        body = " ".join(f"{i}. {f.title}: {f.detail}" for i, f in enumerate(top, 1))
        act = f" First action: {top[0].action}" if top[0].action else ""
        return (lead + body + act).strip()
