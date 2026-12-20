"""Connects to an AI model. Supports Google Gemini and Anthropic Claude over their REST APIs.

No SDK is needed - only the 'requests' package. API keys are read from the
sidebar or from a local .env file and are never written to disk or logs.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import requests

PROVIDERS = {
    "Offline (no AI - rule-based draft)": None,
    "Google Gemini": {"env_key": "GEMINI_API_KEY", "default_model": "gemini-2.5-flash"},
    "Anthropic Claude": {"env_key": "ANTHROPIC_API_KEY", "default_model": "claude-sonnet-5-5"},
    "OpenAI-compatible": {"env_key": "OPENAI_API_KEY", "default_model": "gpt-4o-mini",
                          "default_base": "https://api.openai.com/v1"},
}
AI_ENGINES = [p for p, c in PROVIDERS.items() if c]

TIMEOUT = 120


class LLMError(RuntimeError):
    pass


def load_env_file(path: Path) -> None:
    """Minimal .env reader (KEY=value lines) so python-dotenv is not needed."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def call_llm(provider: str, api_key: str, model: str, system: str, prompt: str,
             max_tokens: int = 4000, temperature: float = 0.2, base_url: str = "") -> str:
    if not api_key and provider != "OpenAI-compatible":
        raise LLMError("No API key provided. Add it in the sidebar or in the .env file.")
    try:
        if provider == "Anthropic Claude":
            r = requests.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": model,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                    "system": system,
                    "messages": [{"role": "user", "content": prompt}],
                },
                timeout=TIMEOUT,
            )
            if r.status_code != 200:
                raise LLMError(f"Claude API error {r.status_code}: {r.text[:300]}")
            data = r.json()
            return "".join(block.get("text", "") for block in data.get("content", []))

        if provider == "Google Gemini":
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": api_key, "content-type": "application/json"},
                json={
                    "systemInstruction": {"parts": [{"text": system}]},
                    "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
                },
                timeout=TIMEOUT,
            )
            if r.status_code != 200:
                raise LLMError(f"Gemini API error {r.status_code}: {r.text[:300]}")
            data = r.json()
            parts = data["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts)
        if provider == "OpenAI-compatible":
            base = (base_url or PROVIDERS[provider]["default_base"]).rstrip("/")
            r = requests.post(
                f"{base}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "content-type": "application/json"},
                json={
                    "model": model,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                },
                timeout=TIMEOUT,
            )
            if r.status_code != 200:
                raise LLMError(f"API error {r.status_code}: {r.text[:300]}")
            return r.json()["choices"][0]["message"]["content"] or ""
    except requests.RequestException as exc:
        raise LLMError(f"Could not reach the AI service: {exc}") from exc
    except (KeyError, IndexError) as exc:
        raise LLMError("The AI service returned an unexpected response.") from exc

    raise LLMError(f"Unknown provider: {provider}")


def parse_json_reply(text: str) -> dict:
    """Pull a JSON object out of a model reply, tolerating ```json fences."""
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.M)
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end == -1:
        raise LLMError("The AI did not return the analysis in the expected format.")
    try:
        return json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError as exc:
        raise LLMError("The AI's analysis could not be read (invalid JSON).") from exc
