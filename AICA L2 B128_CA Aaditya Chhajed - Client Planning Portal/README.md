# Client Planning Portal
### A Digital Client Onboarding & Goal-Planning Tool

**AICA Level 2 Capstone Project** · Batch **B128** · Group **B128G1**

Built for **Turtle Trail Wealth Private Limited** — an AMFI-registered Mutual Fund Distributor (ARN-334012).

**Live app:** https://ttw-client-planner.streamlit.app
**Source repo (full code):** https://github.com/chhajedaaditya/ttw-client-planning-portal

---

## Team
| Member | Membership No. (MRN) |
|---|---|
| CA Aaditya Prakash Chhajed | 181181 |
| CA Archana Kulkarni | 108155 |
| CA Anurag Padalkar | 638658 |
| CA Anirudha Asgekar | 141886 |

---

## What it does
A client self-serves a complete, goal-based financial plan through **eight guided stages**, ending in a ready-to-action plan and KYC capture for the firm's team:

1. **Welcome & client segment**
2. **Risk profile** — the firm's own 10-question (capacity + tolerance) framework
3. **Assets & liabilities**
4. **Income & expenses**
5. **Goals**
6. **Goal-wise SIP plan** — each goal its own SIP and scheme split
7. **Execution plan (PDF)** — branded, client-ready
8. **KYC documents** — PAN, bank proof, photo, signature, nominee (Aadhaar masked-only)

## Key features
- **Goal-wise SIP** (not a blended figure): equity split across Nifty 50 (India), S&P 500 (US) and Emerging Markets; arbitrage for debt; a gold sleeve — tuned to each goal's horizon.
- **Firm methodology:** a 10-question risk engine feeds an allocation matrix; PAN validated at entry.
- **Secure, compliant backend (DPDP-ready):** submissions and documents in a locked Supabase database (Mumbai/India region) with row-level security and a private document vault; explicit, timestamped consent per client; masked Aadhaar.
- **Team visibility:** in-app password-gated Team view, email alert per lead, Supabase dashboard and a Google Sheet mirror.

## Planning assumptions (indicative, not guarantees)
- **Returns:** Equity 12% · Hybrid 9% · Debt 7% · Gold 8%
- **Inflation:** Education 10% · Retirement/House/Marriage/Other 6% · Car 5%
- **Retirement:** age 60 · life expectancy 85 · post-retirement return 7%

## Tech stack
Python · Streamlit · Supabase (Postgres + Storage) · ReportLab (PDF) · GitHub · Streamlit Community Cloud. Built with AI assistance (Claude).

## How to run locally
pip install -r requirements.txt
streamlit run app.py

## Disclaimer
Educational / planning use only. Not investment advice. Mutual fund investments are subject to market risks. Returns shown are assumptions, not guarantees.
