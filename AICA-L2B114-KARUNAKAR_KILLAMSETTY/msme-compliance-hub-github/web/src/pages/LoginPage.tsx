import { useState } from 'react';
import { LogIn, Mail } from 'lucide-react';
import { signInEmail, signInMicrosoft, signInPassword } from '@/api/auth';
import { USE_MOCK, CONFIG_MISSING } from '@/api/client';
import { Button, Input, errorMessage } from '@/components/ui';

// Optional sign-in methods, off by default (Microsoft needs an Entra ID app; magic links hit the Free plan e-mail limit)
const ENABLE_MICROSOFT = import.meta.env.VITE_ENABLE_MICROSOFT === 'true';
const ENABLE_MAGIC_LINK = import.meta.env.VITE_ENABLE_MAGIC_LINK === 'true';

function MsLogo() {
  return (
    <svg viewBox="0 0 21 21" className="h-4 w-4" aria-hidden>
      <rect x="1" y="1" width="9" height="9" fill="#f25022" />
      <rect x="11" y="1" width="9" height="9" fill="#7fba00" />
      <rect x="1" y="11" width="9" height="9" fill="#00a4ef" />
      <rect x="11" y="11" width="9" height="9" fill="#ffb900" />
    </svg>
  );
}

export default function LoginPage() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState<'pw' | 'ms' | 'mail' | null>(null);
  const [err, setErr] = useState<string | null>(null);

  // Supabase puts link errors in the URL hash (e.g. expired e-mail link); show them once, then clean the URL
  const hashErr = new URLSearchParams(window.location.hash.slice(1)).get('error_description');

  return (
    <div className="grid min-h-screen place-items-center bg-slate-100 p-4 dark:bg-slate-950">
      <div className="w-full max-w-sm rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-5 flex items-center gap-3">
          <div className="grid h-10 w-10 place-items-center rounded-lg bg-brand-600 text-xs font-bold text-white">MSE</div>
          <div>
            <h1 className="font-display text-lg font-semibold leading-tight">MSME Compliance Hub</h1>
            <p className="text-xs text-slate-500">Star Cement · Finance (internal)</p>
          </div>
        </div>
        {(USE_MOCK || CONFIG_MISSING) && (
          <div className="mb-4 rounded-md bg-amber-100 px-3 py-2 text-xs text-amber-900">
            Mock mode: any e-mail and password open the app on <b>sample data</b>.
          </div>
        )}

        <form
          className="space-y-3"
          onSubmit={async (e) => {
            e.preventDefault();
            setErr(null);
            setBusy('pw');
            try {
              if (window.location.hash) history.replaceState(null, '', window.location.pathname);
              await signInPassword(email.trim().toLowerCase(), password);
            } catch (e2) {
              setErr(errorMessage(e2));
              setBusy(null);
            }
          }}
        >
          <div>
            <label htmlFor="login-email" className="label">E-mail</label>
            <Input id="login-email" type="email" required placeholder="name@starcement.co.in" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" />
          </div>
          <div>
            <label htmlFor="login-password" className="label">Password</label>
            <Input id="login-password" type="password" required value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" />
          </div>
          <Button type="submit" variant="primary" className="w-full" loading={busy === 'pw'} icon={<LogIn className="h-4 w-4" />}>
            Sign in
          </Button>
        </form>
        {(err || hashErr) && <p className="mt-3 text-xs text-red-600">{err ?? hashErr}</p>}
        <p className="mt-3 text-2xs text-slate-500">Forgot your password? Ask the Hub administrator to reset it (Administration → Users).</p>

        {(ENABLE_MICROSOFT || ENABLE_MAGIC_LINK) && (
          <div className="my-4 flex items-center gap-2 text-2xs uppercase tracking-wide text-slate-400">
            <span className="h-px flex-1 bg-slate-200 dark:bg-slate-700" /> or <span className="h-px flex-1 bg-slate-200 dark:bg-slate-700" />
          </div>
        )}
        {ENABLE_MICROSOFT && (
          <Button
            className="mb-2 w-full"
            loading={busy === 'ms'}
            icon={<MsLogo />}
            onClick={async () => {
              setErr(null);
              setBusy('ms');
              try {
                await signInMicrosoft();
              } catch (e) {
                setErr(errorMessage(e));
                setBusy(null);
              }
            }}
          >
            Sign in with Microsoft
          </Button>
        )}
        {ENABLE_MAGIC_LINK &&
          (sent ? (
            <p className="rounded-md bg-emerald-50 p-3 text-sm text-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200">
              Check <b>{email}</b> for a sign-in link.
            </p>
          ) : (
            <Button
              className="w-full"
              loading={busy === 'mail'}
              icon={<Mail className="h-4 w-4" />}
              onClick={async () => {
                setErr(null);
                if (!email.trim()) {
                  setErr('Enter your e-mail first');
                  return;
                }
                setBusy('mail');
                try {
                  await signInEmail(email.trim());
                  setSent(true);
                } catch (e2) {
                  setErr(errorMessage(e2));
                } finally {
                  setBusy(null);
                }
              }}
            >
              Email me a sign-in link instead
            </Button>
          ))}
        <p className="mt-5 text-2xs text-slate-500">Accounts are created by the Hub administrator.</p>
      </div>
    </div>
  );
}
