"""Plotly figures: moving risk heat map, relationship network, leave-versus-activity timeline."""
import math

import pandas as pd
import plotly.graph_objects as go

COL = {"Low": "#14A38B", "Medium": "#E5A823", "High": "#EE7B30", "Critical": "#D6293E"}
FONT = dict(family="Segoe UI, system-ui, Arial, sans-serif", size=12, color="#0B1F3A")
KIND = {"emp": ("circle", "#0F4C81"), "vendor": ("square", "#E5A823"), "acct": ("diamond", "#D6293E"),
        "cust": ("triangle-up", "#14A38B"), "event": ("star", "#7a8793"), "sys": ("hexagon", "#0E9AA7"),
        "data": ("square-open", "#7a8793"), "incident": ("star", "#7a8793")}


def _short(label, n=2):
    return " ".join(label.split(" (")[0].replace("LLC", "").split()[:n])


def fig_heatmap(reg_before, reg_after=None, title=None):
    """5x5 likelihood-impact grid. With reg_after, each moved risk gets an arrow from old to new position."""
    z = [[l * i for i in range(1, 6)] for l in range(1, 6)]
    scale = [[0, "#D6F0EA"], [0.28, "#D6F0EA"], [0.28, "#FFF3C8"], [0.56, "#FFF3C8"], [0.56, "#FFE0C2"], [0.76, "#FFE0C2"],
             [0.76, "#F8C9CF"], [1, "#F8C9CF"]]
    fig = go.Figure(go.Heatmap(z=z, x=[1, 2, 3, 4, 5], y=[1, 2, 3, 4, 5], colorscale=scale, zmin=1, zmax=25, showscale=False,
                               text=[[str(v) for v in row] for row in z], texttemplate="%{text}", textfont=dict(size=11, color="#9aa3ad"),
                               hoverinfo="skip", xgap=3, ygap=3))
    jit = [(-0.24, 0.22), (0.24, 0.22), (-0.24, -0.22), (0.24, -0.22), (0.0, 0.0), (0.0, 0.34), (0.0, -0.34)]
    slots = {}

    def pos(row):
        k = (int(row.impact), int(row.likelihood))
        n = slots.get(k, 0)
        slots[k] = n + 1
        dx, dy = jit[n % len(jit)]
        return row.impact + dx, row.likelihood + dy
    base = reg_after if reg_after is not None else reg_before
    after_pos = {r.risk_id: pos(r) for r in base.itertuples()}
    if reg_after is not None:
        slots.clear()
        before_pos = {r.risk_id: pos(r) for r in reg_before.itertuples()}
        for r in reg_after.itertuples():
            b, a = before_pos[r.risk_id], after_pos[r.risk_id]
            if b != a and (int(reg_before[reg_before.risk_id == r.risk_id].iloc[0].likelihood) != int(r.likelihood)):
                fig.add_annotation(x=a[0], y=a[1], ax=b[0], ay=b[1], xref="x", yref="y", axref="x", ayref="y", showarrow=True,
                                   arrowhead=3, arrowsize=1.3, arrowwidth=2.2, arrowcolor="#0F4C81", standoff=14)
                fig.add_trace(go.Scatter(x=[b[0]], y=[b[1]], mode="markers+text", text=[r.risk_id], textfont=dict(size=9, color="#7a8793"),
                                         marker=dict(size=24, color="white", line=dict(width=1.5, color="#9aa3ad")), showlegend=False,
                                         hoverinfo="skip"))
    for r in base.itertuples():
        x, y = after_pos[r.risk_id]
        fig.add_trace(go.Scatter(x=[x], y=[y], mode="markers+text", text=[r.risk_id], textfont=dict(size=10, color="white"),
                                 marker=dict(size=30, color=COL[r.rating], line=dict(width=2, color="white")), showlegend=False,
                                 hovertext=f"{r.risk_id} {r.risk}<br>L{r.likelihood} x I{r.impact} = {r.score} ({r.rating})<br>Owner: {r.owner}",
                                 hoverinfo="text"))
    fig.update_layout(height=520, margin=dict(l=10, r=10, t=36 if title else 10, b=10), font=FONT, title=dict(text=title, font=dict(size=14)) if title else None,
                      plot_bgcolor="white", xaxis=dict(title="Impact", range=[0.5, 5.5], tickvals=[1, 2, 3, 4, 5], showgrid=False, zeroline=False),
                      yaxis=dict(title="Likelihood", range=[0.5, 5.5], tickvals=[1, 2, 3, 4, 5], showgrid=False, zeroline=False))
    return fig


