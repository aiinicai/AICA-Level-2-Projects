/* CompliDesk AI - offline AI (optional).
   Talks only to a model running on this device (LM Studio / Ollama on localhost).
   Identifiers are masked before the prompt leaves the page and restored in the reply.
   With no local model, every feature works from the built-in templates. */
(function (CD) {
  "use strict";
  const AI = (CD.AI = {});
  const LOCAL = ["localhost", "127.0.0.1", "[::1]", "::1"];
  const PATTERNS = [
    ["CIN", /\b[LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}\b/g],
    ["PAN", /\b[A-Z]{5}\d{4}[A-Z]\b/g],
    ["EMAIL", /\b[\w.+-]+@[\w-]+\.[\w.]+\b/g],
    ["AADHAAR", /\b\d{4}\s?\d{4}\s?\d{4}\b/g],
    ["MOBILE", /(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)/g],
    ["DIN", /\bDIN[:\s]*\d{8}\b/gi],
  ];
  AI.mask = function (text) {
    const key = {};
    const seen = {};
    let out = String(text);
    PATTERNS.forEach(([label, rx]) => {
      let n = 0;
      out = out.replace(rx, (v) => {
        if (seen[v]) return seen[v];
        const tok = "[" + label + "_" + ++n + "]";
        seen[v] = tok; key[tok] = v;
        return tok;
      });
    });
    return [out, key];
  };
  AI.unmask = (text, key) => Object.keys(key).reduce((t, k) => t.split(k).join(key[k]), String(text));
  AI.isLocal = function (url) {
    try { return LOCAL.includes(new URL(url).hostname.toLowerCase()); } catch (e) { return false; }
  };
  AI.available = async function (url) {
    if (!AI.isLocal(url)) return false;
    try {
      const base = url.split("/v1/")[0];
      const c = new AbortController();
      setTimeout(() => c.abort(), 2500);
      const r = await fetch(base + "/v1/models", { signal: c.signal });
      return r.ok;
    } catch (e) { return false; }
  };
  AI.PROMPT_POLISH = "You are a company-secretarial drafting assistant in a Chartered Accountant's office in India. Improve the language of the draft corporate document so it reads as a clean, formal Indian corporate document. STRICT RULES: 1. Do not change any date, number, name, amount, section number, form number or resolution type. 2. Do not add any resolution, agenda item, legal provision or fact that is not in the draft. 3. Keep every placeholder token exactly as it is, e.g. [CIN_1], [PAN_1], [MOBILE_1]. 4. Keep the line structure and markup prefixes ('# ', '## ', '^ ', '| '). Use Indian English. 5. If something looks legally wrong, do not fix it silently; add one line at the end starting with 'REVIEW NOTE:'. 6. Output only the document text.";
  AI.polish = async function (settings, text) {
    const url = settings.llmUrl;
    if (!AI.isLocal(url)) throw new Error("Blocked: AI address must be on this device (localhost). Client data is never sent to the internet.");
    const [masked, key] = AI.mask(text);
    const r = await fetch(url, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model: settings.llmModel || "local-model", temperature: 0.2, messages: [{ role: "system", content: AI.PROMPT_POLISH }, { role: "user", content: masked }] }),
    });
    if (!r.ok) throw new Error("Local model returned " + r.status);
    const j = await r.json();
    return AI.unmask(j.choices[0].message.content.trim(), key);
  };
})((globalThis.CD = globalThis.CD || {}));
