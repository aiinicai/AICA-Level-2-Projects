"""Step 8 - Plain-language explanations ('Why this stock') and the Ask Sarathi chatbot.

Uses a free LLM API if a key is set (Gemini or Groq); otherwise falls back to a
rule-based explanation so the app always works. The LLM only explains numbers the
engine computed - it is told never to invent figures.
"""
import json
import os
import urllib.request

from scoring import GURUS

SYSTEM_PROMPT = (
    "You are Nivesh Sarathi, an educational stock-analysis assistant for Indian retail investors. "
    "Explain ONLY using the numbers provided in the context. Never invent figures, prices or targets. "
    "Use plain English a first-time investor understands, under 120 words. "
    "Mention 2-3 strengths and 1-2 risks. Never promise returns. "
    "End with: 'Educational output, not investment advice.'"
)


def _call_gemini(prompt, key, model):
    url = (f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
           f"?key={key}")
    body = {"system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": [{"parts": [{"text": prompt}]}]}
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    return data["candidates"][0]["content"]["parts"][0]["text"]


def _call_groq(prompt, key, model):
    body = {"model": model, "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                                         {"role": "user", "content": prompt}],
            "temperature": 0.3}
    req = urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",
                                 data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json",
                                          "Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    return data["choices"][0]["message"]["content"]


def ask_llm(prompt):
    """Returns text, or None if no key is configured or the call fails."""
    try:
        if os.getenv("GEMINI_API_KEY"):
            return _call_gemini(prompt, os.environ["GEMINI_API_KEY"],
                                os.getenv("GEMINI_MODEL", "gemini-flash-latest"))
        if os.getenv("GROQ_API_KEY"):
            return _call_groq(prompt, os.environ["GROQ_API_KEY"],
                              os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"))
    except Exception as e:      # network, quota (HTTP 429), wrong model name...
        return f"(AI explanation unavailable: {e}. Showing rule-based explanation.)\n\n"
    return None


def stock_context(row, risk_profile):
    models = {k: row[k] for k in GURUS}
    return {
        "company": row["name"], "sector": row["sector"], "investor_profile": risk_profile,
        "composite_score": row["composite"], "guru_scores": models,
        "roe_avg10": row["roe_avg10"], "roce_avg10": row["roce_avg10"],
        "eps_cagr5": row["eps_cagr5"], "pe": row["pe"], "pe_5y_avg": row["pe_5y_avg"],
        "debt_equity": row["debt_equity"], "promoter_holding": row["promoter_holding"],
        "promoter_pledge": row["promoter_pledge"], "piotroski": row["piotroski"],
        "dividend_yield": row["dividend_yield"],
    }


def rule_based(row, risk_profile):
    strengths, risks = [], []
    if row["roe_avg10"] >= 18:
        strengths.append(f"high average ROE of {row['roe_avg10']:.0f}% over 10 years")
    if row["debt_equity"] <= 0.3:
        strengths.append(f"low debt (debt/equity {row['debt_equity']:.2f})")
    if row["eps_cagr5"] >= 15:
        strengths.append(f"earnings growing {row['eps_cagr5']:.0f}% a year")
    if row["pe"] < row["pe_5y_avg"]:
        strengths.append(f"P/E of {row['pe']:.0f} below its 5-year average of {row['pe_5y_avg']:.0f}")
    if row["piotroski"] >= 7:
        strengths.append(f"strong Piotroski score of {row['piotroski']}/9")
    if row["pe"] > 1.2 * row["pe_5y_avg"]:
        risks.append(f"valuation stretched (P/E {row['pe']:.0f} vs 5-yr average {row['pe_5y_avg']:.0f})")
    if row["debt_equity"] > 1:
        risks.append(f"high debt (debt/equity {row['debt_equity']:.2f})")
    if row["eps_cagr5"] < 5:
        risks.append(f"slow earnings growth ({row['eps_cagr5']:.0f}% a year)")
    if row["promoter_holding_change1y"] < -2:
        risks.append("promoters reduced their stake in the last year")
    if row["mcap_cr"] < 5000:
        risks.append("smaller company: prices can swing sharply")
    if not risks:
        risks.append("all stocks can fall 30-50% in a market crash, whatever their quality")
    top_models = sorted(GURUS, key=lambda k: row[k], reverse=True)[:3]
    names = ", ".join(GURUS[k].split(" - ")[0] for k in top_models)
    return (f"**{row['name']}** scores **{row['composite']:.0f}/100** for a "
            f"{risk_profile.lower()} investor and fits best with the approaches of {names}. "
            f"Strengths: {'; '.join(strengths[:3]) or 'balanced scores across models'}. "
            f"Risks: {'; '.join(risks[:2])}. "
            "_Educational output, not investment advice._")


def explain_stock(row, risk_profile, use_llm=True):
    if use_llm:
        prompt = ("Explain why this stock was selected for this investor.\nContext (JSON):\n"
                  + json.dumps(stock_context(row, risk_profile), default=float))
        text = ask_llm(prompt)
        if text and not text.startswith("(AI explanation unavailable"):
            return text
        if text:
            return text + rule_based(row, risk_profile)
    return rule_based(row, risk_profile)


def answer_question(question, portfolio_summary):
    prompt = (f"Investor question: {question}\n\nTheir portfolio (JSON):\n{portfolio_summary}\n"
              "Answer using only this data. If the data can't answer it, say so.")
    text = ask_llm(prompt)
    return text or ("Add a free GEMINI_API_KEY or GROQ_API_KEY to enable Ask Sarathi. "
                    "See README for how to get one.")
