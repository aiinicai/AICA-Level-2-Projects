import React, {useEffect, useMemo, useState} from 'react';
import {
  LayoutDashboard,
  FileSpreadsheet,
  TrendingUp,
  Scale,
  SlidersHorizontal,
  BarChart3,
  Columns3,
  Award,
  FileDown,
  Menu,
  X,
} from 'lucide-react';
import {
  AccountGroup,
  BudgetPnLMap,
  CapstoneProfile,
  CurrencyMode,
  FISCAL_MONTHS,
  FiscalMonth,
  NavTab,
  PnLCategoryKey,
  TrialBalanceRow,
} from './types/finance';
import {
  SAMPLE_DATASETS,
  buildBudgetFromTrialBalance,
} from './data/sampleDatasets';
import {
  PNL_GROUP_MAP,
  computeBalanceSheet,
  computeFinancialRatios,
  computeMonthlyPnLMatrix,
  computeMonthlyTrends,
  computePnL,
  getRowMonthlyActual,
  sumMonthly,
} from './utils/accountingEngine';
import {buildPresentationPDF} from './utils/pdfExporter';
import {OverviewView} from './components/OverviewView';
import {TrialBalanceView} from './components/TrialBalanceView';
import {PnLView} from './components/PnLView';
import {BalanceSheetView} from './components/BalanceSheetView';
import {BudgetEditorView} from './components/BudgetEditorView';
import {MonthlyTrendsView} from './components/MonthlyTrendsView';
import {MonthlyMISCompareView} from './components/MonthlyMISCompareView';
import {CapstoneKitView} from './components/CapstoneKitView';

const STORAGE_KEY = 'finledger_icai_aica_capstone_v1';

const DEFAULT_PROFILE: CapstoneProfile = {
  studentName: 'CA Swaroop',
  icaiRegNo: 'ICAI-M-XXXXXX',
  batchName: 'AICA Level-2 Capstone Batch',
  companyName: SAMPLE_DATASETS[0].name,
  financialYear: SAMPLE_DATASETS[0].financialYear,
  facultyMentor: 'ICAI AICA Faculty Panel',
  githubRepoUrl: '',
};

const NAV_ITEMS: {
  id: NavTab;
  label: string;
  icon: React.ComponentType<{className?: string}>;
}[] = [
  {id: 'overview', label: 'Executive MIS', icon: LayoutDashboard},
  {id: 'trial-balance', label: 'Trial Balance', icon: FileSpreadsheet},
  {id: 'pnl', label: 'Profit & Loss', icon: TrendingUp},
  {id: 'balance-sheet', label: 'Balance Sheet', icon: Scale},
  {id: 'budget-editor', label: 'Budgeted P&L', icon: SlidersHorizontal},
  {id: 'monthly-trends', label: 'Monthly Trends', icon: BarChart3},
  {id: 'monthly-mis', label: 'Monthly MIS Compare', icon: Columns3},
  {id: 'capstone-kit', label: 'ICAI Capstone Kit', icon: Award},
];

interface StoredState {
  activeDatasetId: string;
  tbRows: TrialBalanceRow[];
  budget: BudgetPnLMap;
  profile: CapstoneProfile;
  currency: CurrencyMode;
}

function loadInitialState(): StoredState {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as Partial<StoredState>;
      if (parsed.tbRows && parsed.budget && parsed.profile) {
        return {
          activeDatasetId: parsed.activeDatasetId || SAMPLE_DATASETS[0].id,
          tbRows: parsed.tbRows,
          budget: parsed.budget,
          profile: parsed.profile,
          currency: parsed.currency || 'INR_LAKHS',
        };
      }
    }
  } catch {
    // Fall back to default sample dataset
  }
  return {
    activeDatasetId: SAMPLE_DATASETS[0].id,
    tbRows: SAMPLE_DATASETS[0].rows,
    budget: SAMPLE_DATASETS[0].initialBudget,
    profile: DEFAULT_PROFILE,
    currency: 'INR_LAKHS',
  };
}

function getInitialTabFromUrl(): NavTab {
  if (typeof window === 'undefined') return 'overview';
  const param = new URLSearchParams(window.location.search).get('tab');
  const validTabs: NavTab[] = [
    'overview',
    'trial-balance',
    'pnl',
    'balance-sheet',
    'budget-editor',
    'monthly-trends',
    'monthly-mis',
    'capstone-kit',
  ];
  if (param && validTabs.includes(param as NavTab)) {
    return param as NavTab;
  }
  return 'overview';
}

