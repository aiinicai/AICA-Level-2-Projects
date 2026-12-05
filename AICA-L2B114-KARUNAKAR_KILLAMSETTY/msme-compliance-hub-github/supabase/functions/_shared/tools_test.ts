// deno-lint-ignore-file no-explicit-any
// Tool registry tests with a fake supabase client. Run: deno test supabase/functions
import assert from "node:assert/strict";
import { READ_TOOLS, roundAmounts, ToolRegistry, validateArgs, WRITE_TOOLS } from "./tools.ts";
import { stripPersonalFields, stripPersonalFieldsText } from "./util.ts";
import { fakeClient } from "./testing.ts";

const tool = (n: string) => [...READ_TOOLS, ...WRITE_TOOLS].find((t) => t.name === n)!;
const parse = (r: { content: unknown }) => (typeof r.content === "string" ? r.content : r.content) as any;

function invoice(i: number, extra: Record<string, unknown> = {}) {
  return {
    id: i, doc_no: `51000${i}`, company_code: "1000", plant: "P100", vendor_name: `Vendor ${i % 7}`,
    udyam_no: `UDYAM-MH-01-00000${i % 7}`, bp_number: `BP${i % 7}`, outstanding: 1000.4 + i, interest_to_date: 10.456,
    days_overdue: i, status: "OVERDUE", gst_amount: 18, posting_date: "2026-01-01", gender: "F", ...extra,
  };
}

Deno.test("validation: required, types, coercion, enum, dates, unknown args, requireOneOf", () => {
  assert.deepEqual(validateArgs(tool("search_help"), {}).errors, ["query: is required"]);
  const ok = validateArgs(tool("search_help"), { query: "interest", limit: "5" });
  assert.equal(ok.ok, true);
  assert.equal(ok.value.limit, 5); // coerced
  assert.match(validateArgs(tool("search_help"), { query: "x y", limit: 99 }).errors[0], /<= 20/);
  assert.match(validateArgs(tool("search_help"), { query: "abc", foo: 1 }).errors[0], /foo: unknown argument/);
  assert.match(validateArgs(tool("search_vendors"), { text: "abc", status: "BIG" }).errors[0], /must be one of/);
  assert.match(validateArgs(tool("get_upcoming_dues"), { from: "2026-02-30" }).errors.join(), /date/);
  assert.match(validateArgs(tool("get_invoice_timeline"), { invoice_id: 1.5 }).errors[0], /expected integer/);
  assert.match(validateArgs(tool("get_vendor_status"), {}).errors[0], /udyam_no\s+OR\s+bp_number/);
  assert.equal(validateArgs(tool("get_vendor_status"), { bp_number: "100234" }).ok, true);
  assert.match(validateArgs(tool("calculate_interest"), { principal: 100 }).errors[0], /provide one of/);
  assert.equal(validateArgs(tool("calculate_interest"), {
    principal: 100000, appointed_day: "2026-05-01", end_date: "2026-11-29", payments: [{ date: "2026-06-01", amount: 5000 }],
  }).ok, true);
  assert.match(validateArgs(tool("calculate_interest"), {
    principal: 1, appointed_day: "2026-05-01", end_date: "2026-11-29", payments: [{ date: "x" }],
  }).errors.join(), /payments\[0\]\.amount: is required/);
  assert.equal(validateArgs(tool("search_help"), "nope").ok, false);
  assert.match(validateArgs(tool("get_help_article"), { article_id: "s3'; drop" }).errors[0], /invalid format/);
});

Deno.test("list_overdue_items trims rows, totals all fetched rows, rounds, keeps ids for links", async () => {
  const rows = Array.from({ length: 100 }, (_, i) => invoice(i + 1));
  const db = fakeClient({ rpc: { overdue_items: () => rows } });
  const reg = new ToolRegistry();
  const r = await reg.call(db, "list_overdue_items", { company_code: "1000", limit: 10 });
  assert.equal(r.isError, undefined);
  const c = parse(r);
  assert.equal(c.items.length, 10);
  assert.equal(c.summary.items_returned, 100);
  assert.equal(c.summary.maybe_more, true);
  assert.equal(c.items[0].outstanding, 1001); // rounded to rupees
  assert.equal(c.items[0].interest_to_date, 10.46); // interest 2 dp
  assert.equal(c.items[0].gender, undefined); // non-whitelisted fields dropped
  assert.equal(c.items[0].posting_date, undefined);
  const expectedTotal = rows.reduce((s, x) => s + x.outstanding, 0);
  assert.equal(c.summary.outstanding, Math.round(expectedTotal));
  assert.deepEqual(db.calls[0].args, { p_company_code: "1000", p_min_days: 1, p_limit: 100 }); // undefined args omitted
  assert.ok(r.links.some((l) => l.type === "invoice" && l.id === "1"));
  assert.ok(r.links.some((l) => l.type === "vendor"));
  assert.ok(JSON.stringify(r.content).length < 6000);
});

