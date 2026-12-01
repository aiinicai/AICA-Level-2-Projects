import React, { useEffect, useState } from 'react';
import { apiFetch, getStoredToken, setStoredToken } from './api';
import { AuthSession, Lang, NavSection } from './types';
import { AuthScreen } from './components/AuthScreen';
import { Layout } from './components/Layout';
import { OnboardingWizard } from './components/OnboardingWizard';
import { DashboardView } from './components/DashboardView';
import { CustomersView } from './components/CustomersView';
import { InvoicesView } from './components/InvoicesView';
import { FollowUpsView } from './components/FollowUpsView';
import { WhatsAppView } from './components/WhatsAppView';
import { PaymentsView } from './components/PaymentsView';
import { DisputesView } from './components/DisputesView';
import { ReportsView } from './components/ReportsView';
import { AiAssistantView } from './components/AiAssistantView';
import { SettingsView } from './components/SettingsView';
import { CustomerPortalView } from './components/CustomerPortalView';

function detectInitialPortalToken(): string | null {
  const m = window.location.pathname.match(/^\/portal\/([^/]+)/);
  return m ? decodeURIComponent(m[1]) : null;
}

export default function App() {
  const [lang, setLang] = useState<Lang>('en');
  const [session, setSession] = useState<AuthSession | null>(null);
  const [booting, setBooting] = useState(true);
  const [activeTab, setActiveTab] = useState<NavSection>('dashboard');
  const [portalToken, setPortalToken] = useState<string | null>(detectInitialPortalToken);
  const [dismissedOnboarding, setDismissedOnboarding] = useState(false);

  // Drill-down & Quick Action state
  const [selectedCustomerId, setSelectedCustomerId] = useState<string | undefined>(undefined);
  const [selectedInvoiceId, setSelectedInvoiceId] = useState<string | undefined>(undefined);
  const [invoiceStatusFilter, setInvoiceStatusFilter] = useState('');
  const [invoiceAgeingFilter, setInvoiceAgeingFilter] = useState('');
  const [whatsappInvoiceId, setWhatsappInvoiceId] = useState<string | undefined>(undefined);
  const [createInvoiceTrigger, setCreateInvoiceTrigger] = useState(0);
  const [createPaymentTrigger, setCreatePaymentTrigger] = useState(0);
  const [createFollowUpTrigger, setCreateFollowUpTrigger] = useState(0);

  useEffect(() => {
    document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr';
    document.documentElement.lang = lang;
  }, [lang]);

  async function refreshSession() {
    const token = getStoredToken();
    if (!token) {
      setSession(null);
      setBooting(false);
      return;
    }
    try {
      const s = await apiFetch<AuthSession>('/auth/me');
      setStoredToken(s.token);
      setSession(s);
    } catch {
      setStoredToken(null);
      setSession(null);
    } finally {
      setBooting(false);
    }
  }

  useEffect(() => {
    refreshSession();
  }, []);

  if (portalToken) {
    return (
      <CustomerPortalView
        token={portalToken}
        onExitPortal={() => {
          setPortalToken(null);
          if (window.location.pathname.startsWith('/portal/')) {
            window.history.replaceState({}, '', '/');
          }
        }}
      />
    );
  }

  if (booting) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center text-xs text-slate-500">
        Loading Wasool Oman...
      </div>
    );
  }

  if (!session) {
    return (
      <AuthScreen
        lang={lang}
        onToggleLang={() => setLang((l) => (l === 'en' ? 'ar' : 'en'))}
        onAuthenticated={(s) => {
          setSession(s);
          setActiveTab('dashboard');
          setDismissedOnboarding(false);
        }}
        onOpenPortalPreview={(tok) => setPortalToken(tok)}
      />
    );
  }

  async function handleSwitchBusiness(businessId: string) {
    const updated = await apiFetch<AuthSession>('/auth/switch-business', {
      method: 'POST',
      body: JSON.stringify({ businessId }),
    });
    setStoredToken(updated.token);
    setSession(updated);
    setSelectedCustomerId(undefined);
    setSelectedInvoiceId(undefined);
    setActiveTab('dashboard');
  }

  function handleSignOut() {
    setStoredToken(null);
    setSession(null);
  }

  function handleQuickAction(action: 'invoice' | 'payment' | 'followup') {
    if (action === 'invoice') {
      setActiveTab('invoices');
      setCreateInvoiceTrigger((n) => n + 1);
    } else if (action === 'payment') {
      setActiveTab('payments');
      setCreatePaymentTrigger((n) => n + 1);
    } else {
      setActiveTab('followups');
      setCreateFollowUpTrigger((n) => n + 1);
    }
  }

  function handleDrillDown(
    tab: NavSection,
    opts?: { statusFilter?: string; ageingFilter?: string; customerId?: string }
  ) {
    setInvoiceStatusFilter(opts?.statusFilter || '');
    setInvoiceAgeingFilter(opts?.ageingFilter || '');
    setSelectedCustomerId(opts?.customerId);
    setActiveTab(tab);
  }

  return (
    <Layout
      session={session}
      activeTab={activeTab}
      lang={lang}
      onSelectTab={(tab) => {
        if (tab !== 'invoices') {
          setInvoiceStatusFilter('');
          setInvoiceAgeingFilter('');
          setSelectedInvoiceId(undefined);
        }
        if (tab !== 'customers') {
          setSelectedCustomerId(undefined);
        }
        setActiveTab(tab);
      }}
      onToggleLang={() => setLang((l) => (l === 'en' ? 'ar' : 'en'))}
      onQuickAction={handleQuickAction}
      onSearchSelect={(type, id) => {
        if (type === 'customer') {
          setSelectedCustomerId(id);
          setActiveTab('customers');
        } else {
          setSelectedInvoiceId(id);
          setActiveTab('invoices');
        }
      }}
      onSwitchBusiness={handleSwitchBusiness}
      onSignOut={handleSignOut}
    >
      {session.business.onboarding_completed === 0 && !dismissedOnboarding && activeTab === 'dashboard' && (
        <OnboardingWizard
          business={session.business}
          lang={lang}
          onNavigate={(tab) => setActiveTab(tab)}
          onUpdated={refreshSession}
          onDismiss={() => setDismissedOnboarding(true)}
        />
      )}

      {activeTab === 'dashboard' && (
        <DashboardView session={session} lang={lang} onDrillDown={handleDrillDown} />
      )}
      {activeTab === 'customers' && (
        <CustomersView
          session={session}
          lang={lang}
          initialCustomerId={selectedCustomerId}
          onOpenPortalPreview={(tok) => setPortalToken(tok)}
        />
      )}
      {activeTab === 'invoices' && (
        <InvoicesView
          session={session}
          lang={lang}
          initialStatusFilter={invoiceStatusFilter}
          initialAgeingFilter={invoiceAgeingFilter}
          initialInvoiceId={selectedInvoiceId}
          openCreateTrigger={createInvoiceTrigger}
          onJumpToWhatsApp={(invId) => {
            setWhatsappInvoiceId(invId);
            setActiveTab('whatsapp');
          }}
        />
      )}
      {activeTab === 'followups' && (
        <FollowUpsView session={session} lang={lang} openLogTrigger={createFollowUpTrigger} />
      )}
      {activeTab === 'whatsapp' && (
        <WhatsAppView session={session} lang={lang} preselectedInvoiceId={whatsappInvoiceId} />
      )}
      {activeTab === 'payments' && (
        <PaymentsView session={session} lang={lang} openCreateTrigger={createPaymentTrigger} />
      )}
      {activeTab === 'disputes' && <DisputesView session={session} lang={lang} />}
      {activeTab === 'reports' && <ReportsView lang={lang} />}
      {activeTab === 'ai' && <AiAssistantView session={session} lang={lang} />}
      {activeTab === 'settings' && (
        <SettingsView session={session} lang={lang} onSessionUpdated={refreshSession} />
      )}
    </Layout>
  );
}
