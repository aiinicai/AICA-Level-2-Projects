import { useState } from 'react';
import { KeyRound } from 'lucide-react';
import { updatePassword } from '@/api/auth';
import { useAuth } from '@/context/AuthContext';
import { Button, Input, errorMessage, useToast } from '@/components/ui';

function weakness(p: string): string | null {
  if (p.length < 10) return 'Use at least 10 characters.';
  if (!/[a-z]/.test(p) || !/[A-Z]/.test(p) || !/\d/.test(p)) return 'Mix upper-case, lower-case letters and digits.';
  return null;
}

/** Full-screen when a temporary password must be replaced; also used from the user menu (embedded). */
export default function ChangePasswordPage({ forced = false, onDone }: { forced?: boolean; onDone?: () => void }) {
  const { me, reload, signOut } = useAuth();
  const { toast } = useToast();
  const [p1, setP1] = useState('');
  const [p2, setP2] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const form = (
    <form
      className="space-y-3"
      onSubmit={async (e) => {
        e.preventDefault();
        const w = weakness(p1);
        if (w) return setErr(w);
        if (p1 !== p2) return setErr('The two passwords do not match.');
        setErr(null);
        setBusy(true);
        try {
          await updatePassword(p1);
          toast('Password changed');
          setP1('');
          setP2('');
          await reload();
          onDone?.();
        } catch (e2) {
          setErr(errorMessage(e2));
        } finally {
          setBusy(false);
        }
      }}
    >
      <input type="email" value={me?.email ?? ''} autoComplete="username" readOnly hidden />
      <div>
        <label htmlFor="pw-new" className="label">New password</label>
        <Input id="pw-new" type="password" required value={p1} onChange={(e) => setP1(e.target.value)} autoComplete="new-password" />
      </div>
      <div>
        <label htmlFor="pw-confirm" className="label">Repeat new password</label>
        <Input id="pw-confirm" type="password" required value={p2} onChange={(e) => setP2(e.target.value)} autoComplete="new-password" />
      </div>
      {err && <p className="text-xs text-red-600">{err}</p>}
      <Button type="submit" variant="primary" className="w-full" loading={busy} icon={<KeyRound className="h-4 w-4" />}>
        Save new password
      </Button>
      <p className="text-2xs text-slate-500">At least 10 characters with upper-case, lower-case letters and digits.</p>
    </form>
  );

  if (!forced) return <div className="max-w-sm">{form}</div>;
  return (
    <div className="grid min-h-screen place-items-center bg-slate-100 p-4 dark:bg-slate-950">
      <div className="w-full max-w-sm rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h1 className="font-display text-lg font-semibold">Set your password</h1>
        <p className="mb-4 mt-1 text-sm text-slate-600 dark:text-slate-400">
          You signed in as <b>{me?.email}</b> with a temporary password. Choose your own password to continue.
        </p>
        {form}
        <button className="mt-4 text-xs text-slate-500 underline" onClick={() => void signOut()}>
          Sign out
        </button>
      </div>
    </div>
  );
}
