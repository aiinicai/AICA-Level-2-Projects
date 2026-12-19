import { createInitialWorkspaceStore } from '../data/demoData';
import { createDeccanDemoBanking, createKaveriDemoBanking } from '../data/bankingDemoData';
import { DEFAULT_BANKING_THRESHOLDS } from '../engines/bankingAnalysisEngine';
import { DEFAULT_WARNING_THRESHOLDS } from '../engines/warningEngine';
import { CompanyWorkspace, WorkspaceStore } from '../types/financial';

export const WORKSPACE_STORAGE_KEY = 'msme_fhewp_workspace_v1';

export interface StorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

function getBrowserStorage(): StorageLike | null {
  try {
    if (typeof window !== 'undefined' && window.localStorage) {
      return window.localStorage;
    }
  } catch {
    return null;
  }
  return null;
}

export function validateWorkspaceStore(parsed: unknown): parsed is WorkspaceStore {
  if (!parsed || typeof parsed !== 'object') return false;
  const candidate = parsed as Partial<WorkspaceStore>;
  if (!Array.isArray(candidate.companies)) return false;
  if (candidate.displayUnit && !['rupees', 'lakhs', 'crores'].includes(candidate.displayUnit)) {
    return false;
  }
  for (const c of candidate.companies) {
    if (!c || typeof c !== 'object') return false;
    if (!c.profile || typeof c.profile.id !== 'string' || typeof c.profile.name !== 'string') {
      return false;
    }
    if (!Array.isArray(c.statements)) return false;
  }
  return true;
}

export function saveWorkspaceStore(
  store: WorkspaceStore,
  storage: StorageLike | null = getBrowserStorage()
): { ok: boolean; error?: string } {
  if (!storage) return { ok: false, error: 'Browser local storage is unavailable.' };
  try {
    storage.setItem(WORKSPACE_STORAGE_KEY, JSON.stringify(store));
    return { ok: true };
  } catch (err) {
    return {
      ok: false,
      error: err instanceof Error ? err.message : 'Unable to persist workspace locally.',
    };
  }
}

export function loadWorkspaceStore(
  storage: StorageLike | null = getBrowserStorage()
): WorkspaceStore {
  if (!storage) return createInitialWorkspaceStore();
  try {
    const raw = storage.getItem(WORKSPACE_STORAGE_KEY);
    if (!raw) {
      const initial = createInitialWorkspaceStore();
      saveWorkspaceStore(initial, storage);
      return initial;
    }
    const parsed = JSON.parse(raw);
    if (!validateWorkspaceStore(parsed)) {
      return createInitialWorkspaceStore();
    }
    // Ensure thresholds and banking container exist on every company without altering financial records
    const companies: CompanyWorkspace[] = parsed.companies.map((c) => {
      const demoBanking =
        c.profile.id === 'demo-deccan-precision'
          ? createDeccanDemoBanking()
          : c.profile.id === 'demo-kaveri-agro'
          ? createKaveriDemoBanking()
          : undefined;
      return {
        ...c,
        thresholds: { ...DEFAULT_WARNING_THRESHOLDS, ...(c.thresholds ?? {}) },
        receivables: Array.isArray(c.receivables) ? c.receivables : [],
        payables: Array.isArray(c.payables) ? c.payables : [],
        cashFlowBaseline: Array.isArray(c.cashFlowBaseline) ? c.cashFlowBaseline : [],
        banking: c.banking
          ? {
              accounts: Array.isArray(c.banking.accounts) ? c.banking.accounts : [],
              transactions: Array.isArray(c.banking.transactions) ? c.banking.transactions : [],
              thresholds: { ...DEFAULT_BANKING_THRESHOLDS, ...(c.banking.thresholds ?? {}) },
              lastAppraisalSummary: c.banking.lastAppraisalSummary,
            }
          : demoBanking ?? {
              accounts: [],
              transactions: [],
              thresholds: { ...DEFAULT_BANKING_THRESHOLDS },
            },
        reconciliationDrafts:
          c.reconciliationDrafts && typeof c.reconciliationDrafts === 'object'
            ? c.reconciliationDrafts
            : {},
        creditAppraisals: Array.isArray(c.creditAppraisals) ? c.creditAppraisals : [],
      };
    });
    return {
      version: 1,
      activeCompanyId:
        parsed.activeCompanyId && companies.some((c) => c.profile.id === parsed.activeCompanyId)
          ? parsed.activeCompanyId
          : companies[0]?.profile.id ?? '',
      activeFinancialYear: parsed.activeFinancialYear || 'FY 2025-26',
      displayUnit: parsed.displayUnit || 'lakhs',
      companies,
    };
  } catch {
    return createInitialWorkspaceStore();
  }
}

export function clearWorkspaceStore(
  storage: StorageLike | null = getBrowserStorage()
): void {
  storage?.removeItem(WORKSPACE_STORAGE_KEY);
}

export function exportWorkspaceJson(store: WorkspaceStore): string {
  return JSON.stringify(
    {
      exportedAt: new Date().toISOString(),
      platform: 'MSME Financial Health & Early Warning Platform',
      ...store,
    },
    null,
    2
  );
}

export function importWorkspaceJson(rawJson: string): {
  store: WorkspaceStore | null;
  error?: string;
} {
  try {
    const parsed = JSON.parse(rawJson);
    if (!validateWorkspaceStore(parsed)) {
      return {
        store: null,
        error: 'Invalid backup JSON structure. Please select an exported workspace backup file.',
      };
    }
    const companies: CompanyWorkspace[] = parsed.companies.map((c) => ({
      ...c,
      thresholds: { ...DEFAULT_WARNING_THRESHOLDS, ...(c.thresholds ?? {}) },
      receivables: Array.isArray(c.receivables) ? c.receivables : [],
      payables: Array.isArray(c.payables) ? c.payables : [],
      cashFlowBaseline: Array.isArray(c.cashFlowBaseline) ? c.cashFlowBaseline : [],
      banking: c.banking
        ? {
            accounts: Array.isArray(c.banking.accounts) ? c.banking.accounts : [],
            transactions: Array.isArray(c.banking.transactions) ? c.banking.transactions : [],
            thresholds: { ...DEFAULT_BANKING_THRESHOLDS, ...(c.banking.thresholds ?? {}) },
            lastAppraisalSummary: c.banking.lastAppraisalSummary,
          }
        : {
            accounts: [],
            transactions: [],
            thresholds: { ...DEFAULT_BANKING_THRESHOLDS },
          },
      reconciliationDrafts:
        c.reconciliationDrafts && typeof c.reconciliationDrafts === 'object'
          ? c.reconciliationDrafts
          : {},
      creditAppraisals: Array.isArray(c.creditAppraisals) ? c.creditAppraisals : [],
    }));
    return {
      store: {
        version: 1,
        activeCompanyId:
          parsed.activeCompanyId && companies.some((c) => c.profile.id === parsed.activeCompanyId)
            ? parsed.activeCompanyId
            : companies[0]?.profile.id ?? '',
        activeFinancialYear: parsed.activeFinancialYear || companies[0]?.profile.financialYear || 'FY 2025-26',
        displayUnit: parsed.displayUnit || 'lakhs',
        companies,
      },
    };
  } catch (err) {
    return {
      store: null,
      error: err instanceof Error ? `Failed to parse JSON: ${err.message}` : 'Invalid JSON file.',
    };
  }
}

export function triggerTextDownload(content: string, filename: string, mimeType: string) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}
