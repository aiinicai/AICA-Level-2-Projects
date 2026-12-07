import { signInWithPopup } from 'firebase/auth';
import React, { useState } from 'react';
import { APP_NAME } from '../config';
import { auth, googleProvider } from '../firebase';
import { db } from '../services/db';
import { hashPin, uid } from '../services/utils';
import type { Employee, Shift } from '../types';
import { Alert, Btn, Card, Field, inputCls, Msg } from './ui';

const Shell = ({ children }: { children: React.ReactNode }) => (
  <div className="min-h-screen flex items-center justify-center p-4">
    <div className="w-full max-w-sm">
      <div className="text-center mb-6">
        <div className="text-3xl font-extrabold text-indigo-600">{APP_NAME}</div>
        <div className="text-sm text-slate-500">Selfie + location attendance</div>
        <div className="mt-3 text-xs text-left text-sky-800 bg-sky-50 border border-sky-200 rounded-lg px-3 py-2">
          <b>Note:</b> AttendBox is a <b>mobile web app</b>, not a native Android app. It runs in the browser on Android phones and laptops.
          <br />
          To use it like an app on Android: open this link in <b>Chrome</b> → menu <b>⋮</b> → <b>Add to Home screen</b>. Allow camera and
          location when asked.
        </div>
      </div>
      {children}
    </div>
  </div>
);

export function GoogleSignIn() {
  const [msg, setMsg] = useState<Msg>(null);
  const [busy, setBusy] = useState(false);

  const signIn = async () => {
    setMsg(null);
    setBusy(true);
    try {
      await signInWithPopup(auth, googleProvider);
    } catch (e: any) {
      if (e?.code !== 'auth/popup-closed-by-user') {
        setMsg({ kind: 'error', text: e?.message || 'Could not sign in with Google. Please allow popups and try again.' });
      }
      setBusy(false);
    }
  };

  return (
    <Shell>
      <Card className="text-center">
        <h2 className="font-semibold text-lg mb-1">Connect your device</h2>
        <p className="text-sm text-slate-500 mb-4">Sign in with Google first, then enter your Employee Code and PIN.</p>
        <Alert msg={msg} />
        <Btn className="w-full" onClick={signIn} disabled={busy}>
          {busy ? 'Signing in…' : 'Continue with Google'}
        </Btn>
      </Card>
    </Shell>
  );
}

// First run: create the first admin (or import previous Demo Mode data)
export function Setup({ onDone, userEmail, onSignOut }: { onDone: (admin: Employee) => void; userEmail?: string | null; onSignOut: () => void }) {
  const [name, setName] = useState('');
  const [code, setCode] = useState('ADMIN');
  const [pin, setPin] = useState('');
  const [msg, setMsg] = useState<Msg>(null);
  const [busy, setBusy] = useState(false);
  const legacy = db.getLegacyDemoSummary();
  const hasLegacy = legacy.employees > 0 || legacy.sites > 0;

  const importDemo = async () => {
    setBusy(true);
    setMsg(null);
    try {
      await db.importLegacyDemoData();
      const emps = await db.list<Employee>('employees');
      const admin = emps.find((e) => e.role === 'admin' && e.active) || emps[0];
      if (admin) {
        onDone(admin);
      } else {
        setMsg({ kind: 'info', text: 'Imported sites/shifts. Now create your cloud admin account below.' });
        setBusy(false);
      }
    } catch (e: any) {
      setMsg({ kind: 'error', text: e?.message || 'Could not import previous data.' });
      setBusy(false);
    }
  };

  const create = async () => {
    const cleanPin = pin.trim();
    if (!name.trim() || !code.trim()) return setMsg({ kind: 'error', text: 'Enter name and login code.' });
    if (!/^\d{4,6}$/.test(cleanPin)) return setMsg({ kind: 'error', text: 'PIN must be 4 to 6 digits.' });
    setBusy(true);
    setMsg(null);
    try {
      const shift: Shift = { id: uid(), name: 'General', start: '09:30', end: '18:30', graceMin: 15 };
      await db.saveShift(shift);
      const admin: Employee = {
        id: uid(),
        code: code.trim().toUpperCase(),
        name: name.trim(),
        phone: '',
        pinHash: await hashPin(code, cleanPin),
        role: 'admin',
        siteIds: [],
        shiftId: shift.id,
        allowGps: true,
        allowWifi: true,
        active: true,
      };
      await db.saveEmployee(admin);
      await db.loginWithPin(code, cleanPin);
      onDone(admin);
    } catch (e: any) {
      setMsg({ kind: 'error', text: e.message });
      setBusy(false);
    }
  };

  return (
    <Shell>
      {hasLegacy && (
        <Card className="mb-4 bg-amber-50 border-amber-200">
          <div className="font-semibold text-sm text-amber-900 mb-1">Previous Demo Mode data found</div>
          <p className="text-xs text-amber-800 mb-3">
            Found {legacy.employees} employee(s), {legacy.sites} site(s), and {legacy.shifts} shift(s) saved in this browser from Demo Mode.
            Import them into your Firebase Cloud database so employees can log in from any phone.
          </p>
          <Btn className="w-full" onClick={importDemo} disabled={busy}>
            {busy ? 'Importing…' : 'Import previous data to Cloud'}
          </Btn>
        </Card>
      )}
      <Card>
        <h2 className="font-semibold text-lg mb-1">First-time setup</h2>
        <p className="text-sm text-slate-500 mb-4">Create the cloud admin account.</p>
        <Field label="Admin name">
          <input className={inputCls} value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <Field label="Login code">
          <input className={inputCls} value={code} onChange={(e) => setCode(e.target.value)} />
        </Field>
        <Field label="PIN (4-6 digits)">
          <input className={inputCls} type="password" inputMode="numeric" value={pin} onChange={(e) => setPin(e.target.value)} />
        </Field>
        <Alert msg={msg} />
        <Btn className="w-full" onClick={create} disabled={busy}>
          {busy ? 'Creating…' : 'Create admin'}
        </Btn>
        {userEmail && (
          <div className="mt-3 text-center text-xs text-slate-500">
            Signed in as {userEmail} ·{' '}
            <button type="button" onClick={onSignOut} className="text-indigo-600 underline">
              Switch account
            </button>
          </div>
        )}
      </Card>
    </Shell>
  );
}

