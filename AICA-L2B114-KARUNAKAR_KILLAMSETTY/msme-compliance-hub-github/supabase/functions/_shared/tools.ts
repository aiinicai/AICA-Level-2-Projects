// deno-lint-ignore-file no-explicit-any
// MSME Hub MCP tool registry, resources and prompts.
// Runtime-neutral: no Deno/Node APIs, no supabase-js import. Handlers receive a minimal DbClient
// (a supabase-js client created with the caller's JWT, or a fake in tests) and only call the
// RPCs / tables listed in docs/API_CONTRACT.md.

import { addDays, compact, num, pick, round, todayIST, truncate } from "./util.ts";

// ---------------------------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------------------------

export interface DbError {
  message: string;
  code?: string;
  details?: string | null;
  hint?: string | null;
}
export interface DbResult {
  data: any;
  error: DbError | null;
  count?: number | null;
}
/** The subset of supabase-js the tools use. `from()` returns a PostgREST query builder. */
export interface DbClient {
  rpc(fn: string, args?: Record<string, unknown>): PromiseLike<DbResult>;
  from(table: string): any;
}

export type LinkType = "invoice" | "vendor" | "help";
export interface Link {
  type: LinkType;
  id: string;
  label: string;
}
export interface ToolResult {
  content: unknown; // concise JSON-able object or plain text for the model
  links: Link[];
  isError?: boolean;
}

export interface JsonSchema {
  type?: string | string[];
  description?: string;
  properties?: Record<string, JsonSchema>;
  required?: string[];
  items?: JsonSchema;
  enum?: unknown[];
  pattern?: string;
  format?: string;
  minimum?: number;
  maximum?: number;
  maxLength?: number;
  minLength?: number;
  additionalProperties?: boolean | JsonSchema;
  default?: unknown;
}

export interface ToolDef {
  name: string;
  title?: string;
  description: string;
  inputSchema: JsonSchema;
  /** At least one of these key-groups must be fully present (kept out of inputSchema because
   *  the Anthropic API rejects top-level anyOf/oneOf in tool schemas). */
  requireOneOf?: string[][];
  write?: boolean;
  annotations?: { readOnlyHint?: boolean; destructiveHint?: boolean; idempotentHint?: boolean; openWorldHint?: boolean };
  handler(client: DbClient, args: Record<string, any>): Promise<ToolResult>;
}

export class ToolError extends Error {}

// ---------------------------------------------------------------------------------------------
// Validation (minimal JSON Schema subset: type, required, enum, pattern, min/max, lengths,
// items, additionalProperties=false). Integers/numbers/booleans given as strings are coerced.
// ---------------------------------------------------------------------------------------------

export interface ValidationResult {
  ok: boolean;
  errors: string[];
  value: Record<string, unknown>;
}

function typeOf(v: unknown): string {
  if (v === null) return "null";
  if (Array.isArray(v)) return "array";
  if (typeof v === "number") return Number.isInteger(v) ? "integer" : "number";
  return typeof v;
}

function coerce(v: unknown, t: string): unknown {
  if (typeof v !== "string") return v;
  const s = v.trim();
  if ((t === "integer" || t === "number") && s !== "" && !isNaN(Number(s))) return Number(s);
  if (t === "boolean" && (s === "true" || s === "false")) return s === "true";
  return v;
}

function checkValue(v: unknown, schema: JsonSchema, path: string, errors: string[]): unknown {
  const types = schema.type === undefined ? [] : Array.isArray(schema.type) ? schema.type : [schema.type];
  if (types.length) {
    let matched = false;
    for (const t of types) {
      const c = coerce(v, t);
      const actual = typeOf(c);
      if (actual === t || (t === "number" && actual === "integer")) {
        v = c;
        matched = true;
        break;
      }
    }
    if (!matched) {
      errors.push(`${path}: expected ${types.join("|")}, got ${typeOf(v)}`);
      return v;
    }
  }
  if (schema.enum && !schema.enum.includes(v)) {
    errors.push(`${path}: must be one of ${schema.enum.map((e) => JSON.stringify(e)).join(", ")}`);
  }
  if (typeof v === "string") {
    if (schema.minLength !== undefined && v.length < schema.minLength) errors.push(`${path}: too short`);
    if (schema.maxLength !== undefined && v.length > schema.maxLength) {
      errors.push(`${path}: longer than ${schema.maxLength} characters`);
    }
    if (schema.pattern && !new RegExp(schema.pattern).test(v)) errors.push(`${path}: invalid format`);
    if (schema.format === "date" && !isIsoDate(v)) errors.push(`${path}: must be a date YYYY-MM-DD`);
  }
  if (typeof v === "number") {
    if (schema.minimum !== undefined && v < schema.minimum) errors.push(`${path}: must be >= ${schema.minimum}`);
    if (schema.maximum !== undefined && v > schema.maximum) errors.push(`${path}: must be <= ${schema.maximum}`);
  }
  if (Array.isArray(v) && schema.items) {
    v = v.map((item, i) => checkValue(item, schema.items!, `${path}[${i}]`, errors));
  }
  if (typeOf(v) === "object" && schema.properties) {
    v = checkObject(v as Record<string, unknown>, schema, path, errors);
  }
  return v;
}

function checkObject(
  obj: Record<string, unknown>,
  schema: JsonSchema,
  path: string,
  errors: string[],
): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  const props = schema.properties ?? {};
  for (const req of schema.required ?? []) {
    if (obj[req] === undefined || obj[req] === null || obj[req] === "") {
      errors.push(`${path ? path + "." : ""}${req}: is required`);
    }
  }
  for (const [k, v] of Object.entries(obj)) {
    const p = path ? `${path}.${k}` : k;
    if (props[k]) {
      if (v === null || v === undefined) continue; // treat explicit null as "not given"
      out[k] = checkValue(v, props[k], p, errors);
    } else if (schema.additionalProperties === false) {
      errors.push(`${p}: unknown argument`);
    } else {
      out[k] = v;
    }
  }
  return out;
}

