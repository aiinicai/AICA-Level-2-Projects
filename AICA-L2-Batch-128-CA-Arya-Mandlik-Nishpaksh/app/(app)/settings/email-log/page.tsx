import type { Metadata } from "next";
import { Icon } from "@/components/icons";
import { AutoFilter } from "@/components/ui/AutoFilter";
import { EmailLogTable, SendQueuedButton, type EmailRow } from "@/components/settings/EmailLog";
import { guardPage } from "@/lib/guard";
import { createClient } from "@/lib/supabase/server";
import { renderEmail, templateLabel } from "@/lib/rules/email";
import { loadEmails, type EmailFilter } from "@/lib/data/email-log";
import { auditLookups } from "@/lib/data/audit";
import { RANGES } from "@/lib/rules/audit";

export const metadata: Metadata = { title: "Email Log" };

const EXPORT = "/settings/email-log/export";

type Q = EmailFilter;

export default async function EmailLogPage({ searchParams }: { searchParams: Promise<Q> }) {
  await guardPage("/settings/email-log");
  const q = await searchParams;
  const limit = Math.min(1000, Math.max(50, Number(q.limit ?? 50) || 50));
  const supabase = await createClient();
  const [{ rows: data, more }, { data: people }, { data: settings }, { data: templates }, { count: queued }, lk] = await Promise.all([
    loadEmails(q, limit),
    supabase.from("profiles").select("email, full_name"),
    supabase.from("settings").select("key, value").in("key", ["firm", "jobs"]),
    supabase.from("email_log").select("template").order("template").limit(2000),
    supabase.from("email_log").select("id", { count: "exact", head: true }).in("status", ["queued", "sending"]),
    auditLookups(),
  ]);
  const names: Record<string, string> = Object.fromEntries((people ?? []).map((p) => [p.email.toLowerCase(), p.full_name]));
  const cfg = Object.fromEntries((settings ?? []).map((r) => [r.key, r.value])) as Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
  const appUrl = cfg.jobs?.app_url ?? "https://nishpaksh-eight.vercel.app";
  const firm = cfg.firm ?? {};
  const rows: EmailRow[] = data.map((e) => ({
    id: e.id, created_at: e.created_at, sent_at: e.sent_at, to: e.to_addresses, cc: e.cc_addresses ?? [],
    toNames: (e.to_addresses as string[]).map((a) => names[a.toLowerCase()] ?? a), subject: e.subject,
    template: e.template, templateLabel: templateLabel(e.template), related: relatedLabel(e.related_entity, e.related_id),
    status: e.status, error: e.error, delivered_to: e.delivered_to, note: e.delivery_note,
    html: renderEmail({ subject: e.subject, body: e.body_html ?? "", template: e.template, relatedEntity: e.related_entity, relatedId: e.related_id,
      to: e.to_addresses, names, appUrl, firm }),
  }));
  const templateNames = [...new Set((templates ?? []).map((t) => t.template as string))];
  const filters = new URLSearchParams(Object.entries(q).filter(([k, v]) => v && k !== "limit" && v !== "all") as [string, string][]);
  const qs = new URLSearchParams(Object.entries({ ...q, limit: String(limit + 100) }).filter(([, v]) => v) as [string, string][]);

  return (
    <>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
        <div>
          <h2>Email Log</h2>
          <p className="small muted">Every email Nishpaksh sends, from the compliance mailbox{firm.mailbox ? ` (${firm.mailbox})` : ""}. Click a row to see the email.</p>
        </div>
        <div className="actions">
          <SendQueuedButton queued={queued ?? 0} />
          <a className="btn btn-secondary" href={`${EXPORT}?${filters}`} download><Icon name="download" size={16} />Export</a>
        </div>
      </div>
      {!firm.mailbox && (
        <div className="banner info" role="status"><Icon name="alert" size={20} />
          <div><div className="bt">No compliance mailbox yet</div><p>Emails are not sent until the sending mailbox is entered in Settings → General → Firm details.</p></div>
        </div>
      )}
      <section className="card flush">
        <AutoFilter>
          <div className="field">
            <label htmlFor="et">Template</label>
            <select id="et" name="template" className="select" defaultValue={q.template ?? "all"}>
              <option value="all">All templates</option>
              {templateNames.map((t) => <option key={t} value={t}>{templateLabel(t)}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="es">Status</label>
            <select id="es" name="status" className="select" defaultValue={q.status ?? "all"}>
              <option value="all">All</option><option value="sent">Sent</option><option value="failed">Failed</option>
              <option value="queued">Waiting to send</option><option value="not_sent">Not sent (demo address or before Phase 4)</option>
            </select>
          </div>
          <div className="field" style={{ minWidth: 180 }}>
            <label htmlFor="ep">Person</label>
            <select id="ep" name="person" className="select" defaultValue={q.person ?? "all"}>
              <option value="all">Anyone</option>
              {lk.peopleList.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="ed">Date range</label>
            <select id="ed" name="range" className="select" defaultValue={q.range ?? "all"}>
              {RANGES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </div>
          <div className="field" style={{ minWidth: 180 }}>
            <label htmlFor="ec">Client</label>
            <select id="ec" name="client" className="select" defaultValue={q.client ?? "all"}>
              <option value="all">Any client</option>
              {lk.clientList.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </div>
          <div className="field" style={{ minWidth: 180 }}>
            <label htmlFor="eg">Engagement</label>
            <select id="eg" name="engagement" className="select" defaultValue={q.engagement ?? "all"}>
              <option value="all">Any engagement</option>
              {lk.engagementList.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </div>
          <div className="field" style={{ minWidth: 200 }}>
            <label htmlFor="eq">Search</label>
            <input id="eq" name="q" className="input" type="search" placeholder="Subject" defaultValue={q.q} />
          </div>
          <button type="submit" className="sr-only">Apply filters</button>
        </AutoFilter>
        <EmailLogTable rows={rows} from={firm.mailbox || "(compliance mailbox not set)"} />
        <div className="card-f"><span>Newest first · {rows.length} shown</span>{more && <a className="btn btn-secondary btn-sm" href={`?${qs}`}>Load older</a>}</div>
      </section>
    </>
  );
}

function relatedLabel(entity: string | null, id: string | null): { label: string; href: string | null } {
  if (!entity) return { label: "—", href: null };
  switch (entity) {
    case "conflict": return { label: "Conflict", href: id ? `/conflicts/${id}` : null };
    case "engagement": return { label: "Engagement", href: id ? `/engagements/${id}` : null };
    case "client": return { label: "Client / prospect", href: id ? `/prospects/${id}` : null };
    case "declaration_request": return { label: "Declaration request", href: null };
    case "questionnaire_version": return { label: "Questionnaire version", href: id ? `/compliance/questionnaires/${id}` : null };
    case "profile": return { label: "Person", href: "/users" };
    case "quarter": return { label: id ?? "Quarter", href: null };
    default: return { label: entity.replace(/_/g, " "), href: null };
  }
}
