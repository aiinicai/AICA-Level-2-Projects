"""
One interface for the optional AI step. The rest of the app never talks to a
model directly: it calls `ask_json()` with already-masked text.

Providers
  * off     - no AI; AI checks are reported as "Not checked"
  * gemini  - Google Gemini API, user's own key (never stored)
  * ollama  - local model via Ollama at http://localhost:11434 (fully offline)
  * cached  - saved responses for the demo cases, so the demo works with no key
Every call is screened by core.leak_guard first and recorded in a log that the
user can inspect and export.
"""
from __future__ import annotations

import json
import re
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from .leak_guard import redact_preview, scan

DEFAULT_GEMINI_MODEL = "auto"        # pick the newest Flash model this key can use
_PREFERRED = ("flash",)
_AVOID = ("lite", "image", "tts", "live", "audio", "embedding", "thinking", "exp")
CACHE_DIR = Path(__file__).resolve().parent.parent / "demo" / "ai_cache"


class LeakBlocked(Exception):
    def __init__(self, findings):
        self.findings = findings
        super().__init__("Outgoing text still contains identifiers: " +
                         ", ".join(f"{f['type']} ({redact_preview(f['value'])})" for f in findings[:6]))


@dataclass
class AIConfig:
    provider: str = "off"                # off | gemini | ollama | cached
    api_key: str = ""
    model: str = ""
    ollama_url: str = "http://localhost:11434"
    cache_key: str = ""                   # demo case id for cached responses
    extra_names: list = field(default_factory=list)   # user-listed names to mask (directors, guarantors ...)
    log: list = field(default_factory=list)

    @property
    def enabled(self) -> bool:
        return self.provider != "off"

    @property
    def label(self) -> str:
        return {"gemini": f"Gemini ({self.model if self.model not in ('', 'auto') else 'latest Flash'})",
                "ollama": f"Ollama ({self.model or 'local model'})",
                "cached": "Demo (saved AI response)", "off": "Off"}[self.provider]


def ask_json(cfg: AIConfig, task: str, system: str, masked_text: str, schema_hint: str,
             protected_names: list[str] | None = None) -> dict:
    """Send masked text with an instruction; return parsed JSON. Raises LeakBlocked."""
    leaks = scan(masked_text, protected_names)
    if leaks:
        cfg.log.append({"task": task, "provider": cfg.label, "status": "BLOCKED by leak guard",
                        "sent": "", "received": "",
                        "blocked": [f"{f['type']}: {redact_preview(f['value'])}" for f in leaks]})
        raise LeakBlocked(leaks)

    prompt = (f"{system}\n\nReturn ONLY valid JSON matching this shape:\n{schema_hint}\n\n"
              f"--- DOCUMENT TEXT (identifiers replaced by tokens such as COMPANY_1, LENDER_1, AMT_1) ---\n"
              f"{masked_text}\n--- END ---")
    t0 = time.time()
    try:
        if cfg.provider == "gemini":
            raw = _gemini(cfg, prompt)
        elif cfg.provider == "ollama":
            raw = _ollama(cfg, prompt)
        elif cfg.provider == "cached":
            raw = _cached(cfg, task)
        else:
            raise RuntimeError("AI is switched off")
        data = _parse_json(raw)
    except Exception as e:
        cfg.log.append({"task": task, "provider": cfg.label, "status": f"FAILED: {str(e)[:300]}",
                        "seconds": round(time.time() - t0, 1), "sent": prompt, "received": ""})
        raise
    cfg.log.append({"task": task, "provider": cfg.label, "status": "OK",
                    "seconds": round(time.time() - t0, 1), "sent": prompt, "received": raw})
    return data


def available_gemini_models(client, include_lite: bool = False) -> list[str]:
    """Flash models this key can call, newest first (e.g. gemini-3.8-flash, gemini-3.5-flash ...).
    With include_lite, Flash-Lite models are appended as a last resort (usually less congested)."""
    names, lite = [], []
    for m in client.models.list():
        name = (getattr(m, "name", "") or "").replace("models/", "")
        actions = getattr(m, "supported_actions", None) or getattr(m, "supported_generation_methods", None) or []
        if actions and "generateContent" not in actions:
            continue
        low = name.lower()
        if any(p in low for p in _PREFERRED) and not any(a in low for a in _AVOID):
            names.append(name)
        elif include_lite and "flash-lite" in low and not any(a in low for a in _AVOID if a != "lite"):
            lite.append(name)

    def version(n):
        m = re.search(r"gemini-(\d+(?:\.\d+)?)", n)
        return (float(m.group(1)) if m else 0.0, "preview" not in n, "latest" not in n, -len(n))
    return sorted(set(names), key=version, reverse=True) + sorted(set(lite), key=version, reverse=True)[:2]


