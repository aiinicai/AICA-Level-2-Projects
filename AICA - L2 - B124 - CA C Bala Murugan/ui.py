"""Styles, tiles and charts."""
from html import escape
from urllib.parse import quote

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

import indicators as ta
import nse_data as nse
from indices import group_of

UP, DOWN, FLAT, INK, MUTED = "#07603a", "#a8201a", "#52607a", "#14213d", "#46536b"
# hover box and chart toolbar: Streamlit's own colours are too pale
READABLE = dict(hoverlabel=dict(bgcolor="#ffffff", bordercolor=MUTED, font=dict(color=INK, size=13), namelength=-1),
                modebar=dict(bgcolor="#ffffff", color=MUTED, activecolor=INK))
BLUE, AMBER, PURPLE = "#1f5fbf", "#d98200", "#7a3fa0"
# Trend item -> sessions of history it needs.
TREND = {"10-day average": 10, "20-day average": 20, "50-day average": 50, "200-day average": 200,
         "Supertrend": 11, "MACD": 34, "ADX": 28}
AVERAGES = {"10-day average": (10, "sma10", "#0f8b8d"), "20-day average": (20, "sma20", AMBER), "50-day average": (50, "sma50", BLUE),
            "200-day average": (200, "sma200", PURPLE)}

CSS = """<style>
.block-container {padding: 74px 1.5rem 2rem; max-width: 1560px;}
@media (max-width: 768px) {.block-container {padding-top: 116px;}}
[data-testid="stMain"] [data-testid="stVerticalBlock"] {gap: .55rem;}
[data-testid="stMain"] [data-testid="stElementContainer"]:has(> [data-testid="stHtml"] > style:only-child) {display: none;}
.st-key-filters [data-testid="stWidgetLabel"] {min-height: 0; margin-bottom: 2px;}
@media (max-width: 640px) {.st-key-filters [data-testid="stHorizontalBlock"] {flex-wrap: wrap;} .st-key-filters [data-testid="stColumn"] {min-width: calc(50% - .5rem); flex: 1 1 calc(50% - .5rem);}}
.bar {position: fixed; top: 0; left: 0; right: 0; height: 64px; z-index: 999990; background: #0c1730; color: #fff;
      display: flex; align-items: center; gap: 28px; padding: 0 22px; border-bottom: 3px solid #f0a81c;
      box-sizing: border-box; font-variant-numeric: tabular-nums;}
.brand {font-size: 1.12rem; font-weight: 700; white-space: nowrap; width: 250px; flex: none;}
.brand small {display: block; font-size: .72rem; font-weight: 400; color: #a9b7d1;}
.ticks {display: flex; gap: 30px; flex: 1; height: 44px; overflow: hidden; flex-wrap: wrap;}
.tick {height: 44px; white-space: nowrap; line-height: 1.35;}
.tick b {display: block; font-size: .95rem;}
.tick span {font-size: .74rem; color: #a9b7d1;}
.tick .u {color: #5fd6a0;} .tick .d {color: #ff9a8f;}
.when {text-align: right; font-size: .86rem; font-weight: 600; white-space: nowrap;}
.when small {display: block; font-weight: 400; font-size: .72rem; color: #a9b7d1;}
[data-testid="stSidebar"] {top: 64px; height: calc(100vh - 64px) !important;}
[data-testid="stSidebarContent"] {scrollbar-width: none;} [data-testid="stSidebarContent"]::-webkit-scrollbar {display: none;}
[data-testid="stPopoverBody"]:has(.st-key-download) {width: 320px; box-sizing: border-box;}
[data-testid="stPopoverBody"]:has(.st-key-download) [data-testid="stMarkdownContainer"] p {color: #fff; font-size: .9rem;}
[data-testid="stPopoverBody"]:has(.st-key-download) [data-testid="stBaseButton-secondary"] {background: #203254; border: 1px solid #f0a81c; color: #fff;} [data-testid="stPopoverBody"]:has(.st-key-download) [data-testid="stBaseButton-secondary"]:hover {background: #3a5585;}
[data-testid="stPopoverBody"]:has(.st-key-download) [data-testid="stAlertContainer"] {background: #203254; color: #fff;}
[data-testid="stPopoverBody"]:has(.st-key-download) [data-testid="stCaptionContainer"] p {color: #d5deee;}
[data-testid="stPopoverBody"]:has(.st-key-download) [data-testid="stBaseButton-primary"], [data-testid="stPopoverBody"]:has(.st-key-download) [data-testid="stBaseButton-primary"] p {color: #13213c; font-weight: 700;}
[data-testid="stSidebarHeader"] {height: 28px; min-height: 28px; margin: 0; padding: 0;}
[data-testid="stSidebarUserContent"] {padding-bottom: 12px;}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {gap: 8px;}
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] {min-height: 0; margin-bottom: 2px;}
[data-testid="stSidebar"] [data-testid="stCheckbox"] {min-height: 0;}
[data-testid="stSidebar"][data-collapsed="false"] .st-key-side_trend {display: grid; grid-template-columns: 1fr 1fr; gap: 6px 4px;}
[data-testid="stSidebar"][data-collapsed="false"] .st-key-side_trend > :first-child {grid-column: 1 / -1;}
[data-testid="stSidebar"] .st-key-side_trend p {white-space: nowrap;}
[data-testid="stSidebar"] hr {margin: 4px 0;}
[data-testid="stHeader"] {top: 64px; background: transparent; pointer-events: none;}
[data-testid="stHeader"] button {pointer-events: auto;}
[data-testid="stSidebar"] [data-testid="stElementContainer"]:has([data-testid="stRadio"]), [data-testid="stSidebar"] [data-testid="stRadio"], [data-testid="stSidebar"] [data-testid="stRadioGroup"], [data-testid="stSidebar"] [data-testid="stRadioGroup"] > div {width: 100%;}
[data-testid="stSidebar"] [data-testid="stRadioOption"] {width: 100%; padding: 4px 12px; border-radius: 8px; margin: 0; box-sizing: border-box;}
[data-testid="stSidebar"] [data-testid="stRadioOption"] > div > div:not([data-testid="stMarkdownContainer"]) {display: none;}
@media (max-height: 740px) {[data-testid="stSidebar"][data-collapsed="false"] [data-testid="stRadioOption"] {padding: 2px 12px;}
  [data-testid="stSidebar"][data-collapsed="false"] [data-testid="stVerticalBlock"] {gap: 6px;} [data-testid="stSidebar"][data-collapsed="false"] [data-testid="stSidebarUserContent"] {padding-bottom: 6px;}}
[data-testid="stSidebar"] [data-testid="stRadioOption"]:hover {background: #203254;}
[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] {background: #f0a81c;}
[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] p {color: #13213c; font-weight: 700;}
[data-testid="stSidebar"] [data-testid="stRadioOption"]:has(input:focus-visible) {outline: 2px solid #fff;}
[data-testid="stDateInputCalendar"] [role="button"] {color: #fff; font-weight: 600;}
[data-testid="stDateInputCalendar"] [role="button"]:hover {background: #3a5585; color: #fff;}
[data-testid="stDateInputCalendar"] [role="button"][data-disabled="true"] {color: #9aa9c6; font-weight: 400;}
[data-testid="stDateInputCalendar"] [role="button"][data-selected="true"] {background: #f0a81c; color: #13213c; font-weight: 700;}
[data-testid="stDateInputCalendar"] {background: #203254; border: 1px solid #47608c;}
[data-testid="stDateInputCalendar"] > div, [data-testid="stDateInputCalendar"] th, [data-testid="stDateInputCalendar"] header, [data-testid="stDateInputCalendar"] header *, [data-testid="stDateInputCalendar"] button {color: #fff;}
[data-testid="stDateInputCalendar"] button {background-color: transparent;} [data-testid="stDateInputCalendar"] button:disabled {color: #9aa9c6;}
[data-testid="stDateInputCalendar"]:has([data-selection-start]) [role="button"][data-selected="true"]:not([data-selection-start]):not([data-selection-end]) {background: #3a5585; color: #fff; font-weight: 600;}
[data-testid="stDateInputCalendar"] [role="button"][data-selected="true"]::before, [data-testid="stDateInputCalendar"] [role="button"][data-selected="true"]::after {background: transparent;}
[data-testid="stDateInputHeaderPickerPopover"] [data-disabled="true"] {color: #9aa9c6; opacity: 1;}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {color: #46536b; opacity: 1;}
.checks {display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; color: #14213d;}
@media (max-width: 900px) {.checks {grid-template-columns: 1fr;}}
.t-blue {--c: #1f5fbf; --d: #163f86; --tint: #eaf1fc;} .t-purple {--c: #7a3fa0; --d: #552a73; --tint: #f5edfa;}
.t-teal {--c: #0b6668; --d: #084648; --tint: #e6f4f4;} .t-amber {--c: #8f5200; --d: #5f3600; --tint: #fdf3e3;}
.t-indigo {--c: #4549b0; --d: #2c2f78; --tint: #eeeffc;} .t-plum {--c: #8a2f73; --d: #5c1d4c; --tint: #faecf6;}
.t-slate {--c: #43536f; --d: #2b374d; --tint: #eef1f6;}
.t-green {--c: #0a7045; --d: #044a2c; --tint: #e6f4ec;} .t-red {--c: #b3261e; --d: #7d1712; --tint: #fcebea;}
.card {background: #fff; border: 1px solid #e1e6ef; border-radius: 16px; overflow: hidden; color: #14213d;}
.card .top {display: grid; grid-template-columns: 1fr 132px; gap: 12px; align-items: center; padding: 16px 20px;
  background: linear-gradient(120deg, var(--c), var(--d)); color: #fff;}
.card .top h3 {font-size: 1.25rem; margin: 0; padding: 0; color: #fff;}
.card .top p {margin: 2px 0 8px; font-size: .88rem; color: #fff;}
.card .top b {font-size: .8rem; background: #fff; color: var(--d); padding: 2px 10px; border-radius: 6px;}
.art {height: 84px; background: center / contain no-repeat;}
.bartop {display: flex; align-items: center; gap: 4px 12px; flex-wrap: wrap; padding: 8px 16px; cursor: default; list-style: none; color: #fff; background: linear-gradient(120deg, var(--c), var(--d));}
.bartop::-webkit-details-marker {display: none;}
details > .bartop {cursor: pointer;} details > .bartop:focus-visible {outline: 3px solid #f0a81c; outline-offset: -3px;}
.bartop h1, .bartop h2 {margin: 0; padding: 0; color: #fff; line-height: 1.3;} .bartop h1 {font-size: 1.25rem;} .bartop h2 {font-size: 1rem;}
.bartop p {margin: 0; font-size: .86rem; color: #fff; flex: 1 1 180px;}
.bartop .art {width: 38px; height: 26px; flex: none;}
.bartop .more {margin-left: auto; font-size: .78rem; font-weight: 600; color: var(--d); background: #fff; border-radius: 6px; padding: 2px 10px; white-space: nowrap;}
.bartop .more::after {content: " \\25BE";} details[open] > .bartop .more::after {content: " \\25B4";}
.sectbox, .banner {border-radius: 12px; overflow: hidden; background: #fff; border: 1px solid #e1e6ef; color: #14213d;}
.sectbox .bartop {padding: 6px 14px;} .sectbox .why, .banner .why {padding: 8px 16px 12px;}
.banner .about {margin: 0; padding: 10px 16px; background: var(--tint); font-size: .88rem; line-height: 1.5;}
.stats {display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 8px;} .stats.stack {grid-template-columns: 1fr 1fr;}
.stat {border-radius: 12px; overflow: hidden; background: var(--tint); border: 1px solid #e1e6ef; display: flex; flex-direction: column;}
.stat .up {padding: 7px 12px 8px; color: #fff; background: linear-gradient(120deg, var(--c), var(--d)); position: relative;}
.stat .l {font-size: .82rem; font-weight: 600; line-height: 1.3; padding-right: 32px;} .stat .n {font-size: 1.4rem; font-weight: 700; line-height: 1.2; font-variant-numeric: tabular-nums;}
.stat .s {font-size: .74rem; line-height: 1.35;} .stat .means {padding: 6px 12px 8px; font-size: .78rem; line-height: 1.4; color: #14213d;}
.stat .art {position: absolute; right: 10px; top: 8px; width: 30px; height: 20px;}
.facts {display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 8px;}
.fact {border-radius: 10px; padding: 8px 12px; color: #14213d; background: #e9edf4; border-left: 6px solid #43536f; font-size: .82rem; line-height: 1.4;}
.fact.met {background: #cdeedb; border-color: #07603a;} .fact.unmet {background: #fde0c2; border-color: #9a4a00;}
.fact b {float: right; margin-left: 8px; font-size: .76rem;} .fact em {display: block; font-style: normal; font-weight: 700; font-size: 1rem; font-variant-numeric: tabular-nums;}
.card details > summary {cursor: pointer; padding: 8px 20px; font-size: .84rem; font-weight: 600; color: var(--d); background: var(--tint);}
.guide {display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 12px 24px; font-size: .86rem; line-height: 1.5;}
.card .guide {padding: 16px 20px;} .guide b {display: block; color: var(--d); font-size: .92rem;}
.share {height: 8px; border-radius: 4px; background: #e1e6ef; margin: 6px 0 2px;} .share i {display: block; height: 8px; border-radius: 4px; background: var(--c);}
[data-testid="stPlotlyChart"] {border: 1px solid #e1e6ef; border-radius: 14px; overflow: hidden; background: #fff;}
[data-testid="stExpandSidebarButton"] {background: #fff; border: 1px solid #c9d2e2; border-radius: 8px;}
@media (max-width: 700px) {.card .top {grid-template-columns: 1fr 88px; padding: 12px 16px;}}
@media (min-width: 769px) { /* hidden sidebar: a slim strip of icons that uses the same controls */
[data-testid="stSidebar"][data-collapsed="true"] {width: 60px !important; min-width: 60px !important; max-width: 60px !important; transform: none !important; z-index: 1000;}
[data-testid="stSidebar"][data-collapsed="true"], [data-testid="stSidebar"][data-collapsed="true"] [data-testid="stSidebarContent"], [data-testid="stSidebar"][data-collapsed="true"] [data-testid="stSidebarUserContent"] {overflow: visible;}
[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stSidebarContent"] {width: 60px; padding: 0 10px; box-sizing: border-box;}
[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stSidebarUserContent"] {padding: 0;} [data-testid="stSidebar"][data-collapsed="true"] [data-testid="stSidebarHeader"] {height: 46px;}
[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stVerticalBlock"] {width: 40px;}
[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stRadioOption"] {width: 40px; height: 34px; padding: 4px 10px; overflow: hidden; position: relative;}
[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stRadioOption"] p {font-size: 0; white-space: nowrap; display: flex; align-items: center; gap: 10px;}
[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stRadioOption"] p [data-testid="stIconMaterial"], [data-testid="stSidebar"][data-collapsed="true"] [data-testid="stRadioOption"] p [role="img"] {font-size: 20px;}
[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stRadioOption"]:is(:hover, :has(input:focus-visible)) {width: max-content; z-index: 5; box-shadow: 0 4px 14px rgba(0,0,0,.35);}
[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stRadioOption"]:is(:hover, :has(input:focus-visible)) p {font-size: .95rem;}
[data-testid="stSidebar"][data-collapsed="true"] div:has(> :is(.st-key-side_date, .st-key-side_index, .st-key-side_trend)) {position: relative; width: 40px; height: 36px;}
[data-testid="stSidebar"][data-collapsed="true"] :is(.st-key-side_date, .st-key-side_index, .st-key-side_trend) {position: absolute; top: 0; left: 0; width: 40px; height: 36px; overflow: hidden; border-radius: 8px; box-sizing: border-box;
  padding: 0; z-index: 7; background-color: transparent; background-repeat: no-repeat; background-position: 10px 8px; background-size: 20px;}
[data-testid="stSidebar"][data-collapsed="true"] :is(.st-key-side_date, .st-key-side_index, .st-key-side_trend) > * {display: none;}
[data-testid="stSidebar"][data-collapsed="true"] :is(.st-key-side_date, .st-key-side_index, .st-key-side_trend):is(:hover, :focus-within, :has([aria-expanded="true"])) {width: 290px; max-width: none; height: auto; overflow: visible; z-index: 6; padding: 8px 12px 10px 50px; background-color: #203254; box-shadow: 0 4px 14px rgba(0,0,0,.35);}
[data-testid="stSidebar"][data-collapsed="true"] :is(.st-key-side_date, .st-key-side_index, .st-key-side_trend):is(:hover, :focus-within, :has([aria-expanded="true"])) > * {display: flex;}
[data-testid="stSidebar"][data-collapsed="true"] .st-key-side_save {position: relative; z-index: 7;}
[data-testid="stSidebar"][data-collapsed="true"] :is(.st-key-side_date, .st-key-side_index, .st-key-side_trend) [data-testid="stDateInput"] [role="group"], [data-testid="stSidebar"][data-collapsed="true"] :is(.st-key-side_date, .st-key-side_index, .st-key-side_trend) [data-testid="stSelectbox"] [role="group"] {background: #13213c;}
[data-testid="stSidebar"][data-collapsed="true"] .st-key-side_date {background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='white' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'%3E%3Crect x='3' y='5' width='18' height='16' rx='2'/%3E%3Cpath d='M3 10h18M8 3v4M16 3v4'/%3E%3C/svg%3E");}
[data-testid="stSidebar"][data-collapsed="true"] .st-key-side_index {background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='white' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M8 6h13M8 12h13M8 18h13M3.5 6h.01M3.5 12h.01M3.5 18h.01'/%3E%3C/svg%3E");}
[data-testid="stSidebar"][data-collapsed="true"] .st-key-side_trend {background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='white' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M3 17l6-6 4 4 8-9M15 6h6v6'/%3E%3C/svg%3E");}
[data-testid="stSidebar"][data-collapsed="true"] .st-key-side_save button {width: 40px; min-width: 0; padding: 0 9px; overflow: hidden; justify-content: flex-start; white-space: nowrap;}
[data-testid="stSidebar"][data-collapsed="true"] .st-key-side_save button p {font-size: 0;} [data-testid="stSidebar"][data-collapsed="true"] .st-key-side_save button:is(:hover, :focus-visible) p {font-size: .95rem;}
[data-testid="stSidebar"][data-collapsed="true"] .st-key-side_save button:is(:hover, :focus-visible) {width: max-content; background: #203254; z-index: 5;}
[data-testid="stExpandSidebarButton"] {position: fixed; left: 14px; top: 74px; background: #203254; border-color: #47608c; color: #fff;}
[data-testid="stExpandSidebarButton"] * {color: #fff;}
}
.card .about {margin: 0; padding: 12px 20px; background: var(--tint); font-size: .86rem; line-height: 1.5;}
.card .list {padding: 4px 20px 12px;}
.card .check {font-size: .92rem; padding: 12px 0;} .card .check:first-child {border-top: 0;}
.card .check em {display: block; font-style: normal; font-weight: 700; font-size: 1.02rem; margin: 2px 0; font-variant-numeric: tabular-nums;}
.why {display: grid; grid-template-columns: 1fr 1fr; gap: 20px; padding: 14px 20px 4px; font-size: .86rem; line-height: 1.5;}
.why b {display: block; color: var(--d); font-size: .92rem;}
@media (max-width: 700px) {.why {grid-template-columns: 1fr; gap: 10px;}}
.card .state .impact {display: block; margin-top: 6px; font-size: .86rem; line-height: 1.45;}
.card .state {border: 0; border-radius: 10px; padding: 12px 14px; margin-top: 10px; background: #e9edf4;}
.card .state.met {background: #cdeedb;} .card .state.unmet {background: #fde0c2;}
.state .tag {font-size: .84rem; padding: 5px 12px; border-radius: 8px; background: #43536f; color: #fff;}
.state.met .tag {background: #07603a;} .state.unmet .tag {background: #9a4a00;}
.check {display: grid; grid-template-columns: 1fr auto; gap: 10px; padding: 9px 0; border-top: 1px solid #edf0f5; font-size: .86rem;}
.check small {display: block; color: #46536b;}
.tag {align-self: center; font-size: .74rem; font-weight: 600; padding: 2px 9px; border-radius: 6px; background: #edf0f5; white-space: nowrap;}
.meter {display: flex; gap: 4px; margin: 4px 0 18px;} .meter i {flex: 1; height: 10px; border-radius: 3px; background: #d8deea;}
.meter i[class] {background: var(--c);}
@media (max-width: 900px) {.brand {width: auto;} .ticks {display: none;} .when {margin-left: auto;}}
.grid {display: grid; grid-template-columns: repeat(auto-fill, minmax(275px, 1fr)); gap: 14px;}
.tile {border-radius: 14px; color: #14213d; font-variant-numeric: tabular-nums; border: 1px solid rgba(20,33,61,.14); overflow: hidden;}
.tile .head {padding: 14px 16px 12px; color: #fff; background: linear-gradient(120deg, var(--c), var(--d));}
.tile .body {padding: 10px 16px 16px;}
.tile .line {display: flex; justify-content: space-between; align-items: center; gap: 12px;} .tile .line > div:first-child {min-width: 0;}
.sym {font-weight: 700; font-size: 1.05rem;}
.name {font-size: .78rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;}
.pct {font-weight: 700; font-size: .95rem; color: var(--d); background: #fff; padding: 3px 9px; border-radius: 8px; white-space: nowrap;}
.price {font-size: 1.6rem; font-weight: 700; letter-spacing: -.02em; margin-top: 6px; line-height: 1.2;}
.spark {width: 96px; height: 34px; flex: none; background: center / 100% 100% no-repeat;}
.chg {font-size: .82rem; color: #46536b;}
.range {position: relative; height: 6px; border-radius: 3px; background: rgba(20,33,61,.16); margin: 14px 6px 10px;}
.range span {position: absolute; top: 50%; transform: translate(-50%, -50%);}
.open {width: 3px; height: 14px; background: #46536b; border-radius: 2px;}
.close {width: 13px; height: 13px; border-radius: 50%; border: 2px solid #fff;}
.four {display: grid; grid-template-columns: repeat(4, auto); justify-content: space-between; gap: 4px;}
.two {display: grid; grid-template-columns: 1fr 1fr; gap: 8px;}
.sec {border-top: 1px solid rgba(20,33,61,.12); margin-top: 10px; padding-top: 9px;}
.k {font-size: .72rem; color: #46536b;}
.v {font-size: .84rem; font-weight: 600;}
.chips {display: flex; flex-wrap: wrap; gap: 5px; margin-top: 6px;}
.chip {font-size: .74rem; padding: 2px 8px; border-radius: 6px; background: rgba(20,33,61,.08); color: #14213d;}
.chip.red {background: #a8201a; color: #fff; font-weight: 600;}
.chip.green {background: #07603a; color: #fff; font-weight: 600;}
.none {font-size: .78rem; line-height: 1.45; color: #46536b; margin-top: 6px;}
.warn {font-size: .74rem; color: #7a4b00; margin-top: 6px;}
</style>"""


