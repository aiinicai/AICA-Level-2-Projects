import type { ReactNode } from 'react';

export function Card({ title, actions, children, className = '', bodyClass = 'p-3' }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; bodyClass?: string }) {
  return (
    <section className={`rounded-lg border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900 ${className}`}>
      {(title || actions) && (
        <header className="flex items-center justify-between gap-2 border-b border-slate-100 px-3 py-2 dark:border-slate-800">
          <h3 className="text-sm font-semibold text-slate-800 dark:text-slate-100">{title}</h3>
          {actions && <div className="flex items-center gap-1.5">{actions}</div>}
        </header>
      )}
      <div className={bodyClass}>{children}</div>
    </section>
  );
}

export function KV({ items, cols = 2 }: { items: [ReactNode, ReactNode][]; cols?: 1 | 2 | 3 }) {
  const c = cols === 1 ? 'grid-cols-1' : cols === 3 ? 'sm:grid-cols-3' : 'sm:grid-cols-2';
  return (
    <dl className={`grid grid-cols-1 gap-x-6 gap-y-1.5 text-sm ${c}`}>
      {items.map(([k, v], i) => (
        <div key={i} className="flex min-w-0 justify-between gap-3 border-b border-dashed border-slate-100 py-1 dark:border-slate-800">
          <dt className="shrink-0 text-slate-500 dark:text-slate-400">{k}</dt>
          <dd className="num min-w-0 truncate text-right font-medium">{v ?? '—'}</dd>
        </div>
      ))}
    </dl>
  );
}
