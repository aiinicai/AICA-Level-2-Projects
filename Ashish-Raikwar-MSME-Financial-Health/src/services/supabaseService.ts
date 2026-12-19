import { createClient, SupabaseClient } from '@supabase/supabase-js';
import { CompanyWorkspace } from '../types/financial';

let cachedClient: SupabaseClient | null = null;

export function isSupabaseConfigured(): boolean {
  const url = import.meta.env.VITE_SUPABASE_URL as string | undefined;
  const anonKey = import.meta.env.VITE_SUPABASE_ANON_KEY as string | undefined;
  return Boolean(url && anonKey && url.startsWith('https://'));
}

export function getSupabaseClient(): SupabaseClient | null {
  if (!isSupabaseConfigured()) return null;
  if (!cachedClient) {
    cachedClient = createClient(
      import.meta.env.VITE_SUPABASE_URL as string,
      import.meta.env.VITE_SUPABASE_ANON_KEY as string
    );
  }
  return cachedClient;
}

export async function syncCompanyToSupabase(
  company: CompanyWorkspace
): Promise<{ ok: boolean; message: string }> {
  const client = getSupabaseClient();
  if (!client) {
    return {
      ok: false,
      message: 'Supabase environment variables (VITE_SUPABASE_URL / VITE_SUPABASE_ANON_KEY) are not configured.',
    };
  }
  const { data: sessionData, error: authErr } = await client.auth.getSession();
  if (authErr || !sessionData.session) {
    return {
      ok: false,
      message: 'Sign in with a Supabase authenticated session before syncing cloud records.',
    };
  }
  const userId = sessionData.session.user.id;

  const { error: companyErr } = await client.from('companies').upsert({
    id: company.profile.id,
    owner_id: userId,
    name: company.profile.name,
    industry: company.profile.industry,
    constitution: company.profile.constitution,
    financial_year: company.profile.financialYear,
    state: company.profile.state,
    description: company.profile.description,
    analysis_date: company.profile.analysisDate,
    is_demo: Boolean(company.profile.isDemo),
    updated_at: new Date().toISOString(),
  });

  if (companyErr) {
    return { ok: false, message: `Company sync error: ${companyErr.message}` };
  }

  for (const stmt of company.statements) {
    const { data: periodRow, error: periodErr } = await client
      .from('financial_periods')
      .upsert(
        {
          id: stmt.id,
          company_id: company.profile.id,
          owner_id: userId,
          financial_year: stmt.financialYear,
          notes: stmt.notes ?? null,
        },
        { onConflict: 'id' }
      )
      .select('id')
      .single();

    if (periodErr || !periodRow) {
      return { ok: false, message: `Period sync error: ${periodErr?.message ?? 'Unknown'}` };
    }

    const { error: stmtErr } = await client.from('financial_statements').upsert({
      period_id: periodRow.id,
      company_id: company.profile.id,
      owner_id: userId,
      pnl_json: stmt.pnl,
      balance_sheet_json: stmt.balanceSheet,
      additional_json: stmt.additional,
      updated_at: new Date().toISOString(),
    });
    if (stmtErr) {
      return { ok: false, message: `Statement sync error: ${stmtErr.message}` };
    }
  }

  return {
    ok: true,
    message: `Synced company profile, periods, and financial statements for "${company.profile.name}" to Supabase.`,
  };
}
