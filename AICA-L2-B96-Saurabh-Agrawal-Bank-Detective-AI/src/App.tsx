import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  CreditCard,
  FileSpreadsheet,
  GitCompareArrows,
  LayoutDashboard,
  ListFilter,
  Loader2,
  LogIn,
  LogOut,
  Menu,
  MessageSquare,
  Moon,
  ShieldCheck,
  Sun,
  Upload,
  X,
} from 'lucide-react';
import { AuthProvider, useAuth } from './context/AuthContext.tsx';
import { OverviewDashboard } from './components/OverviewDashboard.tsx';
import { TransactionsLedger } from './components/TransactionsLedger.tsx';
import { DetectiveAlertsView } from './components/DetectiveAlertsView.tsx';
import { ReconciliationView } from './components/ReconciliationView.tsx';
import { AssistantView } from './components/AssistantView.tsx';
import { ReportsAndAccountsView } from './components/ReportsAndAccountsView.tsx';
import { BillingSecurityView } from './components/BillingSecurityView.tsx';
import {
  UploadReviewModal,
  type DemoConfirmedPayload,
} from './components/UploadReviewModal.tsx';
import type {
  AuditLogRecord,
  BankAccount,
  CategorizationRule,
  DetectiveAlert,
  ExtractedTransaction,
  StatementRecord,
  SubscriptionPlanId,
  UserProfile,
} from './types/finance.ts';

type NavTab =
  | 'overview'
  | 'transactions'
  | 'alerts'
  | 'reconcile'
  | 'assistant'
  | 'reports'
  | 'billing';

const NAV_ITEMS: Array<{ id: NavTab; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: 'overview', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'transactions', label: 'Transactions', icon: ListFilter },
  { id: 'alerts', label: 'Detective Flags', icon: AlertTriangle },
  { id: 'reconcile', label: 'Reconciliation', icon: GitCompareArrows },
  { id: 'assistant', label: 'AI Assistant', icon: MessageSquare },
  { id: 'reports', label: 'Reports & Accounts', icon: FileSpreadsheet },
  { id: 'billing', label: 'Plans & Security', icon: CreditCard },
];

