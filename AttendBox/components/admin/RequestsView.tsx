import React, { useEffect, useState } from 'react';
import { auth } from '../../firebase';
import { isLate } from '../../services/attendance';
import { db } from '../../services/db';
import { dateStr, uid } from '../../services/utils';
import type { Employee, Punch, RegRequest, Shift } from '../../types';
import { Alert, Badge, Btn, Card, Msg } from '../ui';

export default function RequestsView({ me, employees, shifts }: { me: Employee; employees: Employee[]; shifts: Shift[] }) {
  const [list, setList] = useState<RegRequest[]>([]);
  const [msg, setMsg] = useState<Msg>(null);

  const load = async () => setList((await db.list<RegRequest>('requests')).sort((a, b) => b.createdAt.localeCompare(a.createdAt)));
  useEffect(() => {
    load();
  }, []);

  const decide = async (r: RegRequest, approve: boolean) => {
    setMsg(null);
    // Maker-checker: nobody approves their own correction
    if (r.empId === me.id || (r.ownerUid && r.ownerUid === auth.currentUser?.uid)) {
      return setMsg({ kind: 'error', text: 'You cannot approve your own request. Another admin must do it.' });
    }
    try {
      await db.decideRequest(r.id, approve ? 'APPROVED' : 'REJECTED', me.name);
      if (approve) {
        const emp = employees.find((e) => e.id === r.empId);
        const when = new Date(`${r.date}T${r.time}:00`);
        const p: Punch = {
          id: uid(),
          empId: r.empId,
          empName: r.empName,
          ownerUid: r.ownerUid,
          type: r.type,
          ts: when.toISOString(),
          date: r.date,
          mode: 'REGULARISED',
          siteId: '',
          siteName: 'Manual correction',
          late: r.type === 'IN' && emp ? isLate(emp, shifts, when) : undefined,
          device: `Approved by ${me.name}`,
          note: r.reason,
        };
        await db.savePunch(p);
      }
      await load();
    } catch (err: any) {
      setMsg({ kind: 'error', text: err?.message || 'Could not update request.' });
    }
  };

  const pending = list.filter((r) => r.status === 'PENDING');
  const done = list.filter((r) => r.status !== 'PENDING');

  return (
    <>
      <Alert msg={msg} />
      <Card className="mb-4">
        <h3 className="font-semibold mb-2">Pending ({pending.length})</h3>
        {pending.length === 0 && <p className="text-sm text-slate-500">Nothing pending.</p>}
        {pending.map((r) => (
          <div key={r.id} className="py-2 border-b last:border-0 flex flex-wrap items-center gap-3 justify-between">
            <div className="text-sm">
              <b>{r.empName}</b> · {dateStr(r.date)} · {r.type} {r.time}
              <div className="text-xs text-slate-500">{r.reason}</div>
            </div>
            <div className="flex gap-2">
              <Btn kind="success" onClick={() => decide(r, true)}>
                Approve
              </Btn>
              <Btn kind="danger" onClick={() => decide(r, false)}>
                Reject
              </Btn>
            </div>
          </div>
        ))}
      </Card>
      <Card>
        <h3 className="font-semibold mb-2">History</h3>
        {done.map((r) => (
          <div key={r.id} className="text-sm py-2 border-b last:border-0 flex justify-between gap-2">
            <div>
              {r.empName} · {dateStr(r.date)} · {r.type} {r.time}
              <div className="text-xs text-slate-500">
                {r.reason} — by {r.decidedBy}
              </div>
            </div>
            <Badge color={r.status === 'APPROVED' ? 'green' : 'red'}>{r.status}</Badge>
          </div>
        ))}
      </Card>
    </>
  );
}
