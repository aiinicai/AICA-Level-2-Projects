import { AlertIcon } from './Icons.jsx';

export function Loading({ label = 'Loading…' }) {
  return (
    <div role="status" aria-label={label} className="grid gap-3 py-1">
      <div className="panel animate-pulse overflow-hidden">
        <div className="section-head"><div className="h-3.5 w-32 rounded bg-zinc-200" /></div>
        <div className="grid gap-2.5 p-4">
          <div className="h-3 w-full rounded bg-zinc-100" />
          <div className="h-3 w-5/6 rounded bg-zinc-100" />
          <div className="h-3 w-2/3 rounded bg-zinc-100" />
        </div>
      </div>
      <span className="sr-only">{label}</span>
    </div>
  );
}

export function ErrorNote({ error, onRetry }) {
  if (!error) return null;
  return (
    <div role="alert" className="my-2.5 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-rose-300 bg-rose-50 px-3.5 py-2.5 text-[13px] text-rose-900 shadow-xs">
      <span className="flex items-center gap-2">
        <AlertIcon className="size-4 text-rose-700" />
        <span>{error.message}</span>
      </span>
      {onRetry && <button className="btn" onClick={onRetry}>Try again</button>}
    </div>
  );
}

/** Shows the loading or error state until data has arrived. */
export function Loaded({ source, children }) {
  if (source.error) return <ErrorNote error={source.error} onRetry={source.reload} />;
  return source.data ? children(source.data) : <Loading />;
}

export function PageHeader({ title, note, children }) {
  return (
    <header className="page-bar">
      <div className="min-w-0">
        <h1>{title}</h1>
        {note && <p className="mt-0.5 text-xs text-zinc-600">{note}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </header>
  );
}