export function isIsoDate(s: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(s)) return false;
  const d = new Date(`${s}T00:00:00Z`);
  return !isNaN(d.getTime()) && d.toISOString().slice(0, 10) === s;
}

export function validateArgs(tool: ToolDef, args: unknown): ValidationResult {
  const errors: string[] = [];
  if (args === undefined || args === null) args = {};
  if (typeOf(args) !== "object") return { ok: false, errors: ["arguments must be an object"], value: {} };
  const value = checkObject(args as Record<string, unknown>, tool.inputSchema, "", errors);
  if (tool.requireOneOf && errors.length === 0) {
    const has = (k: string) => value[k] !== undefined && value[k] !== null && value[k] !== "";
    if (!tool.requireOneOf.some((g) => g.every(has))) {
      errors.push(`provide one of: ${tool.requireOneOf.map((g) => g.join(" + ")).join("  OR  ")}`);
    }
  }
  return { ok: errors.length === 0, errors, value };
}

// ---------------------------------------------------------------------------------------------
// Trimming helpers
// ---------------------------------------------------------------------------------------------

const MONEY_KEYS = new Set([
  "amount", "gross_amount", "gst_amount", "tds_amount", "net_payable", "paid_amount", "outstanding",
  "open_amount", "overdue_amount", "principal", "principal_delayed", "mse_outstanding", "risk_43bh",
  "undisputed", "disputed", "paid_late_amount",
]);
const INTEREST_KEYS = new Set(["interest", "interest_to_date", "interest_fy", "total", "interest_period", "interest_cumulative"]);

/** Rounds money to whole rupees and interest/rates to 2 dp, recursively. */
export function roundAmounts(value: unknown, key = ""): unknown {
  if (Array.isArray(value)) return value.map((v) => roundAmounts(v, key));
  if (value && typeof value === "object") {
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(value as Record<string, unknown>)) out[k] = roundAmounts(v, k);
    return out;
  }
  if (MONEY_KEYS.has(key)) return round(value, 0);
  if (INTEREST_KEYS.has(key) || /rate|spread|multiplier/.test(key)) return round(value, 2);
  return value;
}

function cap<T>(rows: T[] | null | undefined, n: number): { rows: T[]; total: number; truncated: boolean } {
  const all = Array.isArray(rows) ? rows : [];
  return { rows: all.slice(0, n), total: all.length, truncated: all.length > n };
}

function dbFail(fn: string, error: DbError): never {
  const msg = error.message || "unknown error";
  if (/permission|not allowed|denied|insufficient|42501/i.test(msg + (error.code ?? ""))) {
    throw new ToolError(`Not permitted for your role/scope (${fn}).`);
  }
  throw new ToolError(`${fn} failed: ${truncate(msg, 300)}`);
}

async function rpc(client: DbClient, fn: string, args: Record<string, unknown>): Promise<any> {
  // Omit undefined args so SQL defaults apply.
  const clean: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(args)) if (v !== undefined) clean[k] = v;
  const { data, error } = await client.rpc(fn, clean);
  if (error) dbFail(fn, error);
  return data;
}

async function query(builder: PromiseLike<DbResult>, label: string): Promise<any> {
  const { data, error } = await builder;
  if (error) dbFail(label, error);
  return data;
}

const INVOICE_LIST_KEYS = [
  "id", "company_code", "plant", "doc_no", "invoice_ref", "vendor_name", "udyam_no", "bp_number", "msme_status",
  "acceptance_date", "appointed_day", "outstanding", "days_overdue", "days_to_due", "status", "interest_to_date",
  "dispute_flag", "hold_reason", "open_task_id",
];

function invoiceLinks(rows: Record<string, unknown>[]): Link[] {
  const links: Link[] = [];
  for (const r of rows) {
    if (r.id !== undefined && r.id !== null) {
      links.push({ type: "invoice", id: String(r.id), label: `${r.doc_no ?? r.id}${r.vendor_name ? " · " + r.vendor_name : ""}` });
    }
  }
  return links;
}

function vendorLink(udyam: unknown, name: unknown): Link | null {
  if (!udyam) return null;
  return { type: "vendor", id: String(udyam), label: name ? String(name) : String(udyam) };
}

function dedupeLinks(links: (Link | null)[]): Link[] {
  const seen = new Set<string>();
  const out: Link[] = [];
  for (const l of links) {
    if (!l) continue;
    const k = `${l.type}:${l.id}`;
    if (!seen.has(k)) {
      seen.add(k);
      out.push(l);
    }
  }
  return out;
}

function invoiceListResult(rows: any[], show: number, fetchLimit: number, extra: Record<string, unknown>): ToolResult {
  const all = Array.isArray(rows) ? rows : [];
  const c = cap(all, show);
  const totalOutstanding = all.reduce((s, r) => s + num(r.outstanding), 0);
  const totalInterest = all.reduce((s, r) => s + num(r.interest_to_date), 0);
  const vendors = new Set(all.map((r) => r.udyam_no ?? r.bp_number)).size;
  const items = c.rows.map((r) => compact(pick(r, INVOICE_LIST_KEYS)));
  return {
    content: roundAmounts({
      ...extra,
      summary: {
        items_returned: all.length,
        maybe_more: all.length >= fetchLimit,
        outstanding: totalOutstanding,
        interest_to_date: totalInterest,
        vendors,
      },
      items,
      shown: items.length,
      note: c.truncated ? `Showing first ${items.length} of ${all.length} rows.` : undefined,
    }),
    links: dedupeLinks([
      ...invoiceLinks(c.rows),
      ...c.rows.map((r) => vendorLink(r.udyam_no, r.vendor_name)),
    ]),
  };
}

