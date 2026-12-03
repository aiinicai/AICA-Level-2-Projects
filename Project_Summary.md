# Project Summary – NiftyThetaAI

**Title:** NiftyThetaAI – Intraday Options Regime Analyzer & Theta Capture Advisor  
**Participant:** Amit Vijayvargiya  
**Course:** AICA Level 2 (ICAI)

## Objective
Build a practical decision-support tool that helps intraday options traders quickly assess market regime and identify high-probability theta-decay setups on Nifty/Sensex.

## Solution
A Streamlit web application that:
- Accepts live market inputs (Spot, VIX, PCR, IV, OI changes)
- Classifies regime with probability scores using transparent rules
- Recommends strategy (Short ATM Straddle / Short Strangle / Avoid)
- Generates monitoring points and copy-ready AI commentary

## Tools Used
- Python + Streamlit (core app)
- Pandas / NumPy (data handling)
- Plotly (visualisation)
- Prompt engineering templates for Gemini / ChatGPT

## Outcome
Reduces the time spent on manual regime assessment from several minutes to under 30 seconds while maintaining a clear, auditable logic path. Suitable for daily use and easy to demonstrate.