def top_bar(day, indices: pd.DataFrame):
    ticks = []
    for name in ("Nifty 50", "Nifty Bank", "NIFTY Midcap 100", "Nifty IT", "India VIX"):
        if name in indices.index:
            r = indices.loc[name]
            css, arrow = ("u", "▲") if r["pct"] > 0 else ("d", "▼") if r["pct"] < 0 else ("", "■")
            ticks.append(f'<div class="tick"><span>{escape(name)}</span><b>{nse.rupees(r["close"])} '
                         f'<span class="{css}">{arrow} {r["pct"]:+.2f}%</span></b></div>')
    return (f'<div class="bar"><div class="brand">NSE Market Analysis<small>Technical and fundamental</small></div>'
            f'<div class="ticks">{"".join(ticks)}</div>'
            f'<div class="when">{day:%d %B %Y}<small>End-of-day figures</small></div></div>')


# Pictures, drawn in white on a 132 x 84 canvas.
ART = {
    "trend": "<path d='M4 44 20 22l16 14 16-20 18 42 16-14 18 16 24-26' stroke-width='4'/>"
             "<path d='M4 36C34 26 54 30 72 38s36 12 56 4' stroke-width='2.5' stroke-dasharray='5 6' opacity='.75'/>"
             "<path d='M4 78h124' stroke-width='2' opacity='.5'/>",
    "gauge": "<path d='M18 72a48 48 0 0 1 96 0' stroke-width='9' opacity='.35'/><path d='M18 72a48 48 0 0 1 24-41.6' stroke-width='9'/>"
             "<path d='M66 72 88 40' stroke-width='5'/><circle cx='66' cy='72' r='6' fill='white'/>",
    "volume": "<g fill='white' stroke='none'><rect x='8' y='52' width='15' height='24' rx='3' opacity='.55'/>"
              "<rect x='29' y='38' width='15' height='38' rx='3' opacity='.7'/><rect x='50' y='58' width='15' height='18' rx='3' opacity='.55'/>"
              "<rect x='71' y='26' width='15' height='50' rx='3'/><rect x='92' y='44' width='15' height='32' rx='3' opacity='.7'/>"
              "<rect x='113' y='12' width='15' height='64' rx='3'/></g>",
    "report": "<path d='M14 8h42l16 16v52H14z' stroke-width='3.5'/><path d='M56 8v16h16M26 36h32M26 48h32M26 60h20' stroke-width='3'/>"
              "<circle cx='102' cy='52' r='22' stroke-width='3.5'/><path d='M93 42h18M93 49h18M94 42c14 0 14 13 0 13l12 11' stroke-width='3'/>",
    "mosaic": "<g fill='white' stroke='none'><rect x='12' y='8' width='44' height='32' rx='5'/><rect x='62' y='8' width='26' height='32' rx='5' opacity='.5'/>"
              "<rect x='94' y='8' width='26' height='32' rx='5' opacity='.75'/><rect x='12' y='46' width='26' height='30' rx='5' opacity='.6'/>"
              "<rect x='44' y='46' width='26' height='30' rx='5' opacity='.85'/><rect x='76' y='46' width='44' height='30' rx='5' opacity='.45'/></g>",
    "compass": "<path d='M66 4v76M20 42h92' stroke-width='2.5' opacity='.6'/><path d='M92 20a34 34 0 1 1-16-10' stroke-width='4'/>"
               "<path d='M70 2l8 8-9 7' stroke-width='4'/><g fill='white' stroke='none'><circle cx='84' cy='30' r='6'/>"
               "<circle cx='50' cy='28' r='4'/><circle cx='48' cy='56' r='6'/><circle cx='80' cy='56' r='4'/></g>",
    "arrows": "<path d='M18 72V20M8 30l10-12 10 12M50 72V34M40 44l10-12 10 12M82 12v52M72 54l10 12 10-12M114 72V26M104 36l10-12 10 12' stroke-width='4.5'/>",
    "city": "<path d='M4 78h124' stroke-width='3'/><path d='M14 78V38h26v40M40 78V14h30v64M70 78V30h22v48M92 78V48h26v30' stroke-width='3.5'/>"
            "<path d='M22 50h10M22 62h10M50 28h10M50 42h10M50 56h10M78 44h6M78 58h6M101 60h8' stroke-width='3'/>",
    "candles": "<path d='M20 10v64M48 22v56M76 6v60M104 18v58' stroke-width='3'/><g fill='white' stroke='none'><rect x='12' y='24' width='16' height='34' rx='2'/>"
               "<rect x='40' y='38' width='16' height='26' rx='2' opacity='.6'/><rect x='68' y='18' width='16' height='32' rx='2'/>"
               "<rect x='96' y='32' width='16' height='30' rx='2' opacity='.6'/></g>",
    "checklist": "<rect x='30' y='10' width='72' height='68' rx='7' stroke-width='3.5'/><path d='M54 4h24v12H54z' fill='white' stroke-width='2'/>"
                 "<path d='M40 32l5 5 9-10M40 52l5 5 9-10M62 33h30M62 53h30M62 68h18M42 68h8' stroke-width='3.5'/>",
    "clock": "<path d='M36 24a36 36 0 1 1-6 24' stroke-width='4.5'/><path d='M32 6v20h20' stroke-width='4.5'/><path d='M66 24v22l16 9' stroke-width='4.5'/>",
}


