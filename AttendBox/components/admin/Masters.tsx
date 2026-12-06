import React, { useState } from 'react';
import { DEFAULT_GPS_RADIUS_M } from '../../config';
import { db } from '../../services/db';
import { getPosition, getPublicIp, hashPin, uid } from '../../services/utils';
import type { Employee, Role, Shift, Site } from '../../types';
import { Alert, Badge, Btn, Card, Field, inputCls, Msg } from '../ui';

// ======================= EMPLOYEES =======================
const blankEmp = (shiftId: string): Employee => ({
  id: '',
  code: '',
  name: '',
  phone: '',
  pinHash: '',
  role: 'employee',
  siteIds: [],
  shiftId,
  allowGps: true,
  allowWifi: false,
  active: true,
});

export function EmployeesView({
  me,
  employees,
  sites,
  shifts,
  reload,
}: {
  me: Employee;
  employees: Employee[];
  sites: Site[];
  shifts: Shift[];
  reload: () => Promise<void>;
}) {
  const [form, setForm] = useState<Employee | null>(null);
  const [pin, setPin] = useState('');
  const [msg, setMsg] = useState<Msg>(null);
  const [syncMsg, setSyncMsg] = useState<Msg>(null);
  const [syncing, setSyncing] = useState(false);
  const [legacy, setLegacy] = useState(() => db.getLegacyDemoSummary());

  const edit = (e: Employee) => {
    setForm({ ...e });
    setPin('');
    setMsg(null);
  };

  const syncLogins = async () => {
    setSyncing(true);
    setSyncMsg(null);
    try {
      const count = await db.syncAllLoginLookups(employees);
      setSyncMsg({ kind: 'success', text: `Synced ${count} employee login(s) to Cloud.` });
    } catch (err: any) {
      setSyncMsg({ kind: 'error', text: err?.message || 'Could not sync logins.' });
    } finally {
      setSyncing(false);
    }
  };

  const importDemo = async () => {
    setSyncing(true);
    setSyncMsg(null);
    try {
      const res = await db.importLegacyDemoData(employees.map((e) => e.code));
      setLegacy({ employees: 0, sites: 0, shifts: 0 });
      await reload();
      setSyncMsg({ kind: 'success', text: `Imported ${res.employees} employee(s), ${res.sites} site(s), ${res.shifts} shift(s) to Cloud.` });
    } catch (err: any) {
      setSyncMsg({ kind: 'error', text: err?.message || 'Could not import previous data.' });
    } finally {
      setSyncing(false);
    }
  };

  const save = async () => {
    if (!form) return;
    const code = form.code.trim().toUpperCase();
    const cleanPin = pin.trim();
    if (!code || !form.name.trim()) return setMsg({ kind: 'error', text: 'Code and name are required.' });
    if (employees.some((e) => e.code === code && e.id !== form.id)) return setMsg({ kind: 'error', text: 'This code is already used.' });
    const old = employees.find((e) => e.id === form.id);
    const codeChanged = old && old.code !== code;
    if ((!old || codeChanged) && !cleanPin) return setMsg({ kind: 'error', text: 'Set a PIN (required for new employee or changed code).' });
    if (cleanPin && !/^\d{4,6}$/.test(cleanPin)) return setMsg({ kind: 'error', text: 'PIN must be 4 to 6 digits.' });
    if (form.id === me.id && (form.role !== 'admin' || !form.active))
      return setMsg({ kind: 'error', text: 'You cannot remove your own admin access.' });
    if (form.active && !form.siteIds.length) return setMsg({ kind: 'error', text: 'Assign at least one site.' });

    try {
      const rec: Employee = {
        ...form,
        id: form.id || uid(),
        code,
        name: form.name.trim(),
        pinHash: cleanPin ? await hashPin(code, cleanPin) : form.pinHash,
      };
      await db.saveEmployee(rec, old?.pinHash);
      setForm(null);
      await reload();
    } catch (err: any) {
      setMsg({ kind: 'error', text: err?.message || 'Could not save employee.' });
    }
  };

  const toggleSite = (id: string) =>
    form && setForm({ ...form, siteIds: form.siteIds.includes(id) ? form.siteIds.filter((s) => s !== id) : [...form.siteIds, id] });

  return (
    <>
      {(legacy.employees > 0 || legacy.sites > 0) && (
        <Card className="mb-4 bg-amber-50 border-amber-200 flex flex-wrap items-center justify-between gap-3">
          <div className="text-xs text-amber-900">
            <b>Previous Demo Mode data found in this browser:</b> {legacy.employees} employee(s), {legacy.sites} site(s), {legacy.shifts} shift(s).
          </div>
          <Btn onClick={importDemo} disabled={syncing}>
            {syncing ? 'Importing…' : 'Import to Cloud'}
          </Btn>
        </Card>
      )}
      <Alert msg={syncMsg} />
      {!form && (
        <div className="flex flex-wrap gap-2 mb-4">
          <Btn onClick={() => edit(blankEmp(shifts[0]?.id || ''))}>+ Add employee</Btn>
          <Btn kind="ghost" onClick={syncLogins} disabled={syncing || !employees.length}>
            {syncing ? 'Syncing…' : 'Re-sync cloud logins'}
          </Btn>
        </div>
      )}

      {form && (
        <Card className="mb-4">
          <h3 className="font-semibold mb-3">{form.id ? 'Edit employee' : 'New employee'}</h3>
          <div className="grid sm:grid-cols-2 gap-x-4">
            <Field label="Employee code (login ID)">
              <input className={inputCls} value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} />
            </Field>
            <Field label="Name">
              <input className={inputCls} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            </Field>
            <Field label="Mobile">
              <input className={inputCls} value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
            </Field>
            <Field label={form.id ? 'New PIN (leave blank to keep)' : 'PIN (4-6 digits)'}>
              <input className={inputCls} inputMode="numeric" value={pin} onChange={(e) => setPin(e.target.value)} />
            </Field>
            <Field label="Role">
              <select className={inputCls} value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Role })}>
                <option value="employee">Employee</option>
                <option value="admin">Admin</option>
              </select>
            </Field>
            <Field label="Shift">
              <select className={inputCls} value={form.shiftId} onChange={(e) => setForm({ ...form, shiftId: e.target.value })}>
                {shifts.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} ({s.start}-{s.end})
                  </option>
                ))}
              </select>
            </Field>
          </div>

          <div className="mb-3">
            <span className="block text-sm text-slate-600 mb-1">Allowed sites</span>
            {sites.length === 0 && <p className="text-sm text-rose-600">Create a site first (Sites tab).</p>}
            <div className="flex flex-wrap gap-3">
              {sites.map((s) => (
                <label key={s.id} className="flex items-center gap-1 text-sm">
                  <input type="checkbox" checked={form.siteIds.includes(s.id)} onChange={() => toggleSite(s.id)} /> {s.name}
                </label>
              ))}
            </div>
          </div>

          <div className="flex flex-wrap gap-4 mb-3 text-sm">
            <label className="flex items-center gap-1">
              <input type="checkbox" checked={form.allowGps} onChange={(e) => setForm({ ...form, allowGps: e.target.checked })} /> Punch by
              GPS (phone)
            </label>
            <label className="flex items-center gap-1">
              <input type="checkbox" checked={form.allowWifi} onChange={(e) => setForm({ ...form, allowWifi: e.target.checked })} /> Punch by
              office Wi-Fi (phone / laptop)
            </label>
            <label className="flex items-center gap-1">
              <input type="checkbox" checked={form.active} onChange={(e) => setForm({ ...form, active: e.target.checked })} /> Active
            </label>
          </div>

          <Alert msg={msg} />
          <div className="flex gap-2">
            <Btn onClick={save}>Save</Btn>
            <Btn kind="ghost" onClick={() => setForm(null)}>
              Cancel
            </Btn>
          </div>
        </Card>
      )}

      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-slate-500 border-b">
              <th className="py-2">Code</th>
              <th>Name</th>
              <th>Role</th>
              <th>Sites</th>
              <th>Methods</th>
              <th>Status</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {employees
              .slice()
              .sort((a, b) => a.code.localeCompare(b.code))
              .map((e) => (
                <tr key={e.id} className="border-b last:border-0">
                  <td className="py-2">{e.code}</td>
                  <td>{e.name}</td>
                  <td>{e.role}</td>
                  <td className="text-xs">{sites.filter((s) => e.siteIds.includes(s.id)).map((s) => s.name).join(', ') || '-'}</td>
                  <td className="text-xs">{[e.allowGps && 'GPS', e.allowWifi && 'Wi-Fi'].filter(Boolean).join(', ') || '-'}</td>
                  <td>{e.active ? <Badge color="green">Active</Badge> : <Badge color="red">Inactive</Badge>}</td>
                  <td>
                    <button className="text-indigo-600 underline" onClick={() => edit(e)}>
                      Edit
                    </button>
                  </td>
                </tr>
              ))}
          </tbody>
        </table>
      </Card>
    </>
  );
}

