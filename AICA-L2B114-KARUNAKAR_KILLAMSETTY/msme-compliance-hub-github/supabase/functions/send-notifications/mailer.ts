// deno-lint-ignore-file no-explicit-any
// Mail providers selected by env MAIL_PROVIDER = smtp | resend | graph.
// NOTE: Supabase Edge Functions block outbound ports 25 and 587. SMTP therefore needs an
// implicit-TLS relay on 465 (or 2525). For Office 365 (smtp.office365.com only offers 587),
// use MAIL_PROVIDER=graph (Microsoft Graph sendMail over HTTPS) or resend.

export interface MailMessage {
  to: string[];
  subject: string;
  text: string;
  html: string;
}
export interface Mailer {
  name: string;
  send(msg: MailMessage): Promise<void>;
}

type Env = (k: string) => string | undefined;

function need(env: Env, k: string): string {
  const v = env(k);
  if (!v) throw new Error(`Missing env ${k}`);
  return v;
}

export function createResendMailer(env: Env, fetchFn: typeof fetch = fetch): Mailer {
  const key = need(env, "RESEND_API_KEY");
  const from = need(env, "MAIL_FROM");
  return {
    name: "resend",
    async send(m) {
      const res = await fetchFn("https://api.resend.com/emails", {
        method: "POST",
        headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
        body: JSON.stringify({ from, to: m.to, subject: m.subject, text: m.text, html: m.html }),
        signal: AbortSignal.timeout(20_000),
      });
      if (!res.ok) throw new Error(`Resend HTTP ${res.status}: ${(await res.text()).slice(0, 200)}`);
    },
  };
}

export function createGraphMailer(env: Env, fetchFn: typeof fetch = fetch): Mailer {
  const tenant = need(env, "GRAPH_TENANT_ID");
  const clientId = need(env, "GRAPH_CLIENT_ID");
  const secret = need(env, "GRAPH_CLIENT_SECRET");
  const from = need(env, "MAIL_FROM").replace(/^.*<([^>]+)>.*$/, "$1");
  let token: { value: string; exp: number } | null = null;
  async function getToken(): Promise<string> {
    if (token && token.exp > Date.now() + 60_000) return token.value;
    const res = await fetchFn(`https://login.microsoftonline.com/${encodeURIComponent(tenant)}/oauth2/v2.0/token`, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({
        client_id: clientId,
        client_secret: secret,
        scope: "https://graph.microsoft.com/.default",
        grant_type: "client_credentials",
      }),
    });
    if (!res.ok) throw new Error(`Graph token HTTP ${res.status}`);
    const j = await res.json();
    token = { value: j.access_token, exp: Date.now() + (j.expires_in ?? 3600) * 1000 };
    return token.value;
  }
  return {
    name: "graph",
    async send(m) {
      const res = await fetchFn(`https://graph.microsoft.com/v1.0/users/${encodeURIComponent(from)}/sendMail`, {
        method: "POST",
        headers: { Authorization: `Bearer ${await getToken()}`, "Content-Type": "application/json" },
        body: JSON.stringify({
          message: {
            subject: m.subject,
            body: { contentType: "HTML", content: m.html },
            toRecipients: m.to.map((address) => ({ emailAddress: { address } })),
          },
          saveToSentItems: false,
        }),
        signal: AbortSignal.timeout(20_000),
      });
      if (res.status !== 202 && !res.ok) throw new Error(`Graph sendMail HTTP ${res.status}: ${(await res.text()).slice(0, 200)}`);
    },
  };
}

export async function createSmtpMailer(env: Env): Promise<Mailer> {
  const host = need(env, "SMTP_HOST");
  const port = parseInt(env("SMTP_PORT") ?? "465", 10);
  const secure = (env("SMTP_SECURE") ?? (port === 465 ? "true" : "false")).toLowerCase() === "true";
  const from = need(env, "MAIL_FROM");
  const nodemailer: any = (await import("npm:nodemailer@6.9.16")).default;
  const transport = nodemailer.createTransport({
    host,
    port,
    secure,
    auth: env("SMTP_USER") ? { user: env("SMTP_USER"), pass: env("SMTP_PASS") } : undefined,
    connectionTimeout: 15_000,
    socketTimeout: 20_000,
  });
  return {
    name: "smtp",
    async send(m) {
      await transport.sendMail({ from, to: m.to.join(", "), subject: m.subject, text: m.text, html: m.html });
    },
  };
}

export async function createMailer(env: Env): Promise<Mailer> {
  const p = (env("MAIL_PROVIDER") ?? "smtp").toLowerCase();
  if (p === "resend") return createResendMailer(env);
  if (p === "graph") return createGraphMailer(env);
  if (p === "smtp") return await createSmtpMailer(env);
  throw new Error(`Unknown MAIL_PROVIDER ${p} (use smtp | resend | graph)`);
}