// ---------------------------------------------------------------------------------------------
// Schemas
// ---------------------------------------------------------------------------------------------

const DATE: JsonSchema = { type: "string", format: "date", pattern: "^\\d{4}-\\d{2}-\\d{2}$", description: "YYYY-MM-DD" };
const CODE: JsonSchema = { type: "string", maxLength: 20, pattern: "^[A-Za-z0-9_\\-]+$" };
const UDYAM: JsonSchema = {
  type: "string",
  maxLength: 25,
  pattern: "^[A-Za-z0-9\\-]+$",
  description: "Udyam registration number, e.g. UDYAM-MH-01-0001234",
};
const VENDOR_STATUS = ["MSE", "MED-PROTECTED", "MEDIUM", "TRADER-PSL", "NON-MSME", "UNVERIFIED"];
const REPORT_CODES = ["MSME1", "SEC22", "AGEING", "43BH", "BRSR", "INTEREST_REGISTER", "AC_PACK"];
const REPORT_REQUIRED: Record<string, string[]> = {
  MSME1: ["company_code", "half"],
  SEC22: ["company_code", "fy_end"],
  AGEING: ["company_code", "as_on"],
  "43BH": ["company_code", "fy_end"],
  BRSR: ["company_code", "fy"],
  INTEREST_REGISTER: ["company_code", "from", "to"],
  AC_PACK: ["company_code", "quarter_end"],
};
const DQ_TYPES = ["sap_mismatch", "missing_acceptance", "reverify_due", "unverified", "expired_sap_tag"];

function obj(properties: Record<string, JsonSchema>, required: string[] = []): JsonSchema {
  return { type: "object", properties, required, additionalProperties: false };
}

const READ_ONLY = { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false };
const WRITE = { readOnlyHint: false, destructiveHint: false, idempotentHint: false, openWorldHint: false };

function needsConfirmation(action: string, details: Record<string, unknown>): ToolResult {
  return {
    content: {
      confirmation_required: true,
      message:
        `Nothing has been changed yet. Ask the user to confirm: ${action}. ` +
        `After the user explicitly confirms, call this tool again with the same arguments and confirmed: true.`,
      proposed: compact(details),
    },
    links: [],
  };
}

// ---------------------------------------------------------------------------------------------
// Tools
// ---------------------------------------------------------------------------------------------

