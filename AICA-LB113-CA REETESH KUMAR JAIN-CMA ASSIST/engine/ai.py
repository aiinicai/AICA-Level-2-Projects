"""
Optional AI narrative. The tool works fully offline with rule-based text;
if the user enters an API key in Settings, the executive summary, SWOT and
recommendation are redrafted by an LLM from the COMPUTED FIGURES ONLY
(no uploaded documents are sent).
"""
import json
import urllib.request

SYSTEM = ("You are a Chartered Accountant in India drafting a bank loan proposal. Write in formal Indian "
          "banking English, concise, factual, no hype. Use only the figures given; never invent numbers. "
          "Amounts are in Rs. lakhs.")


def ai_text(settings, prompt, max_tokens=900):
    """Return AI text, or None if AI is disabled / fails (caller falls back to offline text)."""
    if not settings or not settings.get("ai_enabled") or not settings.get("api_key"):
        return None
    provider = settings.get("provider", "Anthropic")
    try:
        if provider == "Anthropic":
            body = {"model": settings.get("model") or "claude-sonnet-5-5", "max_tokens": max_tokens,
                    "system": SYSTEM, "messages": [{"role": "user", "content": prompt}]}
            req = urllib.request.Request(
                "https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
                headers={"x-api-key": settings["api_key"], "anthropic-version": "2023-06-01",
                         "content-type": "application/json"})
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = json.loads(resp.read())
            return "".join(b.get("text", "") for b in data.get("content", [])).strip() or None
        body = {"model": settings.get("model") or "gpt-4o-mini", "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]}
        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions", data=json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {settings['api_key']}", "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = json.loads(resp.read())
        return data["choices"][0]["message"]["content"].strip() or None
    except Exception as exc:  # network, auth, quota - fall back silently but record
        settings["_last_error"] = str(exc)
        return None
