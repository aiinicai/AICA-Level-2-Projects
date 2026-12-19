/**
 * Audit Log viewer (S27, R34). The database records every change as the table, the action
 * (insert / update / delete) and the row before and after. These helpers turn an entry into
 * plain words: what happened, which record, and what changed.
 */
import { CONFLICT_CHIP, type ConflictStatus } from "@/lib/rules/conflicts";
import { ROLE_LABEL } from "@/lib/rules/engagements";
import { REPORTS, type ReportKey } from "@/lib/rules/reports";

export interface AuditEntry {
  id: number; at: string; actor_id: string | null; action: string; entity: string; entity_id: string | null;
  before: Record<string, unknown> | null; after: Record<string, unknown> | null; chain_no?: number | null; row_hash?: string | null;
}

export interface AuditLookups {
  people: Map<string, string>;
  clients: Map<string, string>;
  engagements: Map<string, string>;
}

export interface AuditView {
  action: string;
  record: { label: string; href: string | null };
  before: string | null;
  after: string | null;
}

/** Record types, as offered in the "Record type" filter. */
export const ENTITY_LABEL: Record<string, string> = {
  profiles: "Person",
  clients: "Client or prospect",
  client_groups: "Client group",
  client_isins: "Client ISIN",
  engagement_types: "Engagement type",
  engagements: "Engagement",
  engagement_members: "Engagement team",
  declaration_requests: "Declaration request",
  declarations: "Declaration",
  declaration_answers: "Declaration answer",
  conflicts: "Conflict",
  conflict_events: "Conflict decision",
  overrides: "Override",
  holdings: "Holding",
  holdings_snapshots: "Holdings confirmation",
  isin_master: "ISIN master",
  questionnaires: "Questionnaire",
  questionnaire_versions: "Questionnaire version",
  questions: "Question",
  settings: "Setting",
  report_exports: "Report export",
};

export const ACTION_FILTER: Record<string, string> = { insert: "Created", update: "Changed", delete: "Removed" };

const KIND: Record<string, string> = { annual: "Annual", new_joiner: "New joiner", engagement: "Engagement", prospect: "Prospect", change: "Update" };
const EVENT: Record<string, string> = {
  opened: "Conflict detected", notified: "Reviewer notified", clarification_requested: "Clarification requested",
  resubmitted: "Clarification given", recommendation: "Recommendation added", safeguard_approved: "Approved with safeguards",
  disqualified: "Disqualified", divestment_submitted: "Divestment evidence submitted", divested: "Resolved – divested",
  recheck: "Re-check required", override: "Override recorded",
};
const OVERRIDE: Record<string, string> = { access_block: "Access unblocked", team_picker: "Team picker override", prohibited_nas: "Prohibited service override" };

/** Columns that change on every save and say nothing to a reader. */
const NOISE = new Set(["updated_at", "created_at", "search", "body_html", "row_hash", "prev_hash", "chain_no"]);

export const humanize = (v: unknown): string => {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "boolean") return v ? "Yes" : "No";
  if (Array.isArray(v)) return v.length ? v.map(humanize).join(", ") : "—";
  if (typeof v === "object") return JSON.stringify(v);
  const s = String(v);
  if (/^\d{4}-\d{2}-\d{2}T/.test(s)) return s.slice(0, 10);
  if (CONFLICT_CHIP[s as ConflictStatus]) return CONFLICT_CHIP[s as ConflictStatus].label;
  if (/^[a-z]+(_[a-z]+)+$/.test(s) || /^[a-z]+$/.test(s)) {
    const t = s.replace(/_/g, " ");
    return t[0].toUpperCase() + t.slice(1);
  }
  return s;
};

/** The fields that differ between before and after (update entries). */
export function changedFields(before: Record<string, unknown> | null, after: Record<string, unknown> | null): string[] {
  if (!before || !after) return [];
  return [...new Set([...Object.keys(before), ...Object.keys(after)])]
    .filter((k) => !NOISE.has(k) && JSON.stringify(before[k] ?? null) !== JSON.stringify(after[k] ?? null));
}