Deno.test("get_vendor_status resolves bp via vendor_bp", async () => {
  const db = fakeClient({
    tables: { vendor_bp: [{ bp_number: "100234", udyam_no: "UDYAM-KA-03-0000001", vendor_name: "Acme" }] },
    rpc: {
      vendor_status_explain: (a) => ({
        udyam_no: a.p_udyam_no, name: "Acme", status: "MSE", class: "Small", reason: "Small per FY 2026-27",
        history: Array.from({ length: 15 }, (_, i) => ({ fy: `20${10 + i}`, class_type: "Small" })), sap_tags: [], sap_mismatch: false,
        proprietor_name: "Should be dropped",
      }),
    },
  });
  const r = await new ToolRegistry().call(db, "get_vendor_status", { bp_number: "100234" });
  const c = parse(r);
  assert.equal(c.udyam_no, "UDYAM-KA-03-0000001");
  assert.equal(c.resolved_from, "bp 100234");
  assert.equal(c.history.length, 10);
  assert.equal(c.proprietor_name, undefined);
  assert.deepEqual(r.links, [{ type: "vendor", id: "UDYAM-KA-03-0000001", label: "Acme" }]);
  const miss = await new ToolRegistry().call(db, "get_vendor_status", { bp_number: "999" });
  assert.equal(miss.isError, true);
});

Deno.test("calculate_interest routes to invoice_interest or calc_interest_whatif", async () => {
  const slices = Array.from({ length: 50 }, (_, i) => ({ seg_from: "2026-01-01", interest: 1.23456, principal: 100000.49, annual_rate: 17.25, block_no: i }));
  const db = fakeClient({
    rpc: {
      invoice_interest: () => ({ total: 1234.567, days: 30, basis: "monthly", slices, doc_no: "5100001", vendor_name: "X", udyam_no: "U1" }),
      calc_interest_whatif: () => ({ total: 99.999, days: 10, basis: "monthly", slices: slices.slice(0, 2) }),
    },
  });
  const reg = new ToolRegistry();
  const a = parse(await reg.call(db, "calculate_interest", { invoice_id: 7 }));
  assert.equal(a.mode, "invoice");
  assert.equal(a.total, 1234.57);
  assert.equal(a.slices.length, 40);
  assert.match(a.slices_truncated, /40 of 50/);
  assert.equal(a.slices[0].principal, 100000);
  const b = await reg.call(db, "calculate_interest", { principal: 100000, appointed_day: "2026-05-01", end_date: "2026-11-29" });
  assert.equal(parse(b).mode, "what-if");
  assert.deepEqual(db.calls[1].args, { p_principal: 100000, p_appointed_day: "2026-05-01", p_end_date: "2026-11-29", p_payments: [] });
  const bad = await reg.call(db, "calculate_interest", { principal: 1, appointed_day: "2026-12-01", end_date: "2026-11-01" });
  assert.equal(bad.isError, true);
});

Deno.test("get_report_figures: required params per code, first 50 rows + row count", async () => {
  const db = fakeClient({
    rpc: {
      report_run: (a) => ({
        report_code: a.p_report_code, title: "MSME-1", params: a.p_params, generated_at: "2026-11-29T10:00:00Z",
        columns: [{ key: "udyam_no", label: "Udyam" }], summary: { amount: 5000000.4 }, notes: [],
        rows: Array.from({ length: 120 }, (_, i) => ({ udyam_no: `U${i}`, vendor_name: `V${i}`, amount: i + 0.5 })),
      }),
    },
    tables: { report_snapshot: [{ id: 9, report_code: "MSME1", status: "FROZEN", created_at: "x" }] },
  });
  const reg = new ToolRegistry();
  const miss = await reg.call(db, "get_report_figures", { report_code: "MSME1", params: { company_code: "1000" } });
  assert.equal(miss.isError, true);
  assert.match(String(miss.content), /half/);
  const r = await reg.call(db, "get_report_figures", { report_code: "MSME1", params: { company_code: "1000", half: "2026-H1" } });
  const c = parse(r);
  assert.equal(c.row_count, 120);
  assert.equal(c.rows.length, 50);
  assert.equal(c.summary.amount, 5000000);
  assert.equal(c.snapshot.id, 9);
  assert.deepEqual(c.columns, ["udyam_no"]);
  assert.ok(r.links.length <= 50);
});

