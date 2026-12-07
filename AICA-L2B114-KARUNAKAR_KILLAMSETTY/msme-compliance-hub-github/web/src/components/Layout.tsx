import { useState, type ComponentType } from 'react';
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom';
import { KeyRound } from 'lucide-react';
import {
  LayoutDashboard, ListTodo, Building2, FileText, Calculator, Percent, FileBarChart, CalendarDays, Upload, BookOpen, ShieldCheck, Menu, LogOut, Sun, Moon, Monitor,
} from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { USE_MOCK, CONFIG_MISSING } from '@/api/client';
import { NotificationsBell } from './NotificationsBell';
import { ChatPanel } from './ChatPanel';
import { ErrorBoundary } from './ErrorBoundary';
import { applyTheme, getThemePref, type ThemePref } from '@/lib/theme';
import { getMockRole, setMockRole } from '@/mock/mockBackend';
import { ROLES, type Role } from '@/api/types';
import type { Perm } from '@/lib/roles';

interface NavItem {
  to: string;
  label: string;
  icon: ComponentType<{ className?: string }>;
  perm?: Perm;
}
const NAV: NavItem[] = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/actions', label: 'Action queue', icon: ListTodo },
  { to: '/vendors', label: 'Vendors', icon: Building2 },
  { to: '/invoices', label: 'Invoices', icon: FileText },
  { to: '/interest', label: 'Interest', icon: Calculator },
  { to: '/rates', label: 'Rate master', icon: Percent },
  { to: '/reports', label: 'Reports', icon: FileBarChart },
  { to: '/calendar', label: 'Calendar', icon: CalendarDays },
  { to: '/uploads', label: 'Data uploads', icon: Upload },
  { to: '/help', label: 'Help', icon: BookOpen },
  { to: '/admin', label: 'Admin', icon: ShieldCheck, perm: 'admin' },
];

function ThemeToggle() {
  const [pref, setPref] = useState<ThemePref>(getThemePref());
  const next: Record<ThemePref, ThemePref> = { system: 'light', light: 'dark', dark: 'system' };
  const Icon = pref === 'light' ? Sun : pref === 'dark' ? Moon : Monitor;
  return (
    <button
      className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
      title={`Theme: ${pref} (click to change)`}
      aria-label="Toggle theme"
      onClick={() => {
        const n = next[pref];
        setPref(n);
        applyTheme(n);
      }}
    >
      <Icon className="h-4 w-4" />
    </button>
  );
}

export function Layout() {
  const loc = useLocation();
  const { me, signOut, can, reload } = useAuth();
  const [open, setOpen] = useState(false);
  const items = NAV.filter((n) => !n.perm || can(n.perm));

  return (
    <div className="flex h-screen overflow-hidden">
      {/* sidebar: full on lg, icons on md, drawer on small */}
      <aside
        className={`fixed inset-y-0 left-0 z-30 flex w-56 flex-col border-r border-slate-200 bg-white transition-transform dark:border-slate-800 dark:bg-slate-900 md:static md:w-14 md:translate-x-0 lg:w-56 ${open ? 'translate-x-0' : '-translate-x-full'}`}
      >
        <div className="flex h-12 items-center gap-2 border-b border-slate-200 px-3 dark:border-slate-800">
          <div className="grid h-7 w-7 shrink-0 place-items-center rounded bg-brand-600 text-2xs font-bold text-white">MSE</div>
          <div className="min-w-0 md:hidden lg:block">
            <div className="truncate font-display text-sm font-semibold leading-tight">MSME Compliance Hub</div>
            <div className="text-2xs text-slate-500">Star Cement</div>
          </div>
        </div>
        <nav className="flex-1 overflow-y-auto p-2">
          {items.map((n) => (
            <NavLink
              key={n.to}
              to={n.to}
              end={n.to === '/'}
              title={n.label}
              onClick={() => setOpen(false)}
              className={({ isActive }) =>
                `mb-0.5 flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-sm ${isActive ? 'bg-brand-50 font-semibold text-brand-700 dark:bg-brand-600/15 dark:text-brand-100' : 'text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'}`
              }
            >
              <n.icon className="h-4 w-4 shrink-0" />
              <span className="md:hidden lg:inline">{n.label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-slate-200 p-2 text-2xs text-slate-500 dark:border-slate-800 md:hidden lg:block">v0.1 · data per your access (RLS)</div>
      </aside>
      {open && <div className="fixed inset-0 z-20 bg-slate-900/30 md:hidden" onClick={() => setOpen(false)} />}

      <div className="flex min-w-0 flex-1 flex-col">
        {(USE_MOCK || CONFIG_MISSING) && (
          <div className="flex flex-wrap items-center justify-center gap-x-3 gap-y-1 bg-amber-400 px-3 py-1 text-center text-xs font-semibold text-amber-950">
            <span>{CONFIG_MISSING ? 'Supabase env not set - running on SAMPLE DATA (mock mode).' : 'MOCK MODE - all figures are SAMPLE DATA for demonstration only.'}</span>
            <label className="inline-flex items-center gap-1 font-normal">
              Act as role
              <select
                className="rounded border border-amber-700/40 bg-amber-100 px-1 py-0 text-xs"
                value={getMockRole()}
                onChange={(e) => {
                  setMockRole(e.target.value as Role);
                  void reload();
                }}
              >
                {ROLES.map((r) => (
                  <option key={r}>{r}</option>
                ))}
              </select>
            </label>
          </div>
        )}
        <header className="flex h-12 shrink-0 items-center gap-2 border-b border-slate-200 bg-white px-3 dark:border-slate-800 dark:bg-slate-900">
          <button className="rounded p-1.5 hover:bg-slate-100 dark:hover:bg-slate-800 md:hidden" onClick={() => setOpen(true)} aria-label="Open menu">
            <Menu className="h-5 w-5" />
          </button>
          <div className="flex-1" />
          <ThemeToggle />
          <NotificationsBell />
          <div className="ml-1 hidden text-right leading-tight sm:block">
            <div className="max-w-[16rem] truncate text-xs font-medium">{me?.full_name || me?.email}</div>
            <div className="text-2xs text-slate-500">
              {me?.role}
              {me?.units?.length ? ` · ${me.units.join(', ')}` : ''}
              {me?.purch_groups?.length ? ` · buyer ${me.purch_groups.join(', ')}` : ''}
              {me?.plants?.length ? ` · ${me.plants.join(', ')}` : ''}
            </div>
          </div>
          <Link to="/account" className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800" title="Change password" aria-label="Change password">
            <KeyRound className="h-4 w-4" />
          </Link>
          <button className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800" onClick={() => void signOut()} title="Sign out" aria-label="Sign out">
            <LogOut className="h-4 w-4" />
          </button>
        </header>
        <main className="min-w-0 flex-1 overflow-y-auto p-3 sm:p-4">
          <ErrorBoundary key={loc.pathname}>
            <Outlet />
          </ErrorBoundary>
        </main>
      </div>
      <ErrorBoundary compact>
        <ChatPanel />
      </ErrorBoundary>
    </div>
  );
}