def fig_network(case):
    """Everyone and everything the case's findings touch, joined by what each test saw."""
    ents = case["entities"]
    keys = sorted(ents, key=lambda k: (list(KIND).index(k.split(":")[0]), ents[k]["label"]))
    n = len(keys)
    ang = {k: math.pi / 2 - 2 * math.pi * i / max(n, 1) for i, k in enumerate(keys)}
    xy = {k: (math.cos(a), math.sin(a)) for k, a in ang.items()}
    fig = go.Figure()
    seen = set()
    for f in case["findings"] + [dict(edges=case.get("owner_edges", []))]:
        for a, b, lab in f["edges"]:
            if a in xy and b in xy and (a, b, lab) not in seen:
                seen.add((a, b, lab))
                (x0, y0), (x1, y1) = xy[a], xy[b]
                dash = "dot" if "approved" in lab else None
                fig.add_trace(go.Scatter(x=[x0, x1], y=[y0, y1], mode="lines", hoverinfo="skip", showlegend=False,
                                         line=dict(color="#D6293E" if "salary" in lab or "payments" in lab else "#8a97a3", width=2.4, dash=dash)))
                fig.add_trace(go.Scatter(x=[(x0 + x1) / 2], y=[(y0 + y1) / 2], mode="markers", hovertext=lab, hoverinfo="text", showlegend=False,
                                         marker=dict(size=9, color="white", line=dict(width=1.5, color="#8a97a3"))))
    for k in keys:
        kind = k.split(":")[0]
        sym, col = KIND[kind]
        roles = ents[k]["roles"]
        if kind == "emp" and roles == ["approver"] or roles == ["primary"]:
            col = "#7f93b8"
        x, y = xy[k]
        right, top = x > 0.2, y > 0.85
        pos = "top center" if abs(x) <= 0.2 and y > 0 else "bottom center" if abs(x) <= 0.2 else "middle right" if right else "middle left"
        if kind == "acct" or ents[k]["n"] >= 3:
            fig.add_trace(go.Scatter(x=[x], y=[y], mode="markers", hoverinfo="skip", showlegend=False,
                                     marker=dict(size=50, color="rgba(214,41,62,0.13)" if kind == "acct" else "rgba(15,76,129,0.10)")))
        fig.add_trace(go.Scatter(x=[x * 1.0], y=[y], mode="markers+text", text=[_short(ents[k]["label"], 3)], textposition=pos, textfont=dict(size=11),
                                 showlegend=False, hoverinfo="text",
                                 hovertext=f"{ents[k]['label']}<br>role: {', '.join(roles)}<br>appears in {ents[k]['n']} finding(s)",
                                 marker=dict(size=22, symbol=sym, color=col, line=dict(width=2, color="white"))))
    fig.update_layout(height=520, margin=dict(l=10, r=10, t=10, b=10), font=FONT, plot_bgcolor="white",
                      xaxis=dict(visible=False, range=[-2.1, 2.1]), yaxis=dict(visible=False, range=[-1.55, 1.55], scaleanchor="x"))
    return fig


LANE_ORDER = ["Procurement Manager on leave", "POs just below the limit", "Finance Manager on leave", "Login from a new location",
              "Bank-detail change", "Payments to new account", "Credit-limit overrides", "Credit notes", "Night-time write-offs",
              "Stock count", "Duplicate payments", "Owner on leave", "Failed-login burst", "Login after the burst", "Login while owner on leave",
              "Bulk export", "Incident detected", "Regulator notified", "Leaver exit date", "Login after leaving", "Request deadline missed"]
RED_LANE_WORDS = ("new account", "Night", "new location", "Bulk export", "Failed", "after leaving", "owner on leave", "burst")


def fig_timeline(case):
    events, bars = [], []
    for f in case["findings"]:
        events += f["events"]
        bars += f["bars"]
    if not events and not bars:
        return None
    lanes = [l for l in LANE_ORDER if any(e["lane"] == l for e in events) or any(b["lane"] == l for b in bars)]
    idx = {l: len(lanes) - 1 - i for i, l in enumerate(lanes)}
    fig = go.Figure()
    seen = set()
    for b in bars:
        key = (b["lane"], b["start"], b["end"])
        if key in seen:
            continue
        seen.add(key)
        y = idx[b["lane"]]
        fig.add_shape(type="rect", x0=b["start"], x1=pd.Timestamp(b["end"]) + pd.Timedelta(days=1), y0=y - 0.32, y1=y + 0.32,
                      fillcolor="rgba(232,116,42,0.28)", line=dict(color="rgba(232,116,42,0.8)", width=1))
        fig.add_annotation(x=b["start"], y=y + 0.45, text=b["label"], showarrow=False, xanchor="left", font=dict(size=10, color="#a24a0a"))
    mx = max([e["amount"] for e in events] + [1])
    used = {}
    for lane in lanes:
        ev = [e for e in events if e["lane"] == lane]
        uniq = {(e["date"], e["label"]): e for e in ev}.values()
        if not uniq:
            continue
        fig.add_trace(go.Scatter(
            x=[e["date"] for e in uniq], y=[idx[lane]] * len(uniq), mode="markers", showlegend=False, hoverinfo="text",
            hovertext=[f"{e['label']}<br>{pd.Timestamp(e['date']):%d %b %Y %H:%M}" + (f"<br>{e['amount']:,.0f}" if e["amount"] else "") for e in uniq],
            marker=dict(size=[12 + 20 * e["amount"] / mx if e["amount"] else 14 for e in uniq], color="#D6293E" if any(w in lane for w in RED_LANE_WORDS) else "#0F4C81",
                        symbol="diamond" if "change" in lane or "stock count" in lane.lower() or "Incident" in lane or "Regulator" in lane else "circle", line=dict(width=1.5, color="white"), opacity=0.9)))
    allx = [e["date"] for e in events] + [b[k] for b in bars for k in ("start", "end")]
    lo, hi = min(allx), max(allx)
    pad = max(pd.Timedelta(days=3), (hi - lo) * 0.08)
    fig.update_layout(height=120 + 62 * len(lanes), margin=dict(l=10, r=10, t=10, b=10), font=FONT, plot_bgcolor="white",
                      xaxis=dict(range=[lo - pad, hi + pad], gridcolor="#eef1f4"),
                      yaxis=dict(tickvals=list(idx.values()), ticktext=list(idx.keys()), range=[-0.7, len(lanes) - 0.1], gridcolor="#eef1f4"))
    return fig
