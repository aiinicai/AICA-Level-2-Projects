export const MCQ_PURCHASE_URL = "https://jaspreetai.app.n8n.cloud/webhook/gyan-gurucull-mcq-purchase";
export const MCQ_RESULT_URL = "https://jaspreetai.app.n8n.cloud/webhook/gyan-gurucull-mcq-result";

export async function sendMcqWebhook(url: string, payload: unknown, webhookKey: string | undefined, request: typeof fetch = fetch) {
  if (!webhookKey) { console.error("MCQ n8n notification: shared key is not configured"); return false; }
  try {
    const response = await request(url, { method: "POST", headers: { "Content-Type": "application/json", "X-GG-Key": webhookKey }, body: JSON.stringify(payload), signal: AbortSignal.timeout(30_000), redirect: "manual" });
    if (!response.ok) {
      const body = (await response.text()).split(webhookKey).join("[REDACTED]");
      console.error(`MCQ n8n said ${response.status}: ${body}`);
      return false;
    }
    return true;
  } catch { console.error("MCQ n8n notification failed without an HTTP response"); return false; }
}
