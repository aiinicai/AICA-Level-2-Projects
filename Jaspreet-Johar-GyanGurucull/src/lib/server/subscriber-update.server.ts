export const UPDATE_ATTACHMENT_VALIDITY_SECONDS = 2 * 60 * 60;
const SUBSCRIBER_PAGE_SIZE = 1000;
const UPDATE_WEBHOOK_URL = "https://jaspreetai.app.n8n.cloud/webhook/gyan-gurucull-send-update";

type UpdateInput = {
  subject: string;
  message: string;
  attachmentPath?: string;
  attachmentName?: string;
};

export async function processSubscriberUpdate(input: UpdateInput, dependencies: {
  webhookKey: string | undefined;
  loadSubscriberPage: (from: number, to: number) => Promise<{ email: string }[]>;
  signAttachment: (path: string, expiresIn: number) => Promise<string>;
  request?: typeof fetch;
}) {
  if (!dependencies.webhookKey) throw new Error("Update could not be sent: the n8n key is not configured.");
  const recipients: string[] = [];
  for (let from = 0; ; from += SUBSCRIBER_PAGE_SIZE) {
    const page = await dependencies.loadSubscriberPage(from, from + SUBSCRIBER_PAGE_SIZE - 1);
    recipients.push(...page.map(({ email }) => email));
    if (page.length < SUBSCRIBER_PAGE_SIZE) break;
  }
  const attachmentUrl = input.attachmentPath
    ? await dependencies.signAttachment(input.attachmentPath, UPDATE_ATTACHMENT_VALIDITY_SECONDS)
    : "";
  let response: Response;
  try {
    response = await (dependencies.request ?? fetch)(UPDATE_WEBHOOK_URL, {
      method: "POST",
      redirect: "manual",
      signal: AbortSignal.timeout(30_000),
      headers: { "Content-Type": "application/json", "X-GG-Key": dependencies.webhookKey },
      body: JSON.stringify({
        subject: input.subject,
        message: input.message,
        recipients,
        attachment_url: attachmentUrl,
        attachment_name: input.attachmentPath ? input.attachmentName || "attachment" : "",
      }),
    });
  } catch {
    const error = "Update could not be sent to n8n. No HTTP response was received; please try again.";
    console.error(error);
    return { success: false, error, status: null, responseText: "" } as const;
  }
  if (!response.ok) {
    let responseText: string;
    try {
      responseText = await response.text();
    } catch {
      responseText = "Response text could not be read";
    }
    // An external service may echo request credentials; never return or log them.
    for (const secret of new Set([dependencies.webhookKey, encodeURIComponent(dependencies.webhookKey), JSON.stringify(dependencies.webhookKey).slice(1, -1)])) {
      responseText = responseText.split(secret).join("[REDACTED]");
    }
    const error = `n8n said ${response.status}: ${responseText}`;
    console.error(error);
    return { success: false, error, status: response.status, responseText } as const;
  }
  return { success: true, total: recipients.length } as const;
}