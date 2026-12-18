import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ErrorNote } from '../components/Feedback.jsx';
import { BrandMark, EyeIcon, EyeOffIcon, LockIcon } from '../components/Icons.jsx';
import { useAuth } from '../context/AuthContext.jsx';

/** Opened from an invite or reset link: /set-password#type=invite&token=... */
export default function SetPassword() {
  const { auth } = useAuth();
  const navigate = useNavigate();
  const [link] = useState(() => Object.fromEntries(new URLSearchParams(window.location.hash.slice(1))));
  const [verified, setVerified] = useState(false);
  const [values, setValues] = useState({ password: '', repeat: '' });
  const [show, setShow] = useState(false);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  // Keeps the one-time token out of the browser history.
  useEffect(() => { window.history.replaceState(window.history.state, '', window.location.pathname); }, []);

  async function submit(event) {
    event.preventDefault();
    setError(null);
    if (values.password !== values.repeat) return setError(new Error('The two passwords are different.'));
    setBusy(true);
    try {
      if (!verified) {
        await auth.verifyLink(link.type, link.token);
        setVerified(true); // the link works once, so a second attempt must skip it
      }
      await auth.setPassword(values.password);
      navigate('/', { replace: true });
    } catch (problem) {
      setError(problem);
      setBusy(false);
    }
  }

  return (
    <main className="grid min-h-dvh place-items-center bg-[#f6f6f4] p-4">
      <div className="panel w-full max-w-md p-6 sm:p-8">
        <div className="mb-5 flex items-center gap-3">
          <BrandMark className="size-9" />
          <div>
            <span className="block text-sm font-semibold text-zinc-950">IT Asset Inventory</span>
            <span className="block text-xs text-zinc-500">Account Activation</span>
          </div>
        </div>

        <h1 className="flex items-center gap-2 text-2xl font-bold text-zinc-950">
          <LockIcon className="size-5 text-orange-700" />
          <span>Set your password</span>
        </h1>

        {link.token ? (
          <form onSubmit={submit} className="mt-5 grid gap-4">
            <div>
              <label htmlFor="new-password" className="mb-1 block text-sm font-medium text-zinc-800">
                New password <span className="text-rose-600" aria-hidden="true">*</span>
              </label>
              <div className="relative">
                <input id="new-password" type={show ? 'text' : 'password'} required minLength={10} autoComplete="new-password"
                  className="input pr-10" value={values.password} onChange={(e) => setValues((old) => ({ ...old, password: e.target.value }))} />
                <button type="button" onClick={() => setShow((s) => !s)} aria-label={show ? 'Hide password' : 'Show password'}
                  className="absolute inset-y-0 right-0 flex items-center px-3 text-zinc-400 hover:text-zinc-700">
                  {show ? <EyeOffIcon className="size-4" /> : <EyeIcon className="size-4" />}
                </button>
              </div>
              <p className="mt-1 text-xs text-zinc-500">Use at least 10 characters.</p>
            </div>

            <div>
              <label htmlFor="repeat-password" className="mb-1 block text-sm font-medium text-zinc-800">
                Repeat the password <span className="text-rose-600" aria-hidden="true">*</span>
              </label>
              <input id="repeat-password" type={show ? 'text' : 'password'} required minLength={10} autoComplete="new-password"
                className="input" value={values.repeat} onChange={(e) => setValues((old) => ({ ...old, repeat: e.target.value }))} />
            </div>

            <ErrorNote error={error} />
            <button className="btn btn-primary w-full py-2.5" disabled={busy}>{busy ? 'Saving…' : 'Save and continue'}</button>
          </form>
        ) : (
          <p className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-3 text-sm text-amber-900">
            This link is incomplete or was already used. Ask your administrator for a new one.
          </p>
        )}
      </div>
    </main>
  );
}
