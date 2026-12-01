import React, { useEffect, useState } from 'react';
import {
  AlertOctagon,
  BarChart3,
  Bot,
  CalendarClock,
  CreditCard,
  FileText,
  Globe,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquare,
  Plus,
  Search,
  Settings,
  Users,
  X,
} from 'lucide-react';
import { apiFetch } from '../api';
import { formatOMR, t } from '../i18n';
import { AuthSession, Lang, NavSection } from '../types';

interface Props {
  session: AuthSession;
  activeTab: NavSection;
  lang: Lang;
  onSelectTab: (tab: NavSection) => void;
  onToggleLang: () => void;
  onQuickAction: (action: 'invoice' | 'payment' | 'followup') => void;
  onSearchSelect: (type: 'customer' | 'invoice', id: string) => void;
  onSwitchBusiness: (businessId: string) => void;
  onSignOut: () => void;
  children: React.ReactNode;
}

export function Layout({
  session,
  activeTab,
  lang,
  onSelectTab,
  onToggleLang,
  onQuickAction,
  onSearchSelect,
  onSwitchBusiness,
  onSignOut,
  children,
}: Props) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const [searchResults, setSearchResults] = useState<{
    customers: any[];
    invoices: any[];
    payments: any[];
  } | null>(null);

  const dict = t(lang);
  const isAr = lang === 'ar';
  const canWrite = session.user.role !== 'viewer';

  const navItems: Array<{ id: NavSection; label: string; icon: React.ComponentType<{ className?: string }> }> = [
    { id: 'dashboard', label: dict.nav.dashboard, icon: LayoutDashboard },
    { id: 'customers', label: dict.nav.customers, icon: Users },
    { id: 'invoices', label: dict.nav.invoices, icon: FileText },
    { id: 'followups', label: dict.nav.followups, icon: CalendarClock },
    { id: 'whatsapp', label: dict.nav.whatsapp, icon: MessageSquare },
    { id: 'payments', label: dict.nav.payments, icon: CreditCard },
    { id: 'disputes', label: dict.nav.disputes, icon: AlertOctagon },
    { id: 'reports', label: dict.nav.reports, icon: BarChart3 },
    { id: 'ai', label: dict.nav.ai, icon: Bot },
    { id: 'settings', label: dict.nav.settings, icon: Settings },
  ];

  useEffect(() => {
    const trimmed = searchTerm.trim();
    if (trimmed.length < 2) {
      setSearchResults(null);
      return;
    }
    const timer = setTimeout(() => {
      apiFetch(`/search?q=${encodeURIComponent(trimmed)}`)
        .then((res) => setSearchResults(res))
        .catch(() => setSearchResults(null));
    }, 200);
    return () => clearTimeout(timer);
  }, [searchTerm]);

  const brandName = isAr ? session.business.app_name_ar || session.business.app_name : session.business.app_name;

  const sidebarContent = (
    <div className="flex flex-col h-full bg-[#0F2744] text-white w-60 shrink-0">
      <div className="px-5 py-4 border-b border-white/10 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2.5 min-w-0">
          <div
            className="w-8 h-8 rounded-md flex items-center justify-center text-xs font-bold text-white shrink-0"
            style={{ backgroundColor: session.business.logo_color || '#0D9488' }}
          >
            {session.business.logo_text || 'WO'}
          </div>
          <span className="text-sm font-semibold tracking-tight truncate">{brandName}</span>
        </div>
        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          className="lg:hidden p-1 text-slate-300 hover:text-white"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      <div className="px-4 py-3 border-b border-white/10">
        {session.available_businesses.length > 1 ? (
          <select
            value={session.business.id}
            onChange={(e) => onSwitchBusiness(e.target.value)}
            className="w-full bg-white/10 text-white text-xs rounded-md px-2.5 py-1.5 border border-white/15 focus:outline-none"
          >
            {session.available_businesses.map((b) => (
              <option key={b.business_id} value={b.business_id} className="text-slate-900">
                {b.legal_name} ({b.role})
              </option>
            ))}
          </select>
        ) : (
          <div className="text-xs text-slate-200 truncate font-medium">
            {isAr && session.business.legal_name_ar
              ? session.business.legal_name_ar
              : session.business.legal_name}
          </div>
        )}
        <div className="mt-1 flex items-center gap-1.5 text-[11px] text-slate-300">
          <span className="capitalize">{session.user.role}</span>
          <span aria-hidden="true">·</span>
          <span>{session.subscription.plan.name}</span>
        </div>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-3 space-y-0.5">
        {navItems.map((item) => {
          const Icon = item.icon;
          const active = activeTab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                onSelectTab(item.id);
                setMobileOpen(false);
              }}
              className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-md text-xs font-medium transition-colors whitespace-nowrap ${
                active
                  ? 'bg-teal-600 text-white'
                  : 'text-slate-300 hover:text-white hover:bg-white/10'
              }`}
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span className="truncate">{item.label}</span>
            </button>
          );
        })}
      </nav>

      <div className="p-3 border-t border-white/10 space-y-2">
        <div className="px-2">
          <p className="text-xs font-medium text-white truncate">{session.user.name}</p>
          <p className="text-[11px] text-slate-400 truncate">{session.user.email}</p>
        </div>
        <button
          type="button"
          onClick={onSignOut}
          className="w-full flex items-center gap-2 px-3 py-2 text-xs font-medium text-slate-300 hover:text-white hover:bg-white/10 rounded-md transition-colors"
        >
          <LogOut className="w-4 h-4 shrink-0" />
          <span>{dict.common.signOut}</span>
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-slate-50 text-slate-900">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:flex lg:sticky lg:top-0 lg:h-screen">{sidebarContent}</aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-slate-900/50" onClick={() => setMobileOpen(false)} />
          <div className="relative z-10 flex h-full">{sidebarContent}</div>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Bar */}
        <header className="sticky top-0 z-30 bg-white border-b border-slate-200 px-4 lg:px-6 py-3 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 flex-1 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 -ms-2 text-slate-600 hover:text-slate-900 rounded-md"
              aria-label="Open navigation"
            >
              <Menu className="w-5 h-5" />
            </button>

            <div className="relative flex-1 max-w-md">
              <Search className="w-4 h-4 text-slate-400 absolute top-1/2 -translate-y-1/2 start-3 pointer-events-none" />
              <input
                type="text"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder={dict.common.searchPlaceholder}
                className="w-full ps-9 pe-3 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-md focus:outline-none focus:bg-white focus:border-teal-600"
              />
              {searchResults && (
                <div className="absolute top-full mt-1 start-0 end-0 bg-white border border-slate-200 rounded-lg shadow-lg z-40 max-h-80 overflow-y-auto p-2 space-y-2">
                  {searchResults.customers.length === 0 &&
                  searchResults.invoices.length === 0 &&
                  searchResults.payments.length === 0 ? (
                    <p className="text-xs text-slate-500 p-2">{dict.common.noData}</p>
                  ) : (
                    <>
                      {searchResults.customers.map((c) => (
                        <button
                          key={c.id}
                          type="button"
                          onClick={() => {
                            setSearchTerm('');
                            setSearchResults(null);
                            onSearchSelect('customer', c.id);
                          }}
                          className="w-full text-start px-2.5 py-1.5 hover:bg-slate-50 rounded text-xs flex items-center justify-between"
                        >
                          <span className="font-medium text-slate-900">{c.name}</span>
                          <span className="text-[11px] text-slate-500 font-mono-tabular">{c.phone}</span>
                        </button>
                      ))}
                      {searchResults.invoices.map((inv) => (
                        <button
                          key={inv.id}
                          type="button"
                          onClick={() => {
                            setSearchTerm('');
                            setSearchResults(null);
                            onSearchSelect('invoice', inv.id);
                          }}
                          className="w-full text-start px-2.5 py-1.5 hover:bg-slate-50 rounded text-xs flex items-center justify-between"
                        >
                          <span>
                            <span className="font-mono-tabular font-semibold text-teal-700">
                              {inv.invoice_number}
                            </span>{' '}
                            · {inv.customer_name}
                          </span>
                          <span className="font-mono-tabular text-slate-700">
                            {formatOMR(inv.outstanding_baisa, lang)}
                          </span>
                        </button>
                      ))}
                    </>
                  )}
                </div>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {canWrite && (
              <div className="hidden md:flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => onQuickAction('invoice')}
                  className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-semibold text-white bg-teal-600 hover:bg-teal-700 rounded-md transition-colors whitespace-nowrap shrink-0"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>{dict.common.quickInvoice}</span>
                </button>
                {['owner', 'admin', 'accountant'].includes(session.user.role) && (
                  <button
                    type="button"
                    onClick={() => onQuickAction('payment')}
                    className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-medium text-slate-700 border border-slate-200 hover:bg-slate-50 rounded-md transition-colors whitespace-nowrap shrink-0"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    <span>{dict.common.quickPayment}</span>
                  </button>
                )}
              </div>
            )}

            <button
              type="button"
              onClick={onToggleLang}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-700 border border-slate-200 hover:bg-slate-50 rounded-md whitespace-nowrap shrink-0"
            >
              <Globe className="w-3.5 h-3.5 text-teal-700" />
              <span>{isAr ? 'EN' : 'عربي'}</span>
            </button>
          </div>
        </header>

        {!canWrite && (
          <div className="bg-slate-100 border-b border-slate-200 px-4 lg:px-6 py-2 text-xs text-slate-600">
            {dict.common.readOnlyNotice}
          </div>
        )}

        <main className="flex-1 p-4 lg:p-6 max-w-[1400px] w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