function WorkspaceShell() {
  const {
    firebaseUser,
    authReady,
    isDark,
    toggleTheme,
    loginWithGoogle,
    logout,
    authenticatedFetch,
    authError,
  } = useAuth();

  const [activeTab, setActiveTab] = useState<NavTab>('overview');
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [seeding, setSeeding] = useState(false);

  const [isDemo, setIsDemo] = useState(true);
  const [userProfile, setUserProfile] = useState<UserProfile>({
    id: 0,
    uid: 'demo',
    email: 'demo@bankdetective.ai',
    displayName: 'Demo Workspace',
    plan: 'business',
    retentionDays: 90,
    monthlyUploadsUsed: 1,
    monthlyAiQueriesUsed: 0,
  });
  const [accounts, setAccounts] = useState<BankAccount[]>([]);
  const [statements, setStatements] = useState<StatementRecord[]>([]);
  const [transactions, setTransactions] = useState<ExtractedTransaction[]>([]);
  const [alerts, setAlerts] = useState<DetectiveAlert[]>([]);
  const [rules, setRules] = useState<CategorizationRule[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogRecord[]>([]);
  const [selectedAccountFilter, setSelectedAccountFilter] = useState<string>('all');

  const loadWorkspace = useCallback(async () => {
    if (!authReady) return;
    setLoading(true);
    setError(null);
    try {
      const res = firebaseUser
        ? await authenticatedFetch('/api/workspace')
        : await fetch('/api/demo/workspace');

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || 'Failed to load workspace.');
      }

      setIsDemo(Boolean(data.isDemo));
      setUserProfile(data.user);
      setAccounts(data.accounts || []);
      setStatements(data.statements || []);
      setTransactions(data.transactions || []);
      setAlerts(data.alerts || []);
      setRules(data.rules || []);
      setAuditLogs(data.auditLogs || []);
    } catch (err: any) {
      setError(err.message || 'Could not load financial data.');
    } finally {
      setLoading(false);
    }
  }, [authReady, firebaseUser, authenticatedFetch]);

  useEffect(() => {
    loadWorkspace();
  }, [loadWorkspace]);

  const filteredStatements = useMemo(() => {
    if (selectedAccountFilter === 'all') return statements;
    return statements.filter(
      (s) => String(s.bankAccountId) === selectedAccountFilter
    );
  }, [statements, selectedAccountFilter]);

  const filteredTransactions = useMemo(() => {
    if (selectedAccountFilter === 'all') return transactions;
    return transactions.filter(
      (t) => String(t.bankAccountId) === selectedAccountFilter
    );
  }, [transactions, selectedAccountFilter]);

  const filteredAlerts = useMemo(() => {
    if (selectedAccountFilter === 'all') return alerts;
    const stmtIds = new Set(filteredStatements.map((s) => s.id));
    return alerts.filter((a) => stmtIds.has(a.statementId));
  }, [alerts, filteredStatements, selectedAccountFilter]);

  const handleSeedSampleForUser = async () => {
    setSeeding(true);
    try {
      const res = await authenticatedFetch('/api/demo/seed', { method: 'POST' });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || 'Failed to load sample dataset.');
      await loadWorkspace();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSeeding(false);
    }
  };

  const handleUpdateTransaction = async (
    txId: number,
    updates: {
      category: string;
      counterparty: string;
      isGstRelated: boolean;
      rememberRule: boolean;
      ruleKeyword: string;
    }
  ) => {
    if (isDemo) {
      setTransactions((prev) =>
        prev.map((t) => {
          const matchesRule =
            updates.rememberRule &&
            updates.ruleKeyword.trim().length >= 3 &&
            t.description
              .toUpperCase()
              .includes(updates.ruleKeyword.trim().toUpperCase());
          if (t.id === txId || matchesRule) {
            return {
              ...t,
              category: updates.category,
              counterparty: updates.counterparty,
              isGstRelated: updates.isGstRelated,
              isReviewed: true,
            };
          }
          return t;
        })
      );
      if (updates.rememberRule && updates.ruleKeyword.trim()) {
        setRules((prev) => [
          {
            id: Date.now(),
            keyword: updates.ruleKeyword.trim(),
            category: updates.category,
            counterparty: updates.counterparty,
            isGstRelated: updates.isGstRelated,
          },
          ...prev,
        ]);
      }
      return;
    }

    const res = await authenticatedFetch(`/api/transactions/${txId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(updates),
    });
    if (res.ok) {
      await loadWorkspace();
    }
  };

  const handleDeleteRule = async (ruleId: number) => {
    const res = await authenticatedFetch(`/api/rules/${ruleId}`, {
      method: 'DELETE',
    });
    if (res.ok) {
      setRules((prev) => prev.filter((r) => r.id !== ruleId));
    }
  };

  const handleUpdateAlertStatus = async (
    alertId: number,
    status: 'open' | 'verified' | 'dismissed'
  ) => {
    if (isDemo) {
      setAlerts((prev) =>
        prev.map((a) => (a.id === alertId ? { ...a, status } : a))
      );
      return;
    }
    const res = await authenticatedFetch(`/api/alerts/${alertId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status }),
    });
    if (res.ok) {
      setAlerts((prev) =>
        prev.map((a) => (a.id === alertId ? { ...a, status } : a))
      );
    }
  };

  const handleAddAccount = async (payload: {
    accountName: string;
    bankName: string;
    accountNumberMasked: string;
    accountType: string;
    ifscCode: string;
  }) => {
    const res = await authenticatedFetch('/api/accounts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      setError(data.error || 'Could not add bank account.');
      return;
    }
    await loadWorkspace();
  };

  const handleDeleteStatement = async (id: number) => {
    setError(null);
    if (isDemo) {
      const target = statements.find((s) => s.id === id);
      setStatements((prev) => prev.filter((s) => s.id !== id));
      setTransactions((prev) => prev.filter((t) => t.statementId !== id));
      setAlerts((prev) => prev.filter((a) => a.statementId !== id));
      setAuditLogs((prev) => [
        {
          id: Date.now(),
          action: 'REMOVE_SESSION_STATEMENT',
          resourceType: 'statement',
          resourceId: String(id),
          details: `Removed statement ${target?.fileName || id} from active session.`,
          createdAt: new Date().toISOString(),
        },
        ...prev,
      ]);
      return;
    }

    const res = await authenticatedFetch(`/api/statements/${id}`, {
      method: 'DELETE',
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      setError(data.error || 'Failed to delete statement.');
      return;
    }
    await loadWorkspace();
  };

  const handleChangePlan = async (plan: SubscriptionPlanId) => {
    const res = await authenticatedFetch('/api/subscription', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ plan }),
    });
    if (res.ok) {
      await loadWorkspace();
    }
  };

  const handleChangeRetention = async (retentionDays: number) => {
    const res = await authenticatedFetch('/api/retention', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ retentionDays }),
    });
    if (res.ok) {
      await loadWorkspace();
    }
  };

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 flex-col justify-between border-r border-slate-200 bg-white lg:flex dark:border-slate-800 dark:bg-slate-900">
        <div>
          <div className="border-b border-slate-200 px-5 py-4 dark:border-slate-800">
            <div className="flex items-center gap-2.5">
              <ShieldCheck className="h-5 w-5 shrink-0 text-blue-700 dark:text-blue-400" />
              <span className="text-base font-bold tracking-tight text-slate-900 whitespace-nowrap dark:text-slate-100">
                Bank Detective AI
              </span>
            </div>
            <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">
              Your Bank Statement. Our Intelligence.
            </p>
          </div>

          <nav className="space-y-1 p-3">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setActiveTab(item.id)}
                  className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-sm font-medium transition-colors whitespace-nowrap ${
                    active
                      ? 'bg-blue-50 text-blue-800 dark:bg-blue-950/60 dark:text-blue-300'
                      : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100'
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span className="truncate">{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        <div className="border-t border-slate-200 p-4 dark:border-slate-800">
          {accounts.length > 0 && (
            <div className="mb-3">
              <label className="mb-1 block text-[11px] font-medium text-slate-500 dark:text-slate-400">
                Active Account Scope
              </label>
              <select
                value={selectedAccountFilter}
                onChange={(e) => setSelectedAccountFilter(e.target.value)}
                className="w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs text-slate-800 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-200"
              >
                <option value="all">All Accounts ({accounts.length})</option>
                {accounts.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.accountName}
                  </option>
                ))}
              </select>
            </div>
          )}

          <div className="flex items-center justify-between text-xs">
            <span className="truncate text-slate-600 dark:text-slate-400">
              {firebaseUser ? firebaseUser.email : 'Demo Sandbox'}
            </span>
            <button
              onClick={toggleTheme}
              aria-label="Toggle Light/Dark theme"
              className="rounded-lg border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            >
              {isDark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </div>
      </aside>

      {/* Mobile Navigation Drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-950/50"
            onClick={() => setMobileMenuOpen(false)}
          />
          <div className="relative z-10 flex w-64 flex-col justify-between bg-white p-4 dark:bg-slate-900">
            <div>
              <div className="mb-4 flex items-center justify-between">
                <span className="font-bold text-slate-900 dark:text-slate-100">
                  Bank Detective AI
                </span>
                <button
                  onClick={() => setMobileMenuOpen(false)}
                  className="rounded p-1 text-slate-500"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>
              <nav className="space-y-1">
                {NAV_ITEMS.map((item) => {
                  const Icon = item.icon;
                  const active = activeTab === item.id;
                  return (
                    <button
                      key={item.id}
                      onClick={() => {
                        setActiveTab(item.id);
                        setMobileMenuOpen(false);
                      }}
                      className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium ${
                        active
                          ? 'bg-blue-50 text-blue-800 dark:bg-blue-950/60 dark:text-blue-300'
                          : 'text-slate-600 dark:text-slate-400'
                      }`}
                    >
                      <Icon className="h-4 w-4" />
                      {item.label}
                    </button>
                  );
                })}
              </nav>
            </div>
            <button
              onClick={toggleTheme}
              className="flex items-center justify-center gap-2 rounded-lg border border-slate-200 py-2 text-xs font-medium dark:border-slate-700"
            >
              {isDark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
              {isDark ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
            </button>
          </div>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Clean Top Header Bar */}
        <header className="flex items-center justify-between gap-4 border-b border-slate-200 bg-white px-4 py-3 sm:px-6 dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileMenuOpen(true)}
              aria-label="Open menu"
              className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden dark:text-slate-300 dark:hover:bg-slate-800"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="truncate text-sm font-medium text-slate-600 dark:text-slate-400">
              <span>Bank Detective AI</span>
              <span className="mx-2">/</span>
              <span className="font-semibold text-slate-900 dark:text-slate-100">
                {NAV_ITEMS.find((i) => i.id === activeTab)?.label}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            <button
              onClick={() => setUploadOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-blue-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-800 whitespace-nowrap shrink-0"
            >
              <Upload className="h-3.5 w-3.5" />
              Upload Statement
            </button>

            {firebaseUser ? (
              <button
                onClick={logout}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800 whitespace-nowrap shrink-0"
              >
                <LogOut className="h-3.5 w-3.5" />
                Sign Out
              </button>
            ) : (
              <button
                onClick={loginWithGoogle}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-900 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:hover:bg-slate-800 whitespace-nowrap shrink-0"
              >
                <LogIn className="h-3.5 w-3.5" />
                Sign in with Google
              </button>
            )}
          </div>
        </header>

        {/* Clearly Labeled Sample Demo / Empty Onboarding Banner */}
        {isDemo && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-amber-200 bg-amber-50 px-6 py-2.5 text-xs text-amber-900 dark:border-amber-900/50 dark:bg-amber-950/30 dark:text-amber-200">
            <span>
              <strong>Sample Demo Mode:</strong> Viewing realistic Indian MSME sample data (Apex Precision Components Pvt Ltd). Sign in with Google to persist your own isolated customer statements.
            </span>
            <button
              onClick={loginWithGoogle}
              className="font-semibold underline hover:no-underline whitespace-nowrap"
            >
              Create Private Workspace
            </button>
          </div>
        )}

        {!isDemo && !loading && statements.length === 0 && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-blue-200 bg-blue-50 px-6 py-2.5 text-xs text-blue-900 dark:border-blue-900/50 dark:bg-blue-950/30 dark:text-blue-200">
            <span>
              Welcome to your private workspace, <strong>{userProfile.email}</strong>. Upload your first statement or load our clearly labeled Indian MSME sample statement to test all tools.
            </span>
            <button
              onClick={handleSeedSampleForUser}
              disabled={seeding}
              className="rounded-md bg-blue-700 px-3 py-1 font-semibold text-white hover:bg-blue-800 disabled:opacity-50 whitespace-nowrap"
            >
              {seeding ? 'Loading Sample...' : 'Load Sample Statement'}
            </button>
          </div>
        )}

        {(error || authError) && (
          <div className="mx-6 mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700 dark:border-red-900/50 dark:bg-red-950/40 dark:text-red-300">
            {error || authError}
          </div>
        )}

        {/* Viewport Content */}
        <main className="mx-auto w-full max-w-[1320px] flex-1 p-4 sm:p-6">
          {loading ? (
            <div className="flex h-72 items-center justify-center">
              <div className="flex items-center gap-2.5 text-sm text-slate-500">
                <Loader2 className="h-5 w-5 animate-spin text-blue-600" />
                Loading financial workspace...
              </div>
            </div>
          ) : (
            <>
              {activeTab === 'overview' && (
                <OverviewDashboard
                  accounts={accounts}
                  statements={filteredStatements}
                  transactions={filteredTransactions}
                  alerts={filteredAlerts}
                  isDemo={isDemo}
                  onOpenUpload={() => setUploadOpen(true)}
                  onNavigate={(tab) => setActiveTab(tab as NavTab)}
                  onDeleteStatement={handleDeleteStatement}
                  onLoadSample={isDemo ? loadWorkspace : handleSeedSampleForUser}
                />
              )}

              {activeTab === 'transactions' && (
                <TransactionsLedger
                  transactions={filteredTransactions}
                  rules={rules}
                  isDemo={isDemo}
                  onUpdateTransaction={handleUpdateTransaction}
                  onDeleteRule={handleDeleteRule}
                />
              )}

              {activeTab === 'alerts' && (
                <DetectiveAlertsView
                  alerts={filteredAlerts}
                  onUpdateAlertStatus={handleUpdateAlertStatus}
                />
              )}

              {activeTab === 'reconcile' && (
                <ReconciliationView
                  statements={filteredStatements}
                  transactions={filteredTransactions}
                  isDemo={isDemo}
                  authenticatedFetch={authenticatedFetch}
                />
              )}

              {activeTab === 'assistant' && (
                <AssistantView
                  statements={filteredStatements}
                  transactions={filteredTransactions}
                  alerts={filteredAlerts}
                  isDemo={isDemo}
                  authenticatedFetch={authenticatedFetch}
                />
              )}

              {activeTab === 'reports' && (
                <ReportsAndAccountsView
                  accounts={accounts}
                  statements={filteredStatements}
                  transactions={filteredTransactions}
                  alerts={filteredAlerts}
                  isDemo={isDemo}
                  onRequireAuth={loginWithGoogle}
                  onAddAccount={handleAddAccount}
                  onDeleteStatement={handleDeleteStatement}
                  onNavigateReconcile={() => setActiveTab('reconcile')}
                />
              )}

              {activeTab === 'billing' && (
                <BillingSecurityView
                  user={userProfile}
                  accountCount={accounts.length}
                  auditLogs={auditLogs}
                  isDemo={isDemo}
                  onRequireAuth={loginWithGoogle}
                  onChangePlan={handleChangePlan}
                  onChangeRetention={handleChangeRetention}
                />
              )}
            </>
          )}
        </main>
      </div>

      <UploadReviewModal
        isOpen={uploadOpen}
        onClose={() => setUploadOpen(false)}
        accounts={accounts}
        isDemoMode={isDemo}
        onRequireAuth={loginWithGoogle}
        authenticatedFetch={authenticatedFetch}
        onSuccess={loadWorkspace}
        onDemoConfirmed={(payload: DemoConfirmedPayload) => {
          const uniqueStmtId = Date.now();
          const newStmt = { ...payload.statement, id: uniqueStmtId };
          const newTxs = payload.transactions.map((t) => ({
            ...t,
            statementId: uniqueStmtId,
          }));
          const newAlerts = payload.alerts.map((a) => ({
            ...a,
            statementId: uniqueStmtId,
          }));

          const hasOnlyInitialSample =
            statements.length === 1 &&
            statements[0].id === 1 &&
            statements[0].isDemo;

          if (statements.length === 0 || hasOnlyInitialSample) {
            setAccounts([payload.account]);
            setStatements([newStmt]);
            setTransactions(newTxs);
            setAlerts(newAlerts);
          } else {
            setAccounts((prev) =>
              prev.some((a) => a.id === payload.account.id)
                ? prev
                : [...prev, payload.account]
            );
            setStatements((prev) => [...prev, newStmt]);
            setTransactions((prev) => [...prev, ...newTxs]);
            setAlerts((prev) => [...prev, ...newAlerts]);
          }
          setSelectedAccountFilter('all');
          setActiveTab('overview');
        }}
      />
    </div>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <WorkspaceShell />
    </AuthProvider>
  );
}