def svg_url(shapes, box="0 0 132 84", more=""):
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='{box}' {more} fill='none' stroke='white' "
           f"stroke-linecap='round' stroke-linejoin='round'>{shapes}</svg>")
    return f"url('data:image/svg+xml,{quote(svg)}')"


CSS += "<style>" + "".join(f".art.{k} {{background-image: {svg_url(v)};}}" for k, v in ART.items()) + "</style>"


def notes(why, mind):
    return f'<div class="why"><div><b>Why it matters</b>{escape(why)}</div><div><b>Keep in mind</b>{escape(mind)}</div></div>'


def title(text, note, about, theme, art, why, mind):
    """Slim coloured heading of a page. Its notes open on a click, so the figures stay on the first screen."""
    st.html(f'<details class="banner t-{theme}"><summary class="bartop"><div class="art {art}"></div><h1>{escape(text)}</h1>'
            f'<p>{escape(note)}</p><span class="more">About this page</span></summary>'
            f'<p class="about">{escape(about)}</p>{notes(why, mind)}</details>')


def section(text, note, theme, why=None, mind=None):
    bar = f'<h2>{escape(text)}</h2>' + (f'<p>{escape(note)}</p>' if note else "")
    st.html(f'<details class="sectbox t-{theme}"><summary class="bartop">{bar}<span class="more">Notes</span></summary>{notes(why, mind)}</details>'
            if why else f'<div class="sectbox t-{theme}"><div class="bartop">{bar}</div></div>')


