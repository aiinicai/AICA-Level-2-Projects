import React, { useState } from 'react';
import { Check, ChevronRight, X } from 'lucide-react';
import { apiFetch } from '../api';
import { Business, Lang, NavSection } from '../types';

interface Props {
  business: Business;
  lang: Lang;
  onNavigate: (tab: NavSection) => void;
  onUpdated: () => void;
  onDismiss: () => void;
}

export function OnboardingWizard({ business, lang, onNavigate, onUpdated, onDismiss }: Props) {
  const isAr = lang === 'ar';
  const [step, setStep] = useState(Math.min(6, Math.max(1, business.onboarding_step || 1)));
  const [legalName, setLegalName] = useState(business.legal_name);
  const [crNumber, setCrNumber] = useState(business.cr_number);
  const [bankIban, setBankIban] = useState(business.bank_iban);
  const [saving, setSaving] = useState(false);

  const steps = [
    { num: 1, title: isAr ? 'ملف الشركة' : 'Business Profile', tab: 'settings' as NavSection },
    { num: 2, title: isAr ? 'الفريق والفروع' : 'Team & Branches', tab: 'settings' as NavSection },
    { num: 3, title: isAr ? 'استيراد العملاء والفواتير' : 'Import Invoices', tab: 'invoices' as NavSection },
    { num: 4, title: isAr ? 'ربط واتساب' : 'WhatsApp Setup', tab: 'whatsapp' as NavSection },
    { num: 5, title: isAr ? 'سياسة التذكير' : 'Reminder Policy', tab: 'whatsapp' as NavSection },
    { num: 6, title: isAr ? 'معاينة أول تذكير' : 'First Preview', tab: 'whatsapp' as NavSection },
  ];

  async function saveProfileAndAdvance(nextStep: number, complete = false) {
    setSaving(true);
    try {
      await apiFetch('/settings/business', {
        method: 'PUT',
        body: JSON.stringify({
          ...business,
          legal_name: legalName,
          cr_number: crNumber,
          bank_iban: bankIban,
          onboarding_step: nextStep,
          onboarding_completed: complete ? 1 : 0,
        }),
      });
      setStep(nextStep);
      onUpdated();
      if (complete) onDismiss();
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="bg-white border border-slate-200 rounded-lg p-5 mb-6">
      <div className="flex items-center justify-between gap-4 pb-4 border-b border-slate-200">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">
            {isAr ? 'دليل الإعداد السريع للشركة' : 'Business Onboarding Checklist'}
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            {isAr
              ? 'أكمل الخطوات الست لتفعيل التحصيل وتذكيرات واتساب'
              : 'Complete these 6 steps to configure your Oman receivables workflow'}
          </p>
        </div>
        <button
          type="button"
          onClick={onDismiss}
          className="p-1.5 text-slate-400 hover:text-slate-700 rounded-md"
          title="Dismiss onboarding guide"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2 my-4">
        {steps.map((s) => {
          const done = step > s.num || business.onboarding_completed === 1;
          const active = step === s.num;
          return (
            <button
              key={s.num}
              type="button"
              onClick={() => setStep(s.num)}
              className={`flex items-center gap-2 px-3 py-2 rounded-md border text-left text-xs transition-colors ${
                active
                  ? 'border-teal-600 bg-teal-50 text-teal-900 font-semibold'
                  : done
                  ? 'border-emerald-200 bg-emerald-50/60 text-emerald-800'
                  : 'border-slate-200 text-slate-600 hover:bg-slate-50'
              }`}
            >
              <span className="w-5 h-5 rounded-full flex items-center justify-center text-[11px] font-mono-tabular bg-white border border-current shrink-0">
                {done ? <Check className="w-3 h-3" /> : s.num}
              </span>
              <span className="truncate">{s.title}</span>
            </button>
          );
        })}
      </div>

      {step === 1 && (
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 items-end pt-2">
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">
              {isAr ? 'الاسم القانوني' : 'Legal Name'}
            </label>
            <input
              value={legalName}
              onChange={(e) => setLegalName(e.target.value)}
              className="w-full px-3 py-1.5 text-sm border border-slate-300 rounded-md"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">
              {isAr ? 'السجل التجاري' : 'CR Number'}
            </label>
            <input
              value={crNumber}
              onChange={(e) => setCrNumber(e.target.value)}
              className="w-full px-3 py-1.5 text-sm border border-slate-300 rounded-md"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">
              {isAr ? 'رقم الآيبان (IBAN)' : 'Bank IBAN'}
            </label>
            <input
              value={bankIban}
              onChange={(e) => setBankIban(e.target.value)}
              placeholder="OM48..."
              className="w-full px-3 py-1.5 text-sm border border-slate-300 rounded-md font-mono-tabular"
            />
          </div>
          <button
            type="button"
            disabled={saving}
            onClick={() => saveProfileAndAdvance(2)}
            className="inline-flex items-center justify-center gap-1.5 px-4 py-2 text-xs font-semibold text-white bg-teal-600 hover:bg-teal-700 rounded-md whitespace-nowrap"
          >
            <span>{isAr ? 'حفظ والمتابعة' : 'Save & Continue'}</span>
            <ChevronRight className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {step > 1 && (
        <div className="flex flex-wrap items-center justify-between gap-3 pt-2 text-xs text-slate-600">
          <p>
            {step === 2 &&
              (isAr
                ? 'أضف الفروع وأعضاء الفريق وحدد صلاحيات المحصلين والمحاسبين.'
                : 'Add Oman branches and invite your Accountant, Collector, or Viewer team members.')}
            {step === 3 &&
              (isAr
                ? 'قم باستيراد الفواتير عبر ملف CSV أو أضف أول عميل وفاتورة يدوياً.'
                : 'Download our CSV template and import customers & open invoices with duplicate checks.')}
            {step === 4 &&
              (isAr
                ? 'اربط منصة واتساب للأعمال الرسمية أو اختبر القوالب في وضع المحاكاة.'
                : 'Review WhatsApp Cloud API status or test bilingual templates safely in Simulation mode.')}
            {step === 5 &&
              (isAr
                ? 'اضبط جدول التذكير (-3، 0، +3، +7، +14، +30 يوماً) وساعات الهدوء وعطلة نهاية الأسبوع.'
                : 'Configure reminder schedule offsets, quiet hours, and Oman weekend days.')}
            {step === 6 &&
              (isAr
                ? 'عاين أول رسالة تذكير مع التحقق من الموافقة والنزاعات قبل الإرسال.'
                : 'Preview your first eligible reminder message and verify consent safeguards.')}
          </p>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => onNavigate(steps[step - 1].tab)}
              className="px-3 py-1.5 text-xs font-medium text-teal-700 border border-teal-600 rounded-md hover:bg-teal-50 whitespace-nowrap"
            >
              {isAr ? 'الانتقال للقسم' : `Open ${steps[step - 1].title}`}
            </button>
            {step < 6 ? (
              <button
                type="button"
                onClick={() => saveProfileAndAdvance(step + 1)}
                className="px-3 py-1.5 text-xs font-semibold text-white bg-teal-600 hover:bg-teal-700 rounded-md whitespace-nowrap"
              >
                {isAr ? 'الخطوة التالية' : 'Next Step'}
              </button>
            ) : (
              <button
                type="button"
                onClick={() => saveProfileAndAdvance(6, true)}
                className="px-3 py-1.5 text-xs font-semibold text-white bg-emerald-600 hover:bg-emerald-700 rounded-md whitespace-nowrap"
              >
                {isAr ? 'إكمال الإعداد' : 'Complete Setup'}
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
