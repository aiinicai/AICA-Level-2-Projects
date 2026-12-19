import React, { useEffect, useMemo, useState } from 'react';
import {
  AdvisorNarrative,
  CashFlowWeek,
  CompanyProfile,
  CompanyWorkspace,
  DisplayUnit,
  FinancialStatement,
  InvoiceRecord,
  NavSection,
  WarningThresholdConfig,
  WorkspaceStore,
} from './types/financial';
import { createDemoWorkspaces } from './data/demoData';
import { computeRatios } from './engines/financialEngine';
import {
  DEFAULT_WARNING_THRESHOLDS,
  evaluateEarlyWarnings,
  summarizeWarningCounts,
} from './engines/warningEngine';
import { analyzeAgeing } from './engines/ageingEngine';
import { runCashFlowScenario, SCENARIO_PRESETS } from './engines/forecastEngine';
import { generateRuleBasedNarrative } from './engines/advisorEngine';
import {
  clearWorkspaceStore,
  loadWorkspaceStore,
  saveWorkspaceStore,
} from './services/storageService';
import { checkServerHealth, ServerHealthStatus } from './services/aiService';
import { LayoutShell } from './components/shared/LayoutShell';
import { BankingWorkspaceData } from './types/banking';
import { CreditAppraisalReport, ReconciliationPeriodDraft } from './types/reconciliation';
import { DEFAULT_BANKING_THRESHOLDS } from './engines/bankingAnalysisEngine';
import { BankingAnalysisView } from './components/views/BankingAnalysisView';
import { ReconciliationView } from './components/views/ReconciliationView';
import { CreditAppraisalView } from './components/views/CreditAppraisalView';
import { OverviewView } from './components/views/OverviewView';
import { CompanyWorkspaceView } from './components/views/CompanyWorkspaceView';
import { FinancialDataView } from './components/views/FinancialDataView';
import { FinancialPdfExtractorView } from './components/views/FinancialPdfExtractorView';
import { RatioAnalysisView } from './components/views/RatioAnalysisView';
import { EarlyWarningView } from './components/views/EarlyWarningView';
import { DebtorsCreditorsView } from './components/views/DebtorsCreditorsView';
import { CashFlowPlannerView } from './components/views/CashFlowPlannerView';
import { AiAdvisorView } from './components/views/AiAdvisorView';
import { ReportsView } from './components/views/ReportsView';
import { SettingsView } from './components/views/SettingsView';

function buildEmpty13Weeks(startDateIso: string): CashFlowWeek[] {
  const start = new Date(`${startDateIso}T00:00:00Z`);
  return Array.from({ length: 13 }, (_, i) => {
    const dt = new Date(start.getTime() + i * 7 * 86400000);
    return {
      weekNumber: i + 1,
      weekStartDate: dt.toISOString().slice(0, 10),
      openingCash: 0,
      expectedCollections: 0,
      otherInflows: 0,
      supplierPayments: 0,
      salaries: 0,
      operatingExpenses: 0,
      taxes: 0,
      interest: 0,
      principalRepayments: 0,
      capex: 0,
      otherOutflows: 0,
    };
  });
}

