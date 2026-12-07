// In-memory backend for demo mode (VITE_USE_MOCK=true). All data is SAMPLE data.
import { ApiError, type AuthSession, type Backend, type Filter, type ListOptions } from '@/api/backend';
import type {
  ChatResponse,
  DashboardSummary,
  InterestRunItem,
  InvoiceTimeline,
  InvoiceV,
  Me,
  Role,
  VendorStatusExplain,
  VendorV,
} from '@/api/types';
import { addDays, diffDays, fyEnd, fyStart, monthKey, todayISO, addMonths } from '@/lib/dates';
import { calcSec16 } from '@/lib/interest';
import * as D from './data';
import { mockReport } from './reports';

const delay = (ms = 180) => new Promise((r) => setTimeout(r, ms));
const T = () => todayISO();
const now = () => new Date().toISOString();

const ROLE_KEY = 'mock_role';
export function getMockRole(): Role {
  try {
    return (localStorage.getItem(ROLE_KEY) as Role) || 'ADMIN';
  } catch {
    return 'ADMIN';
  }
}
export function setMockRole(r: Role) {
  try {
    localStorage.setItem(ROLE_KEY, r);
  } catch {
    /* ignore */
  }
}
const SIGNED_KEY = 'mock_signed_in';

function me(): Me {
  const role = getMockRole();
  const u = D.users.find((x) => x.role === role) ?? D.users[0];
  return { id: u.id, email: u.email, full_name: `${u.full_name ?? ''} [sample]`, role, company_codes: u.company_codes, plants: u.plants, active: true };
}

function settingValue<T>(key: string, fallback: T): T {
  const s = D.settings.find((x) => x.key === key);
  return (s?.value as T) ?? fallback;
}

function approvedRates() {
  return D.rates.filter((r) => r.status === 'APPROVED');
}

function scopeInvoices(rows: InvoiceV[]): InvoiceV[] {
  const m = me();
  return rows.filter((r) => (!m.plants?.length || m.plants.includes(r.plant ?? '')) && (!m.company_codes?.length || m.company_codes.includes(r.company_code)));
}

function vendorV(): VendorV[] {
  const today = T();
  return D.vendors.map((v) => {
    const bps = D.vendorBps.filter((b) => b.udyam_no === v.udyam_no);
    const inv = D.invoices.filter((i) => i.udyam_no === v.udyam_no);
    const tag = bps[0];
    const tagClass = tag?.sap_id_type === 'MSME01' ? 'Micro' : tag?.sap_id_type === 'MSME02' ? 'Small' : tag?.sap_id_type === 'MSME03' ? 'Medium' : null;
    const expired = !!tag?.sap_valid_to && tag.sap_valid_to < today;
    const od = inv.filter((i) => i.status === 'OVERDUE');
    return {
      ...v,
      bp_numbers: bps.map((b) => b.bp_number),
      sap_tag_class: tagClass,
      sap_tag_valid_to: tag?.sap_valid_to ?? null,
      sap_mismatch: expired || (!!v.derived_class && !!tagClass && tagClass !== v.derived_class && v.derived_status !== 'MED-PROTECTED'),
      open_amount: inv.reduce((s, i) => s + (i.outstanding ?? 0), 0),
      overdue_amount: od.reduce((s, i) => s + (i.outstanding ?? 0), 0),
      overdue_count: od.length,
    };
  });
}

function runItems(runId: number): InterestRunItem[] {
  const run = D.runs.find((r) => r.id === runId);
  if (!run) return [];
  const items: InterestRunItem[] = [];
  for (const inv of D.invoices) {
    if (!inv.in_scope || !inv.appointed_day || inv.company_code !== run.company_code) continue;
    if (inv.appointed_day >= run.period_to) continue;
    const end = inv.last_payment_date && inv.last_payment_date <= run.period_to ? inv.last_payment_date : run.period_to;
    if (end <= inv.appointed_day) continue;
    if (inv.last_payment_date && inv.last_payment_date < run.period_from) continue;
    const rates = approvedRates();
    const cum = calcSec16(inv.net_payable ?? 0, inv.appointed_day, end, [], rates, settingValue('part_month_basis', 'CALENDAR'));
    const before = run.period_from > inv.appointed_day ? calcSec16(inv.net_payable ?? 0, inv.appointed_day, addDays(run.period_from, -1) < end ? addDays(run.period_from, -1) : end, [], rates).total : 0;
    const used = [...new Set(cum.slices.map((s) => s.annual_rate.toFixed(2) + '%'))].join(' -> ');
    items.push({
      run_id: runId,
      invoice_id: inv.id,
      vendor_name: inv.vendor_name,
      udyam_no: inv.udyam_no,
      doc_no: inv.doc_no,
      appointed_day: inv.appointed_day,
      end_date: end,
      principal: inv.net_payable ?? 0,
      interest_period: Math.max(0, cum.total - before),
      interest_cumulative: cum.total,
      rates: `${used} x ${(diffDays(inv.appointed_day, end) / 30).toFixed(1)} m`,
    });
  }
  return items;
}

