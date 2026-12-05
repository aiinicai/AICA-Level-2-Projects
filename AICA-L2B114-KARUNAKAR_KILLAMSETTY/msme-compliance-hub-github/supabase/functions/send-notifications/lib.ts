// Pure helpers for send-notifications (runtime-neutral, unit-testable).

export interface NotificationRow {
  id: number;
  user_id: string | null;
  role: string | null;
  channel: "EMAIL" | "TEAMS" | "INAPP";
  subject: string | null;
  body: string | null;
  link: string | null;
  created_at: string;
}
export interface UserRow {
  id: string;
  email: string | null;
  role: string;
  active: boolean;
}

/** Constant-time string comparison (avoid leaking the secret through timing). */
export function safeEqual(a: string, b: string): boolean {
  const ea = new TextEncoder().encode(a);
  const eb = new TextEncoder().encode(b);
  let diff = ea.length ^ eb.length;
  for (let i = 0; i < Math.max(ea.length, eb.length); i++) diff |= (ea[i] ?? 0) ^ (eb[i] ?? 0);
  return diff === 0;
}

/** Authorization: `Bearer <service role key>` or `Bearer <CRON_SECRET>` / `x-cron-secret: <CRON_SECRET>`. */
export function isAuthorizedCaller(headers: Headers, serviceRoleKey?: string, cronSecret?: string): boolean {
  const auth = headers.get("authorization") ?? "";
  const bearer = /^Bearer\s+(.+)$/i.exec(auth.trim())?.[1]?.trim() ?? "";
  const xs = headers.get("x-cron-secret") ?? "";
  if (serviceRoleKey && bearer && safeEqual(bearer, serviceRoleKey)) return true;
  if (cronSecret && ((bearer && safeEqual(bearer, cronSecret)) || (xs && safeEqual(xs, cronSecret)))) return true;
  return false;
}

/** user_id → that user's email (if active); role → all active users with that role. Deduped, lower-cased. */
export function resolveRecipients(n: NotificationRow, byId: Map<string, UserRow>, byRole: Map<string, UserRow[]>): string[] {
  const out = new Set<string>();
  if (n.user_id) {
    const u = byId.get(n.user_id);
    if (u?.active && u.email) out.add(u.email.toLowerCase());
  }
  if (n.role) {
    for (const u of byRole.get(n.role) ?? []) if (u.active && u.email) out.add(u.email.toLowerCase());
  }
  return [...out];
}

export function absoluteLink(link: string | null, baseUrl?: string): string | null {
  if (!link) return null;
  if (/^https?:\/\//i.test(link)) return link;
  if (!baseUrl) return link;
  return baseUrl.replace(/\/$/, "") + (link.startsWith("/") ? link : "/" + link);
}

export function escapeHtml(s: string): string {
  return s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]!));
}

export function emailContent(n: NotificationRow, baseUrl?: string) {
  const subject = (n.subject || "MSME Compliance Hub notification").slice(0, 200);
  const body = n.body ?? "";
  const link = absoluteLink(n.link, baseUrl);
  const text = body + (link ? `\n\nOpen in MSME Compliance Hub: ${link}` : "") +
    "\n\n— MSME Compliance Hub (automated message)";
  const html =
    `<div style="font-family:Segoe UI,Arial,sans-serif;font-size:14px;color:#1f2933">` +
    `<p>${escapeHtml(body).replace(/\n/g, "<br>")}</p>` +
    (link ? `<p><a href="${escapeHtml(link)}">Open in MSME Compliance Hub</a></p>` : "") +
    `<p style="color:#7b8794;font-size:12px">MSME Compliance Hub · automated message</p></div>`;
  return { subject: `[MSME Hub] ${subject}`, text, html };
}

/**
 * Teams payload. Default "adaptive" suits Teams Workflows (Power Automate) webhooks, which replace the retired
 * Office 365 connectors; "messagecard" is the legacy incoming-webhook format.
 */
export function teamsPayload(n: NotificationRow, baseUrl?: string, format: "adaptive" | "messagecard" = "adaptive") {
  const title = n.subject || "MSME Compliance Hub";
  const text = (n.body ?? "").slice(0, 4000);
  const link = absoluteLink(n.link, baseUrl);
  if (format === "messagecard") {
    return {
      "@type": "MessageCard",
      "@context": "https://schema.org/extensions",
      summary: title,
      themeColor: "0B5394",
      title,
      text,
      ...(link ? { potentialAction: [{ "@type": "OpenUri", name: "Open in Hub", targets: [{ os: "default", uri: link }] }] } : {}),
    };
  }
  return {
    type: "message",
    attachments: [{
      contentType: "application/vnd.microsoft.card.adaptive",
      contentUrl: null,
      content: {
        $schema: "http://adaptivecards.io/schemas/adaptive-card.json",
        type: "AdaptiveCard",
        version: "1.4",
        body: [
          { type: "TextBlock", text: title, weight: "Bolder", size: "Medium", wrap: true },
          { type: "TextBlock", text, wrap: true },
          ...(n.role ? [{ type: "TextBlock", text: `For: ${n.role}`, isSubtle: true, spacing: "Small", wrap: true }] : []),
        ],
        ...(link ? { actions: [{ type: "Action.OpenUrl", title: "Open in Hub", url: link }] } : {}),
      },
    }],
  };
}

export function chunk<T>(arr: T[], size: number): T[][] {
  const out: T[][] = [];
  for (let i = 0; i < arr.length; i += size) out.push(arr.slice(i, i + size));
  return out;
}
