import React, { useEffect, useState } from 'react';
import { VERIFY_VALID_SECONDS } from '../config';
import { useGpsValidation } from '../hooks/useGpsValidation';
import { isLate, nextType, summarise, todaysPunches, verifyWifi } from '../services/attendance';
import { db } from '../services/db';
import { dateStr, deviceLabel, lastDayOfMonth, monthStr, timeStr, todayStr, uid } from '../services/utils';
import type { Employee, Punch, PunchType, RegRequest, Shift, Site, VerifyResult } from '../types';
import Camera from './Camera';
import { Alert, Badge, Btn, Card, Field, Header, inputCls, Msg } from './ui';

interface Props {
  me: Employee;
  sites: Site[];
  shifts: Shift[];
  embedded?: boolean; // shown inside admin panel
  onLogout?: () => void;
}

export default function EmployeeHome({ me, sites, shifts, embedded, onLogout }: Props) {
  const [tab, setTab] = useState<'punch' | 'month' | 'request'>('punch');
  const [mode, setMode] = useState<'GPS' | 'WIFI'>(me.allowGps ? 'GPS' : 'WIFI');
  const [today, setToday] = useState<Punch[]>([]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<Msg>(null);
  const [pending, setPending] = useState<(VerifyResult & { type: PunchType }) | null>(null);
  const [clock, setClock] = useState(new Date());

  const gpsActive = tab === 'punch' && mode === 'GPS' && me.allowGps;
  const gps = useGpsValidation(me, sites, gpsActive);

  const shift = shifts.find((s) => s.id === me.shiftId);
  const load = async () => setToday(await todaysPunches(me.id));

  useEffect(() => {
    load().catch((e) => setMsg({ kind: 'error', text: e.message }));
    const t = setInterval(() => setClock(new Date()), 30000);
    return () => clearInterval(t);
  }, [me.id]);

  const next = nextType(today);

  // Step 1: check location / network BEFORE opening camera
  const startPunch = async () => {
    setMsg(null);
    setBusy(true);
    try {
      const v = mode === 'GPS' ? await gps.refresh() : await verifyWifi(me, sites);
      setPending({ ...v, type: next });
    } catch (e: any) {
      setMsg({ kind: 'error', text: e.message });
    } finally {
      setBusy(false);
    }
  };

  // Step 2: selfie taken -> save punch
  const onSelfie = async (selfie: string) => {
    const v = pending!;
    setPending(null);
    if (Date.now() - v.verifiedAt > VERIFY_VALID_SECONDS * 1000) {
      return setMsg({ kind: 'error', text: 'Took too long after the location check. Please punch again.' });
    }
    setBusy(true);
    try {
      const now = new Date();
      const p: Punch = {
        id: uid(),
        empId: me.id,
        empName: me.name,
        type: v.type,
        ts: now.toISOString(),
        date: todayStr(now),
        mode,
        siteId: v.site.id,
        siteName: v.site.name,
        lat: v.lat,
        lng: v.lng,
        accuracyM: v.accuracyM,
        distanceM: v.distanceM,
        ip: v.ip,
        selfie,
        late: v.type === 'IN' && today.length === 0 ? isLate(me, shifts, now) : undefined,
        device: deviceLabel(),
      };
      await db.savePunch(p);
      setMsg({ kind: 'success', text: `Punched ${p.type} at ${timeStr(p.ts)} — ${p.siteName}${p.late ? ' (Late)' : ''}` });
      await load();
    } catch (e: any) {
      setMsg({ kind: 'error', text: e.message });
    } finally {
      setBusy(false);
    }
  };

  const gpsBlocked = mode === 'GPS' && !gps.isWithinRadius;

  const content = (
    <div className="max-w-md mx-auto p-4">
      <div className="flex gap-2 mb-4">
        {(['punch', 'month', 'request'] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`flex-1 py-2 rounded-lg text-sm font-medium ${tab === t ? 'bg-indigo-600 text-white' : 'bg-white border'}`}
          >
            {t === 'punch' ? 'Punch' : t === 'month' ? 'My month' : 'Correction'}
          </button>
        ))}
      </div>

      {tab === 'punch' && (
        <>
          <Card className="text-center">
            <div className="text-4xl font-bold">{clock.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })}</div>
            <div className="text-sm text-slate-500">
              {clock.toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'short', year: 'numeric' })}
            </div>
            {shift && (
              <div className="text-xs text-slate-500 mt-1">
                Shift {shift.name}: {shift.start} – {shift.end} (grace {shift.graceMin} min)
              </div>
            )}

            <div className="flex gap-2 justify-center mt-4">
              {me.allowGps && (
                <button
                  onClick={() => setMode('GPS')}
                  className={`px-3 py-2 rounded-lg text-sm border ${mode === 'GPS' ? 'bg-indigo-50 border-indigo-500 text-indigo-700' : ''}`}
                >
                  📍 GPS location
                </button>
              )}
              {me.allowWifi && (
                <button
                  onClick={() => setMode('WIFI')}
                  className={`px-3 py-2 rounded-lg text-sm border ${mode === 'WIFI' ? 'bg-indigo-50 border-indigo-500 text-indigo-700' : ''}`}
                >
                  📶 Office Wi-Fi
                </button>
              )}
            </div>
            {!me.allowGps && !me.allowWifi && <p className="text-sm text-rose-600 mt-3">No punch method allowed. Contact admin.</p>}

            {gpsActive && (
              <div
                className={`mt-4 rounded-lg border px-3 py-2 text-left text-xs ${
                  gps.status === 'valid'
                    ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                    : gps.status === 'checking' || gps.status === 'idle'
                      ? 'bg-sky-50 border-sky-200 text-sky-800'
                      : 'bg-rose-50 border-rose-200 text-rose-800'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold">
                    {gps.status === 'valid'
                      ? 'GPS verified — inside site radius'
                      : gps.status === 'checking' || gps.status === 'idle'
                        ? 'Checking GPS location…'
                        : 'GPS check failed'}
                  </span>
                  <button
                    type="button"
                    onClick={() => gps.refresh().catch(() => undefined)}
                    disabled={gps.status === 'checking'}
                    className="underline font-medium disabled:opacity-50"
                  >
                    Re-check
                  </button>
                </div>
                {gps.message && <div className="mt-1">{gps.message}</div>}
                {gps.coords && (
                  <div className="mt-1 opacity-80">
                    Coords: {gps.coords.lat.toFixed(5)}, {gps.coords.lng.toFixed(5)} · Accuracy ±{gps.coords.accuracyM} m
                    {gps.site && gps.distanceM !== null && ` · ${gps.distanceM} m from ${gps.site.name}`}
                  </div>
                )}
              </div>
            )}

            <button
              onClick={startPunch}
              disabled={busy || (!me.allowGps && !me.allowWifi) || gpsBlocked}
              className={`mt-5 w-40 h-40 rounded-full text-white text-xl font-bold shadow-lg disabled:opacity-50 disabled:cursor-not-allowed ${
                next === 'IN' ? 'bg-emerald-600 hover:bg-emerald-700' : 'bg-rose-600 hover:bg-rose-700'
              }`}
            >
              {busy ? 'Checking…' : `Punch ${next}`}
            </button>
            <Alert msg={msg} />
          </Card>

          <Card className="mt-4">
            <h3 className="font-semibold mb-2">Today</h3>
            {today.length === 0 && <p className="text-sm text-slate-500">No punch yet.</p>}
            {today.map((p) => (
              <div key={p.id} className="flex items-center gap-3 py-2 border-b last:border-0">
                {p.selfie && <img src={p.selfie} className="w-10 h-10 rounded-full object-cover" />}
                <div className="flex-1 text-sm">
                  <b>{p.type}</b> {timeStr(p.ts)} · {p.siteName}
                  <div className="text-xs text-slate-500">
                    {p.mode}
                    {p.distanceM !== undefined && ` · ${p.distanceM} m`}
                  </div>
                </div>
                {p.late && <Badge color="amber">Late</Badge>}
              </div>
            ))}
          </Card>
        </>
      )}

      {tab === 'month' && <MyMonth me={me} />}
      {tab === 'request' && <MyRequests me={me} />}

      {pending && <Camera onCapture={onSelfie} onCancel={() => setPending(null)} />}
    </div>
  );

  if (embedded) return content;
  return (
    <div className="min-h-screen">
      <Header title={`Hi, ${me.name}`} sub={me.code} onLogout={onLogout} />
      {content}
    </div>
  );
}

function MyMonth({ me }: { me: Employee }) {
  const [month, setMonth] = useState(monthStr());
  const [rows, setRows] = useState<ReturnType<typeof summarise>>([]);

  useEffect(() => {
    db.punches(`${month}-01`, lastDayOfMonth(month)).then((ps) => setRows(summarise(ps.filter((p) => p.empId === me.id))));
  }, [month, me.id]);

  const totalHrs = rows.reduce((s, r) => s + r.hours, 0);
  return (
    <Card>
      <input type="month" className={inputCls} value={month} onChange={(e) => setMonth(e.target.value)} />
      <div className="flex gap-2 my-3 text-sm">
        <Badge color="green">Present {rows.length}</Badge>
        <Badge color="amber">Late {rows.filter((r) => r.late).length}</Badge>
        <Badge color="blue">Hours {totalHrs.toFixed(1)}</Badge>
      </div>
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-slate-500">
            <th>Date</th>
            <th>In</th>
            <th>Out</th>
            <th>Hrs</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.date} className="border-t">
              <td className="py-1">{dateStr(r.date)}</td>
              <td className={r.late ? 'text-amber-700' : ''}>{timeStr(r.firstIn)}</td>
              <td>{r.missingOut ? <span className="text-rose-600">missing</span> : timeStr(r.lastOut)}</td>
              <td>{r.hours.toFixed(1)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length === 0 && <p className="text-sm text-slate-500">No attendance this month.</p>}
    </Card>
  );
}

// Attendance regularisation (forgot to punch / wrong punch)
function MyRequests({ me }: { me: Employee }) {
  const [list, setList] = useState<RegRequest[]>([]);
  const [date, setDate] = useState(todayStr());
  const [type, setType] = useState<PunchType>('IN');
  const [time, setTime] = useState('09:30');
  const [reason, setReason] = useState('');
  const [msg, setMsg] = useState<Msg>(null);

  const load = async () =>
    setList((await db.listMyRequests()).filter((r) => r.empId === me.id).sort((a, b) => b.createdAt.localeCompare(a.createdAt)));
  useEffect(() => {
    load();
  }, []);

  const submit = async () => {
    if (reason.trim().length < 5) return setMsg({ kind: 'error', text: 'Please write a proper reason.' });
    if (date > todayStr()) return setMsg({ kind: 'error', text: 'Future dates are not allowed.' });
    const r: RegRequest = {
      id: uid(),
      empId: me.id,
      empName: me.name,
      date,
      type,
      time,
      reason: reason.trim(),
      status: 'PENDING',
      createdAt: new Date().toISOString(),
    };
    await db.createRequest(r);
    setReason('');
    setMsg({ kind: 'success', text: 'Request sent to admin.' });
    load();
  };

  return (
    <>
      <Card>
        <h3 className="font-semibold mb-3">Request attendance correction</h3>
        <Field label="Date">
          <input type="date" className={inputCls} value={date} max={todayStr()} onChange={(e) => setDate(e.target.value)} />
        </Field>
        <div className="grid grid-cols-2 gap-2">
          <Field label="Punch">
            <select className={inputCls} value={type} onChange={(e) => setType(e.target.value as PunchType)}>
              <option>IN</option>
              <option>OUT</option>
            </select>
          </Field>
          <Field label="Actual time">
            <input type="time" className={inputCls} value={time} onChange={(e) => setTime(e.target.value)} />
          </Field>
        </div>
        <Field label="Reason">
          <textarea className={inputCls} rows={2} value={reason} onChange={(e) => setReason(e.target.value)} />
        </Field>
        <Alert msg={msg} />
        <Btn className="w-full" onClick={submit}>
          Submit request
        </Btn>
      </Card>
      <Card className="mt-4">
        <h3 className="font-semibold mb-2">My requests</h3>
        {list.length === 0 && <p className="text-sm text-slate-500">None.</p>}
        {list.map((r) => (
          <div key={r.id} className="text-sm py-2 border-b last:border-0 flex justify-between gap-2">
            <div>
              {dateStr(r.date)} · {r.type} {r.time}
              <div className="text-xs text-slate-500">{r.reason}</div>
            </div>
            <Badge color={r.status === 'APPROVED' ? 'green' : r.status === 'REJECTED' ? 'red' : 'amber'}>{r.status}</Badge>
          </div>
        ))}
      </Card>
    </>
  );
}
