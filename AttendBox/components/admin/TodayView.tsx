import React, { useEffect, useState } from 'react';
import { db } from '../../services/db';
import { timeStr, todayStr } from '../../services/utils';
import type { Employee, Punch } from '../../types';
import { Badge, Btn, Card } from '../ui';

export default function TodayView({ employees }: { employees: Employee[] }) {
  const [date, setDate] = useState(todayStr());
  const [punches, setPunches] = useState<Punch[]>([]);
  const [photo, setPhoto] = useState<string | null>(null);

  const load = async () => setPunches((await db.punches(date, date, { isAdmin: true })).sort((a, b) => b.ts.localeCompare(a.ts)));
  useEffect(() => {
    load();
  }, [date]);

  const active = employees.filter((e) => e.active);
  const inIds = new Set(punches.filter((p) => p.type === 'IN').map((p) => p.empId));
  const absent = active.filter((e) => !inIds.has(e.id));
  const late = new Set(punches.filter((p) => p.late).map((p) => p.empId));

  // Device clock vs server clock differs by > 5 min -> possible time tampering
  const clockGap = (p: Punch) => (p.serverTs ? Math.abs(new Date(p.serverTs).getTime() - new Date(p.ts).getTime()) / 60000 : 0);

  return (
    <>
      <div className="flex gap-2 items-center mb-4">
        <input type="date" className="border rounded-lg px-3 py-2" value={date} onChange={(e) => setDate(e.target.value)} />
        <Btn kind="ghost" onClick={load}>
          Refresh
        </Btn>
      </div>

      <div className="grid grid-cols-3 gap-3 mb-4">
        <Card className="text-center">
          <div className="text-2xl font-bold text-emerald-600">{inIds.size}</div>
          <div className="text-xs text-slate-500">Present</div>
        </Card>
        <Card className="text-center">
          <div className="text-2xl font-bold text-amber-600">{late.size}</div>
          <div className="text-xs text-slate-500">Late</div>
        </Card>
        <Card className="text-center">
          <div className="text-2xl font-bold text-rose-600">{absent.length}</div>
          <div className="text-xs text-slate-500">Not punched</div>
        </Card>
      </div>

      {absent.length > 0 && (
        <Card className="mb-4">
          <h3 className="font-semibold mb-2">Not punched in</h3>
          <div className="flex flex-wrap gap-2">
            {absent.map((e) => (
              <Badge key={e.id} color="red">
                {e.name} ({e.code})
              </Badge>
            ))}
          </div>
        </Card>
      )}

      <Card>
        <h3 className="font-semibold mb-2">Punches</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-slate-500 border-b">
                <th className="py-2">Selfie</th>
                <th>Employee</th>
                <th>Type</th>
                <th>Time</th>
                <th>Mode</th>
                <th>Site</th>
                <th>Check</th>
                <th>Device</th>
                <th>Flags</th>
              </tr>
            </thead>
            <tbody>
              {punches.map((p) => (
                <tr key={p.id} className="border-b last:border-0">
                  <td className="py-1">
                    {p.selfie ? (
                      <img src={p.selfie} onClick={() => setPhoto(p.selfie!)} className="w-10 h-10 rounded object-cover cursor-pointer" />
                    ) : (
                      '-'
                    )}
                  </td>
                  <td>{p.empName}</td>
                  <td>
                    <Badge color={p.type === 'IN' ? 'green' : 'slate'}>{p.type}</Badge>
                  </td>
                  <td>{timeStr(p.ts)}</td>
                  <td>{p.mode}</td>
                  <td>{p.siteName}</td>
                  <td className="text-xs">
                    {p.distanceM !== undefined && (
                      <a className="text-indigo-600 underline" target="_blank" href={`https://maps.google.com/?q=${p.lat},${p.lng}`}>
                        {p.distanceM} m (±{p.accuracyM})
                      </a>
                    )}
                    {p.ip && <span>IP {p.ip}</span>}
                    {p.note && <span title={p.note}>📝 {p.note.slice(0, 25)}</span>}
                  </td>
                  <td className="text-xs">{p.device}</td>
                  <td className="space-x-1">
                    {p.late && <Badge color="amber">Late</Badge>}
                    {p.mode === 'REGULARISED' && <Badge color="blue">Manual</Badge>}
                    {clockGap(p) > 5 && <Badge color="red">Clock gap {Math.round(clockGap(p))}m</Badge>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {punches.length === 0 && <p className="text-sm text-slate-500 py-2">No punches for this date.</p>}
        </div>
      </Card>

      {photo && (
        <div className="fixed inset-0 bg-black/80 z-50 flex items-center justify-center" onClick={() => setPhoto(null)}>
          <img src={photo} className="max-w-[90vw] max-h-[80vh] rounded-xl" />
        </div>
      )}
    </>
  );
}