def guide(items):
    """What each line and panel on the chart shows."""
    st.html('<div class="card t-slate"><div class="list guide">' + "".join(
        f'<div><b>{escape(name)}</b>{escape(text)}</div>' for name, text in items) + "</div></div>")


def stats(items, stack=False):
    """Coloured figure cards: (label, value, short note, theme, picture, what the value means)."""
    st.html(f'<div class="stats{" stack" if stack else ""}">' + "".join(
        f'<div class="stat t-{theme}"><div class="up"><div class="art {art}"></div><div class="l">{escape(label)}</div>'
        f'<div class="n">{escape(str(value))}</div><div class="s">{escape(note)}</div></div>'
        f'<div class="means">{escape(means)}</div></div>'
        for label, value, note, theme, art, means in items) + "</div>")


def facts(rows):
    """Every condition of one company at a glance: (short name, reading, met or None)."""
    st.html('<div class="facts">' + "".join(
        f'<div class="fact {STATE[ok][0]}"><b>{STATE[ok][1]}</b>{escape(name)}<em>{reading}</em></div>' for name, reading, ok in rows) + "</div>")


def spark(values):
    """Small line of closing prices for a tile heading."""
    s = [v for v in values if nse.finite(v)]
    if len(s) < 2:
        return ""
    lo, span = min(s), (max(s) - min(s)) or 1
    path = " ".join(f"{i * 92 / (len(s) - 1) + 4:.0f},{30 - (v - lo) / span * 26:.0f}" for i, v in enumerate(s))
    url = svg_url(f"<polyline points='{path}' stroke-width='2.2'/>", "0 0 100 34", "preserveAspectRatio='none'")
    return f'<div class="spark" title="Closing price, last {len(s)} sessions" style="background-image:{url}"></div>'


