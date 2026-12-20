"""Thin wrapper around the Gemini API."""
DEFAULT_MODEL = "gemini-3.8-flash"


def make_llm(api_key: str, model: str = DEFAULT_MODEL):
    """Return callable(prompt, schema) -> JSON text, or None when no key is configured."""
    if not api_key:
        return None
    from google import genai

    client = genai.Client(api_key=api_key)

    def call(prompt: str, schema: dict) -> str:
        interaction = client.interactions.create(
            model=model or DEFAULT_MODEL,
            input=prompt,
            store=False,
            response_format={"type": "text", "mime_type": "application/json", "schema": schema},
            timeout=60,
        )
        return interaction.output_text

    return call
