# AI Prompts for NiftyThetaAI

Use these prompts with Gemini, ChatGPT, or any LLM to generate richer commentary after the app produces its analysis.

## Prompt 1 – Full Regime Commentary
```
You are an expert intraday options trader specializing in theta decay strategies on Nifty.

Given the following data:
- Spot: {spot}
- India VIX: {vix}
- PCR: {pcr}
- ATM IV: {atm_iv}%
- Call OI Change: {call_oi}
- Put OI Change: {put_oi}
- Opening Range: {or_points} points
- FII Bias: {fii}

Provide:
1. Clear regime assessment (range-bound vs trending) with reasoning
2. Probability estimate
3. Recommended strategy (or reason to avoid)
4. Exact strike suggestions
5. Key risks and monitoring levels for the rest of the session
6. Expected theta capture range if the regime holds

Keep the tone professional and concise. Focus on non-directional setups.
```

## Prompt 2 – Risk Management Add-on
```
Based on the regime analysis above, suggest:
- Position sizing guidelines for a ₹5 lakh account
- Ideal entry timing (after open / post 10:30 / etc.)
- Adjustment rules if VIX rises 1.5 points or spot moves beyond opening range
- Exit checklist for 2:45–3:00 PM IST
```

## Prompt 3 – Sample Data Explanation
```
Explain why the following scenario is favourable or unfavourable for short straddle:
{paste one row from sample_data.csv}
```
