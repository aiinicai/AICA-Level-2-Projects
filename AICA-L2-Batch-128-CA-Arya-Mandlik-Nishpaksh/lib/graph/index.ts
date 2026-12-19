/**
 * Microsoft Graph, app-only (client credentials): the firm's Entra ID users for the
 * joiner/leaver sync (User.Read.All) and email from the compliance mailbox (Mail.Send).
 *
 * Credentials come from server-only environment variables and never reach the browser:
 *   ENTRA_TENANT_ID, ENTRA_CLIENT_ID, ENTRA_CLIENT_SECRET (secret).
 * `fetch` can be swapped in tests, so no test ever calls Microsoft.
 */
import "server-only";

export interface GraphConfig {
  tenantId: string;
  clientId: string;
  clientSecret: string;
  /** Only for the end-to-end tests, which point the app at a stand-in for Microsoft. */
  graphUrl?: string;
  loginUrl?: string;
}

export interface EntraUser {
  id: string;
  displayName: string | null;
  mail: string | null;
  userPrincipalName: string;
  accountEnabled: boolean | null;
  jobTitle: string | null;
  officeLocation: string | null;
  userType?: string | null;
}

export interface OutgoingMail {
  from: string;
  to: string[];
  cc?: string[];
  bcc?: string[];
  subject: string;
  html: string;
}

type Fetch = typeof fetch;

export class GraphError extends Error {
  constructor(message: string, readonly status?: number, readonly code?: string) {
    super(message);
  }
}

/** The Graph settings from the environment, or null with the names that are missing. */
export function graphConfigFromEnv(env: NodeJS.ProcessEnv = process.env): { config: GraphConfig | null; missing: string[] } {
  const names = ["ENTRA_TENANT_ID", "ENTRA_CLIENT_ID", "ENTRA_CLIENT_SECRET"] as const;
  const missing = names.filter((n) => !env[n]?.trim());
  if (missing.length) return { config: null, missing };
  return {
    config: {
      tenantId: env.ENTRA_TENANT_ID!.trim(), clientId: env.ENTRA_CLIENT_ID!.trim(), clientSecret: env.ENTRA_CLIENT_SECRET!.trim(),
      // E2E_GRAPH_URL / E2E_LOGIN_URL: set only by the end-to-end tests (never on Vercel).
      graphUrl: env.E2E_GRAPH_URL?.trim() || undefined, loginUrl: env.E2E_LOGIN_URL?.trim() || undefined,
    },
    missing: [],
  };
}

const GRAPH = "https://graph.microsoft.com/v1.0";

export class GraphClient {
  private token: { value: string; expires: number } | null = null;

  constructor(private readonly config: GraphConfig, private readonly fetchImpl: Fetch = fetch) {}

  /** App-only access token, cached until five minutes before it expires. */
  async accessToken(): Promise<string> {
    if (this.token && this.token.expires > Date.now() + 5 * 60_000) return this.token.value;
    const login = this.config.loginUrl ?? "https://login.microsoftonline.com";
    const res = await this.fetchImpl(`${login}/${encodeURIComponent(this.config.tenantId)}/oauth2/v2.0/token`, {
      method: "POST",
      headers: { "content-type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({
        client_id: this.config.clientId,
        client_secret: this.config.clientSecret,
        scope: "https://graph.microsoft.com/.default",
        grant_type: "client_credentials",
      }),
    });
    const body = (await res.json().catch(() => ({}))) as { access_token?: string; expires_in?: number; error?: string; error_description?: string };
    if (!res.ok || !body.access_token) {
      throw new GraphError(explainTokenError(body.error, body.error_description), res.status, body.error);
    }
    this.token = { value: body.access_token, expires: Date.now() + (body.expires_in ?? 3600) * 1000 };
    return this.token.value;
  }

  private async call(path: string, init: RequestInit = {}): Promise<Response> {
    const token = await this.accessToken();
    const res = await this.fetchImpl(path.startsWith("http") ? path : (this.config.graphUrl ?? GRAPH) + path, {
      ...init,
      headers: { authorization: `Bearer ${token}`, "content-type": "application/json", ...(init.headers ?? {}) },
    });
    if (!res.ok) {
      const body = (await res.json().catch(() => ({}))) as { error?: { code?: string; message?: string } };
      throw new GraphError(explainGraphError(res.status, body.error?.code, body.error?.message), res.status, body.error?.code);
    }
    return res;
  }

  /** Every member (not guest) account in the tenant, enabled or disabled. */
  async listUsers(): Promise<EntraUser[]> {
    const users: EntraUser[] = [];
    let next: string | null =
      "/users?$select=id,displayName,mail,userPrincipalName,accountEnabled,jobTitle,officeLocation,userType&$top=999";
    while (next) {
      const res = await this.call(next);
      const page = (await res.json()) as { value: EntraUser[]; "@odata.nextLink"?: string };
      users.push(...page.value);
      next = page["@odata.nextLink"] ?? null;
    }
    return users.filter((u) => (u.userType ?? "Member") === "Member");
  }

  /** Send one email from `from` (the compliance mailbox). A copy stays in its Sent Items. */
  async sendMail(m: OutgoingMail): Promise<void> {
    const rcpt = (list?: string[]) => (list ?? []).map((address) => ({ emailAddress: { address } }));
    await this.call(`/users/${encodeURIComponent(m.from)}/sendMail`, {
      method: "POST",
      body: JSON.stringify({
        message: {
          subject: m.subject,
          body: { contentType: "HTML", content: m.html },
          toRecipients: rcpt(m.to),
          ccRecipients: rcpt(m.cc),
          bccRecipients: rcpt(m.bcc),
        },
        saveToSentItems: true,
      }),
    });
  }
}

function explainTokenError(code?: string, description?: string): string {
  const d = description ?? "";
  if (/AADSTS7000215|AADSTS7000222/.test(d)) return "Microsoft 365 rejected the client secret (wrong or expired). Enter the current secret in Vercel.";
  if (/AADSTS700016/.test(d)) return "Microsoft 365 does not know this application (client) ID in this tenant.";
  if (/AADSTS90002/.test(d)) return "The tenant ID is not right.";
  return `Microsoft 365 sign-in for the app failed${code ? ` (${code})` : ""}.`;
}

function explainGraphError(status: number, code?: string, message?: string): string {
  if (status === 403 || code === "Authorization_RequestDenied" || code === "ErrorAccessDenied") {
    return "Microsoft 365 refused: the app is missing a permission or admin consent (User.Read.All / Mail.Send).";
  }
  if (status === 404 || code === "MailboxNotEnabledForRESTAPI" || code === "ResourceNotFound" || code === "ErrorInvalidUser") {
    return "Microsoft 365 could not find the sending mailbox. Check the compliance mailbox in Settings.";
  }
  if (status === 429) return "Microsoft 365 asked us to slow down; the email will be retried.";
  return `Microsoft 365 error ${status}${code ? ` ${code}` : ""}${message ? `: ${message.slice(0, 200)}` : ""}`;
}