export default function App() {
  const [store, setStore] = useState<WorkspaceStore>(() => loadWorkspaceStore());
  const [activeSection, setActiveSection] = useState<NavSection>('overview');
  const [serverHealth, setServerHealth] = useState<ServerHealthStatus>({
    status: 'checking',
    geminiConfigured: false,
  });

  // Persist workspace automatically whenever store mutates
  useEffect(() => {
    saveWorkspaceStore(store);
  }, [store]);

  useEffect(() => {
    checkServerHealth().then(setServerHealth);
  }, []);

  const activeCompany = useMemo(
    () =>
      store.companies.find((c) => c.profile.id === store.activeCompanyId) ??
      store.companies[0],
    [store.companies, store.activeCompanyId]
  );

  const sortedStatements = useMemo(() => {
    if (!activeCompany) return [];
    return [...activeCompany.statements].sort((a, b) =>
      a.financialYear.localeCompare(b.financialYear)
    );
  }, [activeCompany]);

  const availableYears = useMemo(
    () => sortedStatements.map((s) => s.financialYear),
    [sortedStatements]
  );

  const currentIdx = useMemo(() => {
    if (sortedStatements.length === 0) return -1;
    const match = sortedStatements.findIndex(
      (s) => s.financialYear === store.activeFinancialYear
    );
    return match >= 0 ? match : sortedStatements.length - 1;
  }, [sortedStatements, store.activeFinancialYear]);

  const currentStmt = currentIdx >= 0 ? sortedStatements[currentIdx] : null;
  const previousStmt = currentIdx > 0 ? sortedStatements[currentIdx - 1] : null;
  const priorToPrevStmt = currentIdx > 1 ? sortedStatements[currentIdx - 2] : null;

  const ratiosBundle = useMemo(() => {
    if (!activeCompany || !currentStmt) return null;
    return computeRatios(
      currentStmt,
      previousStmt,
      priorToPrevStmt,
      activeCompany.thresholds
    );
  }, [activeCompany, currentStmt, previousStmt, priorToPrevStmt]);

  const warnings = useMemo(() => {
    if (!activeCompany || !currentStmt || !ratiosBundle) return [];
    return evaluateEarlyWarnings(
      currentStmt,
      previousStmt,
      ratiosBundle,
      activeCompany.thresholds,
      store.displayUnit
    );
  }, [activeCompany, currentStmt, previousStmt, ratiosBundle, store.displayUnit]);

  const warningCounts = useMemo(() => summarizeWarningCounts(warnings), [warnings]);

  const debtorsAnalysis = useMemo(() => {
    if (!activeCompany) {
      return analyzeAgeing([], 'debtor', new Date().toISOString().slice(0, 10), null);
    }
    return analyzeAgeing(
      activeCompany.receivables,
      'debtor',
      activeCompany.profile.analysisDate,
      currentStmt?.balanceSheet.tradeReceivables ?? null
    );
  }, [activeCompany, currentStmt]);

  const creditorsAnalysis = useMemo(() => {
    if (!activeCompany) {
      return analyzeAgeing([], 'creditor', new Date().toISOString().slice(0, 10), null);
    }
    return analyzeAgeing(
      activeCompany.payables,
      'creditor',
      activeCompany.profile.analysisDate,
      currentStmt?.balanceSheet.tradePayables ?? null
    );
  }, [activeCompany, currentStmt]);

  const baseCashFlow = useMemo(
    () =>
      runCashFlowScenario(
        activeCompany?.cashFlowBaseline ?? buildEmpty13Weeks('2026-04-06'),
        'base',
        SCENARIO_PRESETS.base.adjustments
      ),
    [activeCompany]
  );

  const downsideCashFlow = useMemo(
    () =>
      runCashFlowScenario(
        activeCompany?.cashFlowBaseline ?? buildEmpty13Weeks('2026-04-06'),
        'downside',
        SCENARIO_PRESETS.downside.adjustments
      ),
    [activeCompany]
  );

  const reportNarrative = useMemo(() => {
    if (!activeCompany || !currentStmt || !ratiosBundle) return null;
    if (
      activeCompany.lastAdvisorNarrative &&
      activeCompany.lastAdvisorNarrative.financialYear === currentStmt.financialYear
    ) {
      return activeCompany.lastAdvisorNarrative;
    }
    return generateRuleBasedNarrative({
      profile: activeCompany.profile,
      current: currentStmt,
      previous: previousStmt,
      bundle: ratiosBundle,
      warnings,
      debtors: debtorsAnalysis,
      creditors: creditorsAnalysis,
      baseCashFlow,
      downsideCashFlow,
      unit: store.displayUnit,
    });
  }, [
    activeCompany,
    currentStmt,
    previousStmt,
    ratiosBundle,
    warnings,
    debtorsAnalysis,
    creditorsAnalysis,
    baseCashFlow,
    downsideCashFlow,
    store.displayUnit,
  ]);

  const mutateActiveCompany = (updater: (c: CompanyWorkspace) => CompanyWorkspace) => {
    setStore((prev) => ({
      ...prev,
      companies: prev.companies.map((c) =>
        c.profile.id === prev.activeCompanyId ? updater(c) : c
      ),
    }));
  };

  const handleSelectCompany = (id: string) => {
    const target = store.companies.find((c) => c.profile.id === id);
    if (!target) return;
    const latestFy =
      [...target.statements].sort((a, b) => a.financialYear.localeCompare(b.financialYear)).at(-1)
        ?.financialYear ?? target.profile.financialYear;
    setStore((prev) => ({
      ...prev,
      activeCompanyId: id,
      activeFinancialYear: latestFy,
    }));
  };

  const handleCreateCompany = (profile: CompanyProfile) => {
    const newWorkspace: CompanyWorkspace = {
      profile,
      statements: [
        {
          id: `fy-${Date.now()}`,
          financialYear: profile.financialYear,
          pnl: {
            revenueFromOperations: null,
            otherIncome: null,
            costOfGoodsSold: null,
            employeeExpenses: null,
            otherOperatingExpenses: null,
            depreciation: null,
            interest: null,
            tax: null,
          },
          balanceSheet: {
            capitalEquity: null,
            reserves: null,
            longTermBorrowings: null,
            shortTermBorrowings: null,
            tradePayables: null,
            otherCurrentLiabilities: null,
            otherNonCurrentLiabilities: null,
            netFixedAssets: null,
            inventory: null,
            tradeReceivables: null,
            cashAndBank: null,
            otherCurrentAssets: null,
            otherNonCurrentAssets: null,
            intangibleAssets: null,
          },
          additional: {
            scheduledPrincipalRepayment: null,
            operatingCashFlow: null,
            capitalExpenditure: null,
            openingReceivables: null,
            openingInventory: null,
            openingPayables: null,
          },
        },
      ],
      receivables: [],
      payables: [],
      cashFlowBaseline: buildEmpty13Weeks(profile.analysisDate || '2026-04-06'),
      thresholds: { ...DEFAULT_WARNING_THRESHOLDS },
      banking: {
        accounts: [],
        transactions: [],
        thresholds: { ...DEFAULT_BANKING_THRESHOLDS },
      },
      reconciliationDrafts: {},
      creditAppraisals: [],
    };
    setStore((prev) => ({
      ...prev,
      activeCompanyId: profile.id,
      activeFinancialYear: profile.financialYear,
      companies: [...prev.companies, newWorkspace],
    }));
    setActiveSection('financial-data');
  };

  const handleUpdateCompany = (profile: CompanyProfile) => {
    setStore((prev) => ({
      ...prev,
      companies: prev.companies.map((c) =>
        c.profile.id === profile.id ? { ...c, profile } : c
      ),
    }));
  };

  const handleDeleteCompany = (id: string) => {
    setStore((prev) => {
      const remaining = prev.companies.filter((c) => c.profile.id !== id);
      const nextActive = remaining[0];
      return {
        ...prev,
        companies: remaining,
        activeCompanyId: nextActive?.profile.id ?? '',
        activeFinancialYear:
          nextActive?.statements.at(-1)?.financialYear ?? 'FY 2025-26',
      };
    });
  };

  const handleLoadDemoData = () => {
    const demos = createDemoWorkspaces();
    setStore((prev) => {
      const nonDemo = prev.companies.filter((c) => !c.profile.isDemo);
      const merged = [...demos, ...nonDemo];
      return {
        ...prev,
        activeCompanyId: demos[0].profile.id,
        activeFinancialYear: 'FY 2025-26',
        companies: merged,
      };
    });
  };

  const handleClearAll = () => {
    clearWorkspaceStore();
    setStore({
      version: 1,
      activeCompanyId: '',
      activeFinancialYear: 'FY 2025-26',
      displayUnit: store.displayUnit,
      companies: [],
    });
    setActiveSection('workspace');
  };

  const renderEmptyCompanyGuard = (label: string) => (
    <div className="bg-white border border-slate-200 rounded-lg p-10 text-center space-y-4">
      <h2 className="text-lg font-semibold text-slate-900">No Active Company Selected</h2>
      <p className="text-sm text-slate-600">
        Create a company profile or load the fictional Indian MSME demo companies to view {label}.
      </p>
      <div className="flex items-center justify-center gap-3">
        <button
          type="button"
          onClick={handleLoadDemoData}
          className="px-4 py-2 text-sm font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] cursor-pointer"
        >
          Load Demo Data
        </button>
        <button
          type="button"
          onClick={() => setActiveSection('workspace')}
          className="px-4 py-2 text-sm font-medium text-slate-800 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer"
        >
          Open Company Workspace
        </button>
      </div>
    </div>
  );

  const renderContent = () => {
    switch (activeSection) {
      case 'workspace':
        return (
          <CompanyWorkspaceView
            companies={store.companies}
            activeCompanyId={store.activeCompanyId}
            onSelectCompany={(id) => {
              handleSelectCompany(id);
              setActiveSection('overview');
            }}
            onCreateCompany={handleCreateCompany}
            onUpdateCompany={handleUpdateCompany}
            onDeleteCompany={handleDeleteCompany}
            onLoadDemoData={handleLoadDemoData}
          />
        );
      case 'settings':
        return (
          <SettingsView
            store={store}
            activeCompany={activeCompany}
            serverHealth={serverHealth}
            onSaveNow={() => saveWorkspaceStore(store)}
            onRestoreSaved={() => setStore(loadWorkspaceStore())}
            onImportStore={(next) => setStore(next)}
            onLoadDemoData={handleLoadDemoData}
            onClearAllData={handleClearAll}
          />
        );
      case 'financial-data':
        if (!activeCompany) return renderEmptyCompanyGuard('Financial Data');
        return (
          <FinancialDataView
            company={activeCompany}
            unit={store.displayUnit}
            serverHealth={serverHealth}
            onSaveStatements={(statements: FinancialStatement[]) => {
              mutateActiveCompany((c) => ({
                ...c,
                profile: { ...c.profile, updatedAt: new Date().toISOString() },
                statements,
              }));
              const latest = [...statements].sort((a, b) =>
                a.financialYear.localeCompare(b.financialYear)
              );
              if (
                latest.length > 0 &&
                !latest.some((s) => s.financialYear === store.activeFinancialYear)
              ) {
                setStore((prev) => ({
                  ...prev,
                  activeFinancialYear: latest[latest.length - 1].financialYear,
                }));
              }
            }}
          />
        );
      case 'pdf-extractor':
        if (!activeCompany) return renderEmptyCompanyGuard('Financial PDF Extractor');
        return (
          <FinancialPdfExtractorView
            company={activeCompany}
            unit={store.displayUnit}
            serverHealth={serverHealth}
            onSaveStatements={(statements: FinancialStatement[], targetFy?: string) => {
              mutateActiveCompany((c) => ({
                ...c,
                profile: { ...c.profile, updatedAt: new Date().toISOString() },
                statements,
              }));
              const sorted = [...statements].sort((a, b) =>
                a.financialYear.localeCompare(b.financialYear)
              );
              const nextFy =
                targetFy && sorted.some((s) => s.financialYear === targetFy)
                  ? targetFy
                  : sorted.length > 0 &&
                    !sorted.some((s) => s.financialYear === store.activeFinancialYear)
                  ? sorted[sorted.length - 1].financialYear
                  : null;
              if (nextFy) {
                setStore((prev) => ({
                  ...prev,
                  activeFinancialYear: nextFy,
                }));
              }
            }}
            onNavigate={setActiveSection}
          />
        );
      case 'banking':
        if (!activeCompany) return renderEmptyCompanyGuard('Banking Analysis');
        return (
          <BankingAnalysisView
            profile={activeCompany.profile}
            banking={
              activeCompany.banking ?? {
                accounts: [],
                transactions: [],
                thresholds: { ...DEFAULT_BANKING_THRESHOLDS },
              }
            }
            currentStmt={currentStmt}
            previousStmt={previousStmt}
            unit={store.displayUnit}
            serverHealth={serverHealth}
            onSaveBanking={(banking: BankingWorkspaceData) =>
              mutateActiveCompany((c) => ({
                ...c,
                profile: { ...c.profile, updatedAt: new Date().toISOString() },
                banking,
              }))
            }
          />
        );
      case 'reconciliation':
        if (!activeCompany) return renderEmptyCompanyGuard('Financial–Banking Reconciliation');
        return (
          <ReconciliationView
            company={activeCompany}
            currentStmt={currentStmt}
            previousStmt={previousStmt}
            ratioBundle={ratiosBundle}
            unit={store.displayUnit}
            onSaveDraft={(draft: ReconciliationPeriodDraft) =>
              mutateActiveCompany((c) => ({
                ...c,
                reconciliationDrafts: {
                  ...(c.reconciliationDrafts ?? {}),
                  [draft.draftKey]: draft,
                },
              }))
            }
          />
        );
      case 'credit-appraisal':
        if (!activeCompany) return renderEmptyCompanyGuard('Credit Appraisal');
        return (
          <CreditAppraisalView
            company={activeCompany}
            currentStmt={currentStmt}
            previousStmt={previousStmt}
            ratioBundle={ratiosBundle}
            warningSignals={warnings}
            debtors={debtorsAnalysis}
            creditors={creditorsAnalysis}
            baseCashFlow={baseCashFlow}
            downsideCashFlow={downsideCashFlow}
            unit={store.displayUnit}
            serverHealth={serverHealth}
            onSaveAppraisals={(creditAppraisals: CreditAppraisalReport[]) =>
              mutateActiveCompany((c) => ({
                ...c,
                creditAppraisals,
              }))
            }
          />
        );
      case 'overview':
        if (!activeCompany || !currentStmt || !ratiosBundle) {
          return renderEmptyCompanyGuard('Overview');
        }
        return (
          <OverviewView
            company={activeCompany}
            current={currentStmt}
            previous={previousStmt}
            bundle={ratiosBundle}
            warnings={warnings}
            baseCashFlow={baseCashFlow}
            downsideCashFlow={downsideCashFlow}
            unit={store.displayUnit}
            onNavigate={setActiveSection}
          />
        );
      case 'ratios':
        if (!activeCompany || !currentStmt || !ratiosBundle) {
          return renderEmptyCompanyGuard('Ratio Analysis');
        }
        return (
          <RatioAnalysisView
            companyName={activeCompany.profile.name}
            current={currentStmt}
            previous={previousStmt}
            bundle={ratiosBundle}
            unit={store.displayUnit}
          />
        );
      case 'warnings':
        if (!activeCompany) return renderEmptyCompanyGuard('Early Warning Signals');
        return (
          <EarlyWarningView
            warnings={warnings}
            thresholds={activeCompany.thresholds}
            onUpdateThresholds={(thresholds: WarningThresholdConfig) =>
              mutateActiveCompany((c) => ({ ...c, thresholds }))
            }
          />
        );
      case 'ageing':
        if (!activeCompany) return renderEmptyCompanyGuard('Debtors & Creditors');
        return (
          <DebtorsCreditorsView
            debtorsAnalysis={debtorsAnalysis}
            creditorsAnalysis={creditorsAnalysis}
            receivables={activeCompany.receivables}
            payables={activeCompany.payables}
            asOfDate={activeCompany.profile.analysisDate}
            unit={store.displayUnit}
            onSaveReceivables={(receivables: InvoiceRecord[]) =>
              mutateActiveCompany((c) => ({ ...c, receivables }))
            }
            onSavePayables={(payables: InvoiceRecord[]) =>
              mutateActiveCompany((c) => ({ ...c, payables }))
            }
          />
        );
      case 'cashflow':
        if (!activeCompany) return renderEmptyCompanyGuard('Cash Flow Planner');
        return (
          <CashFlowPlannerView
            baseline={
              activeCompany.cashFlowBaseline.length > 0
                ? activeCompany.cashFlowBaseline
                : buildEmpty13Weeks(activeCompany.profile.analysisDate || '2026-04-06')
            }
            unit={store.displayUnit}
            onSaveBaseline={(cashFlowBaseline: CashFlowWeek[]) =>
              mutateActiveCompany((c) => ({ ...c, cashFlowBaseline }))
            }
          />
        );
      case 'advisor':
        if (!activeCompany || !currentStmt || !ratiosBundle) {
          return renderEmptyCompanyGuard('AI Financial Advisor');
        }
        return (
          <AiAdvisorView
            profile={activeCompany.profile}
            current={currentStmt}
            previous={previousStmt}
            bundle={ratiosBundle}
            warnings={warnings}
            debtors={debtorsAnalysis}
            creditors={creditorsAnalysis}
            baseCashFlow={baseCashFlow}
            downsideCashFlow={downsideCashFlow}
            unit={store.displayUnit}
            serverHealth={serverHealth}
            savedNarrative={activeCompany.lastAdvisorNarrative}
            onSaveNarrative={(narrative: AdvisorNarrative) =>
              mutateActiveCompany((c) => ({ ...c, lastAdvisorNarrative: narrative }))
            }
          />
        );
      case 'reports':
        if (!activeCompany || !currentStmt || !ratiosBundle || !reportNarrative) {
          return renderEmptyCompanyGuard('Reports');
        }
        return (
          <ReportsView
            company={activeCompany}
            current={currentStmt}
            previous={previousStmt}
            bundle={ratiosBundle}
            warnings={warnings}
            debtors={debtorsAnalysis}
            creditors={creditorsAnalysis}
            baseCashFlow={baseCashFlow}
            downsideCashFlow={downsideCashFlow}
            narrative={reportNarrative}
            unit={store.displayUnit}
          />
        );
    }
  };

  return (
    <LayoutShell
      activeSection={activeSection}
      onSelectSection={setActiveSection}
      companies={store.companies}
      activeCompany={activeCompany}
      onSelectCompany={handleSelectCompany}
      availableYears={availableYears}
      activeYear={currentStmt?.financialYear ?? store.activeFinancialYear}
      onSelectYear={(fy) => setStore((prev) => ({ ...prev, activeFinancialYear: fy }))}
      displayUnit={store.displayUnit}
      onSelectUnit={(displayUnit: DisplayUnit) =>
        setStore((prev) => ({ ...prev, displayUnit }))
      }
      warningRedCount={warningCounts.red}
    >
      {renderContent()}
    </LayoutShell>
  );
}