const str = (o: Record<string, unknown> | null, k: string) => (o && o[k] !== null && o[k] !== undefined ? String(o[k]) : null);

/** One entry in plain words. */
export function describeAudit(e: AuditEntry, l: AuditLookups): AuditView {
  const row = e.after ?? e.before ?? {};
  const get = (k: string) => str(row, k);
  const person = (id: string | null) => (id ? l.people.get(id) ?? "Someone" : null);
  const eng = (id: string | null) => (id ? l.engagements.get(id) ?? "Engagement" : null);
  const client = (id: string | null) => (id ? l.clients.get(id) ?? "Client" : null);
  const changed = changedFields(e.before, e.after);
  const diff = (k: string) => ({ before: humanize(e.before?.[k]), after: humanize(e.after?.[k]) });
  const generic = (): { before: string | null; after: string | null } => {
    if (e.action === "insert") return { before: null, after: "Created" };
    if (e.action === "delete") return { before: "Existed", after: "Removed" };
    if (!changed.length) return { before: null, after: "No visible change" };
    const k = changed.includes("status") ? "status" : changed[0];
    const label = k.replace(/_/g, " ");
    const d = diff(k);
    return { before: d.before, after: `${changed.length > 1 ? `${label}: ` : ""}${d.after}${changed.length > 1 ? ` (+${changed.length - 1} more)` : ""}` };
  };
  const verb = e.action === "insert" ? "added" : e.action === "delete" ? "removed" : "changed";
  const out = (action: string, label: string, href: string | null, ba = generic()): AuditView => ({ action, record: { label, href }, ...ba });

  switch (e.entity) {
    case "profiles": {
      const name = get("full_name") ?? "Person";
      if (e.action === "insert") return out(e.actor_id ? "Person added" : "Person added by Microsoft 365 sync", name, "/users",
        { before: null, after: [humanize(get("firm_role")), get("designation")].filter(Boolean).join(" · ") });
      if (e.action === "update" && changed.includes("status")) return out(get("status") === "left" ? "Person marked as left" : "Person status changed", name, "/users", diff("status"));
      if (e.action === "update" && changed.includes("firm_role")) return out("Role changed", name, "/users", diff("firm_role"));
      return out(`Person ${verb}`, name, "/users");
    }
    case "clients": {
      const name = get("name") ?? "Client";
      const href = e.entity_id ? (get("status") === "prospect" ? `/prospects/${e.entity_id}` : `/clients/${e.entity_id}`) : null;
      if (e.action === "insert") return out(get("status") === "prospect" ? "Prospect added" : "Client added", name, href, { before: null, after: humanize(get("status")) });
      if (changed.includes("status")) return out(e.before?.status === "prospect" && get("status") === "active" ? "Prospect converted to client" : "Client status changed", name, href, diff("status"));
      return out(`Client ${verb}`, name, href);
    }
    case "client_isins": return out(`ISIN ${e.action === "insert" ? "linked to" : e.action === "delete" ? "unlinked from" : "changed for"} client`, `${client(get("client_id")) ?? "Client"} · ${get("isin") ?? ""}`, get("client_id") ? `/clients/${get("client_id")}` : null);
    case "client_groups": return out(`Client group ${verb}`, get("name") ?? "Client group", null);
    case "engagement_types": return out(`Engagement type ${verb}`, get("name") ?? "Engagement type", "/settings/general");
    case "engagements": {
      const label = `${get("code") ?? "Engagement"}${get("client_id") ? ` · ${client(get("client_id"))}` : ""}`;
      const href = e.entity_id ? `/engagements/${e.entity_id}` : null;
      if (e.action === "insert") return out("Engagement created", label, href, { before: null, after: humanize(get("status")) });
      if (changed.includes("status")) return out(get("status") === "active" ? "Engagement activated" : "Engagement status changed", label, href, diff("status"));
      return out(`Engagement ${verb}`, label, href);
    }
    case "engagement_members": {
      const label = `${eng(get("engagement_id"))} · ${person(get("user_id"))}`;
      const href = get("engagement_id") ? `/engagements/${get("engagement_id")}` : null;
      if (e.action === "insert") return out("Added to engagement team", label, href, { before: null, after: ROLE_LABEL[get("engagement_role") ?? ""] ?? humanize(get("engagement_role")) });
      if (changed.includes("removed_on") && e.after?.removed_on) return out("Removed from engagement team", label, href, { before: ROLE_LABEL[get("engagement_role") ?? ""] ?? null, after: "Removed" });
      return out("Engagement team changed", label, href);
    }
    case "declaration_requests": {
      const what = get("kind") === "engagement" && get("engagement_id") ? `${eng(get("engagement_id"))} · ${person(get("user_id"))}`
        : `${KIND[get("kind") ?? ""] ?? "Declaration"} · ${person(get("user_id"))}`;
      if (e.action === "insert") return out(`${KIND[get("kind") ?? ""] ?? ""} declaration requested`.trim(), what, null, { before: null, after: `Due ${get("due_on") ?? ""}` });
      if (e.action === "delete") return out("Declaration request withdrawn", what, null);
      if (changed.includes("status")) return out(get("status") === "submitted" ? "Declaration request completed" : get("status") === "cancelled" ? "Declaration request cancelled" : "Declaration request reopened", what, null, diff("status"));
      if (changed.includes("last_reminded_on") || changed.includes("escalation_level")) return out("Reminder sent", what, null, { before: null, after: `Reminder ${get("escalation_level") && get("escalation_level") !== "0" ? `· escalation level ${get("escalation_level")}` : "sent"}` });
      if (changed.includes("due_on")) return out("Due date changed", what, null, diff("due_on"));
      return out("Declaration request changed", what, null);
    }
    case "declarations": {
      const label = `${get("certificate_id") ?? "Declaration"}${get("user_id") ? ` · ${person(get("user_id"))}` : ""}`;
      const href = e.entity_id ? `/declarations/${e.entity_id}` : null;
      if (e.action === "insert") return out("Declaration submitted", label, href, { before: "Pending", after: e.after?.has_conflict ? "Conflict" : "Submitted" });
      if (changed.includes("certificate_id")) return out("Certificate ID assigned", label, href, diff("certificate_id"));
      return out("Declaration record updated", label, href);
    }
    case "declaration_answers": {
      const q = get("question_text_snapshot") ?? "Answer";
      return out(`Answer ${e.action === "insert" ? "recorded" : verb}`, q.length > 60 ? `${q.slice(0, 57)}…` : q,
        get("declaration_id") ? `/declarations/${get("declaration_id")}` : null, { before: null, after: humanize(row.answer) });
    }
    case "conflicts": {
      const label = `Conflict · ${person(get("user_id"))}${get("client_id") ? ` · ${client(get("client_id"))}` : ""}`;
      const href = e.entity_id ? `/conflicts/${e.entity_id}` : null;
      if (e.action === "insert") return out("Conflict created; access blocked", label, href, { before: "Cleared", after: humanize(get("status")) });
      if (changed.includes("status")) return out("Conflict status changed", label, href, diff("status"));
      return out("Conflict changed", label, href);
    }
    case "conflict_events": return out(EVENT[get("action") ?? ""] ?? "Conflict updated", "Conflict", get("conflict_id") ? `/conflicts/${get("conflict_id")}` : null,
      { before: null, after: EVENT[get("action") ?? ""] ?? humanize(get("action")) });
    case "overrides": return out(OVERRIDE[get("kind") ?? ""] ?? "Override recorded", `${person(get("user_id")) ?? "Override"}${get("engagement_id") ? ` · ${eng(get("engagement_id"))}` : ""}`, "/overrides",
      { before: null, after: get("reason") });
    case "holdings": {
      const label = `Holdings · ${person(get("user_id"))}`;
      const what = `${get("company_name") ?? get("isin") ?? ""} · ${get("quantity") ?? ""}`;
      if (e.action === "insert") return out("Holding added", label, null, { before: null, after: what });
      if (e.action === "delete") return out("Holding removed", label, null, { before: what, after: "Removed" });
      if (changed.includes("status")) return out(get("status") === "divested" ? "Holding divested" : "Holding changed", label, null, diff("status"));
      return out("Holding changed", label, null);
    }
    case "holdings_snapshots": return out("Holdings confirmed", `Holdings · ${person(get("user_id"))}`, null, { before: null, after: "Snapshot saved" });
    case "isin_master": return out("ISIN master loaded", "NSE ISIN list", "/settings/integrations", { before: get("nse_rows_before") ? `${get("nse_rows_before")} ISINs` : null, after: get("nse_rows_after") ? `${get("nse_rows_after")} ISINs` : "Loaded" });
    case "questionnaires": return out(`Questionnaire ${verb}`, get("title") ?? "Questionnaire", "/compliance/questionnaires");
    case "questionnaire_versions": {
      const label = `Questionnaire v${get("version_no") ?? "?"}`;
      const href = e.entity_id ? `/compliance/questionnaires/${e.entity_id}` : null;
      if (e.action === "insert") return out(get("status") === "draft" ? "Questionnaire draft started" : "Questionnaire version added", label, href, { before: null, after: humanize(get("status")) });
      if (e.action === "delete") return out("Questionnaire draft discarded", label, href, { before: "Draft", after: "Removed" });
      if (changed.includes("status")) {
        const from = String(e.before?.status ?? ""), to = String(get("status") ?? "");
        const a = to === "pending_approval" ? "Questionnaire submitted for approval" : to === "published" ? "Questionnaire approved and published"
          : to === "retired" ? "Questionnaire version retired" : from === "pending_approval" && to === "draft" ? "Questionnaire sent back" : "Questionnaire status changed";
        return out(a, label, href, diff("status"));
      }
      return out("Questionnaire draft saved", label, href);
    }
    case "questions": return out(`Question ${verb}`, `Question ${get("code") ?? ""}`.trim(), get("version_id") ? `/compliance/questionnaires/${get("version_id")}` : null);
    case "settings": return out(`Setting ${e.action === "insert" ? "created" : verb}`, humanize(get("key") ?? e.entity_id ?? "setting"), "/settings/general",
      e.action === "update" ? { before: "Previous value", after: "New value" } : generic());
    case "report_exports": {
      const r = REPORTS[get("report") as ReportKey];
      return out("Report exported", r?.title ?? "Report", null, { before: null, after: get("summary") });
    }
    default: return out(`${ENTITY_LABEL[e.entity] ?? humanize(e.entity)} ${verb}`, ENTITY_LABEL[e.entity] ?? humanize(e.entity), null);
  }
}