function dashboard(args: Record<string, unknown>): DashboardSummary {
  const asOn = (args.p_as_on as string) || T();
  let inv = scopeInvoices(D.invoices).filter((i) => i.in_scope);
  if (args.p_company_code) inv = inv.filter((i) => i.company_code === args.p_company_code);
  if (args.p_plant) inv = inv.filter((i) => i.plant === args.p_plant);
  const open = inv.filter((i) => (i.outstanding ?? 0) > 0);
  const sum = (a: InvoiceV[]) => a.reduce((s, i) => s + (i.outstanding ?? 0), 0);
  const od = open.filter((i) => i.status === 'OVERDUE');
  const due7 = open.filter((i) => i.status === 'DUE_SOON');
  const buckets = ['Unbilled', 'Not due', '<1 yr', '1-2 yrs', '2-3 yrs', '>3 yrs'];
  const ageing = buckets.map((b) => ({ bucket: b, undisputed: 0, disputed: 0 }));
  for (const i of open) {
    let idx = 1;
    if (i.appointed_day && i.appointed_day < asOn) {
      const d = diffDays(i.appointed_day, asOn);
      idx = d < 365 ? 2 : d < 730 ? 3 : d < 1095 ? 4 : 5;
    }
    ageing[idx][i.dispute_flag ? 'disputed' : 'undisputed'] += i.outstanding ?? 0;
  }
  const byPlant = new Map<string, { plant: string; name: string; amount: number; count: number }>();
  for (const i of od) {
    const k = i.plant ?? '-';
    const e = byPlant.get(k) ?? { plant: k, name: i.plant_name ?? k, amount: 0, count: 0 };
    e.amount += i.outstanding ?? 0;
    e.count++;
    byPlant.set(k, e);
  }
  const byVendor = new Map<string, { udyam_no: string; name: string; amount: number; count: number; max_days: number }>();
  for (const i of od) {
    const k = i.udyam_no ?? '-';
    const e = byVendor.get(k) ?? { udyam_no: k, name: i.vendor_name ?? k, amount: 0, count: 0, max_days: 0 };
    e.amount += i.outstanding ?? 0;
    e.count++;
    e.max_days = Math.max(e.max_days, i.days_overdue ?? 0);
    byVendor.set(k, e);
  }
  const trend = Array.from({ length: 6 }, (_, k) => {
    const m = monthKey(addMonths(asOn, k - 5));
    const factor = 0.6 + k * 0.08;
    return {
      month: m,
      overdue_amount: Math.round(sum(od) * factor),
      paid_late_amount: inv.filter((i) => i.status === 'PAID_LATE' && monthKey(i.last_payment_date ?? '') === m).reduce((s, i) => s + (i.paid_amount ?? 0), 0),
    };
  });
  const fyS = fyStart(asOn);
  const interestFy = inv.reduce((s, i) => {
    if (!i.appointed_day || !(i.days_overdue && i.days_overdue > 0)) return s;
    const end = i.last_payment_date ?? asOn;
    if (end < fyS) return s;
    return s + (i.interest_to_date ?? 0);
  }, 0);
  const vv = vendorV();
  return {
    as_on: asOn,
    mse_outstanding: { amount: sum(open), count: open.length },
    due_7: { amount: sum(due7), count: due7.length },
    overdue: { amount: sum(od), count: od.length, vendors: new Set(od.map((i) => i.udyam_no)).size },
    interest_fy: interestFy,
    risk_43bh: sum(open.filter((i) => i.gl_type === 'REVENUE' && (i.appointed_day ?? '9999') <= fyEnd(asOn))),
    rate_current: approvedRates().filter((r) => r.effective_from <= asOn).sort((a, b) => b.effective_from.localeCompare(a.effective_from))[0]?.msme_rate ?? null,
    ageing,
    by_plant: [...byPlant.values()].sort((a, b) => b.amount - a.amount),
    top_vendors: [...byVendor.values()].sort((a, b) => b.amount - a.amount).slice(0, 8),
    trend,
    data_quality: {
      sap_mismatch: vv.filter((v) => v.sap_mismatch).length,
      missing_acceptance: D.invoices.filter((i) => i.status === 'NO_ACCEPTANCE').length,
      reverify_due: vv.filter((v) => v.reverify_due && v.reverify_due <= asOn).length,
      unverified: vv.filter((v) => v.derived_status === 'UNVERIFIED').length,
    },
    calendar: D.events
      .filter((e) => e.status !== 'DONE' || diffDays(e.due_date, asOn) < 45)
      .sort((a, b) => a.due_date.localeCompare(b.due_date))
      .slice(0, 6)
      .map((e) => ({ id: e.id, title: e.title, due_date: e.due_date, status: e.status, days_left: diffDays(asOn, e.due_date) })),
    last_import: { feed: D.batches[1].feed, created_at: D.batches[1].created_at },
  };
}

