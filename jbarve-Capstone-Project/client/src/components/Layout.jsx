import { useEffect, useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';
import { ROLES } from '../lib/format.js';
import {
  AssetsIcon, BrandMark, CloseIcon, DashboardIcon, ImportIcon,
  LogoutIcon, MenuIcon, PeopleIcon, RepairsIcon, SettingsIcon, VendorsIcon,
} from './Icons.jsx';
import { RoleBadge } from './StatusBadge.jsx';

const NAV_GROUPS = [
  {
    label: 'Operations',
    items: [
      { to: '/', label: 'Dashboard', Icon: DashboardIcon },
      { to: '/assets', label: 'Assets', Icon: AssetsIcon },
      { to: '/repairs', label: 'Repairs', Icon: RepairsIcon },
    ],
  },
  {
    label: 'Directory',
    items: [
      { to: '/people', label: 'People', Icon: PeopleIcon },
      { to: '/vendors', label: 'Vendors', Icon: VendorsIcon },
    ],
  },
  {
    label: 'Administration',
    items: [
      { to: '/import', label: 'Import CSV', Icon: ImportIcon, need: 'canEdit' },
      { to: '/settings', label: 'Settings', Icon: SettingsIcon, need: 'isAdmin' },
    ],
  },
];

const ROUTE_TITLES = [
  ['/', 'Executive Dashboard'],
  ['/assets', 'Asset Registry'],
  ['/repairs', 'Repairs & Maintenance'],
  ['/people', 'Custodian Directory'],
  ['/vendors', 'Vendor Directory'],
  ['/import', 'Bulk CSV Import'],
  ['/settings', 'System Settings'],
];

function initialsOf(name = '') {
  return name.trim().split(/\s+/).slice(0, 2).map((part) => part[0]?.toUpperCase() ?? '').join('') || 'U';
}

export default function Layout() {
  const session = useAuth();
  const { pathname } = useLocation();
  const [open, setOpen] = useState(false);
  const [compact, setCompact] = useState(false);

  useEffect(() => { setOpen(false); window.scrollTo(0, 0); }, [pathname]);

  const currentSection = ROUTE_TITLES.find(([prefix]) => (prefix === '/' ? pathname === '/' : pathname.startsWith(prefix)))?.[1] ?? 'Workspace';

  return (
    <div className={`min-h-dvh transition-[grid-template-columns] duration-200 lg:grid ${compact ? 'lg:grid-cols-[4.25rem_minmax(0,1fr)]' : 'lg:grid-cols-[13.75rem_minmax(0,1fr)]'}`}>
      <aside className="border-r border-zinc-800 bg-zinc-950 text-zinc-100 shadow-lg lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col">
        <div className="flex items-center justify-between border-b border-zinc-800/90 px-3.5 py-3">
          <NavLink to="/" className="flex min-w-0 items-center gap-2.5">
            <BrandMark className="size-7 shadow-sm transition-transform duration-200 hover:scale-105" />
            {!compact && (
              <div className="min-w-0 leading-tight">
                <span className="block truncate text-[13px] font-semibold tracking-tight text-white">IT Asset Inventory</span>
                <span className="block truncate text-[10px] font-medium text-orange-400">Lifecycle &amp; Audit</span>
              </div>
            )}
          </NavLink>
          <button className="inline-flex items-center gap-1 rounded-lg border border-zinc-700 bg-zinc-900 px-2 py-1 text-xs text-zinc-100 transition-colors hover:bg-zinc-800 lg:hidden"
            aria-expanded={open} aria-label={open ? 'Close menu' : 'Open menu'} onClick={() => setOpen(!open)}>
            {open ? <CloseIcon className="size-3.5" /> : <MenuIcon className="size-3.5" />}
            <span>{open ? 'Close' : 'Menu'}</span>
          </button>
        </div>

        <div className={`${open ? 'flex' : 'hidden'} flex-1 flex-col overflow-y-auto lg:flex`}>
          <nav aria-label="Main" className="flex flex-1 flex-col gap-4 px-2 py-3">
            {NAV_GROUPS.map((group) => {
              const visible = group.items.filter((item) => !item.need || session[item.need]);
              if (!visible.length) return null;
              return (
                <div key={group.label}>
                  {!compact && (
                    <p className="mb-1 px-2.5 text-[10px] font-semibold tracking-wider text-zinc-500 uppercase">{group.label}</p>
                  )}
                  <div className="flex flex-col gap-0.5">
                    {visible.map(({ to, label, Icon }) => (
                      <NavLink key={to} to={to} end={to === '/'} title={compact ? label : undefined} className={({ isActive }) =>
                        `group flex items-center ${compact ? 'justify-center px-2' : 'gap-2.5 px-2.5'} rounded-lg py-1.5 text-[13px] transition-all duration-150 ${isActive
                          ? 'bg-zinc-800/95 font-medium text-white shadow-xs ring-1 ring-zinc-700/80'
                          : 'text-zinc-400 hover:translate-x-0.5 hover:bg-zinc-900 hover:text-zinc-100'}`}>
                        {({ isActive }) => (
                          <>
                            <Icon className={`size-4 transition-transform duration-150 group-hover:scale-110 ${isActive ? 'text-orange-400' : 'opacity-80'}`} />
                            {!compact && <span>{label}</span>}
                          </>
                        )}
                      </NavLink>
                    ))}
                  </div>
                </div>
              );
            })}
          </nav>

          <div className="mt-auto border-t border-zinc-800/90 bg-zinc-900/50 p-3">
            <div className={`flex items-center ${compact ? 'flex-col gap-2' : 'gap-2.5'}`}>
              <div className="grid size-8 shrink-0 place-items-center rounded-full bg-orange-700 text-[11px] font-semibold text-white ring-1 ring-orange-500/40"
                title={`${session.user.full_name} (${ROLES[session.user.role]})`}>
                {initialsOf(session.user.full_name)}
              </div>
              {!compact && (
                <div className="min-w-0 flex-1">
                  <p className="truncate text-xs font-medium text-white">{session.user.full_name}</p>
                  <p className="truncate text-[11px] text-zinc-400">
                    {ROLES[session.user.role]}
                    {session.auth.demo && <span className="ml-1 rounded bg-zinc-800 px-1 py-0.5 text-[9px] font-semibold text-orange-300 uppercase ring-1 ring-zinc-700">Demo</span>}
                  </p>
                </div>
              )}
              <button title="Sign out" aria-label="Sign out"
                className="rounded-lg p-1.5 text-zinc-400 transition-colors hover:bg-zinc-800 hover:text-white"
                onClick={() => session.auth.signOut()}>
                <LogoutIcon className="size-4" />
              </button>
            </div>
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-col">
        <div className="hidden border-b border-zinc-300 bg-white px-5 py-2 lg:flex lg:items-center lg:justify-between xl:px-7">
          <div className="flex items-center gap-2.5">
            <button type="button" onClick={() => setCompact((c) => !c)}
              aria-label={compact ? 'Expand sidebar' : 'Collapse sidebar'}
              title={compact ? 'Expand sidebar' : 'Collapse sidebar'}
              className="rounded-md border border-zinc-300 bg-white p-1 text-zinc-600 transition-colors hover:border-zinc-400 hover:bg-zinc-50 hover:text-zinc-950">
              <MenuIcon className="size-3.5" />
            </button>
            <span className="text-[11px] font-semibold tracking-wider text-zinc-600 uppercase">{currentSection}</span>
          </div>
          <div className="flex items-center gap-2 text-xs text-zinc-500">
            <span>Signed in as <strong className="font-medium text-zinc-800">{session.user.full_name}</strong></span>
            <RoleBadge role={session.user.role} />
          </div>
        </div>

        <main className="mx-auto w-full max-w-[1440px] min-w-0 flex-1 px-4 py-4 sm:px-5 lg:px-7 lg:py-5">
          <div key={pathname} className="animate-page min-w-0">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
