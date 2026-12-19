import React, { useState } from 'react';
import {
  CompanyWorkspace,
  WorkspaceStore,
} from '../../types/financial';
import { SUPABASE_SCHEMA_SQL } from '../../data/supabaseSchemaSql';
import {
  exportWorkspaceJson,
  importWorkspaceJson,
  triggerTextDownload,
} from '../../services/storageService';
import {
  isSupabaseConfigured,
  syncCompanyToSupabase,
} from '../../services/supabaseService';
import { ServerHealthStatus } from '../../services/aiService';
import { ConfirmModal, SectionHeader } from '../shared/RiskBadge';

const ROADMAP_ITEMS = [
  { name: 'GST Return Reconciliation', desc: 'Cross-match GSTR-1 / GSTR-3B outward supplies and ITC registers against books.' },
  { name: 'Bank Statement Analysis', desc: 'Analyze monthly credits, inward bounces, average bank balances, and cash sweeps.' },
  { name: 'Bank Transaction Categorization', desc: 'Classify operating receipts, statutory payouts, and promoter drawings.' },
  { name: 'GST vs. Financial Turnover Comparison', desc: 'Highlight timing and reconciliation variances between statutory and audited turnover.' },
  { name: 'Authorized Company Data Retrieval (MCP)', desc: 'Connector interface for user-authorized accounting systems.' },
  { name: 'Automated Financial Statement Extraction', desc: 'Multi-page Schedule III table parser with line-item audit trails.' },
  { name: 'Multi-User Access & Roles', desc: 'Team collaboration with reviewer/maker approval workflows.' },
  { name: 'Full Credit Appraisal Reports', desc: 'Extended CMA data sheets, MPBF calculations, and sanction memo templates.' },
];

const FORMULA_DOCS = [
  ['EBITDA Margin', '(EBITDA / Revenue from Operations) × 100'],
  ['EBIT Margin', '(EBIT / Revenue from Operations) × 100'],
  ['PAT Margin', '(Profit After Tax / Revenue from Operations) × 100'],
  ['Revenue Growth', '((Current Revenue − Previous Revenue) / |Previous Revenue|) × 100'],
  ['Current Ratio', 'Current Assets / Current Liabilities'],
  ['Quick Ratio', '(Current Assets − Inventory − Prepaid Expenses) / Current Liabilities'],
  ['Net Working Capital', 'Current Assets − Current Liabilities'],
  ['Debt / Equity', 'Interest-Bearing Debt (LT + ST) / Net Worth'],
  ['TOL / TNW', 'Total Outside Liabilities / Tangible Net Worth'],
  ['Interest Coverage', 'EBIT / Interest Expense'],
  ['DSCR (Cash-Accrual)', '(PAT + Depreciation + Interest) / (Interest + Scheduled Principal Repayment)'],
  ['Receivable Days', '(Average or Closing Trade Receivables / Revenue) × 365'],
  ['Inventory Days', '(Average or Closing Inventory / COGS) × 365'],
  ['Payable Days', '(Average or Closing Trade Payables / COGS) × 365'],
  ['Cash Conversion Cycle', 'Receivable Days + Inventory Days − Payable Days'],
];