function timeline(id: number): InvoiceTimeline {
  const inv = D.invoices.find((i) => i.id === id);
  if (!inv) throw new ApiError('Invoice not found');
  const ev: InvoiceTimeline['events'] = [];
  const push = (date: string | null, event: string, detail: string | null = null) => date && ev.push({ date, event, detail });
  push(inv.invoice_date, 'Invoice', `Ref ${inv.invoice_ref}, ${inv.gross_amount?.toLocaleString('en-IN')}`);
  push(inv.posting_date, 'MIRO posted', `Doc ${inv.doc_no}`);
  push(inv.delivery_date, 'GRN / delivery', `PO ${inv.po_number}`);
  push(inv.objection_date, 'QC objection', null);
  push(inv.defect_cleared_date, 'Defect cleared', null);
  push(inv.acceptance_date, 'Acceptance', `Source: ${inv.acceptance_source}`);
  push(inv.appointed_day, 'Appointed day', `${inv.credit_days} credit days`);
  const t = D.tasks.find((x) => x.invoice_id === id);
  if (t && t.escalation_level > 0) push(addDays(inv.appointed_day ?? T(), 30), `Escalated (level ${t.escalation_level})`, t.owner_group);
  for (const a of D.allocations.filter((x) => x.invoice_id === id)) push(a.clearing_date, 'Payment', `${a.mode} ${a.clearing_doc}`);
  ev.sort((a, b) => (a.date ?? '').localeCompare(b.date ?? ''));
  return { invoice: inv, events: ev, interest_to_date: inv.interest_to_date, tasks: D.tasks.filter((x) => x.invoice_id === id) };
}

function applyFilter(row: Record<string, unknown>, f: Filter): boolean {
  const v = row[f.col];
  switch (f.op) {
    case 'eq': return String(v) === String(f.value);
    case 'neq': return String(v) !== String(f.value);
    case 'in': return (f.value as unknown[]).map(String).includes(String(v));
    case 'ilike': return String(v ?? '').toLowerCase().includes(String(f.value).toLowerCase());
    case 'gte': return v != null && String(v) >= String(f.value) && (typeof v !== 'number' || v >= Number(f.value));
    case 'lte': return v != null && (typeof v === 'number' ? v <= Number(f.value) : String(v) <= String(f.value));
    case 'gt': return v != null && (typeof v === 'number' ? v > Number(f.value) : String(v) > String(f.value));
    case 'lt': return v != null && (typeof v === 'number' ? v < Number(f.value) : String(v) < String(f.value));
    case 'contains': {
      const want = Array.isArray(f.value) ? f.value : [f.value];
      return Array.isArray(v) && want.every((w) => (v as unknown[]).includes(w));
    }
    case 'is_null': return v == null;
    case 'not_null': return v != null;
  }
}

