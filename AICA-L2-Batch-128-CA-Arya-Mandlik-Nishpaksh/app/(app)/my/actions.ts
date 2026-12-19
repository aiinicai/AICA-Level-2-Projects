"use server";

import { headers } from "next/headers";
import { revalidatePath } from "next/cache";
import { createClient } from "@/lib/supabase/server";
import { requirePerson } from "@/lib/session";
import ExcelJS from "exceljs";
import { ruleMessage } from "@/lib/data/directory";
import { isinLookups } from "@/lib/data/isin";
import { checkRows, type BadRow, type GoodRow, type RawRow } from "@/lib/rules/holdings-upload";

type Result<T = null> = { ok: true; data: T } | { ok: false; error: string };

async function call<T>(fn: string, args: Record<string, unknown>, ...paths: string[]): Promise<Result<T>> {
  await requirePerson();
  const supabase = await createClient();
  const { data, error } = await supabase.rpc(fn, args);
  if (error) return { ok: false, error: ruleMessage(error) };
  for (const p of ["/home", "/my/declarations", ...paths]) revalidatePath(p);
  return { ok: true, data: data as T };
}

/** The address the declaration was submitted from (kept as evidence, R33). */
async function clientIp(): Promise<string | null> {
  const h = await headers();
  const ip = (h.get("x-forwarded-for") ?? h.get("x-real-ip") ?? "").split(",")[0].trim();
  return /^[0-9a-fA-F:.]+$/.test(ip) ? ip : null;
}

export async function saveDraftAction(requestId: string, answers: Record<string, unknown>) {
  return call("save_declaration_draft", { p_request: requestId, p_answers: answers });
}

export interface SubmitResult { declaration_id: string; sha256: string; has_conflict: boolean; conflicts_opened: number }

export async function submitDeclarationAction(requestId: string, answers: Record<string, unknown>, reply: string | null) {
  return call<SubmitResult>("submit_declaration", { p_request: requestId, p_answers: answers, p_reply: reply, p_ip: await clientIp() },
    "/audit-workspace", "/my/holdings");
}

export async function startAnnualAction() {
  return call<string>("start_annual_declaration", {});
}

export async function startChangeAction() {
  return call<string>("start_change_declaration", {});
}

export interface HoldingInput { id?: string; holder: string; isin: string; quantity: number | string; as_of: string }

export async function saveHoldingAction(h: HoldingInput) {
  return call<{ id: string; matches: string[] }>("save_holding", { p: h }, "/my/holdings");
}

export async function importHoldingsAction(rows: HoldingInput[]) {
  return call<number>("import_holdings", { p_rows: rows }, "/my/holdings");
}

export async function submitDivestmentAction(id: string, soldOn: string, quantity: number, proof: string) {
  return call<"verification" | "sold">("submit_divestment", { p_holding: id, p_sold_on: soldOn, p_quantity: quantity, p_proof: proof }, "/my/holdings");
}

/** Company search for the holdings picker: the NSE ISIN master, by name or ISIN. */
export interface CompanyHit { isin: string; company_name: string; symbol: string | null }

export async function searchCompanies(q: string): Promise<CompanyHit[]> {
  await requirePerson();
  const s = q.trim();
  if (s.length < 2) return [];
  const supabase = await createClient();
  const like = `%${s.replace(/[%_,()*]/g, " ")}%`;
  const { data } = await supabase.from("isin_master").select("isin, company_name, symbol")
    .or(`company_name.ilike.${like},isin.ilike.${like},symbol.ilike.${like}`).order("company_name").limit(12);
  // No client information here: whether a company is an audit client is only checked once the
  // holding is saved (Arya, Phase 3 review).
  return (data ?? []) as CompanyHit[];
}

export interface UploadCheck { file: string; read: number; good: GoodRow[]; bad: BadRow[] }

/** Read an uploaded holdings workbook and check every row (nothing is imported yet). */
export async function checkHoldingsUpload(form: FormData): Promise<Result<UploadCheck>> {
  await requirePerson();
  const file = form.get("file");
  if (!(file instanceof File) || file.size === 0) return { ok: false, error: "Choose the Excel file to upload." };
  if (file.size > 5 * 1024 * 1024) return { ok: false, error: "The file is larger than 5 MB." };
  if (!/\.xlsx$/i.test(file.name)) return { ok: false, error: "Upload the Excel template (.xlsx)." };
  const wb = new ExcelJS.Workbook();
  try {
    await wb.xlsx.load(await file.arrayBuffer());
  } catch {
    return { ok: false, error: "This file could not be read. Download the template, fill it in and upload it again." };
  }
  const ws = wb.getWorksheet("Holdings") ?? wb.worksheets[0];
  if (!ws) return { ok: false, error: "The workbook has no sheets." };
  const val = (v: ExcelJS.CellValue): unknown => {
    if (v && typeof v === "object" && !(v instanceof Date)) {
      if ("result" in v) return v.result ?? "";
      if ("richText" in v) return v.richText.map((t) => t.text).join("");
      if ("text" in v) return v.text;
      return "";
    }
    return v;
  };
  const rows: RawRow[] = [];
  ws.eachRow((row, n) => {
    if (n === 1 || n > 1001) return;
    const isin = String(val(row.getCell(3).value) ?? "");
    rows.push({ row: n, holder: val(row.getCell(1).value), company: val(row.getCell(2).value),
      isin: /^not in list$/i.test(isin) ? "" : isin, quantity: val(row.getCell(4).value), as_of: val(row.getCell(5).value) });
  });
  const { byIsin, byName } = await isinLookups(
    rows.map((r) => String(r.isin ?? "").trim().toUpperCase()),
    rows.map((r) => String(r.company ?? "").trim()),
  );
  const today = new Date(Date.now() + 330 * 60_000).toISOString().slice(0, 10);
  const r = checkRows(rows, byIsin, byName, today);
  if (r.read === 0) return { ok: false, error: "The file has no holdings in it. Fill in at least one row." };
  return { ok: true, data: { file: file.name, ...r } };
}