export function SettingsView({
  store,
  activeCompany,
  serverHealth,
  onSaveNow,
  onRestoreSaved,
  onImportStore,
  onLoadDemoData,
  onClearAllData,
}: {
  store: WorkspaceStore;
  activeCompany: CompanyWorkspace | undefined;
  serverHealth: ServerHealthStatus;
  onSaveNow: () => void;
  onRestoreSaved: () => void;
  onImportStore: (next: WorkspaceStore) => void;
  onLoadDemoData: () => void;
  onClearAllData: () => void;
}) {
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [clearConfirm, setClearConfirm] = useState(false);

  const supabaseReady = isSupabaseConfigured();

  const flash = (msg: string) => {
    setStatusMsg(msg);
    setTimeout(() => setStatusMsg(null), 5000);
  };

  const handleExportJson = () => {
    const json = exportWorkspaceJson(store);
    triggerTextDownload(
      json,
      `MSME_Workspace_Backup_${new Date().toISOString().slice(0, 10)}.json`,
      'application/json'
    );
    flash('Exported full JSON workspace backup.');
  };

  const handleImportJson = async (file: File | undefined) => {
    if (!file) return;
    const text = await file.text();
    const { store: imported, error } = importWorkspaceJson(text);
    if (!imported || error) {
      flash(error || 'Invalid backup file.');
      return;
    }
    onImportStore(imported);
    flash(`Restored ${imported.companies.length} company workspace(s) from JSON backup.`);
  };

  const handleSupabaseSync = async () => {
    if (!activeCompany) return;
    setSyncing(true);
    const res = await syncCompanyToSupabase(activeCompany);
    setSyncing(false);
    flash(res.message);
  };

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Settings, Storage & Roadmap"
        subtitle="Manage local browser persistence, JSON backups, optional Supabase cloud sync, formula reference, and planned modules."
      />

      {statusMsg && (
        <div className="bg-slate-50 border border-slate-200 text-slate-800 rounded-md px-4 py-2.5 text-sm">
          {statusMsg}
        </div>
      )}

      {/* Local Storage & Backup */}
      <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Local Browser Workspace Storage</h2>
          <p className="mt-1 text-xs text-slate-600 leading-relaxed">
            Data saved in browser storage (<code className="font-mono">localStorage</code>) is specific to this browser and device. Clearing browser cookies/site data removes it permanently — export regular JSON backups for archival.
          </p>
        </div>

        <div className="flex flex-wrap gap-2.5">
          <button
            type="button"
            onClick={() => {
              onSaveNow();
              flash('Company workspace saved to browser storage.');
            }}
            className="px-3.5 py-2 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] cursor-pointer"
          >
            Save Company Workspace
          </button>
          <button
            type="button"
            onClick={() => {
              onRestoreSaved();
              flash('Restored latest saved workspace from browser storage.');
            }}
            className="px-3.5 py-2 text-xs font-medium text-slate-800 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer"
          >
            Restore Saved Workspace
          </button>
          <button
            type="button"
            onClick={handleExportJson}
            className="px-3.5 py-2 text-xs font-medium text-slate-800 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer"
          >
            Export JSON Backup
          </button>
          <label className="px-3.5 py-2 text-xs font-medium text-slate-800 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer">
            Import JSON Backup
            <input
              type="file"
              accept=".json,application/json"
              className="hidden"
              onChange={(e) => handleImportJson(e.target.files?.[0])}
            />
          </label>
          <button
            type="button"
            onClick={() => {
              onLoadDemoData();
              flash('Loaded both fictional Indian MSME demo workspaces.');
            }}
            className="px-3.5 py-2 text-xs font-medium text-slate-800 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer"
          >
            Load Demo Data
          </button>
          <button
            type="button"
            onClick={() => setClearConfirm(true)}
            className="px-3.5 py-2 text-xs font-medium text-[#B91C1C] bg-white border border-[#FECACA] rounded-md hover:bg-[#FEF2F2] cursor-pointer"
          >
            Delete All Local Data
          </button>
        </div>
      </div>

      {/* Optional Supabase + Gemini Integration Status */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-3">
          <h2 className="text-base font-semibold text-slate-900">Optional Supabase Cloud Sync</h2>
          <p className="text-xs text-slate-600 leading-relaxed">
            Cloud sync is optional — the platform runs fully without Supabase. For authenticated multi-device storage, apply the downloadable PostgreSQL Row-Level Security schema covering all 7 tables and configure <code className="font-mono">VITE_SUPABASE_URL</code> and <code className="font-mono">VITE_SUPABASE_ANON_KEY</code>. Never expose a service-role key in frontend code.
          </p>
          <div className="text-xs font-medium text-slate-700">
            Status: {supabaseReady ? 'Supabase client configured' : 'Not configured (Local-only mode active)'}
          </div>
          <div className="flex flex-wrap gap-2 pt-1">
            <button
              type="button"
              onClick={() =>
                triggerTextDownload(SUPABASE_SCHEMA_SQL, 'supabase_msme_schema_rls.sql', 'text/sql')
              }
              className="px-3.5 py-2 text-xs font-medium text-slate-800 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer"
            >
              Download SQL Schema (RLS)
            </button>
            <button
              type="button"
              disabled={!supabaseReady || syncing || !activeCompany}
              onClick={handleSupabaseSync}
              className="px-3.5 py-2 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] disabled:opacity-45 disabled:cursor-not-allowed cursor-pointer"
            >
              {syncing ? 'Syncing...' : 'Sync Active Company'}
            </button>
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-3">
          <h2 className="text-base font-semibold text-slate-900">Server-Side AI &amp; Security Notes</h2>
          <div className="text-xs font-medium text-slate-700">
            Gemini API Endpoint: {serverHealth.geminiConfigured ? 'Configured on server' : 'Not configured (Rule-based fallback active)'}
          </div>
          <ul className="text-xs text-slate-600 leading-relaxed list-disc pl-4 space-y-1.5">
            <li>API keys are read strictly from server environment variables and never exposed to the browser.</li>
            <li>Uploaded documents are transmitted for AI extraction only after explicit user consent confirmation.</li>
            <li>CSV/XLSX uploads enforce file type and 10 MB size limits with text sanitization.</li>
            <li>This application is an analytical tool with fictional demo data; do not treat it as audited or production-hardened without formal security testing.</li>
          </ul>
        </div>
      </div>

      {/* Formula Reference */}
      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        <div className="px-5 py-3 bg-slate-50 border-b border-slate-200">
          <h2 className="text-sm font-semibold text-slate-900">Financial Formula Reference</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <tbody className="divide-y divide-slate-100">
              {FORMULA_DOCS.map(([name, formula]) => (
                <tr key={name}>
                  <td className="py-2 px-5 font-medium text-slate-900 whitespace-nowrap">{name}</td>
                  <td className="py-2 px-5 font-mono text-slate-600">{formula}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Future Roadmap */}
      <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Future Roadmap</h2>
          <p className="text-xs text-slate-500">
            The modules below are architected for future expansion and are not currently implemented.
          </p>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
          {ROADMAP_ITEMS.map((item) => (
            <div key={item.name} className="border border-slate-200 rounded-md p-3.5 flex flex-col justify-between gap-2">
              <div>
                <h3 className="text-xs font-semibold text-slate-900">{item.name}</h3>
                <p className="mt-1 text-[11px] text-slate-500 leading-relaxed">{item.desc}</p>
              </div>
              <span className="text-[11px] font-semibold text-slate-500">Planned</span>
            </div>
          ))}
        </div>
      </div>

      <ConfirmModal
        open={clearConfirm}
        title="Delete All Local Company Data?"
        message="This removes every company, statement, invoice, and cash flow forecast stored in this browser. Export a JSON backup first if you want to keep your changes."
        confirmLabel="Delete Everything"
        destructive
        onCancel={() => setClearConfirm(false)}
        onConfirm={() => {
          onClearAllData();
          setClearConfirm(false);
          flash('Local workspace cleared. Click "Load Demo Data" to restore fictional MSMEs.');
        }}
      />
    </div>
  );
}
