import { useEffect, useRef, useState } from 'react';
import { MessageSquare, Send, X, BookOpen, FileText, Building2, RotateCcw } from 'lucide-react';
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { sendChat } from '@/api/chat';
import type { ChatCitation } from '@/api/types';
import { Markdown } from '@/lib/markdown';
import { useHelp } from '@/context/HelpContext';
import { errorMessage } from './ui';

interface Msg {
  role: 'user' | 'assistant' | 'error';
  text: string;
  citations?: ChatCitation[];
  tools?: string[];
}
const SESSION_KEY = 'hub_chat_session';

export function ChatPanel() {
  const [open, setOpen] = useState(false);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [sessionId, setSessionId] = useState<string | null>(() => {
    try {
      return sessionStorage.getItem(SESSION_KEY);
    } catch {
      return null;
    }
  });
  const loc = useLocation();
  const [params] = useSearchParams();
  const nav = useNavigate();
  const { openHelp } = useHelp();
  const endRef = useRef<HTMLDivElement>(null);

  // braces matter: newer Chrome returns a Promise from scrollIntoView, and React would treat a returned
  // value as the effect's clean-up function ("n is not a function")
  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [msgs, busy]);

  async function send() {
    const message = text.trim();
    if (!message || busy) return;
    setText('');
    setMsgs((m) => [...m, { role: 'user', text: message }]);
    setBusy(true);
    try {
      const filters: Record<string, unknown> = Object.fromEntries(params.entries());
      const res = await sendChat({ session_id: sessionId, message, context: { screen: loc.pathname, filters } });
      if (res.session_id && res.session_id !== sessionId) {
        setSessionId(res.session_id);
        try {
          sessionStorage.setItem(SESSION_KEY, res.session_id);
        } catch {
          /* ignore */
        }
      }
      setMsgs((m) => [
        ...m,
        {
          role: 'assistant',
          // inline citations arrive as [help:s3]; show them as readable references (chips below link to the article)
          text: (res.answer || '_(no answer)_').replace(/\[help:([A-Za-z0-9_.-]+)\]/g, (_m: string, id: string) =>
            /^s\d+$/.test(id) ? `*(Help §${id.slice(1)})*` : `*(Help: ${id})*`),
          citations: res.citations ?? [],
          tools: (res.tools_used ?? []).map((t) => (typeof t === 'string' ? t : t.name)),
        },
      ]);
    } catch (e) {
      const msg = errorMessage(e);
      setMsgs((m) => [
        ...m,
        {
          role: 'error',
          text: /^503/.test(msg)
            ? 'The Hub Assistant is not available. If this is a new installation, the Claude API key has not been set up yet (Supabase -> Edge Functions -> Secrets -> ANTHROPIC_API_KEY). The rest of the Hub works as usual.'
            : `The assistant is unavailable right now (${msg}). Please try again later.`,
        },
      ]);
    } finally {
      setBusy(false);
    }
  }

  function cite(c: ChatCitation) {
    if (c.type === 'help') openHelp({ id: String(c.id) });
    else if (c.type === 'invoice') nav(`/invoices/${c.id}`);
    else if (c.type === 'vendor') nav(`/vendors/${encodeURIComponent(String(c.id))}`);
  }

  return (
    <>
      {!open && (
        <button onClick={() => setOpen(true)} className="fixed bottom-4 right-4 z-30 inline-flex items-center gap-2 rounded-full bg-brand-600 px-4 py-2.5 text-sm font-medium text-white shadow-lg hover:bg-brand-700" aria-label="Open Hub Assistant">
          <MessageSquare className="h-4 w-4" /> Ask the Hub
        </button>
      )}
      {open && (
        <div className="fixed inset-y-0 right-0 z-50 flex w-full max-w-md flex-col border-l border-slate-200 bg-white shadow-2xl dark:border-slate-700 dark:bg-slate-900">
          <header className="flex items-center justify-between border-b border-slate-100 px-3 py-2.5 dark:border-slate-800">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <MessageSquare className="h-4 w-4 text-brand-600" /> Hub Assistant
            </div>
            <div className="flex items-center gap-1">
              <button
                title="New conversation"
                className="rounded p-1 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
                onClick={() => {
                  setMsgs([]);
                  setSessionId(null);
                  try {
                    sessionStorage.removeItem(SESSION_KEY);
                  } catch {
                    /* ignore */
                  }
                }}
              >
                <RotateCcw className="h-4 w-4" />
              </button>
              <button className="rounded p-1 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800" onClick={() => setOpen(false)} aria-label="Close assistant">
                <X className="h-4 w-4" />
              </button>
            </div>
          </header>
          <div className="border-b border-slate-100 bg-slate-50 px-3 py-1.5 text-2xs text-slate-500 dark:border-slate-800 dark:bg-slate-950">
            Answers cover MSME Compliance Hub data and the compliance reference only. Not legal or tax advice.
          </div>
          <div className="flex-1 space-y-3 overflow-y-auto p-3">
            {msgs.length === 0 && (
              <div className="space-y-2 text-sm text-slate-500">
                <p>Ask about vendors, dues, interest, reports or the compliance reference. I know you are on <code className="rounded bg-slate-100 px-1 dark:bg-slate-800">{loc.pathname}</code>.</p>
                {['Which items go overdue this week?', 'Why is Premier Cryogenics treated as MSE?', 'What is the current Sec 16 interest rate?'].map((s) => (
                  <button key={s} className="block w-full rounded-md border border-slate-200 px-2.5 py-1.5 text-left text-xs hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800" onClick={() => setText(s)}>
                    {s}
                  </button>
                ))}
              </div>
            )}
            {msgs.map((m, i) => (
              <div key={i} className={m.role === 'user' ? 'flex justify-end' : ''}>
                {m.role === 'user' ? (
                  <div className="max-w-[85%] rounded-lg bg-brand-600 px-3 py-2 text-sm text-white">{m.text}</div>
                ) : m.role === 'error' ? (
                  <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800 dark:border-red-500/40 dark:bg-red-950/40 dark:text-red-200">{m.text}</div>
                ) : (
                  <div className="rounded-lg border border-slate-200 px-3 py-2 dark:border-slate-700">
                    <Markdown md={m.text} />
                    {!!m.citations?.length && (
                      <div className="mt-2 flex flex-wrap gap-1">
                        {m.citations.map((c, j) => {
                          const Icon = c.type === 'help' ? BookOpen : c.type === 'invoice' ? FileText : Building2;
                          return (
                            <button key={j} onClick={() => cite(c)} className="inline-flex items-center gap-1 rounded-full border border-slate-300 bg-slate-50 px-2 py-0.5 text-2xs font-medium hover:border-brand-500 hover:text-brand-700 dark:border-slate-600 dark:bg-slate-800 dark:hover:text-brand-100">
                              <Icon className="h-3 w-3" /> {c.label}
                            </button>
                          );
                        })}
                      </div>
                    )}
                    {!!m.tools?.length && <div className="mt-1.5 text-2xs text-slate-400">Used: {m.tools.join(' · ')}</div>}
                  </div>
                )}
              </div>
            ))}
            {busy && <div className="animate-pulse text-xs text-slate-500">Thinking…</div>}
            <div ref={endRef} />
          </div>
          <form
            className="flex gap-2 border-t border-slate-100 p-2 dark:border-slate-800"
            onSubmit={(e) => {
              e.preventDefault();
              void send();
            }}
          >
            <input className="field flex-1" placeholder="Ask about vendors, dues, interest, reports…" value={text} onChange={(e) => setText(e.target.value)} maxLength={2000} />
            <button type="submit" disabled={busy || !text.trim()} className="inline-flex items-center gap-1 rounded-md bg-brand-600 px-3 text-sm font-medium text-white disabled:opacity-50" aria-label="Send">
              <Send className="h-4 w-4" />
            </button>
          </form>
        </div>
      )}
    </>
  );
}
