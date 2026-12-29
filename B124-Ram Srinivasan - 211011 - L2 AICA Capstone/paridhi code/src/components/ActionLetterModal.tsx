import React, { useEffect, useMemo, useState } from 'react';
import { Check, Copy, Download, Printer, Send, X } from 'lucide-react';
import type { Engagement, Staff, TimeEntry } from '../types';
import { formatHours, formatINR } from '../utils/format';
import {
  type ActionLetterType,
  FIRM_LETTERHEAD,
  buildActionLetter,
  letterToPlainText,
} from '../utils/letterTemplates';
import { downloadTextFile } from '../utils/csv';
import { BrandMark } from './BrandMark';

interface ActionLetterModalProps {
  open: boolean;
  initialType: ActionLetterType;
  entry: TimeEntry | null;
  engagement: Engagement | undefined;
  staff: Staff | undefined;
  partner: Staff | undefined;
  onClose: () => void;
  onMarkSent: (entryId: string, letterType: ActionLetterType) => void;
  onNotify: (message: string, tone?: 'success' | 'info') => void;
}

const TYPE_OPTIONS: Array<{ id: ActionLetterType; label: string }> = [
  { id: 'scope_amendment', label: 'Client scope amendment' },
  { id: 'staff_notice', label: 'Staff Sec 144 letter' },
  { id: 'clarification', label: 'Request more details' },
];

