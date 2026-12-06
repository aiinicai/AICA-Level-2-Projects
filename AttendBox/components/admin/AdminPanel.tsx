import React, { useState } from 'react';
import { APP_NAME } from '../../config';
import { CLOUD } from '../../services/db';
import type { Employee, Shift, Site } from '../../types';
import EmployeeHome from '../EmployeeHome';
import { Btn, Card, Field, Header, inputCls } from '../ui';
import { EmployeesView, ShiftsView, SitesView } from './Masters';
import ReportView from './ReportView';
import RequestsView from './RequestsView';
import TodayView from './TodayView';

const TABS = ['Today', 'Report', 'Requests', 'Employees', 'Sites', 'Shifts', 'Kiosk', 'My attendance'] as const;
type Tab = (typeof TABS)[number];

interface Props {
  me: Employee;
  employees: Employee[];
  sites: Site[];
  shifts: Shift[];
  reload: () => Promise<void>;
  onLogout: () => void;
  onStartKiosk: (siteId: string) => void;
}

export default function AdminPanel({ me, employees, sites, shifts, reload, onLogout, onStartKiosk }: Props) {
  const [tab, setTab] = useState<Tab>(sites.length ? 'Today' : 'Sites');
  const [kioskSite, setKioskSite] = useState(sites[0]?.id || '');
  const selectedKioskSite = kioskSite || sites[0]?.id || '';

  return (
    <div className="min-h-screen">
      <Header title={`${APP_NAME} · Admin`} sub={`${me.name} (${me.code})${CLOUD ? '' : ' · DEMO MODE'}`} onLogout={onLogout} />
      <nav className="bg-white border-b overflow-x-auto">
        <div className="flex max-w-6xl mx-auto">
          {TABS.map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`px-4 py-3 text-sm whitespace-nowrap border-b-2 ${
                tab === t ? 'border-indigo-600 text-indigo-700 font-semibold' : 'border-transparent text-slate-600'
              }`}
            >
              {t}
            </button>
          ))}
        </div>
      </nav>

      <main className="max-w-6xl mx-auto p-4">
        {!sites.length && tab !== 'Sites' && (
          <Card className="mb-4 bg-amber-50 border-amber-200 text-sm">Start here: add your office / site in the Sites tab.</Card>
        )}
        {tab === 'Today' && <TodayView employees={employees} />}
        {tab === 'Report' && <ReportView employees={employees} />}
        {tab === 'Requests' && <RequestsView me={me} employees={employees} shifts={shifts} />}
        {tab === 'Employees' && <EmployeesView me={me} employees={employees} sites={sites} shifts={shifts} reload={reload} />}
        {tab === 'Sites' && <SitesView sites={sites} reload={reload} />}
        {tab === 'Shifts' && <ShiftsView shifts={shifts} employees={employees} reload={reload} />}
        {tab === 'Kiosk' && (
          <Card className="max-w-md">
            <h3 className="font-semibold mb-2">Kiosk mode</h3>
            <p className="text-sm text-slate-500 mb-3">
              Turns THIS device (office phone, tablet or laptop with webcam) into a shared punching point for one site. Staff enter code + PIN
              and take a selfie. An admin PIN is needed to exit.
            </p>
            <Field label="Site">
              <select className={inputCls} value={selectedKioskSite} onChange={(e) => setKioskSite(e.target.value)}>
                {sites.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
            </Field>
            <Btn disabled={!selectedKioskSite} onClick={() => onStartKiosk(selectedKioskSite)}>
              Start kiosk on this device
            </Btn>
          </Card>
        )}
        {tab === 'My attendance' && <EmployeeHome me={me} sites={sites} shifts={shifts} embedded />}
      </main>
    </div>
  );
}
