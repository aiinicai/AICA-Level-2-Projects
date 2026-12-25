"""
assistant.py - optional connection to a large language model (LLM).

The app works fully without it. If the user connects one, the LLM only
  (a) words an answer from passages the app has already found in the Act and Rules, or
  (b) improves the language of the management summary.
It never calculates tax. Works with any OpenAI-style endpoint: LM Studio on the same
laptop (nothing leaves the machine), Google Gemini, OpenAI and others.
"""
import requests

PRESETS = {
    "LM Studio (offline, on this laptop)": "http://localhost:1234/v1",
    "Google Gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "OpenAI": "https://api.openai.com/v1",
    "Other (type the address)": "",
}

ASK_PROMPT = """You are helping an Indian Chartered Accountant with TDS under the Income-tax Act, 2025.
Answer ONLY from the passages below. Rules for your answer:
1. Start with a direct answer in one or two sentences.
2. Quote the section or rule number and page after each point, like (Section 398, page 542).
3. If the passages do not contain the answer, say "The passages found do not answer this" and stop.
4. Do not use your memory of the 1961 Act. Do not guess rates or limits.
5. Keep it under 150 words.

PASSAGES
{passages}

QUESTION
{question}"""

SUMMARY_PROMPT = """Rewrite the TDS findings below as a short management summary for a company's Board.
Plain English, polite and firm, 120 to 160 words, one paragraph. Keep every figure exactly as given.
Do not add any figure, section or advice that is not in the findings.

FINDINGS
{facts}"""


class LLMError(Exception):
    pass


def call(cfg, prompt, timeout=90):
    """cfg = {"url":..., "key":..., "model":...}. The key stays in memory for the session only."""
    if not cfg or not cfg.get("url") or not cfg.get("model"):
        raise LLMError("AI is not connected. Add the address and model name in the sidebar.")
    head = {"Content-Type": "application/json"}
    if cfg.get("key"):
        head["Authorization"] = "Bearer " + cfg["key"]
    try:
        r = requests.post(cfg["url"].rstrip("/") + "/chat/completions", headers=head, timeout=timeout,
                          json={"model": cfg["model"], "messages": [{"role": "user", "content": prompt}]})
    except requests.RequestException:
        raise LLMError("The AI service could not be reached. Check that it is running and the address is right.")
    if r.status_code != 200:
        hint = {401: "The key was not accepted.", 403: "The key was not accepted.", 404: "The address or model name is wrong.",
                429: "The usage limit was reached. Try again later."}.get(r.status_code, "Try again.")
        raise LLMError(f"The AI service returned error {r.status_code}. {hint}")
    try:
        return r.json()["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, ValueError, AttributeError):
        raise LLMError("The AI service sent a reply that could not be read.")


def ask(cfg, question, hits):
    passages = "\n\n".join(f"[{h['kind']} {h['no']} - {h['title']}, page {h['page']}]\n{h['text']}" for h in hits)
    return call(cfg, ASK_PROMPT.format(passages=passages, question=question))


def polish(cfg, facts):
    return call(cfg, SUMMARY_PROMPT.format(facts=facts))