export const READ_TOOLS: ToolDef[] = [
  {
    name: "search_help",
    title: "Search help articles",
    description:
      "Full-text search of the MSME Compliance Reference help articles and FAQs (MSMED Act Sec 15/16/22, " +
      "Udyam classification, MSME-1, 43B(h), glossary). Returns article ids to cite and to open with get_help_article.",
    inputSchema: obj({
      query: { type: "string", minLength: 2, maxLength: 200, description: "Search words" },
      limit: { type: "integer", minimum: 1, maximum: 20, default: 8 },
    }, ["query"]),
    annotations: READ_ONLY,
    async handler(client, a) {
      const rows = (await rpc(client, "search_help", { p_query: a.query, p_limit: a.limit ?? 8 })) ?? [];
      const items = (rows as any[]).map((r) => ({
        id: r.id,
        section_no: r.section_no,
        title: r.title,
        snippet: truncate(String(r.snippet ?? "").replace(/<\/?b>/g, ""), 300),
        rank: round(r.rank, 3),
      }));
      return {
        content: items.length ? { results: items } : { results: [], note: "No help article matched. Say so; do not guess." },
        links: items.map((r) => ({ type: "help", id: String(r.id), label: `§${r.section_no ?? ""} ${r.title}`.trim() })),
      };
    },
  },
  {
    name: "get_help_article",
    title: "Get help article",
    description: "Full text (markdown) of one help article / reference section by id (e.g. 's3', 'faq-a', 'glossary').",
    inputSchema: obj({ article_id: { type: "string", maxLength: 60, pattern: "^[A-Za-z0-9_.\\-]+$" } }, ["article_id"]),
    annotations: READ_ONLY,
    async handler(client, a) {
      const row = await query(
        client.from("help_article")
          .select("id,section_no,title,body_md,tags,version,reviewed_on,status,open_point")
          .eq("id", a.article_id)
          .maybeSingle(),
        "help_article",
      );
      if (!row) throw new ToolError(`Help article '${a.article_id}' not found. Use search_help to find ids.`);
      return {
        content: {
          id: row.id,
          section_no: row.section_no,
          title: row.title,
          version: row.version,
          reviewed_on: row.reviewed_on,
          status: row.status,
          open_point: row.open_point || undefined,
          open_point_note: row.open_point ? "Legal position is an open point; say it must be confirmed with auditors." : undefined,
          body_md: truncate(row.body_md, 12000),
        },
        links: [{ type: "help", id: String(row.id), label: `§${row.section_no ?? ""} ${row.title}`.trim() }],
      };
    },
  },
  {
    name: "search_vendors",
    title: "Search vendors",
    description:
      "Find vendors by name, SAP business partner (BP) number or Udyam number. Returns derived MSME status, " +
      "SAP tag mismatch flag and open/overdue amounts (₹).",
    inputSchema: obj({
      text: { type: "string", minLength: 2, maxLength: 100 },
      status: { type: "string", enum: VENDOR_STATUS },
      limit: { type: "integer", minimum: 1, maximum: 50, default: 20 },
    }, ["text"]),
    annotations: READ_ONLY,
    async handler(client, a) {
      const rows = ((await rpc(client, "search_vendors", { p_text: a.text, p_status: a.status, p_limit: a.limit ?? 20 })) ?? []) as any[];
      const items = rows.map((r) => compact(pick(r, [
        "udyam_no", "enterprise_name", "derived_status", "derived_class", "status_reason", "bp_numbers",
        "sap_tag_class", "sap_mismatch", "protected_till", "reverify_due", "open_amount", "overdue_amount", "overdue_count",
      ])));
      return {
        content: roundAmounts({ count: items.length, vendors: items }),
        links: dedupeLinks(rows.map((r) => vendorLink(r.udyam_no, r.enterprise_name))),
      };
    },
  },
  {
    name: "get_vendor_status",
    title: "Explain vendor status",
    description:
      "Explain why a vendor is MSE / MED-PROTECTED / MEDIUM / NON-MSME etc.: Udyam classification history, rule applied, " +
      "protection window and SAP tag mismatch. Give udyam_no or a SAP bp_number.",
    inputSchema: obj({ udyam_no: UDYAM, bp_number: CODE, as_of: DATE }),
    requireOneOf: [["udyam_no"], ["bp_number"]],
    annotations: READ_ONLY,
    async handler(client, a) {
      let udyam = a.udyam_no as string | undefined;
      let resolvedFrom: string | undefined;
      if (!udyam) {
        const bp = await query(
          client.from("vendor_bp").select("bp_number,udyam_no,vendor_name").eq("bp_number", a.bp_number).maybeSingle(),
          "vendor_bp",
        );
        if (!bp) throw new ToolError(`BP ${a.bp_number} not found (or not in your scope).`);
        if (!bp.udyam_no) {
          return {
            content: { bp_number: bp.bp_number, vendor_name: bp.vendor_name, note: "This BP has no Udyam number linked." },
            links: [],
          };
        }
        udyam = bp.udyam_no;
        resolvedFrom = `bp ${bp.bp_number}`;
      }
      const d = await rpc(client, "vendor_status_explain", { p_udyam_no: udyam, p_as_of: a.as_of });
      if (!d) throw new ToolError(`Vendor ${udyam} not found (or not in your scope).`);
      const hist = cap(d.history, 10);
      return {
        content: compact({
          resolved_from: resolvedFrom,
          udyam_no: d.udyam_no,
          name: d.name,
          status: d.status,
          class: d.class,
          reason: d.reason,
          status_from: d.status_from,
          protected_till: d.protected_till,
          history: hist.rows,
          sap_tags: cap(d.sap_tags, 10).rows,
          sap_mismatch: d.sap_mismatch,
        }),
        links: dedupeLinks([vendorLink(d.udyam_no, d.name)]),
      };
    },
  },
  {
    name: "list_overdue_items",
    title: "List overdue MSE items",
    description:
      "Overdue in-scope (MSE) invoices beyond the Sec 15 appointed day, filtered by company code, plant, vendor and minimum " +
      "days overdue. Returns totals and the largest items with invoice ids.",
    inputSchema: obj({
      company_code: CODE,
      plant: CODE,
      udyam_no: UDYAM,
      min_days: { type: "integer", minimum: 0, maximum: 3650, default: 1 },
      limit: { type: "integer", minimum: 1, maximum: 100, default: 25, description: "Rows to show (totals use up to 100 rows)" },
    }),
    annotations: READ_ONLY,
    async handler(client, a) {
      const fetch = 100;
      const rows = await rpc(client, "overdue_items", {
        p_company_code: a.company_code, p_plant: a.plant, p_udyam_no: a.udyam_no,
        p_min_days: a.min_days ?? 1, p_limit: fetch,
      });
      return invoiceListResult(rows, a.limit ?? 25, fetch, { filters: compact({ company_code: a.company_code, plant: a.plant, udyam_no: a.udyam_no, min_days: a.min_days ?? 1 }) });
    },
  },
  {
    name: "get_upcoming_dues",
    title: "Upcoming dues",
    description: "In-scope invoices whose appointed day (Sec 15 due date) falls in a window. Defaults: today to today+7.",
    inputSchema: obj({
      from: DATE,
      to: DATE,
      company_code: CODE,
      plant: CODE,
      limit: { type: "integer", minimum: 1, maximum: 100, default: 25 },
    }),
    annotations: READ_ONLY,
    async handler(client, a) {
      if (a.from && a.to && a.from > a.to) throw new ToolError("'from' must be on or before 'to'.");
      const fetch = 100;
      const rows = await rpc(client, "upcoming_dues", {
        p_from: a.from, p_to: a.to, p_company_code: a.company_code, p_plant: a.plant, p_limit: fetch,
      });
      return invoiceListResult(rows, a.limit ?? 25, fetch, { window: compact({ from: a.from ?? "today", to: a.to ?? "today+7" }) });
    },
  },
  {
    name: "get_invoice_timeline",
    title: "Invoice timeline",
    description:
      "Acceptance → appointed day → payment trail for one invoice (invoice_v id), with the appointed-day logic, interest so far and tasks.",
    inputSchema: obj({ invoice_id: { type: "integer", minimum: 1 } }, ["invoice_id"]),
    annotations: READ_ONLY,
    async handler(client, a) {
      const d = await rpc(client, "invoice_timeline", { p_invoice_id: a.invoice_id });
      if (!d || !d.invoice) throw new ToolError(`Invoice ${a.invoice_id} not found (or not in your scope).`);
      const inv = d.invoice;
      const ev = cap(d.events, 40);
      const tasks = cap(d.tasks, 10);
      return {
        content: roundAmounts({
          invoice: compact(pick(inv, [
            ...INVOICE_LIST_KEYS, "invoice_date", "posting_date", "delivery_date", "objection_date", "defect_cleared_date",
            "acceptance_source", "agreed_credit_days", "credit_days", "gross_amount", "gst_amount", "tds_amount",
            "net_payable", "paid_amount", "last_payment_date", "msme_class", "plant_name", "po_number", "gl_type",
          ])),
          events: ev.rows,
          events_truncated: ev.truncated || undefined,
          interest_to_date: d.interest_to_date,
          tasks: tasks.rows.map((t: any) => compact(pick(t, ["id", "title", "status", "bucket", "owner_group", "reason_code", "escalation_level", "due_by"]))),
        }),
        links: dedupeLinks([
          { type: "invoice", id: String(inv.id ?? a.invoice_id), label: `${inv.doc_no ?? a.invoice_id}${inv.vendor_name ? " · " + inv.vendor_name : ""}` },
          vendorLink(inv.udyam_no, inv.vendor_name),
        ]),
      };
    },
  },
  {
    name: "calculate_interest",
    title: "Calculate Sec 16 interest",
    description:
      "Sec 16 compound interest (monthly rests, 3× RBI bank rate). Either for an invoice (invoice_id, optional as_on) " +
      "or what-if (principal + appointed_day + end_date, optional part-payments). Nothing is saved.",
    inputSchema: obj({
      invoice_id: { type: "integer", minimum: 1 },
      as_on: DATE,
      principal: { type: "number", minimum: 0.01, maximum: 1e12 },
      appointed_day: DATE,
      end_date: DATE,
      payments: {
        type: "array",
        items: obj({ date: DATE, amount: { type: "number", minimum: 0.01 } }, ["date", "amount"]),
        description: "Part payments [{date, amount}]",
      },
    }),
    requireOneOf: [["invoice_id"], ["principal", "appointed_day", "end_date"]],
    annotations: READ_ONLY,
    async handler(client, a) {
      let d: any;
      let mode: string;
      if (a.invoice_id) {
        mode = "invoice";
        d = await rpc(client, "invoice_interest", { p_invoice_id: a.invoice_id, p_as_on: a.as_on });
        if (!d) throw new ToolError(`Invoice ${a.invoice_id} not found (or not in your scope).`);
      } else {
        if (a.appointed_day > a.end_date) throw new ToolError("appointed_day must be on or before end_date.");
        mode = "what-if";
        d = await rpc(client, "calc_interest_whatif", {
          p_principal: a.principal, p_appointed_day: a.appointed_day, p_end_date: a.end_date, p_payments: a.payments ?? [],
        });
      }
      const slices = cap(d?.slices, 40);
      const { slices: _s, ...rest } = d ?? {};
      const result: Record<string, unknown> = {
        mode,
        saved: false,
        ...rest,
        slices: slices.rows,
        slices_truncated: slices.truncated ? `first 40 of ${slices.total}` : undefined,
      };
      const links: Link[] = [];
      if (a.invoice_id) {
        links.push({ type: "invoice", id: String(a.invoice_id), label: `${d.doc_no ?? a.invoice_id}${d.vendor_name ? " · " + d.vendor_name : ""}` });
        const v = vendorLink(d.udyam_no, d.vendor_name);
        if (v) links.push(v);
      }
      return { content: roundAmounts(compact(result)), links };
    },
  },
  {
    name: "get_rate_history",
    title: "Rate history",
    description:
      "Approved Sec 16 rates in force (RBI bank rate × multiplier) overlapping a period, with references. " +
      "Default period: today (= current rate).",
    inputSchema: obj({ from: DATE, to: DATE }),
    annotations: READ_ONLY,
    async handler(client, a) {
      const today = todayIST();
      const from = a.from ?? a.to ?? today;
      const to = a.to ?? (a.from ? today : from);
      if (from > to) throw new ToolError("'from' must be on or before 'to'.");
      const rows = (await query(
        client.from("rate_master_v")
          .select("id,effective_from,effective_to,repo_rate,msf_spread,bank_rate,multiplier,msme_rate,reference,approved_at")
          .eq("status", "APPROVED")
          .lte("effective_from", to)
          .or(`effective_to.is.null,effective_to.gte.${from}`)
          .order("effective_from", { ascending: true })
          .limit(50),
        "rate_master_v",
      )) ?? [];
      return {
        content: roundAmounts({
          period: { from, to },
          rates: (rows as any[]).map((r) => compact(r)),
          note: rows.length ? undefined : "No approved rate covers this period.",
        }),
        links: [],
      };
    },
  },
  {
    name: "get_dashboard_summary",
    title: "Dashboard summary",
    description:
      "Headline KPIs: MSE outstanding, due in 7 days, overdue (amount/count/vendors), interest this FY, 43B(h) risk, " +
      "current rate, ageing, by plant, top vendors, data quality counts, upcoming calendar.",
    inputSchema: obj({ company_code: CODE, plant: CODE, as_on: DATE }),
    annotations: READ_ONLY,
    async handler(client, a) {
      const d = await rpc(client, "dashboard_summary", { p_company_code: a.company_code, p_plant: a.plant, p_as_on: a.as_on });
      if (!d) throw new ToolError("No dashboard data returned.");
      const top = cap(d.top_vendors, 10).rows;
      return {
        content: roundAmounts(compact({
          scope: compact({ company_code: a.company_code ?? "all in your scope", plant: a.plant }),
          as_on: d.as_on,
          mse_outstanding: d.mse_outstanding,
          due_7: d.due_7,
          overdue: d.overdue,
          interest_fy: d.interest_fy,
          risk_43bh: d.risk_43bh,
          rate_current: d.rate_current,
          ageing: d.ageing,
          by_plant: cap(d.by_plant, 20).rows,
          top_vendors: top,
          trend: cap(d.trend, 12).rows,
          data_quality: d.data_quality,
          calendar: cap(d.calendar, 8).rows,
          last_import: d.last_import,
        })),
        links: dedupeLinks(top.map((v: any) => vendorLink(v.udyam_no, v.name))),
      };
    },
  },
  {
    name: "get_report_figures",
    title: "Report figures",
    description:
      "Run a statutory report and return its figures (summary, row count, first 50 rows) plus the latest snapshot " +
      "(FROZEN/DRAFT) if one exists. Params by report_code: MSME1 {company_code, half:'2026-H2'} · SEC22 {company_code, " +
      "fy_end:'2027-03-31'} · AGEING {company_code, as_on} · 43BH {company_code, fy_end} · BRSR {company_code, fy:'2026-27'} · " +
      "INTEREST_REGISTER {company_code, from, to} · AC_PACK {company_code, quarter_end}.",
    inputSchema: obj({
      report_code: { type: "string", enum: REPORT_CODES },
      params: { type: "object", description: "Report parameters (see description)" },
    }, ["report_code", "params"]),
    annotations: READ_ONLY,
    async handler(client, a) {
      const params = (a.params ?? {}) as Record<string, unknown>;
      const missing = (REPORT_REQUIRED[a.report_code] ?? []).filter((k) => params[k] === undefined || params[k] === "");
      if (missing.length) throw new ToolError(`${a.report_code} needs params: ${missing.join(", ")}`);
      for (const [k, v] of Object.entries(params)) {
        if (typeof v === "object" && v !== null) throw new ToolError(`param ${k} must be a scalar`);
        if (typeof v === "string" && v.length > 40) throw new ToolError(`param ${k} too long`);
      }
      const d = await rpc(client, "report_run", { p_report_code: a.report_code, p_params: params });
      if (!d) throw new ToolError("Report returned no data.");
      const rows = cap(d.rows, 50);
      // Best effort: latest snapshot with the same params (not part of report_run's result).
      let snapshot: unknown = undefined;
      try {
        const { data } = await client.from("report_snapshot")
          .select("id,status,created_at,frozen_at")
          .eq("report_code", a.report_code)
          .contains("params", params)
          .order("created_at", { ascending: false })
          .limit(1);
        if (Array.isArray(data) && data[0]) snapshot = data[0];
      } catch { /* optional */ }
      const links: Link[] = [];
      for (const r of rows.rows as any[]) {
        const v = vendorLink(r.udyam_no, r.vendor_name ?? r.name);
        if (v) links.push(v);
        if (r.invoice_id) links.push({ type: "invoice", id: String(r.invoice_id), label: String(r.doc_no ?? r.invoice_id) });
      }
      return {
        content: roundAmounts(compact({
          report_code: d.report_code ?? a.report_code,
          title: d.title,
          params: d.params ?? params,
          generated_at: d.generated_at,
          snapshot: snapshot ?? "none (figures are live, not frozen)",
          summary: d.summary,
          notes: d.notes,
          columns: Array.isArray(d.columns) ? d.columns.map((c: any) => c.key ?? c) : undefined,
          row_count: rows.total,
          rows: rows.rows,
          rows_note: rows.truncated ? `First 50 of ${rows.total} rows shown.` : undefined,
        })),
        links: dedupeLinks(links).slice(0, 50),
      };
    },
  },
  {
    name: "get_compliance_calendar",
    title: "Compliance calendar",
    description:
      "Upcoming statutory filings and tasks (MSME-1, Sec 22 disclosure, 43B(h), BRSR, rate review…) with owner and status. " +
      "Also lists past-due items not yet DONE (last 90 days).",
    inputSchema: obj({
      days_ahead: { type: "integer", minimum: 1, maximum: 400, default: 60 },
      include_done: { type: "boolean", default: false },
    }),
    annotations: READ_ONLY,
    async handler(client, a) {
      const today = todayIST();
      const end = addDays(today, a.days_ahead ?? 60);
      const rows = ((await query(
        client.from("compliance_event")
          .select("id,code,title,law,due_date,owner_role,status,notes")
          .gte("due_date", addDays(today, -90))
          .lte("due_date", end)
          .order("due_date", { ascending: true })
          .limit(200),
        "compliance_event",
      )) ?? []) as any[];
      const items = rows
        .filter((r) => (r.due_date >= today || r.status !== "DONE") && (a.include_done || r.status !== "DONE"))
        .slice(0, 40)
        .map((r) => compact({
          ...r,
          notes: truncate(r.notes, 200),
          days_left: Math.round((Date.parse(r.due_date) - Date.parse(today)) / 86400000),
          past_due: r.due_date < today && r.status !== "DONE" ? true : undefined,
        }));
      return { content: { today, window_to: end, events: items }, links: [] };
    },
  },
  {
    name: "get_data_quality_issues",
    title: "Data quality issues",
    description:
      "Vendor/invoice data gaps: SAP tag vs Udyam mismatch, missing acceptance date, re-verification due, unverified vendors, " +
      "expired SAP tags. Returns counts and the first 20 records per type.",
    inputSchema: obj({ type: { type: "string", enum: DQ_TYPES } }),
    annotations: READ_ONLY,
    async handler(client, a) {
      const d = (await rpc(client, "data_quality_issues", { p_type: a.type })) ?? {};
      const counts: Record<string, number> = {};
      const records: Record<string, unknown[]> = {};
      const links: (Link | null)[] = [];
      for (const t of DQ_TYPES) {
        if (a.type && t !== a.type) continue;
        const list = Array.isArray(d[t]) ? d[t] : [];
        const explicit = d.counts?.[t] ?? d[`${t}_count`];
        counts[t] = typeof explicit === "number" ? explicit : list.length;
        const c = cap(list, 20);
        records[t] = c.rows;
        for (const r of c.rows as any[]) {
          links.push(vendorLink(r.udyam_no, r.enterprise_name ?? r.vendor_name ?? r.name));
          const inv = r.invoice_id ?? (t === "missing_acceptance" ? r.id : undefined);
          if (inv) links.push({ type: "invoice", id: String(inv), label: String(r.doc_no ?? inv) });
        }
      }
      return { content: roundAmounts({ counts, records, note: "Each list shows at most 20 records." }), links: dedupeLinks(links).slice(0, 60) };
    },
  },
];