// ======================= SITES =======================
const blankSite = (): Site => ({ id: '', name: '', lat: 0, lng: 0, radiusM: DEFAULT_GPS_RADIUS_M, officeIps: [] });

export function SitesView({ sites, reload }: { sites: Site[]; reload: () => Promise<void> }) {
  const [form, setForm] = useState<Site | null>(null);
  const [ips, setIps] = useState('');
  const [msg, setMsg] = useState<Msg>(null);

  const edit = (s: Site) => {
    setForm({ ...s, radiusM: Math.max(s.radiusM || 0, DEFAULT_GPS_RADIUS_M) });
    setIps(s.officeIps.join(', '));
    setMsg(null);
  };

  const hereLocation = async () => {
    try {
      const p = await getPosition();
      setForm((f) => f && { ...f, lat: +p.coords.latitude.toFixed(6), lng: +p.coords.longitude.toFixed(6) });
      setMsg({ kind: 'info', text: `Location captured (accuracy ±${Math.round(p.coords.accuracy)} m).` });
    } catch (e: any) {
      setMsg({ kind: 'error', text: e.message });
    }
  };

  const hereIp = async () => {
    try {
      const ip = await getPublicIp();
      const list = ips.split(',').map((x) => x.trim()).filter(Boolean);
      if (!list.includes(ip)) list.push(ip);
      setIps(list.join(', '));
      setMsg({ kind: 'info', text: `Added ${ip}. Do this only while connected to the OFFICE Wi-Fi.` });
    } catch (e: any) {
      setMsg({ kind: 'error', text: e.message });
    }
  };

  const save = async () => {
    if (!form || !form.name.trim()) return setMsg({ kind: 'error', text: 'Site name is required.' });
    const officeIps = ips.split(',').map((x) => x.trim()).filter(Boolean);
    if (!form.lat && !form.lng && !officeIps.length)
      return setMsg({ kind: 'error', text: 'Set the GPS location or at least one office network IP.' });
    if (form.radiusM < 20) return setMsg({ kind: 'error', text: 'Radius should be at least 20 m.' });
    try {
      await db.saveSite({ ...form, id: form.id || uid(), name: form.name.trim(), officeIps });
      setForm(null);
      await reload();
    } catch (err: any) {
      setMsg({ kind: 'error', text: err?.message || 'Could not save site.' });
    }
  };

  const remove = async (s: Site) => {
    if (!confirm(`Delete site ${s.name}? Employees assigned to it will not be able to punch there.`)) return;
    try {
      await db.remove('sites', s.id);
      await reload();
    } catch (err: any) {
      setMsg({ kind: 'error', text: err?.message || 'Could not delete site.' });
    }
  };

  return (
    <>
      {!form && (
        <Btn className="mb-4" onClick={() => edit(blankSite())}>
          + Add site / office
        </Btn>
      )}
      {form && (
        <Card className="mb-4">
          <h3 className="font-semibold mb-3">{form.id ? 'Edit site' : 'New site'}</h3>
          <Field label="Site name">
            <input className={inputCls} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </Field>
          <div className="grid grid-cols-3 gap-2">
            <Field label="Latitude">
              <input className={inputCls} type="number" value={form.lat} onChange={(e) => setForm({ ...form, lat: +e.target.value })} />
            </Field>
            <Field label="Longitude">
              <input className={inputCls} type="number" value={form.lng} onChange={(e) => setForm({ ...form, lng: +e.target.value })} />
            </Field>
            <Field label="Radius (m)">
              <input className={inputCls} type="number" value={form.radiusM} onChange={(e) => setForm({ ...form, radiusM: +e.target.value })} />
            </Field>
          </div>
          <Btn kind="ghost" className="mb-3" onClick={hereLocation}>
            📍 Use my current location
          </Btn>
          <Field label="Office Wi-Fi network IP(s), comma separated">
            <input className={inputCls} value={ips} onChange={(e) => setIps(e.target.value)} placeholder="e.g. 103.21.58.10" />
          </Field>
          <Btn kind="ghost" className="mb-3" onClick={hereIp}>
            📶 Add this network's IP
          </Btn>
          <Alert msg={msg} />
          <div className="flex gap-2">
            <Btn onClick={save}>Save</Btn>
            <Btn kind="ghost" onClick={() => setForm(null)}>
              Cancel
            </Btn>
          </div>
        </Card>
      )}
      <div className="grid sm:grid-cols-2 gap-3">
        {sites.map((s) => (
          <Card key={s.id}>
            <div className="font-semibold">{s.name}</div>
            <div className="text-xs text-slate-500 mt-1">
              GPS: {s.lat}, {s.lng} · radius {Math.max(s.radiusM || 0, DEFAULT_GPS_RADIUS_M)} m
            </div>
            <div className="text-xs text-slate-500">Wi-Fi IPs: {s.officeIps.join(', ') || 'not set'}</div>
            <div className="flex gap-3 mt-2 text-sm">
              <button className="text-indigo-600 underline" onClick={() => edit(s)}>
                Edit
              </button>
              <button className="text-rose-600 underline" onClick={() => remove(s)}>
                Delete
              </button>
            </div>
          </Card>
        ))}
      </div>
    </>
  );
}

