import React, { useState } from 'react';
import {
  AlertTriangle,
  Building2,
  Calculator,
  CalendarClock,
  ClipboardCheck,
  FileSearch2,
  FileSpreadsheet,
  FileText,
  GitCompareArrows,
  Landmark,
  LayoutDashboard,
  Menu,
  Settings,
  Sparkles,
  Users,
  X,
} from 'lucide-react';
import {
  CompanyWorkspace,
  DisplayUnit,
  NavSection,
} from '../../types/financial';
import { UNIT_LABEL } from '../../utils/formatters';

const NAV_ITEMS: Array<{ id: NavSection; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'workspace', label: 'Company Workspace', icon: Building2 },
  { id: 'financial-data', label: 'Financial Data', icon: FileSpreadsheet },
  { id: 'pdf-extractor', label: 'Financial PDF Extractor', icon: FileSearch2 },
  { id: 'banking', label: 'Banking Analysis', icon: Landmark },
  { id: 'reconciliation', label: 'Financial–Banking Reconciliation', icon: GitCompareArrows },
  { id: 'credit-appraisal', label: 'Credit Appraisal', icon: ClipboardCheck },
  { id: 'ratios', label: 'Ratio Analysis', icon: Calculator },
  { id: 'warnings', label: 'Early Warning Signals', icon: AlertTriangle },
  { id: 'ageing', label: 'Debtors & Creditors', icon: Users },
  { id: 'cashflow', label: 'Cash Flow Planner', icon: CalendarClock },
  { id: 'advisor', label: 'AI Financial Advisor', icon: Sparkles },
  { id: 'reports', label: 'Reports', icon: FileText },
  { id: 'settings', label: 'Settings', icon: Settings },
];

export function LayoutShell({
  activeSection,
  onSelectSection,
  companies,
  activeCompany,
  onSelectCompany,
  availableYears,
  activeYear,
  onSelectYear,
  displayUnit,
  onSelectUnit,
  warningRedCount,
  children,
}: {
  activeSection: NavSection;
  onSelectSection: (section: NavSection) => void;
  companies: CompanyWorkspace[];
  activeCompany: CompanyWorkspace | undefined;
  onSelectCompany: (companyId: string) => void;
  availableYears: string[];
  activeYear: string;
  onSelectYear: (fy: string) => void;
  displayUnit: DisplayUnit;
  onSelectUnit: (unit: DisplayUnit) => void;
  warningRedCount: number;
  children: React.ReactNode;
}) {
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleNav = (id: NavSection) => {
    onSelectSection(id);
    setMobileOpen(false);
  };

  return (
    <div className="min-h-screen flex bg-[#F8FAFC] text-[#0F172A]">
      {/* Mobile drawer overlay */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-950/50 lg:hidden no-print"
          onClick={() => setMobileOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Sidebar */}
      <aside
        className={`no-print fixed lg:sticky top-0 left-0 z-50 h-screen w-64 shrink-0 bg-[#0F172A] text-slate-100 flex flex-col transition-transform duration-150 lg:translate-x-0 ${
          mobileOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="h-16 px-5 flex items-center justify-between border-b border-slate-800">
          <div className="min-w-0">
            <span className="font-display text-sm font-semibold tracking-tight text-white block truncate">
              MSME Health Monitor
            </span>
          </div>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            className="lg:hidden p-1.5 text-slate-400 hover:text-white rounded cursor-pointer"
            aria-label="Close navigation menu"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto py-4 px-3 space-y-1" aria-label="Primary navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeSection === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => handleNav(item.id)}
                className={`w-full flex items-center justify-between gap-2 px-3 py-2.5 text-sm font-medium rounded-md transition-colors cursor-pointer text-left ${
                  active
                    ? 'bg-[#0F766E] text-white'
                    : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                }`}
              >
                <span className="flex items-center gap-2.5 min-w-0">
                  <Icon className="w-4 h-4 shrink-0" />
                  <span className="truncate">{item.label}</span>
                </span>
                {item.id === 'warnings' && warningRedCount > 0 && (
                  <span className="font-num text-[11px] font-semibold px-1.5 py-0.5 rounded bg-[#B91C1C] text-white shrink-0">
                    {warningRedCount}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        <div className="px-4 py-3 border-t border-slate-800 text-xs text-slate-400 leading-relaxed">
          Illustrative analytical tool. Data persists in browser storage unless cloud sync is configured.
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 min-w-0 flex flex-col">
        {/* Top Workspace Bar */}
        <header className="no-print sticky top-0 z-30 h-16 bg-white border-b border-slate-200 px-4 lg:px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 -ml-2 text-slate-600 hover:text-slate-900 rounded cursor-pointer"
              aria-label="Open navigation menu"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="min-w-0">
              <label htmlFor="global-company-select" className="sr-only">
                Select Company
              </label>
              <select
                id="global-company-select"
                value={activeCompany?.profile.id ?? ''}
                onChange={(e) => onSelectCompany(e.target.value)}
                className="max-w-[200px] sm:max-w-[300px] text-sm font-semibold text-slate-900 bg-transparent border border-slate-200 rounded-md px-2.5 py-1.5 focus:outline-none focus:ring-2 focus:ring-[#0F766E] truncate cursor-pointer"
              >
                {companies.map((c) => (
                  <option key={c.profile.id} value={c.profile.id}>
                    {c.profile.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="flex items-center gap-2 sm:gap-3 shrink-0">
            {availableYears.length > 0 && (
              <>
                <label htmlFor="global-fy-select" className="sr-only">
                  Financial Year
                </label>
                <select
                  id="global-fy-select"
                  value={activeYear}
                  onChange={(e) => onSelectYear(e.target.value)}
                  className="text-xs sm:text-sm font-medium text-slate-700 bg-white border border-slate-200 rounded-md px-2.5 py-1.5 focus:outline-none focus:ring-2 focus:ring-[#0F766E] whitespace-nowrap cursor-pointer"
                >
                  {availableYears.map((fy) => (
                    <option key={fy} value={fy}>
                      {fy}
                    </option>
                  ))}
                </select>
              </>
            )}

            <div
              className="hidden sm:flex items-center bg-slate-100 p-0.5 rounded-md border border-slate-200"
              role="group"
              aria-label="Currency display unit"
            >
              {(['rupees', 'lakhs', 'crores'] as DisplayUnit[]).map((u) => (
                <button
                  key={u}
                  type="button"
                  onClick={() => onSelectUnit(u)}
                  className={`px-2.5 py-1 text-xs font-medium rounded transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                    displayUnit === u
                      ? 'bg-white text-slate-900 shadow-xs'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {UNIT_LABEL[u].replace('₹ ', '')}
                </button>
              ))}
            </div>

            <select
              aria-label="Display unit"
              value={displayUnit}
              onChange={(e) => onSelectUnit(e.target.value as DisplayUnit)}
              className="sm:hidden text-xs font-medium text-slate-700 bg-white border border-slate-200 rounded-md px-2 py-1.5"
            >
              <option value="lakhs">₹ L</option>
              <option value="crores">₹ Cr</option>
              <option value="rupees">₹</option>
            </select>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-[1400px] w-full mx-auto">
          {children}
        </main>
      </div>
    </div>
  );
}
