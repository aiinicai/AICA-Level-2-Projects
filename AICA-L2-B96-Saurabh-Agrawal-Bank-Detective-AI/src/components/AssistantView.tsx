import React, { useEffect, useRef, useState } from 'react';
import { AlertCircle, Loader2, MessageSquare, Send } from 'lucide-react';
import type {
  DetectiveAlert,
  ExtractedTransaction,
  StatementRecord,
} from '../types/finance.ts';

interface AssistantViewProps {
  statements: StatementRecord[];
  transactions: ExtractedTransaction[];
  alerts: DetectiveAlert[];
  isDemo: boolean;
  authenticatedFetch: (url: string, init?: RequestInit) => Promise<Response>;
}

interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
}

const EXAMPLE_PROMPTS = [
  'Mera total business collection kitna hai?',
  'Is month sabse zyada payment kisko kiya?',
  'Mere account se kitna cash withdraw hua?',
  'Total EMI kitni pay hui?',
  'Kaunse customers se regular payment aa raha hai?',
  'Mere business ka monthly cash flow kaisa hai?',
  'Suspicious transactions kaunse hain?',
];

export function AssistantView({
  statements,
  transactions,
  alerts,
  isDemo,
  authenticatedFetch,
}: AssistantViewProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      role: 'assistant',
      content:
        'Namaste! Main Bank Detective AI Financial Assistant hoon. Aap Hindi, Hinglish ya English mein apne uploaded bank statements ke baare mein koi bhi sawaal pooch sakte hain — main exact dates aur ₹ amounts cite karke jawab dunga.',
    },
  ]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [selectedStmtId, setSelectedStmtId] = useState<string>('');
  const [error, setError] = useState<string | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (
      selectedStmtId &&
      !statements.some((s) => String(s.id) === selectedStmtId)
    ) {
      setSelectedStmtId('');
    }
  }, [statements, selectedStmtId]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages, loading]);

  const sendQuestion = async (questionText: string) => {
    const q = questionText.trim();
    if (!q || loading) return;

    const nextMessages: ChatMessage[] = [
      ...messages,
      { role: 'user', content: q },
    ];
    setMessages(nextMessages);
    setInput('');
    setLoading(true);
    setError(null);

    try {
      const endpoint = isDemo ? '/api/demo/chat' : '/api/assistant/chat';
      const scopedStatements = selectedStmtId
        ? statements.filter((s) => String(s.id) === selectedStmtId)
        : statements;
      const scopedTransactions = selectedStmtId
        ? transactions.filter((t) => String(t.statementId) === selectedStmtId)
        : transactions;
      const scopedAlerts = selectedStmtId
        ? alerts.filter((a) => String(a.statementId) === selectedStmtId)
        : alerts;

      const body = JSON.stringify({
        question: q,
        history: nextMessages.slice(-6),
        ...(selectedStmtId ? { statementId: Number(selectedStmtId) } : {}),
        ...(isDemo
          ? {
              statements: scopedStatements,
              transactions: scopedTransactions,
              alerts: scopedAlerts,
            }
          : {}),
      });

      const res = isDemo
        ? await fetch(endpoint, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body,
          })
        : await authenticatedFetch(endpoint, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body,
          });

      const rawText = await res.text();
      let data: any = {};
      try {
        data = rawText ? JSON.parse(rawText) : {};
      } catch {
        throw new Error(
          res.ok
            ? 'Received unexpected response from AI Assistant.'
            : `Server error (${res.status}). Please try again.`
        );
      }

      if (!res.ok) {
        throw new Error(data.error || 'Failed to get AI response.');
      }

      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content:
            data.answer ||
            'I could not generate a response for that question. Please try again.',
        },
      ]);
    } catch (err: any) {
      setError(err.message || 'Could not reach AI Assistant.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 pb-4 dark:border-slate-800">
        <div>
          <h1 className="text-xl font-semibold text-slate-900 dark:text-slate-100">
            AI Financial Assistant (Hindi & English)
          </h1>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
            Grounded strictly in your active bank statements · Cites real transaction dates and exact ₹ figures
          </p>
        </div>

        {statements.length > 0 && (
          <select
            value={selectedStmtId}
            onChange={(e) => setSelectedStmtId(e.target.value)}
            className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-800 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200"
          >
            <option value="">All Uploaded Statements ({statements.length})</option>
            {statements.map((s) => (
              <option key={s.id} value={s.id}>
                {s.fileName}
              </option>
            ))}
          </select>
        )}
      </div>

      {statements.length === 0 && (
        <div className="flex items-center gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900 dark:border-amber-900/50 dark:bg-amber-950/30 dark:text-amber-200">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>
            No active bank statements in this workspace yet. Upload a bank statement (PDF, image, Excel, or CSV) or load the sample statement on the Dashboard so the AI Assistant can analyze your real transactions.
          </span>
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Chat Pane */}
        <div className="flex h-[560px] flex-col rounded-xl border border-slate-200 bg-white lg:col-span-2 dark:border-slate-800 dark:bg-slate-900">
          <div className="flex-1 space-y-4 overflow-y-auto p-5">
            {messages.map((m, idx) => (
              <div
                key={idx}
                className={`flex ${
                  m.role === 'user' ? 'justify-end' : 'justify-start'
                }`}
              >
                <div
                  className={`max-w-[85%] rounded-xl px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap ${
                    m.role === 'user'
                      ? 'bg-blue-700 text-white'
                      : 'border border-slate-200 bg-slate-50 text-slate-900 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-100'
                  }`}
                >
                  {m.content}
                </div>
              </div>
            ))}
            {loading && (
              <div className="flex justify-start">
                <div className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-300">
                  <Loader2 className="h-4 w-4 animate-spin text-blue-600" />
                  Analyzing statement records...
                </div>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          {error && (
            <div className="mx-5 mb-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-900/50 dark:bg-red-950/40 dark:text-red-300">
              {error}
            </div>
          )}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendQuestion(input);
            }}
            className="flex items-center gap-2 border-t border-slate-200 p-4 dark:border-slate-800"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask in Hindi, Hinglish, or English (e.g. Mera total business collection kitna hai?)..."
              className="flex-1 rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
            />
            <button
              type="submit"
              disabled={loading || !input.trim()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-blue-700 px-4 py-2.5 text-xs font-semibold text-white hover:bg-blue-800 disabled:opacity-50 whitespace-nowrap"
            >
              <Send className="h-3.5 w-3.5" />
              Ask AI
            </button>
          </form>
        </div>

        {/* Bilingual Quick Questions */}
        <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-slate-100">
            <MessageSquare className="h-4 w-4 text-blue-600 dark:text-blue-400" />
            Quick Audit Questions
          </h2>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            Click any prompt to query your uploaded transactions instantly
          </p>

          <div className="mt-4 space-y-2">
            {EXAMPLE_PROMPTS.map((prompt) => (
              <button
                key={prompt}
                type="button"
                onClick={() => sendQuestion(prompt)}
                disabled={loading}
                className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5 text-left text-xs font-medium text-slate-800 transition-colors hover:border-blue-400 hover:bg-blue-50/60 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-200 dark:hover:border-blue-600 dark:hover:bg-blue-950/30"
              >
                {prompt}
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