export const WRITE_TOOLS: ToolDef[] = [
  {
    name: "create_action_task",
    title: "Create action task",
    description:
      "Create a follow-up task in the action queue for an invoice or vendor. Requires explicit user confirmation: " +
      "call first without confirmed, show the proposal, then call again with confirmed: true only after the user says yes.",
    inputSchema: obj({
      title: { type: "string", minLength: 3, maxLength: 200 },
      invoice_id: { type: "integer", minimum: 1 },
      udyam_no: UDYAM,
      owner_group: { type: "string", maxLength: 40 },
      note: { type: "string", maxLength: 1000 },
      confirmed: { type: "boolean" },
    }, ["title"]),
    write: true,
    annotations: WRITE,
    async handler(client, a) {
      if (a.confirmed !== true) {
        return needsConfirmation(`create task "${a.title}"`, { invoice_id: a.invoice_id, udyam_no: a.udyam_no, owner_group: a.owner_group, note: a.note });
      }
      const id = await rpc(client, "task_create", {
        p_title: a.title, p_invoice_id: a.invoice_id, p_udyam_no: a.udyam_no, p_owner_group: a.owner_group, p_note: a.note,
      });
      const links: Link[] = [];
      if (a.invoice_id) links.push({ type: "invoice", id: String(a.invoice_id), label: `Invoice ${a.invoice_id}` });
      if (a.udyam_no) links.push({ type: "vendor", id: a.udyam_no, label: a.udyam_no });
      return { content: { created: true, task_id: id }, links };
    },
  },
  {
    name: "add_task_comment",
    title: "Comment on task",
    description: "Add a comment to an action task (optionally change its status). Requires confirmed: true after the user agrees.",
    inputSchema: obj({
      task_id: { type: "integer", minimum: 1 },
      comment: { type: "string", minLength: 1, maxLength: 2000 },
      status: { type: "string", enum: ["OPEN", "IN_PROGRESS", "CLOSED"] },
      confirmed: { type: "boolean" },
    }, ["task_id", "comment"]),
    write: true,
    annotations: WRITE,
    async handler(client, a) {
      if (a.confirmed !== true) {
        return needsConfirmation(`add a comment to task ${a.task_id}${a.status ? ` and set status ${a.status}` : ""}`, { comment: a.comment });
      }
      await rpc(client, "task_update", { p_task_id: a.task_id, p_status: a.status, p_comment: a.comment });
      return { content: { updated: true, task_id: a.task_id }, links: [] };
    },
  },
  {
    name: "send_reminder",
    title: "Send task reminder",
    description:
      "Nudge the owner of an action task (recorded as a 'Reminder:' comment on the task). Requires confirmed: true after the user agrees.",
    inputSchema: obj({
      task_id: { type: "integer", minimum: 1 },
      message: { type: "string", maxLength: 1000 },
      confirmed: { type: "boolean" },
    }, ["task_id"]),
    write: true,
    annotations: WRITE,
    async handler(client, a) {
      const text = `Reminder: ${a.message ?? "please action this item."}`;
      if (a.confirmed !== true) return needsConfirmation(`send a reminder on task ${a.task_id}`, { comment: text });
      await rpc(client, "task_update", { p_task_id: a.task_id, p_comment: text });
      return { content: { reminded: true, task_id: a.task_id }, links: [] };
    },
  },
];

