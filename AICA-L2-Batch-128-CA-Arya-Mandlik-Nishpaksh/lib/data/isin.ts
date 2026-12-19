import "server-only";
import { createClient } from "@/lib/supabase/server";

export interface IsinRow { isin: string; company_name: string; symbol: string | null }

/** The whole ISIN master (about 2,650 companies), read in pages of 1,000 (the API's row limit). */
export async function loadIsinMaster(): Promise<IsinRow[]> {
  const supabase = await createClient();
  const out: IsinRow[] = [];
  for (let from = 0; ; from += 1000) {
    const { data, error } = await supabase.from("isin_master").select("isin, company_name, symbol")
      .order("company_name").order("isin").range(from, from + 999);
    if (error || !data) break;
    out.push(...(data as IsinRow[]));
    if (data.length < 1000) break;
  }
  return out;
}

const chunks = <T,>(a: T[]) => Array.from({ length: Math.ceil(a.length / 200) }, (_, i) => a.slice(i * 200, i * 200 + 200));

/** Look-ups for checking an upload: ISIN → company, and company name (lower case) → ISIN. */
export async function isinLookups(isins: string[], names: string[]) {
  const supabase = await createClient();
  const byIsin = new Map<string, string>();
  const byName = new Map<string, string>();
  for (const c of chunks([...new Set(isins.filter(Boolean))])) {
    const { data } = await supabase.from("isin_master").select("isin, company_name").in("isin", c);
    for (const r of (data ?? []) as IsinRow[]) byIsin.set(r.isin, r.company_name);
  }
  for (const c of chunks([...new Set(names.filter(Boolean))])) {
    const { data } = await supabase.from("isin_master").select("isin, company_name").in("company_name", c);
    for (const r of (data ?? []) as IsinRow[]) {
      byIsin.set(r.isin, r.company_name);
      if (!byName.has(r.company_name.toLowerCase())) byName.set(r.company_name.toLowerCase(), r.isin);
    }
  }
  return { byIsin, byName };
}