let failCount = 0;
let lockedUntil = 0;

export function Login({
  onLogin,
  userEmail,
  onSignOut,
  quickAdmin,
}: {
  onLogin: (e: Employee) => void;
  userEmail?: string | null;
  onSignOut: () => void;
  quickAdmin?: Employee | null;
}) {
  const [code, setCode] = useState('');
  const [pin, setPin] = useState('');
  const [msg, setMsg] = useState<Msg>(null);
  const [busy, setBusy] = useState(false);

  const login = async () => {
    if (Date.now() < lockedUntil) return setMsg({ kind: 'error', text: 'Too many wrong attempts. Wait 30 seconds.' });
    if (!code.trim() || !pin.trim()) return setMsg({ kind: 'error', text: 'Enter employee code and PIN.' });
    setBusy(true);
    setMsg(null);
    try {
      const { employee, inactive } = await db.loginWithPin(code, pin);
      if (inactive) {
        return setMsg({ kind: 'error', text: 'This employee account is inactive. Ask your admin to activate it.' });
      }
      if (!employee) {
        failCount++;
        if (failCount >= 5) {
          lockedUntil = Date.now() + 30000;
          failCount = 0;
        }
        return setMsg({
          kind: 'error',
          text: 'Wrong code or PIN. Make sure your admin added this employee in the Cloud Admin panel and verify the exact code & PIN.',
        });
      }
      failCount = 0;
      onLogin(employee);
    } catch (e: any) {
      setMsg({ kind: 'error', text: e?.message || 'Login failed. Please try again.' });
    } finally {
      setBusy(false);
    }
  };

  return (
    <Shell>
      <Card>
        <Field label="Employee code">
          <input className={inputCls} value={code} onChange={(e) => setCode(e.target.value)} autoCapitalize="characters" />
        </Field>
        <Field label="PIN">
          <input
            className={inputCls}
            type="password"
            inputMode="numeric"
            value={pin}
            onChange={(e) => setPin(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && login()}
          />
        </Field>
        <Alert msg={msg} />
        <Btn className="w-full" onClick={login} disabled={busy}>
          {busy ? 'Checking…' : 'Login'}
        </Btn>
        {quickAdmin && (
          <Btn kind="ghost" className="w-full mt-2" onClick={() => onLogin(quickAdmin)}>
            Continue as Admin ({quickAdmin.code})
          </Btn>
        )}
        {userEmail && (
          <div className="mt-3 text-center text-xs text-slate-500">
            Google: {userEmail} ·{' '}
            <button type="button" onClick={onSignOut} className="text-indigo-600 underline">
              Switch account
            </button>
          </div>
        )}
        {!quickAdmin && (
          <div className="mt-2 text-center text-[11px] text-slate-400">
            Admin? Click Switch account and sign in with your Admin Google account.
          </div>
        )}
      </Card>
    </Shell>
  );
}