export interface RegistryOptions {
  enableWriteTools?: boolean;
}

export class ToolRegistry {
  readonly tools: ToolDef[];
  private byName = new Map<string, ToolDef>();
  constructor(private opts: RegistryOptions = {}) {
    this.tools = [...READ_TOOLS, ...(opts.enableWriteTools ? WRITE_TOOLS : [])];
    for (const t of this.tools) this.byName.set(t.name, t);
  }
  get(name: string): ToolDef | undefined {
    return this.byName.get(name);
  }
  isKnownDisabled(name: string): boolean {
    return !this.opts.enableWriteTools && WRITE_TOOLS.some((t) => t.name === name);
  }
  list() {
    return this.tools.map((t) => ({
      name: t.name,
      title: t.title,
      description: t.description +
        (t.requireOneOf ? ` Required: ${t.requireOneOf.map((g) => g.join(" + ")).join(" OR ")}.` : ""),
      inputSchema: t.inputSchema,
      annotations: t.annotations,
    }));
  }
  /** Validates and runs a tool. Never throws for tool-level problems (returns isError). */
  async call(client: DbClient, name: string, args: unknown): Promise<ToolResult> {
    const tool = this.get(name);
    if (!tool) {
      return { content: `Tool ${name} is not available.`, links: [], isError: true };
    }
    const v = validateArgs(tool, args);
    if (!v.ok) return { content: `Invalid arguments for ${name}: ${v.errors.join("; ")}`, links: [], isError: true };
    try {
      return await tool.handler(client, v.value as Record<string, any>);
    } catch (e) {
      const msg = e instanceof ToolError ? e.message : `Unexpected error in ${name}.`;
      if (!(e instanceof ToolError)) console.error(`tool ${name} failed`, e);
      return { content: msg, links: [], isError: true };
    }
  }
}