_RESOLVED_MODEL: dict[str, str] = {}      # api-key fingerprint -> model that worked (this session)


def _gen_config(types, level: str | None):
    """Fact extraction needs little reasoning; a low thinking level cuts response time sharply."""
    base = dict(temperature=0, response_mime_type="application/json")
    if level:
        try:
            return types.GenerateContentConfig(**base, thinking_config=types.ThinkingConfig(thinking_level=level))
        except Exception:
            budget = {"minimal": 0, "low": 512}.get(level, 512)
            try:
                return types.GenerateContentConfig(**base, thinking_config=types.ThinkingConfig(thinking_budget=budget))
            except Exception:
                pass
    return types.GenerateContentConfig(**base)


def _gemini(cfg: AIConfig, prompt: str) -> str:
    if not cfg.api_key:
        raise RuntimeError("Enter your Gemini API key in the sidebar.")
    from google import genai
    from google.genai import types
    try:
        client = genai.Client(api_key=cfg.api_key, http_options=types.HttpOptions(timeout=240_000))
    except Exception:
        client = genai.Client(api_key=cfg.api_key)
    fp = cfg.api_key[-6:]
    wanted = (cfg.model or "").strip()
    candidates = [] if wanted in ("", "auto") else [wanted]
    if not candidates and fp in _RESOLVED_MODEL:
        candidates = [_RESOLVED_MODEL[fp]]
    else:
        try:
            candidates += [m for m in available_gemini_models(client, include_lite=True) if m not in candidates][:6]
        except Exception:
            pass                          # listing failed: try the named model only
    if not candidates:
        raise RuntimeError("No Gemini Flash model is available for this API key.")
    last = None
    for m in candidates:
        for attempt in range(3):                       # busy model: wait and retry before moving on
            try:
                resp = None
                for level in ("minimal", "low", None):
                    try:
                        resp = client.models.generate_content(model=m, contents=prompt, config=_gen_config(types, level))
                        break
                    except Exception as e:    # this model does not accept that thinking level -> try the next
                        if "thinking" not in str(e).lower() or level is None:
                            raise
                cfg.model = m
                if wanted in ("", "auto"):
                    _RESOLVED_MODEL[fp] = m
                return resp.text or ""
            except Exception as e:
                last = e
                msg = str(e).lower()
                busy = any(x in msg for x in ("503", "unavailable", "overloaded", "high demand", "429",
                                              "resource_exhausted", "deadline", "timeout"))
                if busy and attempt < 2:
                    time.sleep(4 * (attempt + 1))
                    continue
                break
        msg = str(last).lower()
        if not any(x in msg for x in ("404", "not found", "no longer available", "not supported", "503",
                                       "unavailable", "high demand", "overloaded", "429", "resource_exhausted")):
            break                                     # e.g. invalid key: no point trying other models
        if wanted in ("", "auto") and fp in _RESOLVED_MODEL and _RESOLVED_MODEL[fp] == m:
            try:                                      # cached model busy: consider the others too
                candidates += [x for x in available_gemini_models(client) if x not in candidates][:3]
            except Exception:
                pass
    hint = ""
    if any(x in str(last).lower() for x in ("503", "unavailable", "high demand", "overloaded")):
        hint = " Google's Gemini service is busy right now; try again in a few minutes. Rule-based checks are unaffected."
    elif any(x in str(last).lower() for x in ("429", "resource_exhausted")):
        hint = " The free-tier request limit was reached; wait a minute and try again."
    raise RuntimeError(f"Gemini call failed: {str(last)[:160]}.{hint}")


def _ollama(cfg: AIConfig, prompt: str) -> str:
    body = json.dumps({"model": cfg.model or "qwen2.5:3b", "prompt": prompt, "stream": False,
                       "format": "json", "options": {"temperature": 0}}).encode()
    req = urllib.request.Request(cfg.ollama_url.rstrip("/") + "/api/generate", data=body,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.loads(r.read().decode())["response"]
    except Exception as e:
        raise RuntimeError(f"Could not reach Ollama at {cfg.ollama_url}. Is it running? ({e})")


def _cached(cfg: AIConfig, task: str) -> str:
    p = CACHE_DIR / f"{cfg.cache_key}__{task}.json"
    if not p.exists():
        raise RuntimeError(f"No saved demo response for {task}.")
    return p.read_text(encoding="utf-8")


def save_cache(cache_key: str, task: str, raw: str):
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    (CACHE_DIR / f"{cache_key}__{task}.json").write_text(raw, encoding="utf-8")


def _parse_json(raw: str) -> dict:
    raw = (raw or "").strip()
    raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.M).strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", raw, re.S)
        if m:
            return json.loads(m.group(0))
        raise RuntimeError("The AI did not return valid JSON.")