// ======================= SHIFTS =======================
export function ShiftsView({ shifts, employees, reload }: { shifts: Shift[]; employees: Employee[]; reload: () => Promise<void> }) {
  const [form, setForm] = useState<Shift | null>(null);
  const [msg, setMsg] = useState<Msg>(null);

  const save = async () => {
    if (!form || !form.name.trim()) return setMsg({ kind: 'error', text: 'Shift name is required.' });
    try {
      await db.saveShift({ ...form, id: form.id || uid(), name: form.name.trim() });
      setForm(null);
      await reload();
    } catch (err: any) {
      setMsg({ kind: 'error', text: err?.message || 'Could not save shift.' });
    }
  };

  const remove = async (s: Shift) => {
    if (employees.some((e) => e.shiftId === s.id)) return setMsg({ kind: 'error', text: 'Shift is assigned to employees. Change them first.' });
    if (!confirm(`Delete shift ${s.name}?`)) return;
    try {
      await db.remove('shifts', s.id);
      await reload();
    } catch (err: any) {
      setMsg({ kind: 'error', text: err?.message || 'Could not delete shift.' });
    }
  };

  return (
    <>
      <Alert msg={msg} />
      {!form && (
        <Btn className="mb-4" onClick={() => setForm({ id: '', name: '', start: '09:30', end: '18:30', graceMin: 15 })}>
          + Add shift
        </Btn>
      )}
      {form && (
        <Card className="mb-4">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            <Field label="Name">
              <input className={inputCls} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            </Field>
            <Field label="Start">
              <input type="time" className={inputCls} value={form.start} onChange={(e) => setForm({ ...form, start: e.target.value })} />
            </Field>
            <Field label="End">
              <input type="time" className={inputCls} value={form.end} onChange={(e) => setForm({ ...form, end: e.target.value })} />
            </Field>
            <Field label="Grace (min)">
              <input type="number" className={inputCls} value={form.graceMin} onChange={(e) => setForm({ ...form, graceMin: +e.target.value })} />
            </Field>
          </div>
          <div className="flex gap-2">
            <Btn onClick={save}>Save</Btn>
            <Btn kind="ghost" onClick={() => setForm(null)}>
              Cancel
            </Btn>
          </div>
        </Card>
      )}
      <Card>
        {shifts.map((s) => (
          <div key={s.id} className="flex justify-between items-center py-2 border-b last:border-0 text-sm">
            <div>
              <b>{s.name}</b> · {s.start} – {s.end} · grace {s.graceMin} min
            </div>
            <div className="flex gap-3">
              <button className="text-indigo-600 underline" onClick={() => setForm({ ...s })}>
                Edit
              </button>
              <button className="text-rose-600 underline" onClick={() => remove(s)}>
                Delete
              </button>
            </div>
          </div>
        ))}
      </Card>
    </>
  );
}