function table(name: string): Record<string, unknown>[] {
  const m = me();
  const map: Record<string, () => unknown[]> = {
    company: () => D.companies,
    plant: () => D.plants,
    app_user: () => (m.role === 'ADMIN' ? D.users : D.users.filter((u) => u.id === m.id)),
    vendor: () => D.vendors,
    vendor_v: vendorV,
    udyam_classification: () => D.classifications,
    vendor_bp: () => D.vendorBps,
    vendor_document: () => D.vendorDocs,
    rate_master_v: () => D.rates,
    app_setting: () => D.settings,
    invoice_v: () => scopeInvoices(D.invoices),
    payment_allocation: () => D.allocations,
    interest_run: () => D.runs,
    interest_run_item_v: () => D.runs.flatMap((r) => runItems(r.id)),
    action_task_v: () => D.tasks.filter((t) => !m.plants?.length || !t.plant || m.plants.includes(t.plant)),
    task_comment: () => D.comments,
    reason_code: () => D.reasonCodes,
    compliance_event: () => D.events,
    report_snapshot: () => D.snapshots,
    import_batch: () => D.batches,
    import_error: () => D.importErrors,
    help_article: () => D.help,
    notification: () => D.notifications.filter((n) => n.user_id === m.id || n.role === m.role || (!n.user_id && (n.role === 'AP' || !n.role))),
    audit_log: () => D.audit,
  };
  const f = map[name];
  if (!f) throw new ApiError(`Mock: unknown table ${name}`);
  return f() as Record<string, unknown>[];
}

function requireRole(...roles: Role[]) {
  if (!roles.includes(getMockRole())) throw new ApiError(`Not allowed for role ${getMockRole()} (sample server check)`, '42501');
}

const listeners = new Set<(s: AuthSession | null) => void>();
function session(): AuthSession | null {
  try {
    if (localStorage.getItem(SIGNED_KEY) !== '1') return null;
  } catch {
    /* default signed in */
  }
  return { access_token: 'mock-token', email: me().email, user_id: me().id };
}