Deno.test("get_data_quality_issues: counts + first 20", async () => {
  const list = (n: number, f: (i: number) => object) => Array.from({ length: n }, (_, i) => f(i));
  const db = fakeClient({
    rpc: {
      data_quality_issues: () => ({
        sap_mismatch: list(30, (i) => ({ udyam_no: `U${i}`, enterprise_name: `E${i}` })),
        missing_acceptance: list(3, (i) => ({ id: i + 1, doc_no: `D${i}` })),
        reverify_due: [], unverified: [], expired_sap_tag: [], counts: { sap_mismatch: 250 },
      }),
    },
  });
  const c = parse(await new ToolRegistry().call(db, "get_data_quality_issues", {}));
  assert.equal(c.counts.sap_mismatch, 250);
  assert.equal(c.counts.missing_acceptance, 3);
  assert.equal(c.records.sap_mismatch.length, 20);
  const one = parse(await new ToolRegistry().call(db, "get_data_quality_issues", { type: "missing_acceptance" }));
  assert.deepEqual(Object.keys(one.counts), ["missing_acceptance"]);
});

Deno.test("rate history filters approved + overlap; db errors become tool errors", async () => {
  const db = fakeClient({
    tables: {
      rate_master_v: [
        { id: 1, effective_from: "2025-06-06", effective_to: null, status: "APPROVED", msme_rate: 17.25, bank_rate: 5.75 },
        { id: 2, effective_from: "2026-12-01", effective_to: null, status: "PENDING", msme_rate: 16.5 },
      ],
    },
  });
  const c = parse(await new ToolRegistry().call(db, "get_rate_history", { from: "2026-04-01", to: "2026-11-29" }));
  assert.equal(c.rates.length, 1);
  const ops = db.calls[0].ops!.map((o) => o[0]);
  assert.ok(ops.includes("or") && ops.includes("lte") && ops.includes("eq"));
  const failing = fakeClient({ rpc: { search_help: () => ({ error: { message: "permission denied for function", code: "42501" } }) } });
  const r = await new ToolRegistry().call(failing, "search_help", { query: "rate" });
  assert.equal(r.isError, true);
  assert.match(String(r.content), /Not permitted/);
});

Deno.test("write tools: hidden unless enabled; require confirmed: true", async () => {
  assert.equal(new ToolRegistry().list().some((t) => t.name === "create_action_task"), false);
  assert.equal(new ToolRegistry().isKnownDisabled("send_reminder"), true);
  const reg = new ToolRegistry({ enableWriteTools: true });
  assert.equal(reg.list().filter((t) => ["create_action_task", "add_task_comment", "send_reminder"].includes(t.name)).length, 3);
  const db = fakeClient({ rpc: { task_create: () => 42, task_update: () => null } });
  const p = await reg.call(db, "create_action_task", { title: "Chase GRN", invoice_id: 5 });
  assert.equal(parse(p).confirmation_required, true);
  assert.equal(db.calls.length, 0); // nothing written
  const ok = await reg.call(db, "create_action_task", { title: "Chase GRN", invoice_id: 5, confirmed: true });
  assert.equal(parse(ok).task_id, 42);
  await reg.call(db, "send_reminder", { task_id: 3, confirmed: true });
  assert.equal(db.calls[1].name, "task_update");
  assert.match(String(db.calls[1].args!.p_comment), /^Reminder:/);
  const unconfirmedComment = await reg.call(db, "add_task_comment", { task_id: 3, comment: "x", confirmed: false });
  assert.equal(parse(unconfirmedComment).confirmation_required, true);
  assert.equal(db.calls.length, 2);
});

Deno.test("PII stripping and rounding helpers", () => {
  const v = stripPersonalFields({ a: 1, gender: "M", nested: [{ social_category: "GEN", proprietor_name: "X", ok: true }] });
  assert.deepEqual(v, { a: 1, nested: [{ ok: true }] });
  assert.equal(stripPersonalFieldsText('{"owner_name":"x","b":2}'), '{"b":2}');
  assert.equal(stripPersonalFieldsText("plain text"), "plain text");
  assert.deepEqual(roundAmounts({ outstanding: 10.6, msme_rate: 17.2549, doc_no: "5100.55" }), { outstanding: 11, msme_rate: 17.25, doc_no: "5100.55" });
});
