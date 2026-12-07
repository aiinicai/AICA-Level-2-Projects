import { useQuery } from '@tanstack/react-query';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { Search, AlertTriangle } from 'lucide-react';
import { listArticles, searchHelp } from '@/api/help';
import { Card, ErrorBox, Input, PageHeader, Spinner, Pill } from '@/components/ui';
import { Markdown } from '@/lib/markdown';
import { useUrlState } from '@/lib/useUrlState';
import { useDebounce } from '@/lib/useDebounce';
import { formatDate } from '@/lib/format';

export default function HelpPage() {
  const { id } = useParams();
  const nav = useNavigate();
  const [f, set] = useUrlState(['q'] as const);
  const q = useDebounce(f.q, 300);
  const arts = useQuery({ queryKey: ['help-articles'], queryFn: listArticles });
  const hits = useQuery({ queryKey: ['help-search', q], queryFn: () => searchHelp(q, 12), enabled: q.trim().length >= 2 });
  const list = (arts.data ?? []).filter((a) => a.status === 'PUBLISHED' || !a.status);
  const current = list.find((a) => a.id === id) ?? (id ? undefined : list[0]);
  const latestReview = list.reduce<string | null>((m, a) => (a.reviewed_on && (!m || a.reviewed_on > m) ? a.reviewed_on : m), null);

  return (
    <div>
      <PageHeader
        title="Help centre"
        sub={latestReview ? `Compliance reference · last reviewed ${formatDate(latestReview)}` : 'Compliance reference'}
        actions={
          <div className="relative">
            <Search className="pointer-events-none absolute left-2 top-2.5 h-4 w-4 text-slate-400" />
            <Input className="w-72 pl-8" placeholder="Search help…" value={f.q} onChange={(e) => set({ q: e.target.value })} />
          </div>
        }
      />
      <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
        <Card title="Articles" bodyClass="p-1">
          {arts.isLoading && <Spinner />}
          {arts.error && <ErrorBox error={arts.error} />}
          <ul>
            {list.map((a) => (
              <li key={a.id}>
                <Link to={`/help/${a.id}`} className={`flex gap-2 rounded-md px-2.5 py-1.5 text-sm ${current?.id === a.id ? 'bg-brand-50 font-semibold text-brand-700 dark:bg-brand-600/15 dark:text-brand-100' : 'hover:bg-slate-50 dark:hover:bg-slate-800'}`}>
                  <span className="num w-5 shrink-0 text-right text-slate-400">{a.section_no != null && a.section_no < 90 ? a.section_no : ''}</span>
                  <span className="flex-1">{a.title}</span>
                  {a.open_point && <AlertTriangle className="h-3.5 w-3.5 text-amber-500" aria-label="open point" />}
                </Link>
              </li>
            ))}
          </ul>
        </Card>
        <div className="md:col-span-3">
          {q.trim().length >= 2 ? (
            <Card title={`Search results for “${q}”`}>
              {hits.isLoading && <Spinner />}
              {hits.error && <ErrorBox error={hits.error} />}
              <ul className="space-y-2">
                {(hits.data ?? []).map((h) => (
                  <li key={h.id}>
                    <button className="w-full rounded-md p-2 text-left hover:bg-slate-50 dark:hover:bg-slate-800" onClick={() => { set({ q: null }); nav(`/help/${h.id}`); }}>
                      <div className="text-sm font-medium text-brand-700 dark:text-brand-100">{h.section_no != null && h.section_no < 90 ? `${h.section_no} · ` : ''}{h.title}</div>
                      {/* snippet is plain text from ts_headline; render as text, strip simple tags */}
                      <div className="text-xs text-slate-600 dark:text-slate-400">{h.snippet.replace(/<[^>]+>/g, '')}</div>
                    </button>
                  </li>
                ))}
                {hits.data?.length === 0 && <li className="text-sm text-slate-500">No matches.</li>}
              </ul>
            </Card>
          ) : current ? (
            <Card
              title={`${current.section_no != null && current.section_no < 90 ? `${current.section_no} · ` : ''}${current.title}`}
              actions={<span className="text-2xs text-slate-500">v{current.version ?? 1} · Reviewed {formatDate(current.reviewed_on)}</span>}
            >
              {current.open_point && (
                <div className="mb-3 flex gap-2 rounded-md border border-amber-300 bg-amber-50 p-2 text-xs text-amber-800 dark:border-amber-500/40 dark:bg-amber-950/40 dark:text-amber-200">
                  <AlertTriangle className="h-4 w-4 shrink-0" /> This article contains a legal position marked as an open point; treat as provisional until resolved by the Admin.
                </div>
              )}
              <Markdown md={current.body_md} className="max-w-3xl" />
              {!!current.help_keys?.length && (
                <div className="mt-4 flex flex-wrap items-center gap-1 border-t border-slate-100 pt-2 text-2xs text-slate-500 dark:border-slate-800">
                  Used on screens: {current.help_keys.map((k) => <Pill key={k}>{k}</Pill>)}
                </div>
              )}
            </Card>
          ) : (
            !arts.isLoading && <Card><div className="text-sm text-slate-500">Article not found.</div></Card>
          )}
        </div>
      </div>
    </div>
  );
}
