import { Clock } from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { Button } from '@/components/ui';

export default function InactivePage() {
  const { me, session, signOut, reload } = useAuth();
  return (
    <div className="grid min-h-screen place-items-center bg-slate-100 p-4 dark:bg-slate-950">
      <div className="w-full max-w-md rounded-xl border border-slate-200 bg-white p-6 text-center shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <Clock className="mx-auto mb-2 h-8 w-8 text-amber-500" />
        <h1 className="font-display text-lg font-semibold">Awaiting activation</h1>
        <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
          You are signed in as <b>{me?.email ?? session?.email}</b>, but your account has not been activated yet. An administrator of the MSME Compliance Hub needs to assign your role and plant scope.
        </p>
        <div className="mt-5 flex justify-center gap-2">
          <Button onClick={() => void reload()}>Check again</Button>
          <Button variant="ghost" onClick={() => void signOut()}>
            Sign out
          </Button>
        </div>
      </div>
    </div>
  );
}