export const ActionLetterModal: React.FC<ActionLetterModalProps> = ({
  open,
  initialType,
  entry,
  engagement,
  staff,
  partner,
  onClose,
  onMarkSent,
  onNotify,
}) => {
  const [letterType, setLetterType] = useState<ActionLetterType>(initialType);
  const [extraNote, setExtraNote] = useState('');
  const [includeGst, setIncludeGst] = useState(true);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (open && entry) {
      setLetterType(initialType);
      setExtraNote(entry.reviewer_note || '');
      setIncludeGst(true);
      setCopied(false);
    }
  }, [open, initialType, entry]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  const letter = useMemo(() => {
    if (!entry || !engagement || !staff) return null;
    return buildActionLetter({
      type: letterType,
      entry,
      engagement,
      staff,
      partner,
      extraNote,
      includeGst,
    });
  }, [letterType, entry, engagement, staff, partner, extraNote, includeGst]);

  if (!open || !entry || !engagement || !staff || !letter) return null;

  const plainText = letterToPlainText(letter);

  const handleCopy = async () => {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(plainText);
      } else {
        const ta = document.createElement('textarea');
        ta.value = plainText;
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        document.execCommand('copy');
        document.body.removeChild(ta);
      }
      setCopied(true);
      onNotify('Formatted firm letterhead letter copied to clipboard.', 'success');
      window.setTimeout(() => setCopied(false), 2200);
    } catch {
      onNotify('Could not copy automatically — please download the file.', 'info');
    }
  };

  const handleDownload = () => {
    const suffix =
      letterType === 'scope_amendment'
        ? 'scope_amendment'
        : letterType === 'staff_notice'
          ? 'staff_sec144_notice'
          : 'clarification_request';
    downloadTextFile(
      `${engagement.engagement_id}_${entry.entry_id}_${suffix}.txt`,
      plainText,
      'text/plain;charset=utf-8'
    );
    onNotify(`Downloaded ${suffix}.txt on firm letterhead.`, 'info');
  };

  const handleSend = () => {
    onMarkSent(entry.entry_id, letterType);
    onClose();
  };

  const accentBar =
    letterType === 'staff_notice'
      ? '#DC2626'
      : letterType === 'clarification'
        ? '#7C3AED'
        : '#14A39A';

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#0E1A3A]/65 backdrop-blur-[2px] p-3 sm:p-6 overflow-y-auto print:static print:bg-white print:p-0"
      role="dialog"
      aria-modal="true"
      aria-label="Firm Letterhead Drafter"
      onClick={onClose}
    >
      <div
        className="w-full max-w-4xl max-h-[92vh] rounded-2xl bg-[#F4F7FB] shadow-2xl border border-slate-200 flex flex-col overflow-hidden print:max-h-none print:shadow-none print:border-0 print:rounded-none print:bg-white"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Top Modal Controls (hidden when printing) */}
        <div className="bg-[#0E1A3A] text-white px-5 py-4 flex flex-wrap items-center justify-between gap-3 shrink-0 no-print">
          <div className="min-w-0">
            <div className="text-[11px] font-semibold text-[#14A39A]">
              One-Click Letterhead Drafter · {entry.entry_id}
            </div>
            <h2 className="font-display text-base sm:text-lg font-bold leading-tight truncate">
              {engagement.client_name}
            </h2>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex items-center gap-1 p-1 rounded-lg bg-white/10">
              {TYPE_OPTIONS.map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setLetterType(opt.id)}
                  className={`px-2.5 py-1 rounded-md text-[11px] font-semibold transition-colors cursor-pointer whitespace-nowrap ${
                    letterType === opt.id
                      ? 'bg-white text-[#0E1A3A]'
                      : 'text-slate-200 hover:text-white'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
            <button
              type="button"
              onClick={onClose}
              className="p-1.5 rounded-lg text-slate-300 hover:bg-white/15 hover:text-white cursor-pointer"
              aria-label="Close letter drafter"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Editable Options Bar (hidden when printing) */}
        <div className="px-5 py-3 bg-white border-b border-slate-200 flex flex-col sm:flex-row sm:items-center gap-3 shrink-0 no-print">
          <div className="flex-1 min-w-0">
            <input
              type="text"
              value={extraNote}
              onChange={(e) => setExtraNote(e.target.value)}
              placeholder="Optional partner note injected into the letter body..."
              aria-label="Partner note"
              className="w-full px-3 py-1.5 text-xs rounded-lg border border-slate-200 bg-slate-50 focus:bg-white focus:border-[#0E1A3A] focus:outline-none text-[#0E1A3A]"
            />
          </div>
          {letterType === 'scope_amendment' && letter.feeBreakdown && (
            <label className="inline-flex items-center gap-2 text-xs font-semibold text-[#0E1A3A] whitespace-nowrap cursor-pointer">
              <input
                type="checkbox"
                checked={includeGst}
                onChange={(e) => setIncludeGst(e.target.checked)}
                className="h-4 w-4 rounded border-slate-300 text-[#14A39A] focus:ring-[#14A39A]"
              />
              Include 18% GST
            </label>
          )}
        </div>

        {/* Crisp Printable Firm Letterhead Sheet */}
        <div className="flex-1 overflow-y-auto p-4 sm:p-6 print:p-0 print:overflow-visible">
          <article className="mx-auto max-w-[760px] bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden print:border-0 print:shadow-none print:rounded-none">
            {/* Firm Letterhead Banner */}
            <div className="px-7 sm:px-10 pt-7 pb-5 border-b border-slate-200">
              <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
                <div className="flex items-center gap-3.5">
                  <BrandMark className="w-11 h-11 shrink-0" />
                  <div>
                    <div className="font-display text-xl font-bold text-[#0E1A3A] tracking-tight leading-none">
                      {FIRM_LETTERHEAD.firmName}
                    </div>
                    <div className="text-xs font-semibold text-[#0B6E68] mt-1 tracking-wide">
                      {FIRM_LETTERHEAD.subtitle}
                    </div>
                    <div className="text-[11px] text-slate-500 mt-0.5 tabular-nums">
                      {FIRM_LETTERHEAD.frn}
                    </div>
                  </div>
                </div>
                <div className="text-left sm:text-right text-[11px] text-slate-500 leading-relaxed">
                  <div className="font-medium text-slate-700">
                    {FIRM_LETTERHEAD.address}
                  </div>
                  <div>{FIRM_LETTERHEAD.offices}</div>
                  <div>{FIRM_LETTERHEAD.contact}</div>
                </div>
              </div>
            </div>
            {/* Subtle Firm Rule */}
            <div className="h-1.5 w-full flex">
              <div className="w-2/3 bg-[#0E1A3A]" />
              <div className="w-1/3" style={{ backgroundColor: accentBar }} />
            </div>

            {/* Letter Body */}
            <div className="px-7 sm:px-10 py-7 space-y-5 text-[13px] text-slate-800 leading-relaxed">
              {/* Ref & Date */}
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600 tabular-nums">
                <span>
                  <strong className="text-[#0E1A3A]">Ref:</strong> {letter.refNo}
                </span>
                <span>
                  <strong className="text-[#0E1A3A]">Date:</strong> {letter.dateStr}
                </span>
              </div>

              {/* Recipient Block */}
              <div className="text-xs text-slate-700 leading-relaxed">
                {letter.toBlock.map((line, i) => (
                  <div
                    key={`${line}-${i}`}
                    className={
                      i === 0 && line === line.toUpperCase()
                        ? 'font-bold text-[11px] tracking-wide mb-1'
                        : i === 2
                          ? 'font-semibold text-[#0E1A3A]'
                          : ''
                    }
                    style={
                      i === 0 && line === line.toUpperCase()
                        ? { color: accentBar }
                        : undefined
                    }
                  >
                    {line}
                  </div>
                ))}
              </div>

              {/* Subject */}
              <div className="rounded-lg bg-[#F4F7FB] border border-slate-200 px-4 py-2.5 text-xs font-bold text-[#0E1A3A]">
                Subject: {letter.subject}
              </div>

              {/* Greeting + Body */}
              <div className="space-y-3">
                <p className="font-medium text-[#0E1A3A]">{letter.greeting}</p>
                {letter.paragraphs.map((p, idx) => (
                  <p key={idx} className="text-slate-700 leading-relaxed">
                    {p}
                  </p>
                ))}
              </div>

              {/* Verbatim Clause Quote Box */}
              <div className="rounded-xl border border-slate-200 bg-[#FFF4DC]/35 px-4 py-3.5">
                <div className="text-[11px] font-bold text-[#0E1A3A]">
                  {letter.clauseBoxTitle}
                </div>
                <blockquote className="mt-1.5 text-xs italic text-slate-800 leading-relaxed">
                  “{letter.quote}”
                </blockquote>
              </div>

              {/* Fee Table (Client Scope Amendment) */}
              {letter.feeBreakdown && (
                <div className="overflow-hidden rounded-xl border border-slate-200">
                  <table className="w-full text-xs border-collapse">
                    <thead>
                      <tr className="bg-[#0E1A3A] text-white text-left">
                        <th className="py-2 px-4 font-semibold">Particulars</th>
                        <th className="py-2 px-4 font-semibold text-right">
                          Effort / Rate
                        </th>
                        <th className="py-2 px-4 font-semibold text-right">
                          Amount (INR)
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 tabular-nums">
                      <tr>
                        <td className="py-2.5 px-4 text-slate-800">
                          Additional audit effort ({staff.role} — {staff.name})
                        </td>
                        <td className="py-2.5 px-4 text-right text-slate-600">
                          {formatHours(letter.feeBreakdown.hours)} ×{' '}
                          {formatINR(letter.feeBreakdown.rate)}/hr
                        </td>
                        <td className="py-2.5 px-4 text-right font-semibold text-[#0E1A3A]">
                          {formatINR(letter.feeBreakdown.subtotal)}
                        </td>
                      </tr>
                      {letter.feeBreakdown.includeGst && (
                        <tr>
                          <td className="py-2.5 px-4 text-slate-600" colSpan={2}>
                            Add: Goods &amp; Services Tax (GST @ 18%)
                          </td>
                          <td className="py-2.5 px-4 text-right font-medium text-slate-700">
                            {formatINR(letter.feeBreakdown.gst)}
                          </td>
                        </tr>
                      )}
                      <tr className="bg-[#F4F7FB] font-bold text-[#0E1A3A]">
                        <td className="py-2.5 px-4" colSpan={2}>
                          {letter.feeBreakdown.includeGst
                            ? 'Total Additional Recoverable Fee'
                            : 'Total Additional Fee (excl. GST)'}
                        </td>
                        <td className="py-2.5 px-4 text-right text-sm">
                          {formatINR(letter.feeBreakdown.total)}
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              )}

              {/* Required Actions / Clarification Questions */}
              {letter.closingBullets && letter.closingBullets.length > 0 && (
                <div>
                  <div className="text-xs font-bold text-[#0E1A3A] mb-2">
                    {letterType === 'staff_notice'
                      ? 'Required immediate compliance actions:'
                      : 'Please confirm the following details:'}
                  </div>
                  <ol className="list-decimal pl-5 space-y-1.5 text-xs text-slate-700 leading-relaxed">
                    {letter.closingBullets.map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ol>
                </div>
              )}

              {/* Signature Block */}
              <div className="pt-5 border-t border-slate-100 flex flex-col sm:flex-row sm:items-end justify-between gap-6">
                <div>
                  <div className="text-xs text-slate-600">
                    {letter.signOffLabel}
                  </div>
                  <div className="mt-5 font-display text-sm font-bold text-[#0E1A3A]">
                    {letter.signatoryName}
                  </div>
                  <div className="text-[11px] text-slate-500">
                    {letter.signatoryTitle}
                  </div>
                </div>
                {letterType === 'scope_amendment' && letter.feeBreakdown && (
                  <div className="text-left sm:text-right">
                    <div className="text-[11px] text-slate-500">
                      Accepted &amp; Confirmed for Client
                    </div>
                    <div className="mt-5 border-t border-dashed border-slate-300 pt-1 text-[11px] font-medium text-slate-600">
                      Authorised Signatory · {engagement.client_name}
                    </div>
                  </div>
                )}
              </div>

              {letter.ccLine && (
                <div className="text-[11px] text-slate-500 pt-2">
                  {letter.ccLine}
                </div>
              )}
            </div>
          </article>
        </div>

        {/* Footer Action Bar (hidden when printing) */}
        <div className="px-5 py-3.5 bg-white border-t border-slate-200 flex flex-wrap items-center justify-between gap-2.5 shrink-0 no-print">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-[#0E1A3A] cursor-pointer whitespace-nowrap"
            >
              {copied ? (
                <Check className="w-3.5 h-3.5 text-[#14A39A]" />
              ) : (
                <Copy className="w-3.5 h-3.5" />
              )}
              <span>{copied ? 'Copied' : 'Copy text'}</span>
            </button>
            <button
              type="button"
              onClick={handleDownload}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-[#0E1A3A] cursor-pointer whitespace-nowrap"
            >
              <Download className="w-3.5 h-3.5" />
              <span>Download .txt</span>
            </button>
            <button
              type="button"
              onClick={() => window.print()}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-[#0E1A3A] cursor-pointer whitespace-nowrap"
            >
              <Printer className="w-3.5 h-3.5" />
              <span>Print / PDF</span>
            </button>
          </div>

          <button
            type="button"
            onClick={handleSend}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-white text-xs font-bold transition-opacity hover:opacity-90 cursor-pointer whitespace-nowrap"
            style={{ backgroundColor: accentBar }}
          >
            <Send className="w-3.5 h-3.5" />
            <span>
              {letterType === 'scope_amendment'
                ? 'Mark amendment sent'
                : letterType === 'staff_notice'
                  ? 'Mark staff letter sent'
                  : 'Mark clarification sent'}
            </span>
          </button>
        </div>
      </div>
    </div>
  );
};
