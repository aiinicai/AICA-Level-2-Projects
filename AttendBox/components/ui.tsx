import React from 'react';

type BtnKind = 'primary' | 'ghost' | 'danger' | 'success';

export function Btn({
  kind = 'primary',
  className = '',
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { kind?: BtnKind }) {
  const styles: Record<BtnKind, string> = {
    primary: 'bg-indigo-600 text-white hover:bg-indigo-700',
    ghost: 'bg-white border border-slate-300 text-slate-700 hover:bg-slate-50',
    danger: 'bg-rose-600 text-white hover:bg-rose-700',
    success: 'bg-emerald-600 text-white hover:bg-emerald-700',
  };
  return (
    <button
      {...props}
      className={`px-4 py-2 rounded-lg font-medium transition disabled:opacity-50 disabled:cursor-not-allowed ${styles[kind]} ${className}`}
    />
  );
}

export function Card({ children, className = '' }: { children: React.ReactNode; className?: string }) {
  return <div className={`bg-white rounded-xl shadow-sm border border-slate-200 p-4 ${className}`}>{children}</div>;
}

export function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block mb-3">
      <span className="block text-sm text-slate-600 mb-1">{label}</span>
      {children}
    </label>
  );
}

export const inputCls =
  'w-full border border-slate-300 rounded-lg px-3 py-2 bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500';

export type Msg = { kind: 'error' | 'success' | 'info'; text: string } | null;

export function Alert({ msg }: { msg: Msg }) {
  if (!msg) return null;
  const c = {
    error: 'bg-rose-50 text-rose-700 border-rose-200',
    success: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    info: 'bg-sky-50 text-sky-700 border-sky-200',
  }[msg.kind];
  return <div className={`border rounded-lg px-3 py-2 text-sm my-3 ${c}`}>{msg.text}</div>;
}

export function Header({ title, sub, onLogout }: { title: string; sub?: string; onLogout?: () => void }) {
  return (
    <header className="bg-indigo-600 text-white px-4 py-3 flex items-center justify-between">
      <div>
        <div className="font-bold text-lg">{title}</div>
        {sub && <div className="text-xs text-indigo-100">{sub}</div>}
      </div>
      {onLogout && (
        <button onClick={onLogout} className="text-sm bg-indigo-500 hover:bg-indigo-400 px-3 py-1 rounded-lg">
          Logout
        </button>
      )}
    </header>
  );
}

export function Badge({ children, color = 'slate' }: { children: React.ReactNode; color?: 'slate' | 'green' | 'red' | 'amber' | 'blue' }) {
  const c = {
    slate: 'bg-slate-100 text-slate-700',
    green: 'bg-emerald-100 text-emerald-700',
    red: 'bg-rose-100 text-rose-700',
    amber: 'bg-amber-100 text-amber-800',
    blue: 'bg-sky-100 text-sky-700',
  }[color];
  return <span className={`inline-block text-xs px-2 py-0.5 rounded-full font-medium ${c}`}>{children}</span>;
}
