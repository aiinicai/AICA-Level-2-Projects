import { Link } from 'react-router-dom';
import { BarList, MonthColumns, StatusDonut } from '../components/Charts.jsx';
import DataTable from '../components/DataTable.jsx';
import ExportButton from '../components/ExportButton.jsx';
import { Loaded, PageHeader } from '../components/Feedback.jsx';
import { AssetsIcon, ClockIcon, CurrencyIcon, RepairsIcon } from '../components/Icons.jsx';
import { useApi } from '../lib/api.js';
import { date, money, plural, shortMoney, STATUS } from '../lib/format.js';

const assetLink = {
  key: 'asset_number',
  label: 'Asset',
  render: (row) => (
    <>
      <Link className="asset-tag hover:border-orange-700 hover:text-orange-900" to={`/assets/${row.asset_id ?? row.id}`}>
        {row.asset_number}
      </Link>
      <div className="mt-0.5 text-xs text-zinc-600">{row.make} {row.model}</div>
    </>
  ),
};

const EXPORT_COLUMNS = [['Section', (row) => row[0]], ['Item', (row) => row[1]], ['Value', (row) => row[2]]];

/** The dashboard's figures as one list. */
const exportRows = (d) => [
  ['Summary', 'Assets in use or in stock', d.assets],
  ['Summary', 'Purchase value, incl. tax', d.value],
  ...Object.entries(STATUS).map(([status, label]) => ['Assets by status', label, d.by_status[status] ?? 0]),
  ...d.by_type.map((row) => ['Assets by type', row.label, row.count]),
  ...d.by_location.map((row) => ['Assets by location', row.label, row.count]),
  ...d.repair_spend.map((row) => ['Repair spend', row.month, row.cost]),
  ...d.warranties.map((w) => ['Warranty ends', `${w.asset_number} ${w.make} ${w.model}`, w.warranty_end]),
  ...d.open_repairs.map((r) => ['Open repair since', `${r.asset_number} ${r.make} ${r.model}: ${r.issue}`, r.opened_on]),
];

const STATUS_META = [
  { status: 'assigned', label: STATUS.assigned, hex: '#059669' },
  { status: 'in_stock', label: STATUS.in_stock, hex: '#475569' },
  { status: 'under_repair', label: STATUS.under_repair, hex: '#d97706' },
  { status: 'retired', label: STATUS.retired, hex: '#a1a1aa' },
  { status: 'lost', label: STATUS.lost, hex: '#e11d48' },
];

