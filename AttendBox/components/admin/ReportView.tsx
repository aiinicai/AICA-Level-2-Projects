import React, { useEffect, useState } from 'react';
import { DayRow, summarise } from '../../services/attendance';
import { db } from '../../services/db';
import { dateStr, downloadCsv, lastDayOfMonth, monthStr, timeStr } from '../../services/utils';
import type { Employee } from '../../types';
import { Btn, Card } from '../ui';

export default function ReportView({ employees }: { employees: Employee[] }) {
  const [month, setMonth] = useState(monthStr());
  const [rows, setRows] = useState<DayRow[]>([]);
  const [empFilter, setEmpFilter] = useState('');

  useEffect(() => {
    db.punches(`${month}-01`, lastDayOfMonth(month), { isAdmin: true }).then((ps) => setRows(summarise(ps)));
  }, [month]);

  const shown = empFilter ? rows.filter((r) => r.empId === empFilter) : rows;

  const totals = employees
    .filter((e) => e.active || rows.some((r) => r.empId === e.id))
    .map((e) => {
      const mine = rows.filter((r) => r.empId === e.id);
      return {
        e,
        present: mine.length,
        late: mine.filter((r) => r.late).length,
        missingOut: mine.filter((r) => r.missingOut).length,
        hours: mine.reduce((s, r) => s + r.hours, 0),
      };
    });

  const exportDetail = () =>
    downloadCsv(`attendance-${month}.csv`, [
      ['Date', 'Employee', 'First IN', 'Last OUT', 'Hours', 'Late', 'Missing OUT', 'Modes', 'Punches'],
      ...shown.map((r) => [
        dateStr(r.date),
        r.empName,
        timeStr(r.firstIn),
        timeStr(r.lastOut),
        r.hours.toFixed(2),
        r.late ? 'Yes' : '',
        r.missingOut ? 'Yes' : '',
        r.modes,
        r.punches,
      ]),
    ]);

  const exportSummary = () =>
    downloadCsv(`attendance-summary-${month}.csv`, [
      ['Code', 'Employee', 'Present days', 'Late days', 'Missing OUT days', 'Total hours'],
      ...totals.map((t) => [t.e.code, t.e.name, t.present, t.late, t.missingOut, t.hours.toFixed(2)]),
    ]);

  return (
    <>
      <div className="flex flex-wrap gap-2 items-center mb-4">
        <input type="month" className="border rounded-lg px-3 py-2" value={month} onChange={(e) => setMonth(e.target.value)} />
        <select className="border rounded-lg px-3 py-2" value={empFilter} onChange={(e) => setEmpFilter(e.target.value)}>
          <option value="">All employees</option>
          {employees.map((e) => (
            <option key={e.id} value={e.id}>
              {e.name}
            </option>
          ))}
        </select>
        <Btn kind="ghost" onClick={exportSummary}>
          ⬇ Summary CSV
        </Btn>
        <Btn kind="ghost" onClick={exportDetail}>
          ⬇ Daily CSV
        </Btn>
      </div>

      <Card className="mb-4 overflow-x-auto">
        <h3 className="font-semibold mb-2">Monthly summary</h3>
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-slate-500 border-b">
              <th className="py-2">Employee</th>
              <th>Present</th>
              <th>Late</th>
              <th>Missing OUT</th>
              <th>Hours</th>
            </tr>
          </thead>
          <tbody>
            {totals.map((t) => (
              <tr key={t.e.id} className="border-b last:border-0">
                <td className="py-1">
                  {t.e.name} <span className="text-slate-400">({t.e.code})</span>
                </td>
                <td>{t.present}</td>
                <td>{t.late}</td>
                <td className={t.missingOut ? 'text-rose-600' : ''}>{t.missingOut}</td>
                <td>{t.hours.toFixed(1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      <Card className="overflow-x-auto">
        <h3 className="font-semibold mb-2">Day-wise</h3>
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-slate-500 border-b">
              <th className="py-2">Date</th>
              <th>Employee</th>
              <th>In</th>
              <th>Out</th>
              <th>Hrs</th>
              <th>Mode</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((r) => (
              <tr key={r.empId + r.date} className="border-b last:border-0">
                <td className="py-1">{dateStr(r.date)}</td>
                <td>{r.empName}</td>
                <td className={r.late ? 'text-amber-700 font-medium' : ''}>{timeStr(r.firstIn)}</td>
                <td>{r.missingOut ? <span className="text-rose-600">missing</span> : timeStr(r.lastOut)}</td>
                <td>{r.hours.toFixed(1)}</td>
                <td className="text-xs">{r.modes}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {shown.length === 0 && <p className="text-sm text-slate-500 py-2">No data.</p>}
      </Card>
    </>
  );
}
