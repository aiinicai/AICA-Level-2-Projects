import React, { useState } from 'react';
import { ArrowRight, Building2, Eye, EyeOff, Globe, KeyRound, ShieldCheck, UserCheck } from 'lucide-react';
import { apiFetch, setStoredToken } from '../api';
import { AuthSession, Lang } from '../types';
import { ErrorBanner } from './StatusText';

interface Props {
  lang: Lang;
  onToggleLang: () => void;
  onAuthenticated: (session: AuthSession) => void;
  onOpenPortalPreview: (token: string) => void;
}

export function AuthScreen({ lang, onToggleLang, onAuthenticated, onOpenPortalPreview }: Props) {
  const [mode, setMode] = useState<'login' | 'signup' | 'forgot' | 'invite'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [name, setName] = useState('');
  const [phone, setPhone] = useState('+968 ');
  const [legalName, setLegalName] = useState('');
  const [crNumber, setCrNumber] = useState('');
  const [planId, setPlanId] = useState<'starter' | 'growth' | 'business'>('starter');
  const [resetToken, setResetToken] = useState('');
  const [issuedDemoResetToken, setIssuedDemoResetToken] = useState('');
  const [inviteToken, setInviteToken] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [info, setInfo] = useState('');

  const isAr = lang === 'ar';

  async function handleDemoLogin(demoEmail: string) {
    setError('');
    setLoading(true);
    try {
      const session = await apiFetch<AuthSession>('/auth/demo-login', {
        method: 'POST',
        body: JSON.stringify({ email: demoEmail }),
      });
      setStoredToken(session.token);
      onAuthenticated(session);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    setInfo('');
    setLoading(true);
    try {
      if (mode === 'login') {
        const session = await apiFetch<AuthSession>('/auth/login', {
          method: 'POST',
          body: JSON.stringify({ email: email.trim(), password }),
        });
        setStoredToken(session.token);
        onAuthenticated(session);
      } else if (mode === 'signup') {
        const session = await apiFetch<AuthSession>('/auth/signup', {
          method: 'POST',
          body: JSON.stringify({ name, email, password, phone, legalName, crNumber, planId }),
        });
        setStoredToken(session.token);
        onAuthenticated(session);
      } else if (mode === 'forgot') {
        if (resetToken) {
          await apiFetch('/auth/reset-password', {
            method: 'POST',
            body: JSON.stringify({ token: resetToken, newPassword: password }),
          });
          setInfo(isAr ? 'تم تحديث كلمة المرور بنجاح. يمكنك تسجيل الدخول الآن.' : 'Password updated. You can now sign in.');
          setMode('login');
          setResetToken('');
          setIssuedDemoResetToken('');
        } else {
          const res = await apiFetch<{ message: string; demo_reset_token?: string }>('/auth/forgot-password', {
            method: 'POST',
            body: JSON.stringify({ email }),
          });
          setInfo(res.message);
          if (res.demo_reset_token) {
            setIssuedDemoResetToken(res.demo_reset_token);
            setResetToken(res.demo_reset_token);
          }
        }
      } else if (mode === 'invite') {
        const session = await apiFetch<AuthSession>('/auth/accept-invite', {
          method: 'POST',
          body: JSON.stringify({ token: inviteToken, name, password }),
        });
        setStoredToken(session.token);
        onAuthenticated(session);
      }
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col lg:flex-row">
      {/* Left Brand & Oman Context Panel */}
      <div className="lg:w-[44%] bg-[#0F2744] text-white p-8 lg:p-12 flex flex-col justify-between">
        <div>
          <div className="flex items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <div className="w-9 h-9 rounded-md bg-teal-600 flex items-center justify-center font-bold text-sm tracking-tight">
                WO
              </div>
              <span className="text-lg font-semibold tracking-tight whitespace-nowrap">
                {isAr ? 'وصول عُمان' : 'Wasool Oman'}
              </span>
            </div>
            <button
              type="button"
              onClick={onToggleLang}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-white/20 text-xs font-medium text-white/90 hover:bg-white/10 transition-colors whitespace-nowrap"
            >
              <Globe className="w-3.5 h-3.5" />
              <span>{isAr ? 'English' : 'عربي'}</span>
            </button>
          </div>

          <h1 className="mt-10 text-2xl lg:text-3xl font-semibold leading-tight text-balance">
            {isAr
              ? 'إدارة الذمم المدينة والتحصيل المالي للشركات الصغيرة في عُمان'
              : 'Accounts Receivable & Payment Collection for Oman Businesses'}
          </h1>
          <p className="mt-4 text-sm text-slate-300 leading-relaxed max-w-md">
            {isAr
              ? 'تابع الفواتير غير المدفوعة بالريال العُماني، أرسل تذكيرات واتساب مهذبة، راقب وعود السداد، وسرّع التحصيل النقدي مع عزل كامل لبيانات كل شركة.'
              : 'Track OMR receivables to three decimal places, send consent-checked WhatsApp reminders, monitor promises to pay, and reconcile bank transfers with strict tenant isolation.'}
          </p>

          <div className="mt-8 space-y-3 border-t border-white/15 pt-6 text-xs text-slate-200">
            <div className="flex items-center gap-2.5">
              <ShieldCheck className="w-4 h-4 text-teal-400 shrink-0" />
              <span>
                {isAr
                  ? 'صلاحيات محمية على الخادم: مالك، مدير، محاسب، محصل، ومشاهد'
                  : 'Server-enforced RBAC: Owner, Admin, Accountant, Collector & Viewer'}
              </span>
            </div>
            <div className="flex items-center gap-2.5">
              <Building2 className="w-4 h-4 text-teal-400 shrink-0" />
              <span>
                {isAr
                  ? 'حسابات متعددة الشركات مع عزل كامل وتوقيت مسقط (Asia/Muscat)'
                  : 'Multi-tenant isolation · OMR (0.000) decimal-safe ledger · Asia/Muscat'}
              </span>
            </div>
            <div className="flex items-center gap-2.5">
              <UserCheck className="w-4 h-4 text-teal-400 shrink-0" />
              <span>
                {isAr
                  ? 'بوابة خدمة ذاتية للعملاء لرفع إيصالات التحويل أو فتح نزاع'
                  : 'Expiring self-service customer portal for receipts, promises & disputes'}
              </span>
            </div>
          </div>
        </div>

        <div className="mt-10 pt-6 border-t border-white/15">
          <p className="text-xs font-medium text-teal-300 mb-2">
            {isAr ? 'معاينة بوابة العميل المباشرة' : 'Public Customer Self-Service Portal Preview'}
          </p>
          <button
            type="button"
            onClick={() => onOpenPortalPreview('demo-badr-portal-om2026')}
            className="inline-flex items-center gap-2 text-xs font-medium text-white underline underline-offset-4 hover:text-teal-300"
          >
            <span>
              {isAr
                ? 'فتح بوابة بدر للمقاولات (رابط تجريبي)'
                : 'Open Badr Contracting Customer Portal (Demo Token)'}
            </span>
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Right Auth Form & Demo Sandbox Switcher */}
      <div className="flex-1 p-6 lg:p-12 flex items-center justify-center">
        <div className="w-full max-w-lg space-y-6">
          <div className="bg-white border border-slate-200 rounded-lg p-6 lg:p-8">
            <div className="flex items-center gap-2 border-b border-slate-200 pb-4 mb-5 overflow-x-auto">
              {(
                [
                  ['login', isAr ? 'تسجيل الدخول' : 'Sign In'],
                  ['signup', isAr ? 'حساب شركة جديد' : 'Create Business'],
                  ['forgot', isAr ? 'استعادة كلمة المرور' : 'Reset Password'],
                  ['invite', isAr ? 'قبول دعوة' : 'Accept Invite'],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => {
                    setMode(key);
                    setError('');
                    setInfo('');
                  }}
                  className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 ${
                    mode === key
                      ? 'bg-[#0F2744] text-white'
                      : 'text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            {error && (
              <div className="mb-4">
                <ErrorBanner message={error} onDismiss={() => setError('')} />
              </div>
            )}
            {info && (
              <div className="mb-4 p-3 bg-teal-50 border border-teal-200 rounded-md text-xs text-teal-900 space-y-1">
                <p>{info}</p>
                {issuedDemoResetToken && (
                  <p className="font-mono-tabular text-[11px] text-teal-800">
                    Demo Reset Token: {issuedDemoResetToken}
                  </p>
                )}
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              {mode === 'signup' && (
                <>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block text-xs font-medium text-slate-700 mb-1">
                        {isAr ? 'الاسم القانوني للشركة' : 'Business Legal Name'}
                      </label>
                      <input
                        type="text"
                        required
                        value={legalName}
                        onChange={(e) => setLegalName(e.target.value)}
                        placeholder="Muscat Gulf Trading LLC"
                        className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-teal-600"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-slate-700 mb-1">
                        {isAr ? 'رقم السجل التجاري (اختياري)' : 'CR Number (Optional)'}
                      </label>
                      <input
                        type="text"
                        value={crNumber}
                        onChange={(e) => setCrNumber(e.target.value)}
                        placeholder="1402918"
                        className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-teal-600"
                      />
                    </div>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block text-xs font-medium text-slate-700 mb-1">
                        {isAr ? 'اسمك الكامل' : 'Your Full Name'}
                      </label>
                      <input
                        type="text"
                        required
                        value={name}
                        onChange={(e) => setName(e.target.value)}
                        placeholder="Hamid Al Maskari"
                        className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-teal-600"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-slate-700 mb-1">
                        {isAr ? 'رقم الهاتف (+968)' : 'Phone (+968)'}
                      </label>
                      <input
                        type="text"
                        value={phone}
                        onChange={(e) => setPhone(e.target.value)}
                        className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md font-mono-tabular focus:outline-none focus:ring-2 focus:ring-teal-600"
                      />
                    </div>
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-700 mb-1">
                      {isAr ? 'خطة التجربة (14 يوماً مجاناً - وضع تجريبي)' : 'Trial Plan (14 Days · Demo Billing)'}
                    </label>
                    <div className="grid grid-cols-3 gap-2">
                      {(
                        [
                          ['starter', 'Starter · OMR 19/mo'],
                          ['growth', 'Growth · OMR 49/mo'],
                          ['business', 'Business · OMR 99/mo'],
                        ] as const
                      ).map(([id, label]) => (
                        <button
                          key={id}
                          type="button"
                          onClick={() => setPlanId(id)}
                          className={`p-2 text-xs font-medium rounded-md border text-center transition-colors ${
                            planId === id
                              ? 'border-teal-600 bg-teal-50 text-teal-900'
                              : 'border-slate-200 text-slate-600 hover:bg-slate-50'
                          }`}
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                  </div>
                </>
              )}

              {mode === 'invite' && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-medium text-slate-700 mb-1">
                      {isAr ? 'رمز الدعوة' : 'Invitation Token'}
                    </label>
                    <input
                      type="text"
                      required
                      value={inviteToken}
                      onChange={(e) => setInviteToken(e.target.value)}
                      placeholder="inv_..."
                      className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md font-mono-tabular"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-700 mb-1">
                      {isAr ? 'الاسم الكامل' : 'Your Name'}
                    </label>
                    <input
                      type="text"
                      required
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md"
                    />
                  </div>
                </div>
              )}

              {mode !== 'invite' && (
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    {mode === 'login'
                      ? isAr
                        ? 'البريد الإلكتروني أو اسم المستخدم'
                        : 'Username or Work Email'
                      : isAr
                      ? 'البريد الإلكتروني'
                      : 'Work Email'}
                  </label>
                  <input
                    type={mode === 'login' ? 'text' : 'email'}
                    name={mode === 'login' ? 'username' : 'email'}
                    autoComplete={mode === 'login' ? 'username' : 'email'}
                    required
                    autoCapitalize="none"
                    autoCorrect="off"
                    spellCheck={false}
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder={mode === 'login' ? 'Sandeep25 or owner@almaha.om' : 'owner@almaha.om'}
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-teal-600"
                  />
                </div>
              )}

              {mode === 'forgot' && issuedDemoResetToken && (
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    {isAr ? 'رمز الاستعادة' : 'Recovery Token'}
                  </label>
                  <input
                    type="text"
                    required
                    value={resetToken}
                    onChange={(e) => setResetToken(e.target.value)}
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md font-mono-tabular"
                  />
                </div>
              )}

              {(mode !== 'forgot' || issuedDemoResetToken) && (
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    {mode === 'forgot'
                      ? isAr
                        ? 'كلمة المرور الجديدة (8 أحرف على الأقل)'
                        : 'New Password (min 8 chars)'
                      : isAr
                      ? 'كلمة المرور'
                      : 'Password'}
                  </label>
                  <div className="relative">
                    <input
                      type={showPassword ? 'text' : 'password'}
                      name="password"
                      autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                      required
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="••••••••"
                      className="w-full px-3 py-2 pe-10 text-sm border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-teal-600"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((prev) => !prev)}
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                      className="absolute inset-y-0 end-0 px-3 flex items-center text-slate-400 hover:text-slate-600"
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>
              )}

              <button
                type="submit"
                disabled={loading}
                className="w-full py-2.5 px-4 text-sm font-semibold text-white bg-teal-600 hover:bg-teal-700 disabled:opacity-60 rounded-md transition-colors"
              >
                {loading
                  ? isAr
                    ? 'جاري المعالجة...'
                    : 'Please wait...'
                  : mode === 'login'
                  ? isAr
                    ? 'دخول'
                    : 'Sign In'
                  : mode === 'signup'
                  ? isAr
                    ? 'إنشاء حساب الشركة'
                    : 'Create Business Workspace'
                  : mode === 'invite'
                  ? isAr
                    ? 'تفعيل العضوية'
                    : 'Join Team'
                  : issuedDemoResetToken
                  ? isAr
                    ? 'تحديث كلمة المرور'
                    : 'Set New Password'
                  : isAr
                  ? 'إرسال رمز الاستعادة'
                  : 'Request Recovery Token'}
              </button>
            </form>
          </div>

          {/* Demo Sandbox Access */}
          <div className="bg-white border border-slate-200 rounded-lg p-5">
            <div className="flex items-center justify-between gap-2 mb-3">
              <div className="flex items-center gap-2">
                <KeyRound className="w-4 h-4 text-teal-700" />
                <h2 className="text-xs font-semibold text-slate-900">
                  {isAr
                    ? 'الدخول السريع للبيانات التجريبية (عزل الشركات والصلاحيات)'
                    : 'Demo Sandbox Accounts (Test RBAC & Tenant Isolation)'}
                </h2>
              </div>
              <span className="text-[11px] font-mono-tabular text-slate-500">
                Pass: WasoolDemo2026!
              </span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {[
                { email: 'owner@almaha.om', label: 'Al Maha · Owner (Tariq)' },
                { email: 'admin@almaha.om', label: 'Al Maha · Admin (Amina)' },
                { email: 'accounts@almaha.om', label: 'Al Maha · Accountant (Salim)' },
                { email: 'collector@almaha.om', label: 'Al Maha · Collector (Khalid)' },
                { email: 'viewer@almaha.om', label: 'Al Maha · Read-only Viewer' },
                { email: 'owner@dhofarmep.om', label: 'Tenant 2: Dhofar MEP · Owner' },
              ].map((demo) => (
                <button
                  key={demo.email}
                  type="button"
                  disabled={loading}
                  onClick={() => handleDemoLogin(demo.email)}
                  className="text-left px-3 py-2 border border-slate-200 rounded-md hover:border-teal-600 hover:bg-teal-50/50 transition-colors"
                >
                  <p className="text-xs font-medium text-slate-900 truncate">{demo.label}</p>
                  <p className="text-[11px] text-slate-500 font-mono-tabular truncate">{demo.email}</p>
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
