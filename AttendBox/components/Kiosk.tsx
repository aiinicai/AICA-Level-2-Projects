import React, { useState } from 'react';
import { isLate, nextType, todaysPunches } from '../services/attendance';
import { db } from '../services/db';
import { deviceLabel, hashPin, timeStr, todayStr, uid } from '../services/utils';
import type { Employee, Punch, Shift, Site } from '../types';
import Camera from './Camera';
import { Alert, Btn, Card, Field, Header, inputCls, Msg } from './ui';

// Shared device at the office gate / reception (phone, tablet or laptop with webcam).
// Fixed at one site, so no GPS check: employee enters code + PIN and takes a selfie.
export default function Kiosk({
  site,
  employees,
  shifts,
  onExit,
}: {
  site: Site;
  employees: Employee[];
  shifts: Shift[];
  onExit: () => void;
}) {
  const [code, setCode] = useState('');
  const [pin, setPin] = useState('');
  const [emp, setEmp] = useState<Employee | null>(null);
  const [msg, setMsg] = useState<Msg>(null);
  const [exiting, setExiting] = useState(false);

  const reset = () => {
    setCode('');
    setPin('');
    setEmp(null);
  };

  const check = async () => {
    setMsg(null);
    const e = employees.find((x) => x.code === code.trim().toUpperCase() && x.active);
    if (!e || e.pinHash !== (await hashPin(code, pin))) return setMsg({ kind: 'error', text: 'Wrong code or PIN.' });
    if (!e.siteIds.includes(site.id)) return setMsg({ kind: 'error', text: `${e.name} is not assigned to ${site.name}.` });
    setEmp(e);
  };

  const onSelfie = async (selfie: string) => {
    const e = emp!;
    try {
      const today = await todaysPunches(e.id, true);
      const ownerUid = await db.findBoundUidForEmployee(e.id);
      const type = nextType(today);
      const now = new Date();
      const p: Punch = {
        id: uid(),
        empId: e.id,
        empName: e.name,
        ownerUid,
        type,
        ts: now.toISOString(),
        date: todayStr(now),
        mode: 'KIOSK',
        siteId: site.id,
        siteName: site.name,
        selfie,
        late: type === 'IN' && today.length === 0 ? isLate(e, shifts, now) : undefined,
        device: 'Kiosk · ' + deviceLabel(),
      };
      await db.savePunch(p);
      setMsg({ kind: 'success', text: `${e.name}: punched ${type} at ${timeStr(p.ts)}${p.late ? ' (Late)' : ''}` });
    } catch (err: any) {
      setMsg({ kind: 'error', text: err.message });
    }
    reset();
    setTimeout(() => setMsg(null), 5000);
  };

  const exit = async () => {
    const a = employees.find((x) => x.code === code.trim().toUpperCase() && x.role === 'admin' && x.active);
    if (!a || a.pinHash !== (await hashPin(code, pin))) return setMsg({ kind: 'error', text: 'Admin code / PIN required to exit.' });
    onExit();
  };

  return (
    <div className="min-h-screen">
      <Header title={`Kiosk · ${site.name}`} sub="Enter your code and PIN to punch" />
      <div className="max-w-sm mx-auto p-4">
        <Card>
          <div className="text-center text-3xl font-bold mb-4">
            {new Date().toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })}
          </div>
          <Field label={exiting ? 'Admin code' : 'Employee code'}>
            <input className={inputCls} value={code} onChange={(e) => setCode(e.target.value)} autoCapitalize="characters" />
          </Field>
          <Field label="PIN">
            <input className={inputCls} type="password" inputMode="numeric" value={pin} onChange={(e) => setPin(e.target.value)} />
          </Field>
          <Alert msg={msg} />
          {exiting ? (
            <div className="flex gap-2">
              <Btn kind="ghost" className="flex-1" onClick={() => setExiting(false)}>
                Back
              </Btn>
              <Btn kind="danger" className="flex-1" onClick={exit}>
                Exit kiosk
              </Btn>
            </div>
          ) : (
            <Btn className="w-full" onClick={check}>
              Continue to selfie
            </Btn>
          )}
        </Card>
        {!exiting && (
          <button className="block mx-auto mt-6 text-xs text-slate-400" onClick={() => { reset(); setExiting(true); }}>
            Admin: exit kiosk mode
          </button>
        )}
      </div>
      {emp && <Camera onCapture={onSelfie} onCancel={reset} />}
    </div>
  );
}