export interface AuditFilter { actor?: string; action?: string; entity?: string; range?: string; person?: string; client?: string; engagement?: string; limit?: string }

export const RANGES: [string, string][] = [["7", "Last 7 days"], ["30", "Last 30 days"], ["90", "Last 90 days"], ["365", "Last 12 months"], ["all", "All time"]];

/** The earliest time to show for a date-range choice (default 30 days). */
export function rangeStart(range: string | undefined, now = new Date()): string | null {
  const r = range ?? "30";
  if (r === "all") return null;
  const days = Number(r) || 30;
  return new Date(now.getTime() - days * 86_400_000).toISOString();
}

/** CSV export of audit entries (S27 "Export", and the peer review ZIP). */
export function auditCsv(entries: AuditEntry[], l: AuditLookups, toCsv: (h: string[], r: unknown[][]) => string): string {
  return toCsv(
    ["Entry", "Time (UTC)", "Actor", "Action", "Record", "Before", "After", "Table", "Operation", "Record ID", "Chain no.", "Fingerprint (SHA-256)", "Before (raw)", "After (raw)"],
    entries.map((e) => {
      const v = describeAudit(e, l);
      return [e.id, e.at, e.actor_id ? l.people.get(e.actor_id) ?? e.actor_id : "System", v.action, v.record.label, v.before ?? "", v.after ?? "",
        e.entity, e.action, e.entity_id ?? "", e.chain_no ?? "", e.row_hash ?? "", e.before ?? "", e.after ?? ""];
    }),
  );
}