export default function Dashboard() {
  const dashboard = useApi('/dashboard');
  return (
    <>
      <PageHeader title="Dashboard" note="Live overview of active inventory, warranty expiries, and repair activity.">
        <ExportButton name="dashboard" columns={EXPORT_COLUMNS} rows={dashboard.data && exportRows(dashboard.data)} />
      </PageHeader>
      <Loaded source={dashboard}>
        {(d) => {
          const within = (days) => d.warranties.filter((w) => w.days_left <= days).length;
          const totalAll = Object.values(d.by_status).reduce((sum, n) => sum + n, 0);
          const assignedCount = d.by_status.assigned ?? 0;
          const utilization = d.assets ? Math.round((assignedCount / d.assets) * 100) : 0;
          const repairTotal = d.repair_spend.reduce((sum, r) => sum + r.cost, 0);
          const statusItems = STATUS_META.map((item) => ({ ...item, count: d.by_status[item.status] ?? 0 }));

          return (
            <div className="grid min-w-0 grid-cols-1 gap-4">
              <div className="grid min-w-0 grid-cols-1 gap-3.5 sm:grid-cols-2 xl:grid-cols-4">
                <Figure label="Active fleet" value={d.assets} sub={`${utilization}% currently assigned (${assignedCount})`}
                  to="/assets" Icon={AssetsIcon} accent="border-t-emerald-700" iconBg="bg-emerald-50 text-emerald-800" />
                <Figure label="Purchase value" value={shortMoney(d.value)} title={money(d.value)}
                  sub={`Full value: ${money(d.value)}`} Icon={CurrencyIcon} accent="border-t-zinc-900" iconBg="bg-zinc-100 text-zinc-900" />
                <Figure label="Open repairs" value={d.open_repairs.length}
                  sub={`12-month spend: ${shortMoney(repairTotal)}`} to="/repairs?state=open"
                  Icon={RepairsIcon} accent="border-t-amber-600" iconBg="bg-amber-50 text-amber-800" />
                <Figure label="Warranties ending (90d)" value={d.warranties.length}
                  sub={`${within(30)} critical within 30 days`} to="/assets?warranty_days=90&sort=warranty_end&dir=asc"
                  Icon={ClockIcon} accent="border-t-rose-700" iconBg="bg-rose-50 text-rose-800" />
              </div>

              <section className="panel overflow-hidden" aria-label="Assets by status">
                <div className="section-head">
                  <h2>Fleet status breakdown</h2>
                  <span className="text-xs font-medium text-zinc-500">{plural(totalAll, 'total asset')} recorded</span>
                </div>
                <div className="p-4">
                  <StatusDonut items={statusItems} total={totalAll} />
                </div>
              </section>

              <div className="grid min-w-0 grid-cols-1 gap-4 lg:grid-cols-2">
                <Panel title="Assets by type" subtitle="Click any category to filter">
                  <BarList rows={d.by_type} to={(row) => `/assets?type_id=${row.id}`} />
                </Panel>
                <Panel title="Assets by location" subtitle="Scroll inside to inspect all sites">
                  <BarList rows={d.by_location} to={(row) => (row.id ? `/assets?location_id=${row.id}` : null)} />
                </Panel>
              </div>

              <Panel title="Repair spend, last 12 months" subtitle="Hover or focus any month to inspect exact spend">
                <MonthColumns rows={d.repair_spend} />
              </Panel>

              <div className="grid min-w-0 grid-cols-1 items-start gap-4 xl:grid-cols-2">
                <section className="panel min-w-0 overflow-hidden">
                  <div className="section-head">
                    <h2>Warranties ending soon</h2>
                    <p className="text-xs text-zinc-600">{within(30)} in 30d · {within(60)} in 60d · {within(90)} in 90d</p>
                  </div>
                  <DataTable flush maxHeight="max-h-60" label="Warranties ending soon" rows={d.warranties} empty="No warranties end in the next 90 days." columns={[
                    assetLink,
                    {
                      key: 'warranty_end',
                      label: 'Expires',
                      right: true,
                      render: (w) => {
                        const tone = w.days_left <= 30
                          ? 'bg-rose-50 text-rose-800 border-rose-300'
                          : w.days_left <= 60
                            ? 'bg-amber-50 text-amber-800 border-amber-300'
                            : 'bg-zinc-100 text-zinc-800 border-zinc-300';
                        return (
                          <div className="flex flex-col items-end gap-1">
                            <span className="text-xs font-medium text-zinc-900">{date(w.warranty_end)}</span>
                            <span className={`inline-block rounded-full border px-2 py-0.5 text-[10px] font-medium ${tone}`}>
                              {w.days_left ? `in ${plural(w.days_left, 'day')}` : 'Today'}
                            </span>
                          </div>
                        );
                      },
                    },
                  ]} />
                </section>

                <section className="panel min-w-0 overflow-hidden">
                  <div className="section-head">
                    <h2>Open repairs</h2>
                    <p className="text-xs text-zinc-600">Sorted oldest first</p>
                  </div>
                  <DataTable flush maxHeight="max-h-60" label="Open repairs" rows={d.open_repairs} empty="No open repairs." columns={[
                    assetLink,
                    { key: 'issue', label: 'Issue' },
                    {
                      key: 'days_open',
                      label: 'Duration',
                      right: true,
                      render: (r) => (
                        <span className={`inline-block rounded-full border px-2 py-0.5 text-[11px] font-medium ${
                          r.days_open >= 14 ? 'border-rose-300 bg-rose-50 text-rose-800' : 'border-amber-300 bg-amber-50 text-amber-900'}`}>
                          {plural(r.days_open, 'day')}
                        </span>
                      ),
                    },
                  ]} />
                </section>
              </div>
            </div>
          );
        }}
      </Loaded>
    </>
  );
}

function Figure({ label, value, sub, to, title, Icon, accent, iconBg }) {
  const content = (
    <div className="flex items-start justify-between gap-2.5">
      <div className="min-w-0">
        <p className="text-[11px] font-medium tracking-wide text-zinc-500 uppercase">{label}</p>
        <p className="mt-1 text-xl font-bold tracking-tight text-zinc-950 tabular-nums" title={title}>{value}</p>
        {sub && <p className="mt-0.5 truncate text-[11px] text-zinc-500">{sub}</p>}
      </div>
      {Icon && <div className={`grid size-8 shrink-0 place-items-center rounded-md border border-zinc-200/80 transition-transform duration-200 group-hover:scale-105 ${iconBg}`}><Icon className="size-4" /></div>}
    </div>
  );
  const cls = `group panel-interactive border-t-4 ${accent} p-3.5`;
  return to ? <Link to={to} className={`${cls} block`}>{content}</Link> : <div className={cls}>{content}</div>;
}

function Panel({ title, subtitle, children }) {
  return (
    <section className="panel min-w-0 overflow-hidden">
      <div className="section-head">
        <h2>{title}</h2>
        {subtitle && <span className="text-xs text-zinc-500">{subtitle}</span>}
      </div>
      <div className="p-4">{children}</div>
    </section>
  );
}
