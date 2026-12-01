import React, { useEffect, useState } from 'react';
import {
  AlertOctagon,
  ArrowLeft,
  Calendar,
  CheckCircle2,
  Globe,
  Landmark,
  PhoneCall,
  Upload,
} from 'lucide-react';
import { fileToBase64 } from '../api';
import { formatOMR } from '../i18n';
import { Lang } from '../types';
import { ErrorBanner, StatusText } from './StatusText';

interface Props {
  token: string;
  onExitPortal?: () => void;
}

export function CustomerPortalView({ token, onExitPortal }: Props) {
  const [lang, setLang] = useState<Lang>('en');
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const [payInvId, setPayInvId] = useState('');
  const [payAmount, setPayAmount] = useState('');
  const [payRef, setPayRef] = useState('');
  const [payFile, setPayFile] = useState<File | null>(null);

  const [promiseInvId, setPromiseInvId] = useState('');
  const [promiseDate, setPromiseDate] = useState('');
  const [promiseAmount, setPromiseAmount] = useState('');

  const [disputeInvId, setDisputeInvId] = useState('');
  const [disputeReason, setDisputeReason] = useState('');

  const isAr = lang === 'ar';

  async function loadPortal() {
    setError('');
    try {
      const res = await fetch(`/api/portal/${encodeURIComponent(token)}`);
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.error || 'Portal link invalid or expired');
      }
      const json = await res.json();
      setData(json);
      if (json.customer?.preferred_lang === 'ar') setLang('ar');
      const firstOpen = (json.invoices || []).find((i: any) => i.outstanding_baisa > 0);
      if (firstOpen) {
        setPayInvId(firstOpen.id);
        setPromiseInvId(firstOpen.id);
        setDisputeInvId(firstOpen.id);
      }
    } catch (err: any) {
      setError(err.message);
    }
  }

  useEffect(() => {
    document.documentElement.dir = isAr ? 'rtl' : 'ltr';
  }, [isAr]);

  useEffect(() => {
    loadPortal();
  }, [token]);

  async function postPortal(path: string, body: any, okMsg: string) {
    setError('');
    setSuccess('');
    try {
      const res = await fetch(`/api/portal/${encodeURIComponent(token)}${path}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const json = await res.json();
      if (!res.ok) throw new Error(json.error || 'Action failed');
      setSuccess(okMsg);
      await loadPortal();
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function handleReportPayment(e: React.FormEvent) {
    e.preventDefault();
    let receiptFile = undefined;
    if (payFile) {
      receiptFile = {
        fileName: payFile.name,
        mimeType: payFile.type || 'application/pdf',
        dataBase64: await fileToBase64(payFile),
      };
    }
    await postPortal(
      '/report-payment',
      {
        invoiceId: payInvId,
        amountOmr: payAmount,
        bankReference: payRef,
        receiptFile,
      },
      isAr
        ? 'تم إرسال إشعار التحويل — بانتظار التحقق من فريق الحسابات.'
        : 'Payment reported — marked "Payment reported — verification pending" until verified by accounting.'
    );
    setPayAmount('');
    setPayRef('');
    setPayFile(null);
  }

  if (error && !data) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
        <div className="max-w-md w-full bg-white border border-slate-200 rounded-lg p-6 space-y-4">
          <ErrorBanner message={error} />
          {onExitPortal && (
            <button
              type="button"
              onClick={onExitPortal}
              className="text-xs font-medium text-teal-700 underline"
            >
              Return to Wasool Oman
            </button>
          )}
        </div>
      </div>
    );
  }

  if (!data) {
    return <div className="min-h-screen bg-slate-50 p-8 text-xs text-slate-500">Loading portal...</div>;
  }

  const openInvoices = data.invoices.filter((i: any) => i.outstanding_baisa > 0);
  const totalDue = openInvoices.reduce((s: number, i: any) => s + i.outstanding_baisa, 0);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="bg-[#0F2744] text-white px-6 py-4 flex items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          {onExitPortal && (
            <button
              type="button"
              onClick={onExitPortal}
              className="inline-flex items-center gap-1 px-2.5 py-1 bg-white/10 rounded text-xs hover:bg-white/20"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              <span>{isAr ? 'العودة للتطبيق' : 'Back to App'}</span>
            </button>
          )}
          <div>
            <p className="text-sm font-semibold">
              {isAr && data.business.legal_name_ar ? data.business.legal_name_ar : data.business.legal_name}
            </p>
            <p className="text-[11px] text-slate-300">
              {isAr ? 'بوابة كشف الحساب والخدمة الذاتية للعميل' : 'Customer Account & Self-Service Portal'}
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setLang(isAr ? 'en' : 'ar')}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 border border-white/20 rounded text-xs hover:bg-white/10"
        >
          <Globe className="w-3.5 h-3.5" />
          <span>{isAr ? 'EN' : 'عربي'}</span>
        </button>
      </header>

      <main className="max-w-5xl mx-auto p-6 space-y-6">
        {error && <ErrorBanner message={error} onDismiss={() => setError('')} />}
        {success && (
          <div className="p-3.5 bg-emerald-50 border border-emerald-200 rounded-lg text-xs text-emerald-900 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-700 shrink-0" />
            <span>{success}</span>
          </div>
        )}

        {/* Account Summary + Bank Details */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="bg-white border border-slate-200 rounded-lg p-5">
            <p className="text-xs text-slate-500">{isAr ? 'الحساب:' : 'Customer Account:'}</p>
            <h1 className="text-lg font-semibold text-slate-900 mt-0.5">
              {isAr && data.customer.name_ar ? data.customer.name_ar : data.customer.name}
            </h1>
            <p className="mt-3 text-xs text-slate-500">{isAr ? 'الرصيد المستحق الإجمالي' : 'Total Balance Due'}</p>
            <p className="text-2xl font-semibold text-teal-800 font-mono-tabular mt-0.5">
              {formatOMR(totalDue, lang)}
            </p>
          </div>

          <div className="bg-white border border-slate-200 rounded-lg p-5 text-xs space-y-1.5">
            <div className="flex items-center gap-2 font-semibold text-slate-900">
              <Landmark className="w-4 h-4 text-teal-700" />
              <span>{isAr ? 'تعليمات التحويل البنكي المباشر' : 'Bank Transfer Instructions'}</span>
            </div>
            <p>{data.business.bank_name} · {data.business.bank_account_name}</p>
            <p className="font-mono-tabular">IBAN: {data.business.bank_iban}</p>
            <p className="font-mono-tabular">SWIFT: {data.business.bank_swift}</p>
          </div>
        </div>

        {/* Invoices Table */}
        <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
          <div className="px-5 py-3 border-b border-slate-200 text-sm font-semibold text-slate-900">
            {isAr ? 'الفواتير' : 'Invoices'}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="text-start px-4 py-2.5">Invoice #</th>
                  <th className="text-start px-4 py-2.5">{isAr ? 'تاريخ الاستحقاق' : 'Due Date'}</th>
                  <th className="text-end px-4 py-2.5">{isAr ? 'الأصلي' : 'Original'}</th>
                  <th className="text-end px-4 py-2.5">{isAr ? 'المتبقي' : 'Outstanding'}</th>
                  <th className="text-start px-4 py-2.5">{isAr ? 'الحالة' : 'Status'}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.invoices.map((inv: any) => (
                  <tr key={inv.id}>
                    <td className="px-4 py-2.5 font-mono-tabular font-semibold text-teal-800">
                      {inv.invoice_number}
                    </td>
                    <td className="px-4 py-2.5 font-mono-tabular">{inv.due_date}</td>
                    <td className="px-4 py-2.5 text-end font-mono-tabular">{formatOMR(inv.original_baisa, lang)}</td>
                    <td className="px-4 py-2.5 text-end font-mono-tabular font-semibold">
                      {formatOMR(inv.outstanding_baisa, lang)}
                    </td>
                    <td className="px-4 py-2.5">
                      <StatusText status={inv.derived_status} lang={lang} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Customer Self-Service Actions */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-5 text-xs">
          {/* Report Payment + Upload Receipt */}
          <form onSubmit={handleReportPayment} className="bg-white border border-slate-200 rounded-lg p-5 space-y-3">
            <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5">
              <Upload className="w-4 h-4 text-teal-700" />
              <span>{isAr ? 'إبلاغ عن تحويل ورفع إيصال' : 'Report Payment & Receipt'}</span>
            </h2>
            <select
              value={payInvId}
              onChange={(e) => setPayInvId(e.target.value)}
              className="w-full px-2.5 py-2 border border-slate-300 rounded"
            >
              {openInvoices.map((i: any) => (
                <option key={i.id} value={i.id}>
                  {i.invoice_number} ({formatOMR(i.outstanding_baisa, lang)})
                </option>
              ))}
            </select>
            <input
              type="number"
              step="0.001"
              required
              placeholder="Amount (OMR)"
              value={payAmount}
              onChange={(e) => setPayAmount(e.target.value)}
              className="w-full px-2.5 py-2 border border-slate-300 rounded font-mono-tabular"
            />
            <input
              placeholder="Bank Transfer Reference"
              value={payRef}
              onChange={(e) => setPayRef(e.target.value)}
              className="w-full px-2.5 py-2 border border-slate-300 rounded font-mono-tabular"
            />
            <input
              type="file"
              accept=".pdf,image/*"
              onChange={(e) => setPayFile(e.target.files?.[0] || null)}
              className="w-full text-[11px]"
            />
            <button type="submit" className="w-full py-2 bg-teal-600 text-white font-semibold rounded hover:bg-teal-700">
              {isAr ? 'إرسال للمراجعة' : 'Submit Receipt for Verification'}
            </button>
          </form>

          {/* Propose Payment Date */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              postPortal(
                '/propose-date',
                { invoiceId: promiseInvId, promisedDate: promiseDate, amountOmr: promiseAmount },
                isAr ? 'تم تسجيل موعد السداد المقترح.' : 'Proposed payment date recorded.'
              );
            }}
            className="bg-white border border-slate-200 rounded-lg p-5 space-y-3"
          >
            <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5">
              <Calendar className="w-4 h-4 text-teal-700" />
              <span>{isAr ? 'اقتراح موعد سداد' : 'Propose Payment Date'}</span>
            </h2>
            <select
              value={promiseInvId}
              onChange={(e) => setPromiseInvId(e.target.value)}
              className="w-full px-2.5 py-2 border border-slate-300 rounded"
            >
              {openInvoices.map((i: any) => (
                <option key={i.id} value={i.id}>
                  {i.invoice_number}
                </option>
              ))}
            </select>
            <input
              type="date"
              required
              value={promiseDate}
              onChange={(e) => setPromiseDate(e.target.value)}
              className="w-full px-2.5 py-2 border border-slate-300 rounded font-mono-tabular"
            />
            <input
              type="number"
              step="0.001"
              required
              placeholder="Amount (OMR)"
              value={promiseAmount}
              onChange={(e) => setPromiseAmount(e.target.value)}
              className="w-full px-2.5 py-2 border border-slate-300 rounded font-mono-tabular"
            />
            <button type="submit" className="w-full py-2 bg-[#0F2744] text-white font-semibold rounded hover:bg-slate-800">
              {isAr ? 'تأكيد الموعد' : 'Confirm Proposed Date'}
            </button>
          </form>

          {/* Dispute + Callback + Preferences */}
          <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-4">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                postPortal(
                  '/dispute',
                  { invoiceId: disputeInvId, reason: disputeReason },
                  isAr ? 'تم تسجيل النزاع وإيقاف التذكيرات.' : 'Dispute opened; automated reminders paused.'
                );
                setDisputeReason('');
              }}
              className="space-y-2.5"
            >
              <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-1.5">
                <AlertOctagon className="w-4 h-4 text-red-600" />
                <span>{isAr ? 'رفع نزاع على فاتورة' : 'Raise Invoice Dispute'}</span>
              </h2>
              <select
                value={disputeInvId}
                onChange={(e) => setDisputeInvId(e.target.value)}
                className="w-full px-2.5 py-1.5 border border-slate-300 rounded"
              >
                {openInvoices.map((i: any) => (
                  <option key={i.id} value={i.id}>
                    {i.invoice_number}
                  </option>
                ))}
              </select>
              <input
                required
                placeholder={isAr ? 'سبب النزاع...' : 'Dispute reason...'}
                value={disputeReason}
                onChange={(e) => setDisputeReason(e.target.value)}
                className="w-full px-2.5 py-1.5 border border-slate-300 rounded"
              />
              <button type="submit" className="w-full py-1.5 border border-red-300 text-red-700 font-semibold rounded hover:bg-red-50">
                {isAr ? 'إرسال النزاع' : 'Submit Dispute'}
              </button>
            </form>

            <div className="pt-3 border-t border-slate-200 space-y-2">
              <button
                type="button"
                onClick={() =>
                  postPortal('/callback', { preferredTime: 'Working Hours' }, 'Callback request sent to team.')
                }
                className="w-full inline-flex items-center justify-center gap-1.5 py-1.5 border border-slate-200 rounded hover:bg-slate-50 font-medium"
              >
                <PhoneCall className="w-3.5 h-3.5 text-teal-700" />
                <span>{isAr ? 'طلب اتصال هاتفي' : 'Request Callback'}</span>
              </button>
              <label className="flex items-center justify-between text-[11px] text-slate-600 pt-1">
                <span>{isAr ? 'تفعيل تذكيرات واتساب' : 'Receive WhatsApp Reminders'}</span>
                <input
                  type="checkbox"
                  checked={data.customer.whatsapp_consent_status === 'granted'}
                  onChange={(e) =>
                    postPortal(
                      '/preferences',
                      { allow_whatsapp: e.target.checked },
                      'Communication preferences updated.'
                    )
                  }
                />
              </label>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
