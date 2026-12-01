import React, { useEffect, useState } from 'react';
import { Bot, Check, Send, ShieldAlert } from 'lucide-react';
import { apiFetch } from '../api';
import { formatOMR, t } from '../i18n';
import { AuthSession, Customer, Invoice, Lang } from '../types';
import { ErrorBanner } from './StatusText';

interface Props {
  session: AuthSession;
  lang: Lang;
}

export function AiAssistantView({ session, lang }: Props) {
  const dict = t(lang);
  const isAr = lang === 'ar';
  const canWrite = session.user.role !== 'viewer';

  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [toolTab, setToolTab] = useState<'qa' | 'draft' | 'brief' | 'classify'>('qa');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  // Q&A
  const [question, setQuestion] = useState('');
  const [qaAnswer, setQaAnswer] = useState<{ answer: string; cited_invoices: string[] } | null>(null);

  // Draft reminder
  const [draftInvId, setDraftInvId] = useState('');
  const [draftLang, setDraftLang] = useState<'en' | 'ar'>(lang);
  const [draftTone, setDraftTone] = useState<'friendly' | 'standard' | 'firm'>('friendly');
  const [draftResult, setDraftResult] = useState<{ draft: string; disclaimer: string } | null>(null);

  // Pre-call brief
  const [briefCustId, setBriefCustId] = useState('');
  const [briefResult, setBriefResult] = useState<string>('');

  // Classify reply
  const [replyCustId, setReplyCustId] = useState('');
  const [replyText, setReplyText] = useState('');
  const [classifyResult, setClassifyResult] = useState<any>(null);
  const [recordedMsg, setRecordedMsg] = useState('');

  useEffect(() => {
    Promise.all([apiFetch<Invoice[]>('/invoices'), apiFetch<Customer[]>('/customers')])
      .then(([invs, custs]) => {
        const open = invs.filter((i) => i.outstanding_baisa > 0);
        setInvoices(open);
        setCustomers(custs);
        if (open[0]) setDraftInvId(open[0].id);
        if (custs[0]) {
          setBriefCustId(custs[0].id);
          setReplyCustId(custs[0].id);
        }
      })
      .catch((err) => setError(err.message));
  }, []);

  async function handleAsk(promptOverride?: string) {
    const q = (promptOverride ?? question).trim();
    if (!q) return;
    setLoading(true);
    setError('');
    try {
      const res = await apiFetch('/ai/ask', {
        method: 'POST',
        body: JSON.stringify({ question: q, language: lang }),
      });
      setQaAnswer(res);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleDraft() {
    if (!draftInvId) return;
    setLoading(true);
    setError('');
    try {
      const res = await apiFetch('/ai/draft-reminder', {
        method: 'POST',
        body: JSON.stringify({ invoice_id: draftInvId, language: draftLang, tone: draftTone }),
      });
      setDraftResult(res);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleBrief() {
    if (!briefCustId) return;
    setLoading(true);
    setError('');
    try {
      const res = await apiFetch('/ai/customer-brief', {
        method: 'POST',
        body: JSON.stringify({ customer_id: briefCustId, language: lang }),
      });
      setBriefResult(res.summary);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleClassify() {
    if (!replyText.trim()) return;
    setLoading(true);
    setError('');
    setRecordedMsg('');
    try {
      const res = await apiFetch('/ai/classify-reply', {
        method: 'POST',
        body: JSON.stringify({ reply_text: replyText, customer_id: replyCustId }),
      });
      setClassifyResult(res);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleConfirmExtractedCommitment() {
    if (!classifyResult || !replyCustId) return;
    setLoading(true);
    try {
      await apiFetch('/follow-ups', {
        method: 'POST',
        body: JSON.stringify({
          customer_id: replyCustId,
          channel: 'whatsapp',
          outcome: classifyResult.proposed_date ? 'promised_payment' : 'reminder_sent',
          summary: `Staff confirmed AI extraction (${classifyResult.classification}): ${replyText.slice(0, 180)}`,
          next_action: classifyResult.suggested_next_action,
          promised_amount_omr: classifyResult.proposed_amount_omr || undefined,
          promised_date: classifyResult.proposed_date || undefined,
        }),
      });
      setRecordedMsg('Commitment recorded after human confirmation.');
      setClassifyResult(null);
      setReplyText('');
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">{dict.nav.ai}</h1>
        <p className="text-xs text-slate-500 mt-0.5">
          {isAr
            ? 'مساعد تحصيل مدعوم بـ Gemini ومقيّد ببيانات شركتك المصرح بها فقط'
            : 'Server-side Gemini assistant grounded strictly in your authorised business records'}
        </p>
      </div>

      {/* Safeguard Notice */}
      <div className="p-3.5 bg-slate-100 border border-slate-200 rounded-lg text-xs text-slate-700 flex items-start gap-2.5">
        <ShieldAlert className="w-4 h-4 text-teal-700 shrink-0 mt-0.5" />
        <span>
          AI outputs require staff confirmation before recording commitments or sending messages. AI never computes balances, marks invoices paid, waives amounts, or accesses other tenants.
        </span>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError('')} />}

      <div className="flex items-center gap-1 p-1 bg-slate-100 rounded-lg w-fit overflow-x-auto">
        {(
          [
            ['qa', isAr ? 'اسأل عن المستحقات' : 'Ask Receivables Q&A'],
            ['draft', isAr ? 'صياغة تذكير' : 'Draft Bilingual Reminder'],
            ['brief', isAr ? 'ملخص ما قبل الاتصال' : 'Pre-Call Brief'],
            ['classify', isAr ? 'تصنيف رد العميل' : 'Classify Reply & Extract'],
          ] as const
        ).map(([k, label]) => (
          <button
            key={k}
            type="button"
            onClick={() => setToolTab(k)}
            className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap ${
              toolTab === k ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {toolTab === 'qa' && (
        <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-4">
          <div className="flex flex-wrap gap-2">
            {[
              'Which invoices need attention today?',
              'Who promised payment this week or broke a promise?',
              'Draft a concise weekly collection summary in English.',
              'Suggest cash collection scenarios for the next 14 days (clearly label estimates).',
            ].map((preset) => (
              <button
                key={preset}
                type="button"
                onClick={() => {
                  setQuestion(preset);
                  handleAsk(preset);
                }}
                className="px-3 py-1.5 text-xs bg-slate-50 border border-slate-200 hover:border-teal-600 rounded-md text-slate-700"
              >
                {preset}
              </button>
            ))}
          </div>

          <div className="flex gap-2">
            <input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder={isAr ? 'اكتب سؤالك هنا...' : 'Ask about overdue invoices, promises, or priority tasks...'}
              className="flex-1 px-3 py-2 text-xs border border-slate-300 rounded-md"
            />
            <button
              type="button"
              disabled={loading}
              onClick={() => handleAsk()}
              className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-white bg-teal-600 hover:bg-teal-700 disabled:opacity-50 rounded-md"
            >
              <Send className="w-3.5 h-3.5" />
              <span>{loading ? 'Analyzing...' : 'Ask'}</span>
            </button>
          </div>

          {qaAnswer && (
            <div className="p-4 bg-slate-50 border border-slate-200 rounded-md space-y-2 text-xs">
              <div className="flex items-center gap-1.5 font-semibold text-slate-900">
                <Bot className="w-4 h-4 text-teal-700" />
                <span>Grounded Response</span>
              </div>
              <div className="whitespace-pre-wrap text-slate-800 leading-relaxed">{qaAnswer.answer}</div>
              {qaAnswer.cited_invoices.length > 0 && (
                <p className="text-[11px] text-teal-800 font-mono-tabular pt-2 border-t border-slate-200">
                  Referenced Invoices: {qaAnswer.cited_invoices.join(', ')}
                </p>
              )}
            </div>
          )}
        </div>
      )}

      {toolTab === 'draft' && (
        <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-4 max-w-2xl text-xs">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block font-medium text-slate-700 mb-1">Open Invoice</label>
              <select
                value={draftInvId}
                onChange={(e) => setDraftInvId(e.target.value)}
                className="w-full px-2.5 py-2 border border-slate-300 rounded-md"
              >
                {invoices.map((i) => (
                  <option key={i.id} value={i.id}>
                    {i.invoice_number} — {i.customer_name} ({formatOMR(i.outstanding_baisa, 'en')})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Language</label>
              <select
                value={draftLang}
                onChange={(e) => setDraftLang(e.target.value as any)}
                className="w-full px-2.5 py-2 border border-slate-300 rounded-md"
              >
                <option value="en">English</option>
                <option value="ar">Arabic (عربي)</option>
              </select>
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Respectful Tone</label>
              <select
                value={draftTone}
                onChange={(e) => setDraftTone(e.target.value as any)}
                className="w-full px-2.5 py-2 border border-slate-300 rounded-md"
              >
                <option value="friendly">Friendly</option>
                <option value="standard">Standard</option>
                <option value="firm">Firm (Respectful)</option>
              </select>
            </div>
          </div>

          <button
            type="button"
            disabled={loading || !canWrite}
            onClick={handleDraft}
            className="px-4 py-2 bg-teal-600 text-white font-semibold rounded-md hover:bg-teal-700 disabled:opacity-50"
          >
            {loading ? 'Drafting...' : 'Generate Polite Draft'}
          </button>

          {draftResult && (
            <div className="p-4 bg-slate-50 border border-slate-200 rounded-md space-y-2">
              <p dir={draftLang === 'ar' ? 'rtl' : 'ltr'} className="text-slate-900 leading-relaxed whitespace-pre-wrap">
                {draftResult.draft}
              </p>
              <p className="text-[11px] text-amber-800">{draftResult.disclaimer}</p>
            </div>
          )}
        </div>
      )}

      {toolTab === 'brief' && (
        <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-4 max-w-2xl text-xs">
          <div className="flex flex-col sm:flex-row gap-3">
            <select
              value={briefCustId}
              onChange={(e) => setBriefCustId(e.target.value)}
              className="flex-1 px-3 py-2 border border-slate-300 rounded-md"
            >
              {customers.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={loading}
              onClick={handleBrief}
              className="px-4 py-2 bg-[#0F2744] text-white font-semibold rounded-md hover:bg-slate-800 disabled:opacity-50"
            >
              {loading ? 'Preparing...' : 'Summarize Pre-Call Brief'}
            </button>
          </div>
          {briefResult && (
            <div className="p-4 bg-slate-50 border border-slate-200 rounded-md whitespace-pre-wrap text-slate-800 leading-relaxed">
              {briefResult}
            </div>
          )}
        </div>
      )}

      {toolTab === 'classify' && (
        <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-4 max-w-2xl text-xs">
          <div>
            <label className="block font-medium text-slate-700 mb-1">Customer</label>
            <select
              value={replyCustId}
              onChange={(e) => setReplyCustId(e.target.value)}
              className="w-full px-3 py-2 border border-slate-300 rounded-md"
            >
              {customers.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block font-medium text-slate-700 mb-1">
              Untrusted Customer Message (WhatsApp / Email)
            </label>
            <textarea
              rows={3}
              value={replyText}
              onChange={(e) => setReplyText(e.target.value)}
              placeholder="Paste reply e.g. 'We already paid OMR 450.000 yesterday' or 'Will settle OMR 800 on 2026-11-28'"
              className="w-full px-3 py-2 border border-slate-300 rounded-md"
            />
          </div>
          <button
            type="button"
            disabled={loading || !canWrite}
            onClick={handleClassify}
            className="px-4 py-2 bg-[#0F2744] text-white font-semibold rounded-md hover:bg-slate-800 disabled:opacity-50"
          >
            {loading ? 'Classifying...' : 'Classify & Extract Proposed Commitment'}
          </button>

          {recordedMsg && (
            <div className="p-3 bg-emerald-50 border border-emerald-200 rounded text-emerald-800 flex items-center gap-2">
              <Check className="w-4 h-4" />
              <span>{recordedMsg}</span>
            </div>
          )}

          {classifyResult && (
            <div className="p-4 bg-teal-50 border border-teal-200 rounded-md space-y-2">
              <p>
                Classification: <strong className="font-mono-tabular">{classifyResult.classification}</strong>
              </p>
              <p>Confidence Note: {classifyResult.confidence_note}</p>
              <p className="font-mono-tabular">
                Proposed Date: {classifyResult.proposed_date || 'None'} · Proposed Amount:{' '}
                {classifyResult.proposed_amount_omr ? `OMR ${classifyResult.proposed_amount_omr}` : 'None'}
              </p>
              <p>Suggested Action: {classifyResult.suggested_next_action}</p>
              <button
                type="button"
                disabled={loading}
                onClick={handleConfirmExtractedCommitment}
                className="px-3 py-1.5 bg-teal-600 text-white font-semibold rounded hover:bg-teal-700"
              >
                Staff Confirm & Save to Follow-Ups
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
