"""Shared presentation helpers for the Streamlit modules."""
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from .formatting import AMBER, GREEN, NAVY, RED, SLATE, TEAL, UNITS, indian

MONEY = {"revenue", "materials", "payroll", "opex", "ebitda", "depreciation", "ebit", "interest", "tax",
         "profit", "opening_cash", "cash", "receivables", "inventory", "payables", "gross_ppe", "net_ppe",
         "debt", "equity", "assets", "liabilities_equity", "draw", "principal", "capex", "wc", "wc_change",
         "cfo", "cfi", "cff", "operating_cash_flow", "closing_cash", "minimum_cash", "funding_shortfall",
         "working_capital", "closing_debt", "debt_service", "closing", "operating_cf", "Low impact", "High impact"}


def table(frame, unit="INR"):
    formatted = frame.copy()
    for column in MONEY.intersection(frame.columns):
        formatted[column] = frame[column].map(lambda v: indian(v, unit))
    st.dataframe(formatted, width="stretch")


def chart(frame, x, y, unit="INR", title=None):
    scaled = frame.copy()
    keys = [y] if isinstance(y, str) else y
    for key in keys:
        scaled[key] /= UNITS[unit]
    fig = px.line(scaled, x=x, y=y, title=title, color_discrete_sequence=[TEAL, NAVY, AMBER, RED])
    fig.update_layout(yaxis_title=unit, legend_title_text="", margin=dict(l=12, r=16, t=50, b=12))
    st.plotly_chart(fig, width="stretch")


def fan_chart(values, unit, reserve):
    x = np.arange(1, len(values) + 1)
    values = values / UNITS[unit]
    fig = go.Figure()
    for low, high, shade, label in [(0, 4, "rgba(8,127,121,.12)", "P05 to P95"),
                                    (1, 3, "rgba(8,127,121,.24)", "P25 to P75")]:
        fig.add_scatter(x=x, y=values[:, low], mode="lines", line={"width": 0}, showlegend=False)
        fig.add_scatter(x=x, y=values[:, high], mode="lines", line={"width": 0},
                        fill="tonexty", fillcolor=shade, name=label)
    fig.add_scatter(x=x, y=values[:, 2], name="Median", line={"color": TEAL})
    fig.add_hline(y=reserve / UNITS[unit], line_dash="dot", line_color=RED)
    fig.update_layout(xaxis_title="Forecast month", yaxis_title=unit, title="Simulated cash paths")
    st.plotly_chart(fig, width="stretch")


def tornado_chart(frame, unit):
    scaled = frame.copy()
    scaled[["Low impact", "High impact"]] /= UNITS[unit]
    fig = px.bar(scaled, x=["Low impact", "High impact"], y="Driver", orientation="h", barmode="group",
                 color_discrete_sequence=[AMBER, TEAL], title="Sensitivity of minimum projected cash")
    fig.update_layout(xaxis_title=unit, legend_title_text="", yaxis_title="")
    st.plotly_chart(fig, width="stretch")


def cards(items, columns=4):
    cells = st.columns(columns)
    for i, (label, value, help_text) in enumerate(items):
        cells[i % columns].metric(label, value, help=help_text)