def plain_figure(fig, height, **kw):
    fig.update_layout(**READABLE, height=height, margin=dict(l=16, r=16, t=16, b=12), plot_bgcolor="#fff",
                      paper_bgcolor="#fff", font_color=INK,
                      legend=dict(orientation="h", y=1.02, yanchor="bottom"), **kw)
    fig.update_xaxes(gridcolor="#e3e7ee", zeroline=False, tickfont_color=MUTED, title_font_color=MUTED)
    fig.update_yaxes(gridcolor="#e3e7ee", zeroline=False, tickfont_color=MUTED, title_font_color=MUTED)
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False})


# ---------- small pieces ----------
def kv(label, value, colour=None):
    style = f' style="color:{colour}"' if colour else ""
    return f'<div><div class="k">{label}</div><div class="v"{style}>{value}</div></div>'


def zone_chip(label, value, high, low):
    """Overbought is red, oversold is green."""
    z = ta.zone(value, high, low)
    if z == "n/a":
        return f'<span class="chip">{label} n/a</span>'
    css = {"Overbought": " red", "Oversold": " green"}.get(z, "")
    word = "" if z == "Neutral" else f" {z.lower()}"
    return f'<span class="chip{css}">{label} {value:.0f}{word}</span>'


def look(pct):
    if not nse.finite(pct):
        return "", FLAT, "82,96,122", "n/a"
    p = round(pct, 2)
    arrow, colour, rgb = (("▲", UP, "11,122,75") if p > 0 else ("▼", DOWN, "179,38,30") if p < 0
                          else ("■", FLAT, "82,96,122"))
    return arrow, colour, rgb, f"{p:+.2f}%"


def tile_open(symbol, name, pct, price, history):
    """Heading of a tile, green or red by the day's movement; the body tint deepens with a larger move."""
    arrow, colour, rgb, text = look(pct)
    theme = {UP: "green", DOWN: "red"}.get(colour, "slate")
    tint = 0.03 + (min(abs(pct), 5) / 5 * 0.15 if nse.finite(pct) else 0)
    return (f'<div class="tile t-{theme}" style="background:linear-gradient(rgba({rgb},{tint:.3f}),rgba({rgb},{tint:.3f})),#fff">'
            f'<div class="head"><div class="line"><div><div class="sym">{escape(symbol)}</div>'
            f'<div class="name" title="{escape(name)}">{escape(name)}</div></div>'
            f'<div class="pct">{arrow} {text}</div></div>'
            f'<div class="line"><div class="price">{price}</div>{spark(history)}</div></div><div class="body">'), colour