// ---------------------------------------------------------------------------------------------
// Resources: help articles as msme://help/{id}
// ---------------------------------------------------------------------------------------------

export const HELP_URI_PREFIX = "msme://help/";

export async function listHelpResources(client: DbClient) {
  const rows = ((await query(
    client.from("help_article")
      .select("id,section_no,title,reviewed_on,status")
      .eq("status", "PUBLISHED")
      .order("section_no", { ascending: true })
      .limit(500),
    "help_article",
  )) ?? []) as any[];
  return rows.map((r) => ({
    uri: `${HELP_URI_PREFIX}${encodeURIComponent(r.id)}`,
    name: String(r.id),
    title: `§${r.section_no ?? ""} ${r.title}`.trim(),
    description: r.reviewed_on ? `Last reviewed ${r.reviewed_on}` : undefined,
    mimeType: "text/markdown",
  }));
}

export async function readHelpResource(client: DbClient, uri: string) {
  if (!uri.startsWith(HELP_URI_PREFIX)) return null;
  const id = decodeURIComponent(uri.slice(HELP_URI_PREFIX.length));
  if (!/^[A-Za-z0-9_.\-]{1,60}$/.test(id)) return null;
  const row = await query(
    client.from("help_article").select("id,section_no,title,body_md,version,reviewed_on").eq("id", id).maybeSingle(),
    "help_article",
  );
  if (!row) return null;
  const header = `# ${row.title}\n\n_Section ${row.section_no ?? "-"} · version ${row.version ?? "-"} · last reviewed ${row.reviewed_on ?? "-"}_\n\n`;
  return { contents: [{ uri, mimeType: "text/markdown", text: header + (row.body_md ?? "") }] };
}