export default function App() {
  const initial = useMemo(() => loadInitialState(), []);
  const [activeTab, setActiveTab] = useState<NavTab>(() => getInitialTabFromUrl());
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const [activeDatasetId, setActiveDatasetId] = useState<string>(
    initial.activeDatasetId
  );
  const [tbRows, setTbRows] = useState<TrialBalanceRow[]>(initial.tbRows);
  const [budget, setBudget] = useState<BudgetPnLMap>(initial.budget);
  const [profile, setProfile] = useState<CapstoneProfile>(initial.profile);
  const [currency, setCurrency] = useState<CurrencyMode>(initial.currency);

  useEffect(() => {
    try {
      const url = new URL(window.location.href);
      url.searchParams.set('tab', activeTab);
      window.history.replaceState({}, '', url.toString());
    } catch {
      // Ignore history API restrictions
    }
  }, [activeTab]);

  useEffect(() => {
    try {
      localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({
          activeDatasetId,
          tbRows,
          budget,
          profile,
          currency,
        })
      );
    } catch {
      // Ignore storage quota errors
    }
  }, [activeDatasetId, tbRows, budget, profile, currency]);

  const pnl = useMemo(() => computePnL(tbRows, budget), [tbRows, budget]);
  const bs = useMemo(
    () => computeBalanceSheet(tbRows, pnl.totals.netProfitActual),
    [tbRows, pnl.totals.netProfitActual]
  );
  const trends = useMemo(
    () => computeMonthlyTrends(tbRows, budget),
    [tbRows, budget]
  );
  const monthlyMatrix = useMemo(
    () => computeMonthlyPnLMatrix(tbRows, budget),
    [tbRows, budget]
  );
  const ratios = useMemo(() => computeFinancialRatios(pnl, bs), [pnl, bs]);

  const handleSelectSample = (datasetId: string) => {
    const ds = SAMPLE_DATASETS.find((d) => d.id === datasetId);
    if (!ds) return;
    setActiveDatasetId(ds.id);
    setTbRows(ds.rows);
    setBudget(ds.initialBudget);
    setProfile((prev) => ({
      ...prev,
      companyName: ds.name,
      financialYear: ds.financialYear,
    }));
  };

  const handleUploadRows = (
    rows: TrialBalanceRow[],
    filename: string,
    _hasMonthly: boolean,
    parsedBudget?: BudgetPnLMap
  ) => {
    setActiveDatasetId('custom-upload');
    setTbRows(rows);
    setBudget(parsedBudget ?? buildBudgetFromTrialBalance(rows));
    const cleanEntity = filename.replace(/\.(xlsx|xls|csv)$/i, '').replace(/[_-]+/g, ' ');
    setProfile((prev) => ({
      ...prev,
      companyName: cleanEntity || 'Uploaded Entity',
    }));
  };

  const handleUpdateRowGroup = (id: string, group: AccountGroup) => {
    setTbRows((prev) => prev.map((r) => (r.id === id ? {...r, group} : r)));
  };

  const handleUpdateRowAmount = (
    id: string,
    field: 'debit' | 'credit',
    val: number
  ) => {
    setTbRows((prev) =>
      prev.map((r) =>
        r.id === id
          ? {
              ...r,
              [field]: val,
              monthlyActuals: undefined,
            }
          : r
      )
    );
  };

  const handleAddRow = (row: TrialBalanceRow) => {
    setTbRows((prev) => [...prev, row]);
  };

  const handleDeleteRow = (id: string) => {
    setTbRows((prev) => prev.filter((r) => r.id !== id));
  };

  const handleUpdateBudgetCell = (
    key: PnLCategoryKey,
    month: FiscalMonth,
    amountInInr: number
  ) => {
    setBudget((prev) => ({
      ...prev,
      [key]: {
        ...prev[key],
        monthly: {
          ...prev[key].monthly,
          [month]: Math.max(0, amountInInr),
        },
      },
    }));
  };

  const handleUpdateBudgetAnnual = (
    key: PnLCategoryKey,
    newAnnualInInr: number
  ) => {
    setBudget((prev) => {
      const currentLine = prev[key];
      const currentTotal = sumMonthly(currentLine.monthly);
      const nextMonthly = {} as Record<FiscalMonth, number>;

      let running = 0;
      FISCAL_MONTHS.forEach((m, idx) => {
        if (idx === FISCAL_MONTHS.length - 1) {
          nextMonthly[m] = Math.max(0, Math.round(newAnnualInInr - running));
        } else {
          const weight =
            currentTotal > 0 ? currentLine.monthly[m] / currentTotal : 1 / 12;
          const val = Math.round(newAnnualInInr * weight);
          nextMonthly[m] = Math.max(0, val);
          running += nextMonthly[m];
        }
      });

      return {
        ...prev,
        [key]: {
          ...currentLine,
          monthly: nextMonthly,
        },
      };
    });
  };

  const handleApplyScenario = (
    scenario: 'rev-plus-10' | 'opex-minus-5' | 'match-actuals' | 'reset'
  ) => {
    if (scenario === 'reset') {
      const sample = SAMPLE_DATASETS.find((d) => d.id === activeDatasetId);
      setBudget(
        sample ? sample.initialBudget : buildBudgetFromTrialBalance(tbRows)
      );
      return;
    }

    if (scenario === 'match-actuals') {
      setBudget((prev) => {
        const next = {...prev};
        (Object.keys(next) as PnLCategoryKey[]).forEach((key) => {
          const line = next[key];
          const group = PNL_GROUP_MAP[key];
          const isIncome = line.type === 'income';
          const newMonthly = {} as Record<FiscalMonth, number>;
          FISCAL_MONTHS.forEach((m) => {
            const actualM = tbRows
              .filter((r) => r.group === group)
              .reduce((acc, r) => acc + getRowMonthlyActual(r, m, isIncome), 0);
            newMonthly[m] = Math.max(0, Math.round(actualM));
          });
          next[key] = {...line, monthly: newMonthly};
        });
        return next;
      });
      return;
    }

    if (scenario === 'rev-plus-10') {
      setBudget((prev) => {
        const nextMonthly = {...prev.revenue.monthly};
        FISCAL_MONTHS.forEach((m) => {
          nextMonthly[m] = Math.round(nextMonthly[m] * 1.1);
        });
        return {
          ...prev,
          revenue: {...prev.revenue, monthly: nextMonthly},
        };
      });
      return;
    }

    if (scenario === 'opex-minus-5') {
      setBudget((prev) => {
        const scaleDown = (line: BudgetPnLMap['opex']) => {
          const mObj = {...line.monthly};
          FISCAL_MONTHS.forEach((m) => {
            mObj[m] = Math.round(mObj[m] * 0.95);
          });
          return {...line, monthly: mObj};
        };
        return {
          ...prev,
          cogs: scaleDown(prev.cogs),
          employee: scaleDown(prev.employee),
          opex: scaleDown(prev.opex),
        };
      });
    }
  };

  const handleExportPresentation = () => {
    const doc = buildPresentationPDF(
      profile,
      pnl,
      bs,
      trends,
      ratios,
      currency
    );
    doc.save('ICAI_AICA_Level2_MIS_Presentation.pdf');
  };

  const activeNavLabel =
    NAV_ITEMS.find((n) => n.id === activeTab)?.label ?? 'Overview';

  return (
    <div className="min-h-screen flex flex-col lg:flex-row">
      {/* Sidebar Navigation (Desktop) */}
      <aside className="hidden lg:flex lg:flex-col lg:w-[252px] lg:shrink-0 bg-white/95 border-r border-[#d5e7e1] sticky top-0 h-screen">
        <div className="h-16 px-5 flex items-center gap-2.5 border-b border-[#e6f1ed]">
          <svg
            viewBox="0 0 32 32"
            className="w-7 h-7 shrink-0"
            aria-hidden="true"
          >
            <rect width="32" height="32" rx="7" fill="#e8f7ef" />
            <path
              d="M8 21V15M14 21V11M20 21V13M25 21V8"
              stroke="#0f766e"
              strokeWidth="2.4"
              strokeLinecap="round"
            />
            <circle cx="25" cy="8" r="2" fill="#0369a1" />
          </svg>
          <span className="font-display font-bold text-base tracking-tight text-[#0f2926] whitespace-nowrap">
            FinLedger MIS
          </span>
        </div>

        <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setActiveTab(item.id)}
                className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-xs font-medium transition-colors whitespace-nowrap ${
                  active
                    ? 'bg-gradient-to-r from-[#e8f7ef] to-[#eff7ff] text-[#0f766e] font-semibold border border-[#cde3db]'
                    : 'text-slate-600 hover:bg-[#f4fbf8] hover:text-[#0f2926] border border-transparent'
                }`}
              >
                <Icon
                  className={`w-4 h-4 shrink-0 ${
                    active ? 'text-[#0f766e]' : 'text-slate-400'
                  }`}
                />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="p-4 border-t border-[#e6f1ed] bg-[#f7fbf9] text-[11px] text-slate-600 space-y-1">
          <div className="font-semibold text-[#0f2926] truncate">
            {profile.studentName}
          </div>
          <div className="truncate text-slate-500">
            {profile.icaiRegNo} · AICA Level-2
          </div>
        </div>
      </aside>

      {/* Mobile Slide-Over Navigation */}
      {mobileNavOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-slate-900/30"
            onClick={() => setMobileNavOpen(false)}
          />
          <aside className="relative w-64 max-w-[80vw] bg-white h-full border-r border-[#d5e7e1] flex flex-col z-10">
            <div className="h-16 px-4 flex items-center justify-between border-b border-[#e6f1ed]">
              <span className="font-display font-bold text-base text-[#0f2926]">
                FinLedger MIS
              </span>
              <button
                type="button"
                onClick={() => setMobileNavOpen(false)}
                className="p-1.5 text-slate-500 hover:text-slate-800"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <nav className="flex-1 p-3 space-y-1">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                const active = activeTab === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => {
                      setActiveTab(item.id);
                      setMobileNavOpen(false);
                    }}
                    className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-xs font-medium ${
                      active
                        ? 'bg-[#e8f7ef] text-[#0f766e] font-semibold'
                        : 'text-slate-600 hover:bg-[#f4fbf8]'
                    }`}
                  >
                    <Icon className="w-4 h-4 shrink-0" />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </nav>
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Bar Contract: Breadcrumb on Left, Currency Selector + 1 Primary Action on Right */}
        <header className="h-16 px-4 sm:px-6 bg-white/90 backdrop-blur-xs border-b border-[#d5e7e1] flex items-center justify-between gap-4 sticky top-0 z-20">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              className="lg:hidden p-1.5 rounded-lg border border-[#d5e7e1] text-slate-700"
              aria-label="Open menu"
            >
              <Menu className="w-4 h-4" />
            </button>
            <div className="flex items-center gap-2 text-sm truncate">
              <span className="text-slate-400 hidden sm:inline">
                ICAI Capstone
              </span>
              <span className="text-slate-300 hidden sm:inline">/</span>
              <span className="font-semibold text-[#0f2926] truncate">
                {activeNavLabel}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-3 shrink-0">
            <select
              aria-label="Display Currency Scale"
              value={currency}
              onChange={(e) => setCurrency(e.target.value as CurrencyMode)}
              className="px-3 py-1.5 text-xs font-medium text-[#0f2926] bg-[#f4fbf8] border border-[#cde3db] rounded-lg focus:outline-none focus:border-[#0f766e]"
            >
              <option value="INR_LAKHS">INR (₹ Lakhs)</option>
              <option value="INR_CRORES">INR (₹ Crores)</option>
              <option value="INR_EXACT">INR (₹ Exact)</option>
              <option value="USD">USD ($)</option>
            </select>

            <button
              type="button"
              onClick={handleExportPresentation}
              className="inline-flex items-center gap-2 px-4 py-2 text-xs font-semibold text-white bg-[#0f766e] hover:bg-[#0d655e] rounded-lg transition-colors whitespace-nowrap shrink-0"
            >
              <FileDown className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">Export Presentation PDF</span>
              <span className="sm:hidden">PDF Deck</span>
            </button>
          </div>
        </header>

        {/* Active View Viewport */}
        <main className="flex-1 p-4 sm:p-6 max-w-[1360px] w-full mx-auto">
          {activeTab === 'overview' && (
            <OverviewView
              profile={profile}
              pnl={pnl}
              bs={bs}
              trends={trends}
              ratios={ratios}
              currency={currency}
              onNavigate={setActiveTab}
              onExportPresentation={handleExportPresentation}
            />
          )}

          {activeTab === 'trial-balance' && (
            <TrialBalanceView
              rows={tbRows}
              budget={budget}
              currency={currency}
              activeDatasetId={activeDatasetId}
              onSelectSample={handleSelectSample}
              onUploadRows={handleUploadRows}
              onUpdateRowGroup={handleUpdateRowGroup}
              onUpdateRowAmount={handleUpdateRowAmount}
              onAddRow={handleAddRow}
              onDeleteRow={handleDeleteRow}
            />
          )}

          {activeTab === 'pnl' && (
            <PnLView
              profile={profile}
              pnl={pnl}
              tbRows={tbRows}
              currency={currency}
              onNavigate={setActiveTab}
            />
          )}

          {activeTab === 'balance-sheet' && (
            <BalanceSheetView
              profile={profile}
              bs={bs}
              ratios={ratios}
              currency={currency}
            />
          )}

          {activeTab === 'budget-editor' && (
            <BudgetEditorView
              budget={budget}
              pnl={pnl}
              currency={currency}
              onUpdateCell={handleUpdateBudgetCell}
              onUpdateAnnualTotal={handleUpdateBudgetAnnual}
              onApplyScenario={handleApplyScenario}
            />
          )}

          {activeTab === 'monthly-trends' && (
            <MonthlyTrendsView trends={trends} currency={currency} />
          )}

          {activeTab === 'monthly-mis' && (
            <MonthlyMISCompareView
              profile={profile}
              matrixRows={monthlyMatrix}
              tbRows={tbRows}
              budget={budget}
              currency={currency}
              onUploadRows={handleUploadRows}
            />
          )}

          {activeTab === 'capstone-kit' && (
            <CapstoneKitView
              profile={profile}
              onUpdateProfile={setProfile}
              rows={tbRows}
              budget={budget}
              pnl={pnl}
              bs={bs}
              trends={trends}
              ratios={ratios}
              currency={currency}
            />
          )}
        </main>
      </div>
    </div>
  );
}