def range_bar(r, shown, colour):
    span = r.high - r.low
    if not nse.finite(span) or span <= 0 or not nse.finite(r.open):
        return ""
    at = lambda x: max(0, min(100, (x - r.low) / span * 100))
    return (f'<div class="range"><span class="open" style="left:{at(r.open):.1f}%"></span>'
            f'<span class="close" style="left:{at(shown):.1f}%;background:{colour}"></span></div>')


def ohlc(r):
    return ('<div class="four">' + "".join(kv(k, nse.rupees(v)) for k, v in
            (("Open", r.open), ("Low", r.low), ("High", r.high), ("Close", r.close))) + "</div>")


def trend_chips(r, chosen):
    chips = []
    for label, (n, col, _) in AVERAGES.items():
        if label in chosen:
            v = getattr(r, col)
            text = f"{'Above' if r.close > v else 'Below'} {n}-day" if nse.finite(v) else f"{n}-day n/a"
            chips.append(f'<span class="chip">{text}</span>')
    if "Supertrend" in chosen:
        text = ("rising" if r.super > 0 else "falling") if nse.finite(r.super) else "n/a"
        chips.append(f'<span class="chip">Supertrend {text}</span>')
    if "MACD" in chosen:
        text = (("above" if r.macd > r.macd_signal else "below") + " 9-day line") if nse.finite(r.macd_signal) else "n/a"
        chips.append(f'<span class="chip">MACD {text}</span>')
    if "ADX" in chosen:
        text = f"{r.adx:.0f} {'trending' if r.adx >= 25 else 'weak trend'}" if nse.finite(r.adx) else "n/a"
        chips.append(f'<span class="chip">ADX {text}</span>')
    return f'<div class="sec"><div class="k">Trend</div><div class="chips">{"".join(chips)}</div></div>' if chips else ""


def level(name, value, instead, extreme, colour):
    """A support or resistance level, or the period's lowest or highest price when there is no turning point."""
    return kv(name, nse.rupees(value), colour) if nse.finite(value) else kv(instead, nse.rupees(extreme))


def company_tile(r, chosen, gap, history, sessions=1):
    top, colour = tile_open(r.Index, r.company, r.pct, f"₹{nse.rupees(r.shown)}", history)
    vol = f" ({sessions} sessions)" if sessions > 1 else f" ({r.vol_ratio:.1f}x average)" if nse.finite(r.vol_ratio) else ""
    since = "close before the period" if sessions > 1 else "previous close"
    dp = f"{r.deliv_pct:.2f}%" if nse.finite(r.deliv_pct) else "n/a"
    warn = (f'<div class="warn">Unusual price jump on {gap:%d %b %Y}. Check for a split, demerger or new listing; '
            'indicators may be unreliable.</div>' if gap is not None else "")
    return f"""{top}<div class="chg">{r.shown - r.prev:+,.2f} from {since} {nse.rupees(r.prev)}</div>
{range_bar(r, r.shown, colour)}{ohlc(r)}
<div class="sec two">{kv("Volume" + vol, nse.indian(r.volume))}{kv("Delivery", f"{nse.indian(r.deliv)} ({dp})")}</div>
<div class="sec two">{level("Support", r.support, "Lowest stored", r.low_all, UP)}{level("Resistance", r.resistance, "Highest stored", r.high_all, DOWN)}</div>
<div class="chips">{zone_chip("RSI", r.rsi, 70, 30)}{zone_chip("Stochastic", r.stoch, 80, 20)}</div>
{trend_chips(r, chosen)}{warn}</div></div>"""


def index_tile(r, history, sessions=1):
    top, colour = tile_open(r.Index, group_of(r.Index), r.pct, nse.rupees(r.close), history)
    num = lambda x: f"{x:.2f}" if nse.finite(x) else "n/a"
    prices, past = ohlc(r), history.dropna()
    if not any(nse.finite(v) for v in (r.open, r.low, r.high)):
        prices = ('<div class="four">' + "".join(kv(k, nse.rupees(v)) for k, v in (
            ("Close before" if sessions > 1 else "Previous close", r.close - r.change), ("Close", r.close), ("Lowest close", past.min()), ("Highest close", past.max())))
            + f'</div><div class="none">NSE publishes only the closing value of this index, so there is no open, low or high. '
              f'Lowest and highest are over {len(past)} sessions.</div>')
    if any(nse.finite(v) for v in (r.pe, r.pb, r.dy)):
        valuation = ('<div class="four">' + kv("P/E", num(r.pe)) + kv("P/B", num(r.pb))
                     + kv("Dividend yield", num(r.dy) + ("%" if nse.finite(r.dy) else "")) + "</div>")
    else:
        valuation = '<div class="none">NSE gives no P/E, P/B or dividend yield for this index.</div>'
    return f"""{top}<div class="chg">{f"{r.change:+,.2f} points" if nse.finite(r.change) else ""}</div>
{range_bar(r, r.close, colour)}{prices}
<div class="sec">{valuation}</div>
<div class="chips">{zone_chip("RSI", r.rsi, 70, 30)}</div></div></div>"""


def holiday_marks(days):
    """Marks trading holidays in red in every calendar. Each calendar cell is labelled with its full date."""
    cells = []
    for d in days:
        label = f"{d:%A, %B} {d.day}, {d.year}"
        # Range ends are labelled "Selected Range: ... , <date> selected", so match the cell's own date only.
        cells += [f'[aria-label^="{label}"]', f'[aria-label*="{label} selected"]', f'[aria-label^="Today, {label}"]']
    if not cells:
        return ""
    box = '[data-testid="stDateInputCalendar"]'
    cell = f'{box} [role="button"]:is({", ".join(cells)})'
    return f"""<style>
{cell} {{background: #b3261e !important; color: #fff !important; border-radius: 6px; font-weight: 700;}}
{cell}[data-selected="true"] {{outline: 2px solid #f0a81c; outline-offset: -2px;}}
{box}::after {{content: "Trading holiday"; display: block; color: #fff; font-size: .8rem; padding: 2px 12px 10px 34px;
  background: linear-gradient(#b3261e, #b3261e) 14px 6px / 12px 12px no-repeat;}}
</style>"""


def grid(tiles):
    st.html('<div class="grid">' + "".join(tiles) + "</div>")