export const RESOURCE_TEMPLATES = [
  {
    uriTemplate: "msme://help/{id}",
    name: "help_article",
    title: "MSME Compliance Reference article",
    description: "Help article / FAQ by id (e.g. s3, faq-a, glossary)",
    mimeType: "text/markdown",
  },
];

// ---------------------------------------------------------------------------------------------
// Prompts
// ---------------------------------------------------------------------------------------------

export interface PromptDef {
  name: string;
  title: string;
  description: string;
  arguments: { name: string; description: string; required: boolean }[];
  render(args: Record<string, string>): string;
}

export const PROMPTS: PromptDef[] = [
  {
    name: "msme1_readiness_check",
    title: "MSME-1 readiness check",
    description: "Check whether the half-yearly MSME-1 return can be filed from the Hub's data.",
    arguments: [
      { name: "company_code", description: "Company code (optional; default all in scope)", required: false },
      { name: "half", description: "Half-year, e.g. 2026-H2 (optional)", required: false },
    ],
    render: (a) =>
      `Run an MSME-1 readiness check${a.company_code ? ` for company ${a.company_code}` : ""}${a.half ? ` for ${a.half}` : ""}.\n` +
      `Steps: 1) search_help "MSME-1" and cite the article for what must be reported and the filing due dates. ` +
      `2) get_compliance_calendar (days_ahead 120) for the MSME-1 due date and status. ` +
      `3) get_data_quality_issues (no type) - unverified vendors, SAP mismatches and missing acceptance dates block a clean return. ` +
      `4) get_report_figures report_code MSME1 with params {company_code, half} - give amounts outstanding beyond 45 days and reasons. ` +
      `5) get_dashboard_summary for context. ` +
      `Finish with a READY / NOT READY verdict and a short checklist of blockers with counts. Use only tool figures.`,
  },
  {
    name: "explain_vendor_status",
    title: "Explain vendor status",
    description: "Explain why a vendor is (or is not) treated as MSE and what that means for payment terms.",
    arguments: [{ name: "udyam_no", description: "Udyam registration number", required: true }],
    render: (a) =>
      `Explain the MSME status of vendor ${a.udyam_no}.\n` +
      `Steps: 1) get_vendor_status with udyam_no ${a.udyam_no}. 2) search_help for the classification rule that applies ` +
      `(e.g. "upward change medium protection" or "trader PSL") and cite the article id. ` +
      `3) list_overdue_items with udyam_no ${a.udyam_no} to show any overdue items and interest so far. ` +
      `Explain in plain language: current status and since when, the rule applied, any SAP tag mismatch to fix, and the 45-day rule impact.`,
  },
  {
    name: "month_end_review",
    title: "Month-end review",
    description: "Month-end MSME payables review for a company code.",
    arguments: [{ name: "company_code", description: "Company code", required: true }],
    render: (a) =>
      `Prepare the month-end MSME review for company ${a.company_code}.\n` +
      `Steps: 1) get_dashboard_summary company_code ${a.company_code}. 2) list_overdue_items company_code ${a.company_code} ` +
      `(min_days 1, limit 10) - largest overdue items. 3) get_upcoming_dues company_code ${a.company_code} for the next 15 days. ` +
      `4) get_rate_history for the current month. 5) get_data_quality_issues. 6) get_compliance_calendar days_ahead 45. ` +
      `Summarise: overdue position and change vs trend, interest accrued this FY, 43B(h) risk, actions for AP/plants, data fixes, ` +
      `and filings due. Amounts in ₹ lakh/crore. Figures only from tools.`,
  },
];

export function getPrompt(name: string, args: Record<string, unknown> = {}) {
  const p = PROMPTS.find((x) => x.name === name);
  if (!p) return { error: `Unknown prompt: ${name}` } as const;
  const clean: Record<string, string> = {};
  for (const def of p.arguments) {
    const v = args[def.name];
    if (v === undefined || v === null || v === "") {
      if (def.required) return { error: `Missing required argument: ${def.name}` } as const;
      continue;
    }
    const s = String(v);
    if (!/^[A-Za-z0-9_\-]{1,40}$/.test(s)) return { error: `Invalid value for ${def.name}` } as const;
    clean[def.name] = s;
  }
  return {
    result: {
      description: p.description,
      messages: [{ role: "user", content: { type: "text", text: p.render(clean) } }],
    },
  } as const;
}
