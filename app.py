import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go

st.set_page_config(
    page_title="NiftyThetaAI",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ---------- Helper Functions ----------
def classify_regime(vix, pcr, atm_iv, oi_diff_ratio, opening_range):
    """Rule-based regime classification with probabilities."""
    score_range = 0
    score_trend = 0

    # VIX contribution
    if vix < 13:
        score_range += 30
    elif vix < 16:
        score_range += 15
    else:
        score_trend += 25

    # PCR contribution
    if 1.05 <= pcr <= 1.40:
        score_range += 25
    elif pcr < 0.90 or pcr > 1.50:
        score_trend += 20
    else:
        score_range += 10

    # ATM IV
    if atm_iv < 15:
        score_range += 20
    elif atm_iv > 20:
        score_trend += 20

    # OI difference (put OI change - call OI change) normalized
    if oi_diff_ratio > 0.3:
        score_range += 15
    elif oi_diff_ratio < -0.3:
        score_trend += 15

    # Opening range
    if opening_range < 50:
        score_range += 10
    elif opening_range > 100:
        score_trend += 15

    total = score_range + score_trend
    if total == 0:
        total = 1
    range_prob = round(score_range / total * 100, 1)
    trend_prob = round(100 - range_prob, 1)

    if range_prob >= 65:
        regime = "Range-Bound (High Theta Opportunity)"
        color = "green"
    elif range_prob >= 45:
        regime = "Neutral / Mixed"
        color = "orange"
    else:
        regime = "Trending / Volatile (Avoid Short Premium)"
        color = "red"

    return regime, range_prob, trend_prob, color

def suggest_strategy(regime, range_prob, spot, vix):
    if range_prob >= 65:
        strategy = "Short ATM Straddle"
        strikes = f"{int(round(spot / 50) * 50)} CE + PE"
        theta_range = "0.8% – 1.5% of spot (estimated)"
        sl_points = max(40, int(vix * 3))
        comment = "Strong mean-reversion setup. Ideal for theta decay capture."
    elif range_prob >= 45:
        strategy = "Short 100-point Strangle (or reduce size)"
        strikes = f"{int(round((spot+100)/50)*50)} CE + {int(round((spot-100)/50)*50)} PE"
        theta_range = "0.5% – 1.0% of spot"
        sl_points = max(60, int(vix * 4))
        comment = "Moderate edge. Prefer smaller position size."
    else:
        strategy = "Avoid Short Premium / Stay Flat"
        strikes = "N/A"
        theta_range = "Negative expectancy"
        sl_points = "N/A"
        comment = "High breakout risk. Better to wait or use directional strategies."

    return strategy, strikes, theta_range, sl_points, comment

# ---------- UI ----------
st.title("📊 NiftyThetaAI")
st.caption("Intraday Options Regime Analyzer & Theta Capture Advisor | AICA Level 2 Capstone")

with st.sidebar:
    st.header("Market Inputs")
    spot = st.number_input("Nifty Spot", value=24500, step=10)
    india_vix = st.number_input("India VIX", value=13.5, step=0.1, format="%.1f")
    pcr = st.number_input("PCR (Put-Call Ratio)", value=1.15, step=0.01, format="%.2f")
    atm_iv = st.number_input("ATM IV (%)", value=14.5, step=0.1, format="%.1f")
    
    st.subheader("OI Change (today)")
    call_oi_chg = st.number_input("Call OI Change", value=120000, step=10000)
    put_oi_chg = st.number_input("Put OI Change", value=180000, step=10000)
    
    opening_range = st.number_input("Opening Range (points)", value=45, step=5)
    fii_bias = st.selectbox("FII Bias", ["Neutral", "Buying", "Selling", "Heavy Selling"])

    analyze = st.button("Analyze Regime", type="primary", use_container_width=True)

# Sample data loader
with st.expander("Load Sample Scenario"):
    sample_df = pd.read_csv("sample_data.csv")
    st.dataframe(sample_df, use_container_width=True)
    selected = st.selectbox("Pick a sample", sample_df["scenario"].tolist())
    if st.button("Load Selected Sample"):
        row = sample_df[sample_df["scenario"] == selected].iloc[0]
        st.session_state.update({
            "spot": row["spot"],
            "india_vix": row["india_vix"],
            "pcr": row["pcr"],
            "atm_iv": row["atm_iv"],
            "call_oi_change": row["call_oi_change"],
            "put_oi_change": row["put_oi_change"],
            "opening_range": row["opening_range_points"],
        })
        st.rerun()

if analyze or "analyzed" in st.session_state:
    st.session_state.analyzed = True

    # Calculations
    oi_diff = put_oi_chg - call_oi_chg
    total_oi_chg = abs(call_oi_chg) + abs(put_oi_chg)
    oi_diff_ratio = oi_diff / total_oi_chg if total_oi_chg > 0 else 0

    regime, range_prob, trend_prob, color = classify_regime(
        india_vix, pcr, atm_iv, oi_diff_ratio, opening_range
    )
    strategy, strikes, theta_range, sl_points, comment = suggest_strategy(
        regime, range_prob, spot, india_vix
    )

    # Display
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Regime", regime)
    with col2:
        st.metric("Range-Bound Probability", f"{range_prob}%")
    with col3:
        st.metric("Recommended Strategy", strategy)

    st.markdown("---")

    left, right = st.columns(2)
    with left:
        st.subheader("Strategy Details")
        st.write(f"**Suggested Strikes:** {strikes}")
        st.write(f"**Expected Theta Capture:** {theta_range}")
        st.write(f"**Suggested Stop-Loss:** ~{sl_points} points from entry")
        st.info(comment)

    with right:
        st.subheader("Key Monitoring Points")
        monitoring = [
            f"India VIX above {india_vix + 1.5:.1f} → reduce or exit",
            f"PCR moves outside 0.95–1.45 → reassess",
            f"Spot breaks opening range extremes by >{int(opening_range*0.6)} points",
            "FII activity turns aggressively one-sided",
            "Time decay accelerates after 1:30 PM IST (if range holds)"
        ]
        for point in monitoring:
            st.write(f"• {point}")

    # Probability chart
    fig = go.Figure(data=[
        go.Bar(x=["Range-Bound", "Trending/Volatile"], y=[range_prob, trend_prob],
               marker_color=["#2ecc71", "#e74c3c"])
    ])
    fig.update_layout(title="Regime Probability", height=350, yaxis_title="%")
    st.plotly_chart(fig, use_container_width=True)

    # AI Commentary box
    st.subheader("AI Commentary (Copy-Ready)")
    ai_text = f"""
Market Regime Assessment (Nifty Spot: {spot})

Current readings:
- India VIX: {india_vix}
- PCR: {pcr}
- ATM IV: {atm_iv}%
- Opening Range: {opening_range} points
- OI Bias: Puts added {put_oi_chg:,} vs Calls {call_oi_chg:,}

Regime Probability: {range_prob}% chance of range-bound behaviour.

Recommended Action: {strategy}
Strikes: {strikes}
Risk Note: {comment}

This setup is suitable for theta-decay strategies if the range holds. Monitor VIX and PCR closely.
"""
    st.code(ai_text, language="markdown")

    st.success("Analysis complete. Use the commentary above with Gemini / ChatGPT for deeper narrative if needed.")

else:
    st.info("Enter market data in the sidebar and click **Analyze Regime**.")

st.markdown("---")
st.caption("NiftyThetaAI • AICA Level 2 Capstone Project • Educational tool only • Not investment advice")
