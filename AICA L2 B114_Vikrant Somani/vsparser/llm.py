"""Optional LLM fallback. Modes: off | local (Ollama) | cloud (Anthropic API). Only masked text goes in."""
import json
import re

INVOICE_PROMPT = """You extract data from an Indian GST tax invoice. Use ONLY the text provided.
Tokens like [PAN_1], [PARTY_2], [ACCT_1] are masked values: copy them exactly, never guess them.
Return ONE JSON object, no commentary, with these keys (null if absent, dates as YYYY-MM-DD, amounts as numbers):
supplier_name, supplier_gstin, buyer_name, buyer_gstin, invoice_no, invoice_date, place_of_supply (2-digit state code),
taxable_value, cgst, sgst, igst, cess, round_off, total,
lines: [{{desc, hsn, qty, rate, taxable, gst_rate}}]

INVOICE TEXT:
{text}
"""

BANK_PROMPT = """You extract transactions from a bank statement. Use ONLY the text provided.
Masked tokens such as [ACCT_1] must be copied exactly.
Return ONE JSON object: {{"opening": number|null, "closing": number|null,
"txns": [{{"date": "YYYY-MM-DD", "narration": str, "debit": number, "credit": number, "balance": number}}]}}
Exactly one of debit/credit is non-zero per row. Keep rows in the original order.

STATEMENT TEXT:
{text}
"""


class LLMError(Exception):
    pass


class LLM:
    def __init__(self, mode="off", cloud_model="claude-sonnet-5-5", local_model="llama3.1",
                 local_url="http://localhost:11434", api_key=""):
        self.mode, self.cloud_model, self.local_model = mode, cloud_model, local_model
        self.local_url, self.api_key = local_url.rstrip("/"), api_key

    @property
    def enabled(self):
        return self.mode in ("local", "cloud")

    def _call(self, prompt):
        import requests
        if self.mode == "cloud":
            if not self.api_key:
                raise LLMError("No API key set (Settings > LLM)")
            r = requests.post("https://api.anthropic.com/v1/messages", timeout=120,
                              headers={"x-api-key": self.api_key, "anthropic-version": "2023-06-01",
                                       "content-type": "application/json"},
                              json={"model": self.cloud_model, "max_tokens": 4096,
                                    "messages": [{"role": "user", "content": prompt}]})
            if r.status_code != 200:
                raise LLMError(f"Cloud LLM error {r.status_code}: {r.text[:200]}")
            return "".join(b.get("text", "") for b in r.json().get("content", []))
        if self.mode == "local":
            try:
                r = requests.post(f"{self.local_url}/api/generate", timeout=300,
                                  json={"model": self.local_model, "prompt": prompt, "stream": False, "format": "json"})
            except requests.RequestException as e:
                raise LLMError(f"Cannot reach local model server at {self.local_url}: {e}")
            if r.status_code != 200:
                raise LLMError(f"Local LLM error {r.status_code}: {r.text[:200]}")
            return r.json().get("response", "")
        raise LLMError("LLM is switched off")

    @staticmethod
    def parse_json(txt):
        a, b = txt.find("{"), txt.rfind("}")
        if a < 0 or b < 0:
            raise LLMError("LLM did not return JSON")
        try:
            return json.loads(txt[a:b + 1])
        except json.JSONDecodeError as e:
            raise LLMError(f"LLM returned invalid JSON: {e}")

    def extract_invoice(self, masked_text):
        return self.parse_json(self._call(INVOICE_PROMPT.format(text=masked_text[:14000])))

    def extract_bank(self, masked_text):
        return self.parse_json(self._call(BANK_PROMPT.format(text=masked_text[:20000])))
