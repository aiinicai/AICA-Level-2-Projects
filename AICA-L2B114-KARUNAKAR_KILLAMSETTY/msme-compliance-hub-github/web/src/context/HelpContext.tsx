import { createContext, useCallback, useContext, useState, type ReactNode } from 'react';
import { useQuery } from '@tanstack/react-query';
import { HelpCircle, ExternalLink, AlertTriangle } from 'lucide-react';
import { Link } from 'react-router-dom';
import { getArticle, getArticleByKey } from '@/api/help';
import { Drawer, ErrorBox, Spinner, Empty } from '@/components/ui';
import { Markdown } from '@/lib/markdown';
import { formatDate } from '@/lib/format';

type Target = { key: string } | { id: string } | null;
const Ctx = createContext<{ openHelp: (t: { key: string } | { id: string }) => void } | null>(null);

export function HelpProvider({ children }: { children: ReactNode }) {
  const [target, setTarget] = useState<Target>(null);
  const openHelp = useCallback((t: { key: string } | { id: string }) => setTarget(t), []);
  const q = useQuery({
    queryKey: ['help-drawer', target],
    enabled: !!target,
    queryFn: () => (target && 'key' in target ? getArticleByKey(target.key) : getArticle((target as { id: string }).id)),
  });
  const a = q.data;
  return (
    <Ctx.Provider value={{ openHelp }}>
      {children}
      <Drawer
        open={!!target}
        onClose={() => setTarget(null)}
        z="z-[55]"
        title={
          <span className="flex items-center gap-2">
            <HelpCircle className="h-4 w-4 text-brand-600" />
            {a ? `${a.section_no != null && a.section_no < 90 ? `${a.section_no} · ` : ''}${a.title}` : 'Help'}
          </span>
        }
        footer={
          a && (
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>
                v{a.version ?? 1} · Reviewed {formatDate(a.reviewed_on)}
              </span>
              <Link to={`/help/${a.id}`} onClick={() => setTarget(null)} className="inline-flex items-center gap-1 text-brand-600 hover:underline">
                Open in Help centre <ExternalLink className="h-3 w-3" />
              </Link>
            </div>
          )
        }
      >
        {q.isLoading && <Spinner />}
        {q.error && <ErrorBox error={q.error} />}
        {q.isSuccess && !a && <Empty>No article is linked to “{target && 'key' in target ? target.key : ''}” yet.</Empty>}
        {a && (
          <>
            {a.open_point && (
              <div className="mb-3 flex gap-2 rounded-md border border-amber-300 bg-amber-50 p-2 text-xs text-amber-800 dark:border-amber-500/40 dark:bg-amber-950/40 dark:text-amber-200">
                <AlertTriangle className="h-4 w-4 shrink-0" /> This article contains an open legal point under review.
              </div>
            )}
            <Markdown md={a.body_md} />
          </>
        )}
      </Drawer>
    </Ctx.Provider>
  );
}

export function useHelp() {
  const c = useContext(Ctx);
  if (!c) throw new Error('useHelp outside HelpProvider');
  return c;
}

export function HelpLink({ helpKey, label }: { helpKey: string; label?: string }) {
  const { openHelp } = useHelp();
  return (
    <button
      type="button"
      onClick={(e) => {
        e.preventDefault();
        e.stopPropagation();
        openHelp({ key: helpKey });
      }}
      title={`Help: ${helpKey}`}
      aria-label={`Help on ${helpKey}`}
      className="inline-flex items-center gap-0.5 align-middle text-slate-400 hover:text-brand-600"
    >
      <HelpCircle className="h-3.5 w-3.5" />
      {label && <span className="text-xs">{label}</span>}
    </button>
  );
}