# ---------- chart ----------
def draw_chart(d: pd.DataFrame, chosen, panels, extras, sessions, title):
    """d: open, high, low, close and optionally volume and deliv_pct, one row per session."""
    d = d.dropna(subset=["close"])
    c, h, l = d["close"], d["high"].fillna(d["close"]), d["low"].fillna(d["close"])
    rows = ["Price", *panels]
    fig = make_subplots(rows=len(rows), cols=1, shared_xaxes=True, vertical_spacing=0.025,
                        row_heights=[3.2] + [1] * len(panels))
    show = d.index[-sessions:]
    x = [f"{t:%d %b %y}" for t in show]
    cut = lambda s: s.loc[show]

    def line(s, name, colour, row=1, dash=None, width=1.6):
        s = cut(s)
        if s.notna().any():
            fig.add_scatter(x=x, y=s, name=name, line=dict(color=colour, width=width, dash=dash), showlegend=row == 1,
                            row=row, col=1)

    if d["open"].notna().any():
        fig.add_candlestick(x=x, open=cut(d["open"]), high=cut(h), low=cut(l), close=cut(c), name=title,
                            increasing=dict(line_color=UP, fillcolor=UP),
                            decreasing=dict(line_color=DOWN, fillcolor=DOWN), row=1, col=1)
    else:
        line(c, title, INK)
    for label, (n, _, colour) in AVERAGES.items():
        if label in chosen:
            line(ta.sma(c, n), label, colour)
    if "Supertrend" in chosen and len(c) > 11:
        s, side = ta.supertrend(h, l, c)
        line(s.where(side > 0), "Supertrend rising", UP, dash="dot")
        line(s.where(side < 0), "Supertrend falling", DOWN, dash="dot")
    if "Bollinger Bands" in extras:
        lo, _, hi = ta.bollinger(c)
        line(hi, "Upper Bollinger", "#8a94a6", width=1)
        line(lo, "Lower Bollinger", "#8a94a6", width=1)

    levels = []
    if "Support and resistance" in extras:
        sup, res = ta.support_resistance(h, l, c)
        levels += [(f"Support {i}", v, UP) for i, v in enumerate(sup, 1)]
        levels += [(f"Resistance {i}", v, DOWN) for i, v in enumerate(res, 1)]
        least, _, most, _, _ = ta.period_range(h, l)
        levels += ([] if sup else [("Period low", least, FLAT)]) + ([] if res else [("Period high", most, FLAT)])
    if "Pivot points" in extras:
        levels += [(k, v, UP if k[0] == "S" else DOWN if k[0] == "R" else FLAT)
                   for k, v in ta.pivots(h.iloc[-1], l.iloc[-1], c.iloc[-1]).items()]
    for name, v, colour in levels:
        fig.add_hline(y=v, line=dict(color=colour, width=1.3, dash="dash"), row=1, col=1,
                      annotation=dict(text=f"{name} {nse.rupees(v)}", font=dict(color=colour, size=11),
                                      xanchor="left"), annotation_position="right")

    def bounds(row, high, low):
        fig.add_hrect(y0=high, y1=100, fillcolor=DOWN, opacity=.13, line_width=0, row=row, col=1)
        fig.add_hrect(y0=0, y1=low, fillcolor=UP, opacity=.13, line_width=0, row=row, col=1)
        fig.update_yaxes(range=[0, 100], tickvals=[low, high], row=row, col=1)

    def extremes(s, high, low, row):
        s = cut(s)
        for mask, name, colour in ((s >= high, "Overbought", DOWN), (s <= low, "Oversold", UP)):
            if mask.any():
                fig.add_scatter(x=[a for a, m in zip(x, mask) if m], y=s[mask], mode="markers", name=name,
                                marker=dict(color=colour, size=5), showlegend=False, row=row, col=1)

    for row, p in enumerate(panels, 2):
        if p == "Volume":
            colours = np.where(cut(c.diff()) >= 0, UP, DOWN)
            fig.add_bar(x=x, y=cut(d["volume"]), marker_color=colours, opacity=.55, name="Volume", showlegend=False, row=row, col=1)
            line(ta.sma(d["volume"], 20), "20-day average volume", INK, row)
        elif p == "RSI":
            s = ta.rsi(c)
            line(s, "RSI (14)", INK, row)
            bounds(row, 70, 30)
            extremes(s, 70, 30, row)
        elif p == "Stochastic":
            k, dd = ta.stochastic(h, l, c)
            line(k, "Stochastic %K", INK, row)
            line(dd, "Stochastic %D", "#d98200", row, width=1)
            bounds(row, 80, 20)
            extremes(k, 80, 20, row)
        elif p == "Rate of change":
            line(ta.roc(c), "12-day change %", INK, row)
            fig.add_hline(y=0, line=dict(color=FLAT, width=1), row=row, col=1)
        elif p == "MACD":
            m, sig, hist = ta.macd(c)
            fig.add_bar(x=x, y=cut(hist), marker_color="#b9c2d0", name="MACD difference", showlegend=False,
                        row=row, col=1)
            line(m, "MACD", "#2f5aa8", row)
            line(sig, "MACD 9-day line", "#d98200", row)
        elif p == "ADX":
            a, plus, minus = ta.adx(h, l, c)
            line(a, "ADX", INK, row)
            line(plus, "+DI", UP, row, width=1)
            line(minus, "-DI", DOWN, row, width=1)
        elif p == "ATR":
            line(ta.atr(h, l, c), "ATR (14)", INK, row)
        elif p == "OBV":
            line(ta.obv(c, d["volume"]), "On-balance volume", INK, row)
        elif p == "Delivery %":
            fig.add_bar(x=x, y=cut(d["deliv_pct"]), marker_color="#8fa9d6", name="Delivery %",
                        showlegend=False, row=row, col=1)
            line(ta.sma(d["deliv_pct"], 20), "20-day average delivery", INK, row)
        fig.update_yaxes(title=dict(text=p, font=dict(size=11)), row=row, col=1)
    fig.update_xaxes(type="category", nticks=10, showgrid=False, tickfont_color=MUTED)
    fig.update_yaxes(gridcolor="#e3e7ee", zeroline=False, tickfont_color=MUTED, title_font_color=MUTED)
    fig.update_layout(**READABLE, height=380 + 115 * len(panels), margin=dict(l=16, r=150, t=16, b=12), hovermode="x unified",
                      xaxis_rangeslider_visible=False, plot_bgcolor="#fff", paper_bgcolor="#fff",
                      font_color=INK, legend=dict(orientation="h", y=1.01, yanchor="bottom"), bargap=.15)
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False})


