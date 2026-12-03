# NiftyThetaAI - Intraday Options Regime Analyzer & Theta Capture Advisor

**AICA Level 2 Capstone Project**  
**Author:** Amit Vijayvargiya  
**Domain:** Intraday Nifty 50 / Sensex Options Trading (Theta Decay Strategies)

## Problem Statement

Intraday options traders (especially those running non-directional theta strategies like short straddles/strangles) spend significant time manually assessing:
- Current market regime (range-bound vs trending/volatile)
- India VIX and IV levels
- Put-Call Ratio (PCR) and Open Interest (OI) buildup
- Probability of mean-reversion vs breakout
- Appropriate strike selection and risk parameters

This tool automates the regime analysis and generates high-probability theta-capture setup suggestions with risk management points.

## Features

- Real-time style inputs: Spot, India VIX, PCR, ATM IV, OI data, FII/DII bias
- Regime classification with probability estimates
- Strategy recommendation (Short ATM Straddle / Short Strangle / Avoid)
- Suggested strikes, expected theta capture range, and stop-loss levels
- Key monitoring points for the session
- AI-style commentary generation (prompt-ready for Gemini / ChatGPT)
- Clean Streamlit dashboard

## How to Run

```bash
# 1. Create virtual environment (recommended)
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run the app
streamlit run app.py
```

The app opens in your browser at `http://localhost:8501`.

## Project Structure

```
AmitVijayvargiya-NiftyThetaAI/
├── app.py                 # Main Streamlit application
├── requirements.txt       # Python dependencies
├── sample_data.csv        # Example input scenarios
├── AI_prompts.md          # Ready-to-use prompts for deeper AI commentary
├── README.md              # This file
└── Project_Summary.md     # Short summary for submission
```

## Submission Notes (AICA Level 2)

- This is a complete, runnable prototype demonstrating practical application of AI-assisted analysis + Python for a real professional workflow.
- No large files, no nested `.git` folder.
- Suitable for demo video: show live inputs → regime output → strategy suggestion.

## Disclaimer

This is an educational / decision-support tool. Options trading involves substantial risk of loss. Always apply your own risk management and judgment. Not investment advice.