export function createMockBackend(): Backend {
  const rpcs: Record<string, (a: Record<string, unknown>) => unknown> = {
    me: () => me(),
    dashboard_summary: dashboard,
    invoice_timeline: (a) => timeline(Number(a.p_invoice_id)),
    calc_interest_whatif: (a) =>
      calcSec16(
        Number(a.p_principal),
        String(a.p_appointed_day),
        String(a.p_end_date),
        (a.p_payments as { date: string; amount: number }[]) ?? [],
        approvedRates(),
        settingValue('part_month_basis', 'CALENDAR'),
      ),
    invoice_interest: (a) => {
      const inv = D.invoices.find((i) => i.id === Number(a.p_invoice_id));
      if (!inv) throw new ApiError('Invoice not found');
      if (!inv.appointed_day) return { total: 0, days: 0, basis: 'CALENDAR', slices: [], ...inv };
      const end = inv.last_payment_date ?? String(a.p_as_on ?? T());
      return { ...inv, ...calcSec16(inv.net_payable ?? 0, inv.appointed_day, end, [], approvedRates(), settingValue('part_month_basis', 'CALENDAR')) };
    },
    vendor_status_explain: (a): VendorStatusExplain => {
      const v = vendorV().find((x) => x.udyam_no === a.p_udyam_no);
      if (!v) throw new ApiError('Vendor not found');
      return {
        udyam_no: v.udyam_no,
        name: v.enterprise_name,
        status: v.derived_status ?? 'UNVERIFIED',
        class: v.derived_class,
        reason: v.status_reason,
        status_from: v.status_from,
        protected_till: v.protected_till,
        history: D.classifications.filter((c) => c.udyam_no === v.udyam_no).map((c) => ({ fy: c.fy, class_type: c.class_type, class_date: c.class_date })),
        sap_tags: D.vendorBps.filter((b) => b.udyam_no === v.udyam_no).map((b) => ({ bp_number: b.bp_number, sap_id_type: b.sap_id_type, sap_valid_to: b.sap_valid_to })),
        sap_mismatch: !!v.sap_mismatch,
      };
    },
    vendor_update: (a) => {
      requireRole('ADMIN', 'MDM');
      const v = D.vendors.find((x) => x.udyam_no === a.p_udyam_no);
      if (!v) throw new ApiError('Vendor not found');
      Object.assign(v, a.p_patch as object, { updated_at: now() });
    },
    task_update: (a) => {
      if (getMockRole() === 'VIEWER') throw new ApiError('Read-only role');
      const t = D.tasks.find((x) => x.id === Number(a.p_task_id));
      if (!t) throw new ApiError('Task not found');
      if (a.p_status) {
        t.status = a.p_status as typeof t.status;
        t.closed_at = t.status === 'CLOSED' ? now() : null;
      }
      if (a.p_reason_code !== undefined && a.p_reason_code !== null) t.reason_code = String(a.p_reason_code) || null;
      if (a.p_owner_group) t.owner_group = String(a.p_owner_group);
      if (a.p_comment) {
        D.comments.push({ id: D.comments.length + 100, task_id: t.id, user_id: me().id, user_name: me().full_name, body: String(a.p_comment), created_at: now() });
        t.comment_count = (t.comment_count ?? 0) + 1;
      }
      t.updated_at = now();
    },
    refresh_all: () => {
      requireRole('ADMIN', 'AP');
      return { vendors: D.vendors.length, invoices: D.invoices.length, tasks_opened: 0, tasks_closed: 0, notifications: 0 };
    },
    save_rate: (a) => {
      requireRole('ADMIN');
      const repo = Number(a.p_repo_rate);
      const spread = Number(a.p_msf_spread ?? 0.25);
      const bank = a.p_bank_rate != null ? Number(a.p_bank_rate) : repo + spread;
      const mult = Number(a.p_multiplier ?? 3);
      const id = Math.max(...D.rates.map((r) => r.id)) + 1;
      D.rates.push({ id, effective_from: String(a.p_effective_from), effective_to: null, repo_rate: repo, msf_spread: spread, bank_rate: bank, multiplier: mult, msme_rate: Math.round(bank * mult * 100) / 100, reference: (a.p_reference as string) ?? null, status: 'PENDING', created_by: me().id, approved_by: null, approved_at: null, locked: false });
      return id;
    },
    approve_rate: (a) => {
      requireRole('APPROVER');
      const r = D.rates.find((x) => x.id === Number(a.p_id));
      if (!r) throw new ApiError('Rate not found');
      if (r.created_by === me().id) throw new ApiError('Approver must differ from maker');
      r.status = a.p_approve ? 'APPROVED' : 'REJECTED';
      r.approved_by = me().id;
      r.approved_at = now();
      if (r.status === 'APPROVED') {
        const sorted = approvedRates().sort((x, y) => x.effective_from.localeCompare(y.effective_from));
        sorted.forEach((x, i) => (x.effective_to = sorted[i + 1] ? addDays(sorted[i + 1].effective_from, -1) : null));
      }
    },
    update_setting: (a) => {
      requireRole('ADMIN');
      const s = D.settings.find((x) => x.key === a.p_key);
      if (s) s.value = a.p_value;
      else D.settings.push({ key: String(a.p_key), value: a.p_value, description: null });
    },
    create_interest_run: (a) => {
      requireRole('ADMIN', 'AP');
      const id = Math.max(...D.runs.map((r) => r.id)) + 1;
      D.runs.unshift({ id, run_type: a.p_run_type as 'ADHOC', company_code: String(a.p_company_code), period_from: String(a.p_period_from), period_to: String(a.p_period_to), status: 'DRAFT', totals: null, created_by: me().id, created_at: now(), submitted_by: null, submitted_at: null, decided_by: null, decided_at: null, decision_note: null });
      const items = runItems(id);
      D.runs[0].totals = {
        items: items.length,
        principal_delayed: items.reduce((s, i) => s + i.principal, 0),
        interest_period: items.reduce((s, i) => s + i.interest_period, 0),
        interest_cumulative: items.reduce((s, i) => s + i.interest_cumulative, 0),
      };
      return id;
    },
    submit_interest_run: (a) => {
      requireRole('ADMIN', 'AP');
      const r = D.runs.find((x) => x.id === Number(a.p_run_id))!;
      r.status = 'SUBMITTED';
      r.submitted_by = me().id;
      r.submitted_at = now();
    },
    decide_interest_run: (a) => {
      requireRole('APPROVER');
      const r = D.runs.find((x) => x.id === Number(a.p_run_id))!;
      r.status = a.p_approve ? 'FROZEN' : 'REJECTED';
      r.decided_by = me().id;
      r.decided_at = now();
      r.decision_note = (a.p_note as string) ?? null;
    },
    report_run: (a) => mockReport(String(a.p_report_code), (a.p_params as Record<string, unknown>) ?? {}),
    report_freeze: (a) => {
      requireRole('APPROVER', 'ADMIN');
      const data = mockReport(String(a.p_report_code), (a.p_params as Record<string, unknown>) ?? {});
      const frozen = getMockRole() === 'APPROVER';
      const id = D.snapshots.length + 1;
      D.snapshots.unshift({ id, report_code: String(a.p_report_code), company_code: ((a.p_params as Record<string, unknown>)?.company_code as string) ?? null, params: a.p_params as Record<string, unknown>, data, status: frozen ? 'FROZEN' : 'DRAFT', created_by: me().id, created_at: now(), frozen_by: frozen ? me().id : null, frozen_at: frozen ? now() : null });
      return id;
    },
    search_help: (a) => {
      const q = String(a.p_query ?? '').toLowerCase().trim();
      if (!q) return [];
      return D.help
        .map((h) => {
          const body = h.body_md.toLowerCase();
          const idx = body.indexOf(q);
          const rank = (h.title.toLowerCase().includes(q) ? 2 : 0) + (idx >= 0 ? 1 : 0);
          const snippet = idx >= 0 ? '...' + h.body_md.slice(Math.max(0, idx - 40), idx + 80).replace(/\n/g, ' ') + '...' : h.title;
          return { id: h.id, section_no: h.section_no, title: h.title, snippet, rank };
        })
        .filter((x) => x.rank > 0)
        .sort((x, y) => y.rank - x.rank)
        .slice(0, Number(a.p_limit ?? 8));
    },
    calendar_update: (a) => {
      requireRole('ADMIN', 'AP');
      const e = D.events.find((x) => x.id === Number(a.p_id))!;
      e.status = a.p_status as typeof e.status;
      if (a.p_notes != null) e.notes = String(a.p_notes);
      if (a.p_evidence_path != null) e.evidence_path = String(a.p_evidence_path);
    },
    user_upsert: (a) => {
      requireRole('ADMIN');
      let u = D.users.find((x) => x.email.toLowerCase() === String(a.p_email).toLowerCase());
      if (!u) {
        u = { id: `u-${D.users.length + 1}`, email: String(a.p_email), full_name: null, role: 'VIEWER', company_codes: null, plants: null, active: false };
        D.users.push(u);
      }
      Object.assign(u, { full_name: a.p_full_name, role: a.p_role, company_codes: a.p_company_codes ?? null, plants: a.p_plants ?? null, active: a.p_active ?? true });
      return u.id;
    },
    import_feed: (a) => {
      requireRole('ADMIN', 'AP', 'MDM');
      const rows = (a.p_rows as Record<string, unknown>[]) ?? [];
      const errors = rows.flatMap((r, i) => (Object.values(r).every((x) => x === null || x === '') ? [{ row_no: i + 1, message: 'Empty row' }] : [])).slice(0, 50);
      const id = Math.max(...D.batches.map((b) => b.id)) + 1;
      D.batches.unshift({ id, feed: String(a.p_feed), file_name: String(a.p_file_name ?? ''), source: 'UPLOAD', row_count: rows.length, inserted: rows.length - errors.length, updated: 0, error_count: errors.length, control_total: null, status: errors.length ? 'PARTIAL' : 'OK', created_by: me().email, created_at: now() });
      for (const e of errors) D.importErrors.push({ batch_id: id, row_no: e.row_no, message: e.message, payload: rows[e.row_no - 1] });
      return { batch_id: id, row_count: rows.length, inserted: rows.length - errors.length, updated: 0, error_count: errors.length, errors };
    },
    notifications_mark_read: (a) => {
      for (const id of (a.p_ids as number[]) ?? []) {
        const n = D.notifications.find((x) => x.id === id);
        if (n && !n.read_at) n.read_at = now();
      }
    },
    task_create: () => 0,
    help_save: () => undefined,
  };

  return {
    kind: 'mock',
    async list<T>(name: string, opts: ListOptions = {}) {
      await delay();
      let rows = table(name);
      for (const f of opts.filters ?? []) rows = rows.filter((r) => applyFilter(r, f));
      if (opts.search?.text.trim()) {
        const t = opts.search.text.toLowerCase();
        rows = rows.filter((r) => opts.search!.cols.some((c) => String(r[c] ?? '').toLowerCase().includes(t)));
      }
      for (const o of [...(opts.order ?? [])].reverse()) {
        rows = [...rows].sort((a, b) => {
          const x = a[o.col];
          const y = b[o.col];
          if (x == null && y == null) return 0;
          if (x == null) return 1;
          if (y == null) return -1;
          const c = typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y));
          return o.asc === false ? -c : c;
        });
      }
      const count = rows.length;
      if (opts.range) rows = rows.slice(opts.range[0], opts.range[1] + 1);
      return { rows: structuredClone(rows) as T[], count: opts.count ? count : null };
    },
    async rpc<T>(fn: string, args: Record<string, unknown> = {}) {
      await delay(250);
      const h = rpcs[fn];
      if (!h) throw new ApiError(`Mock: rpc ${fn} not implemented`);
      return structuredClone(h(args) ?? null) as T;
    },
    async insert<T>(name: string, row: Record<string, unknown>) {
      await delay();
      if (name === 'vendor_document') {
        requireRole('ADMIN', 'MDM');
        const doc = { id: D.vendorDocs.length + 1, uploaded_by: me().email, uploaded_at: now(), ...row } as (typeof D.vendorDocs)[number];
        D.vendorDocs.push(doc);
        return doc as T;
      }
      throw new ApiError(`Mock: insert into ${name} not supported`);
    },
    async upload(_bucket, path) {
      await delay(400);
      return path;
    },
    async signedUrl() {
      return 'data:text/plain;charset=utf-8,' + encodeURIComponent('SAMPLE document placeholder (mock mode - no storage).');
    },
    async callFunction<T>(name: string, body: unknown) {
      await delay(900);
      if (name === 'admin-users') {
        const b = body as { email?: string };
        return { ok: true, email: b.email ?? '', temp_password: 'Sample#Temp42' } as T;
      }
      if (name !== 'chat') throw new ApiError(`Mock: function ${name} not available`);
      const msg = String((body as { message?: string }).message ?? '').toLowerCase();
      const res: ChatResponse = { session_id: (body as { session_id?: string }).session_id ?? crypto.randomUUID(), answer: '', citations: [], tools_used: [] };
      if (/weather|cricket|movie|joke|stock/.test(msg)) {
        res.answer = 'I can only help with MSME Compliance Hub topics: vendors, dues, interest, reports and the compliance reference.';
      } else if (/interest|rate/.test(msg)) {
        res.answer = `**Sample answer (mock mode).** Sec 16 interest is compound with monthly rests at 3x the RBI bank rate. The current MSME rate in the rate master is **17.25%** p.a. (from 01-Oct-2026, placeholder).\n\nFor *Premier Cryogenics* inv 9087 interest to date is shown on the invoice page.`;
        res.citations = [{ type: 'help', id: 's3', label: 'Ref Sec 3 - Sec 16' }, { type: 'invoice', id: 1001, label: 'Inv 9087' }];
        res.tools_used = ['get_rate_history', 'calculate_interest'];
      } else {
        const od = D.invoices.filter((i) => i.status === 'OVERDUE');
        res.answer = `**Sample answer (mock mode).** There are **${od.length}** overdue MSE items in the sample data. The largest is with *PREMIER CRYOGENICS LIMITED*.`;
        res.citations = [{ type: 'vendor', id: 'UDYAM-AS-03-0001587', label: 'Premier Cryogenics' }, { type: 'help', id: 's10', label: 'Ref Sec 10' }];
        res.tools_used = ['list_overdue_items'];
      }
      return res as T;
    },
    auth: {
      async getSession() {
        return session();
      },
      onChange(cb) {
        listeners.add(cb);
        return () => listeners.delete(cb);
      },
      async signInMicrosoft() {
        try { localStorage.setItem(SIGNED_KEY, '1'); } catch { /* ignore */ }
        listeners.forEach((l) => l(session()));
      },
      async signInEmail() {
        try { localStorage.setItem(SIGNED_KEY, '1'); } catch { /* ignore */ }
        listeners.forEach((l) => l(session()));
      },
      async signInPassword() {
        try { localStorage.setItem(SIGNED_KEY, '1'); } catch { /* ignore */ }
        listeners.forEach((l) => l(session()));
      },
      async updatePassword() {
        await delay(300);
      },
      async signOut() {
        try { localStorage.removeItem(SIGNED_KEY); } catch { /* ignore */ }
        listeners.forEach((l) => l(null));
      },
    },
  };
}