# ---------- scorecard ----------
# Tile -> (theme, picture, question it answers, what it is about)
CARDS = {
    "Trend": ("blue", "trend", "Where is the price against its recent average?",
              "A moving average smooths daily ups and downs to show the general direction. "
              "These conditions show where the price stands against it."),
    "Momentum": ("purple", "gauge", "How fast is the price moving?",
                 "Momentum looks at the speed of recent price changes, and at how the company has moved "
                 "compared with the index it belongs to."),
    "Participation": ("teal", "volume", "How much trading is behind the move?",
                      "Volume counts the shares traded. Delivery is the part that actually moved between "
                      "demat accounts, rather than being opened and closed the same day."),
    "Fundamental": ("amber", "report", "How is the company valued on its earnings?",
                    "P/E is the share price divided by the yearly earnings per share: the rupees paid for each rupee "
                    "of profit. It means most when compared with similar companies."),
}
# met or not -> (style name, tag text, background)
STATE = {True: ("met", "✓ Met", "#cdeedb"), False: ("unmet", "✕ Not met", "#fde0c2"), None: ("none", "n/a", "#e9edf4")}
# Tile -> (why it matters to a reader, what to keep in mind)
IMPACT = {
    "Trend": ("It puts one day's price in context. The same 2% rise means something different after a rising month than after a falling one.",
              "Averages look backwards, so they react late, and they say little when a price moves sideways."),
    "Momentum": ("It shows whether a move has been strong or fading, and whether it belongs to the company or to the whole market.",
                 "Fast moves can reverse quickly, and a single news item can change these readings."),
    "Participation": ("A move with heavy trading reflects many participants. The same move on thin trading may rest on only a few trades.",
                      "Large one-off deals, index changes and results days can lift volume without any lasting change."),
    "Fundamental": ("It links the share price to the profit of the business, which daily price readings do not show.",
                    "A low P/E does not prove a share is cheap, nor a high one that it is costly. One-off profits or losses distort it."),
}
# Start of a condition -> (what it means when met, what it means when not met)
RESULT = {
    "Price is above its": ("The price is higher than its average for this period, so its recent direction has been upward on this measure.",
                           "The price is at or below its average for this period, so its recent direction has not been upward on this measure."),
    "MACD": ("Recent price movement has been stronger than it was in the days before.",
             "Recent price movement has been no stronger than it was in the days before."),
    "ADX": ("The price has been moving in a clear direction, which may be up or down.",
            "The price has had no clear direction, so trend readings tell less."),
    "RSI": ("Recent gains have at least matched recent losses.", "Recent losses have been larger than recent gains."),
    "Price is higher than 12": ("The price has risen over about two and a half weeks.",
                                "The price has not risen over about two and a half weeks."),
    "Volume": ("More shares changed hands than usual, so the day's price reflects wider activity.",
               "No more shares changed hands than usual, so the day's price move carries less weight."),
    "Delivery": ("More of the trading than usual was for holding beyond the day.",
                 "No more of the trading than usual was for holding beyond the day."),
    "P/E is below its industry": ("Each rupee of profit is priced lower than is typical for its industry. This can reflect slower expected growth or higher risk.",
                                  "Each rupee of profit is priced at or above what is typical for its industry. This can reflect higher expected growth or a dip in profit."),
    "P/E is below its own": ("Each rupee of profit is priced lower than is usual for this company.",
                             "Each rupee of profit is priced at or above what is usual for this company."),
    "Implied EPS": ("Profit for each share has grown over the year.", "Profit for each share has not grown over the year."),
    "Dividend": ("Shareholders were paid cash during the year.", "No cash payment to shareholders was found during the year."),
}
# Start of a condition -> what its reading means
MEANING = {
    "Price is above its": "Shows whether the close is higher than the average close over that many sessions.",
    "MACD": "Compares a faster and a slower average of price. Above its line, the faster average has recently been gaining on the slower one.",
    "ADX": "Measures how strong a trend is, whether up or down. 25 is the commonly used level.",
    "RSI": "Runs from 0 to 100. Above 70 is called overbought and below 30 oversold; 50 is the midpoint.",
    "Price is higher than 12": "The percentage change in price over the last 12 trading days.",
    "Volume": "Today's shares traded divided by the daily average. 1x is a usual day.",
    "Delivery": "The share of today's volume taken for delivery, against its usual level.",
    "P/E is below its industry": "Compares P/E with the middle value for companies of the same industry in this index. NSE gives no P/E for a company without positive earnings.",
    "P/E is below its own": "Compares P/E with the middle value of the company's own last year.",
    "Implied EPS": "Earnings per share worked out from price and P/E, against a year ago.",
    "Dividend": "Dividends per share that went ex in the last 12 months.",
}


def legend():
    return ('<div class="chips">' + "".join(f'<span class="chip" style="background:{colour}">{text}</span>'
                                            for _, text, colour in STATE.values()) + "</div>")


def _meaning(text):
    if " return is above " in text:
        return "The company's return minus the index's return over the same period, in percentage points."
    return next((v for k, v in MEANING.items() if text.startswith(k)), "")


def _impact(text, ok):
    if ok is None:
        return "There is no figure for this condition, so it is not counted."
    if " return is above " in text:
        met, unmet = ("The company did better than its index, so the move was more than the general market rising or falling.",
                      "The company did no better than its index over this period.")
    else:
        met, unmet = next(v for k, v in RESULT.items() if text.startswith(k))
    return met if ok else unmet


def _card(group, badge, lines):
    theme, art, question, about = CARDS[group]
    return (f'<div class="card t-{theme}"><div class="top"><div><h3>{group}</h3><p>{question}</p><b>{badge}</b></div>'
            f'<div class="art {art}"></div></div><details><summary>About this group</summary><p class="about">{about}</p>'
            f'<div class="why"><div><b>Why it matters</b>{IMPACT[group][0]}</div><div><b>Keep in mind</b>{IMPACT[group][1]}</div></div></details>'
            f'<div class="list">{lines}</div></div>')


def scorecard(groups):
    """One company. groups: tile name -> [(condition, reading, met or None)]."""
    cards = ""
    for g, rows in groups.items():
        seen = [ok for *_, ok in rows if ok is not None]
        lines = "".join(
            f'<div class="check state {STATE[ok][0]}"><div>{escape(text)}<em>{reading}</em><small>{_meaning(text)}</small><span class="impact"><b>What this means:</b> {_impact(text, ok)}</span></div>'
            f'<div class="tag">{STATE[ok][1]}</div></div>'
            for text, reading, ok in rows)
        cards += _card(g, f"{sum(seen)} of {len(seen)} met" if seen else "No reading", lines)
    return f'<div class="checks">{cards}</div>'


def scorecard_totals(groups):
    """All companies. groups: tile name -> [(condition, companies meeting it, companies with a reading)]."""
    cards = ""
    for g, rows in groups.items():
        lines = "".join(
            f'<div class="check"><div>{escape(text)}<em>{met} of {seen} companies</em>'
            f'<div class="share"><i style="width:{met / seen * 100 if seen else 0:.0f}%"></i></div></div></div>'
            for text, met, seen in rows)
        cards += _card(g, f"{len(rows)} condition{'s' if len(rows) != 1 else ''}", lines)
    return f'<div class="checks">{cards}</div>'
