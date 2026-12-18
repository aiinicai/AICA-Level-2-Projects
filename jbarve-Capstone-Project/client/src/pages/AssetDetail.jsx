import { useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { ErrorNote, Loaded } from '../components/Feedback.jsx';
import { BrandMark, CurrencyIcon, MapPinIcon, PrintIcon, ShieldIcon, UserIcon } from '../components/Icons.jsx';
import Modal from '../components/Modal.jsx';
import StatusBadge, { ConditionBadge } from '../components/StatusBadge.jsx';
import { useAuth } from '../context/AuthContext.jsx';
import ActionDialog, { RepairDialog } from '../features/assets/ActionDialog.jsx';
import { CustodyTab, FilesTab, HistoryTab, LocationTab, OverviewTab, PurchaseTab, RepairsTab } from '../features/assets/AssetTabs.jsx';
import { api, useApi } from '../lib/api.js';
import { date, money } from '../lib/format.js';

const TABS = {
  overview: ['Overview', OverviewTab], purchase: ['Purchase', PurchaseTab], custody: ['Custody', CustodyTab],
  location: ['Location', LocationTab], repairs: ['Repairs', RepairsTab], files: ['Files', FilesTab], history: ['History', HistoryTab],
};

export default function AssetDetail() {
  const { id } = useParams();
  const source = useApi(`/assets/${id}`);
  return <Loaded source={source}>{(asset) => <AssetPage key={asset.id} asset={asset} reload={source.reload} />}</Loaded>;
}

function AssetPage({ asset, reload }) {
  const { canEdit, isAdmin } = useAuth();
  const [params, setParams] = useSearchParams();
  const [action, setAction] = useState(null);
  const [repair, setRepair] = useState(null);
  const [showTag, setShowTag] = useState(false);
  const [error, setError] = useState(null);
  const tab = TABS[params.get('tab')] ? params.get('tab') : 'overview';
  const Tab = TABS[tab][1];
  const active = asset.lifecycle === 'active';
  const tco = Number(asset.total ?? 0) + Number(asset.repair_cost ?? 0);

  const restore = () => api.post(`/assets/${asset.id}/restore`).then(() => { setError(null); reload(); }, setError);
  const button = (name, label, style = '') => <button className={`btn ${style}`} onClick={() => setAction(name)}>{label}</button>;

  const tabCount = (name) => {
    if (name === 'repairs' && asset.maintenance?.length) return asset.maintenance.length;
    if (name === 'files' && asset.attachments?.length) return asset.attachments.length;
    if (name === 'custody' && asset.assignments?.length) return asset.assignments.length;
    return null;
  };

  return (
    <>
      <div className="mb-3">
        <Link to="/assets" className="link inline-flex items-center gap-1 text-xs">← All assets</Link>
      </div>

      <header className="panel mb-4 overflow-hidden border-l-4 border-l-zinc-900">
        <div className="flex flex-wrap items-start justify-between gap-3 p-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="font-mono tracking-tight">{asset.asset_number}</h1>
              <StatusBadge status={asset.status} />
              <ConditionBadge condition={asset.condition} />
            </div>
            <p className="mt-1 text-xs text-zinc-600">
              <strong className="font-semibold text-zinc-900">{asset.type_name}</strong> · {asset.make} {asset.model}
              {asset.serial_number && <> · <span className="font-mono">{asset.serial_number}</span></>}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button className="btn" onClick={() => setShowTag(true)}>
              <PrintIcon className="size-4 text-zinc-500" />
              <span>Asset tag</span>
            </button>
            {canEdit && active && (asset.assignment_id ? <>{button('return', 'Return', 'btn-primary')}{button('transfer', 'Transfer')}</> : button('issue', 'Issue', 'btn-primary'))}
            {canEdit && !active && asset.assignment_id && button('return', 'Return')}
            {canEdit && active && <>{button('move', 'Move')}{button('maintenance', 'Log repair')}</>}
            {canEdit && <Link className="btn" to={`/assets/${asset.id}/edit`}>Edit</Link>}
            {isAdmin && active && button('retire', 'Retire', 'btn-danger')}
            {isAdmin && !active && <button className="btn" onClick={restore}>Restore</button>}
          </div>
        </div>
      </header>

      <ErrorNote error={error} />
      {!active && (
        <p className="panel mb-4 border-rose-300 bg-rose-50 px-4 py-2.5 text-xs text-rose-900">
          Marked as <strong className="capitalize">{asset.lifecycle}</strong> on {date(asset.lifecycle_date)}: {asset.lifecycle_note}
        </p>
      )}

      <section className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4" aria-label="Asset summary">
        <SummaryCard Icon={UserIcon} label="Custodian" value={asset.custodian_name || 'In stock'} sub={asset.department || (asset.custodian_code ? `ID ${asset.custodian_code}` : 'Unassigned')} />
        <SummaryCard Icon={MapPinIcon} label="Location" value={asset.location_name || 'Not set'} sub="Current physical site" />
        <SummaryCard Icon={ShieldIcon} label="Warranty ends" value={date(asset.warranty_end)} sub={asset.vendor_name ? `Vendor: ${asset.vendor_name}` : 'Purchase warranty'} />
        <SummaryCard Icon={CurrencyIcon} label="Total cost (TCO)" value={money(tco)} sub={`Purchase ${money(asset.total ?? 0)} + Repairs ${money(asset.repair_cost)}`} />
      </section>

      <section className="panel overflow-hidden" aria-label="Asset records">
        <div role="tablist" aria-label="Asset information" className="flex overflow-x-auto border-b border-zinc-300 bg-zinc-100/85">
          {Object.entries(TABS).map(([name, [label]]) => {
            const count = tabCount(name);
            return (
              <button key={name} role="tab" aria-selected={tab === name} className="tab inline-flex items-center gap-1.5"
                onClick={() => setParams(name === 'overview' ? {} : { tab: name }, { replace: true })}>
                <span>{label}</span>
                {count !== null && (
                  <span className="rounded-full border border-zinc-300 bg-white px-1.5 py-0.5 text-[10px] font-semibold text-zinc-700 tabular-nums">{count}</span>
                )}
              </button>
            );
          })}
        </div>

        <div key={tab} role="tabpanel" aria-label={TABS[tab][0]} className="animate-page">
          <Tab asset={asset} editable={canEdit} openAction={setAction} editRepair={setRepair} reload={reload} />
        </div>
      </section>

      {action && <ActionDialog action={action} asset={asset} onSaved={reload} onClose={() => setAction(null)} />}
      {repair && <RepairDialog repair={repair} onSaved={reload} onClose={() => setRepair(null)} />}
      {showTag && <AssetTagDialog asset={asset} onClose={() => setShowTag(false)} />}
    </>
  );
}

function SummaryCard({ Icon, label, value, sub }) {
  return (
    <div className="panel-interactive group flex items-start gap-2.5 p-3">
      <div className="grid size-8 shrink-0 place-items-center rounded-md border border-zinc-200 bg-zinc-100 text-zinc-900 transition-colors duration-150 group-hover:border-orange-200 group-hover:bg-orange-50 group-hover:text-orange-800">
        <Icon className="size-4" />
      </div>
      <div className="min-w-0">
        <p className="text-[10px] font-semibold tracking-wider text-zinc-500 uppercase">{label}</p>
        <p className="mt-0.5 truncate text-[13px] font-semibold text-zinc-950" title={String(value)}>{value}</p>
        {sub && <p className="truncate text-[11px] text-zinc-500" title={sub}>{sub}</p>}
      </div>
    </div>
  );
}

/** Deterministic decorative barcode bars derived from asset_number for printable physical tags. */
function BarcodeBars({ code }) {
  const bars = [];
  for (let i = 0; i < code.length; i += 1) {
    const ch = code.charCodeAt(i);
    bars.push((ch % 3) + 1, ((ch >> 2) % 2) + 1, ((ch >> 4) % 3) + 1, 1);
  }
  let x = 2;
  return (
    <svg viewBox="0 0 180 34" className="h-9 w-full max-w-[14rem]" aria-hidden="true">
      {bars.map((w, idx) => {
        const rect = idx % 2 === 0 ? <rect key={idx} x={x} y={2} width={w * 1.5} height={30} fill="#09090b" /> : null;
        x += w * 1.6 + 1;
        return rect;
      })}
    </svg>
  );
}

function AssetTagDialog({ asset, onClose }) {
  return (
    <Modal title={`Asset tag · ${asset.asset_number}`} onClose={onClose} printArea>
      <div className="rounded-lg border-2 border-zinc-900 bg-white p-5">
        <div className="flex items-center justify-between border-b border-zinc-300 pb-3">
          <div className="flex items-center gap-2.5">
            <BrandMark className="size-7" />
            <div>
              <p className="text-xs font-semibold tracking-wider text-zinc-950 uppercase">IT Asset Property</p>
              <p className="text-[11px] text-zinc-500">{asset.type_name}</p>
            </div>
          </div>
          <span className="font-mono text-lg font-bold tracking-tight text-zinc-950">{asset.asset_number}</span>
        </div>

        <div className="mt-4 grid gap-2 text-xs sm:grid-cols-2">
          <div><span className="text-zinc-500">Model: </span><strong className="text-zinc-900">{asset.make} {asset.model}</strong></div>
          <div><span className="text-zinc-500">Serial: </span><strong className="font-mono text-zinc-900">{asset.serial_number || 'N/A'}</strong></div>
          <div><span className="text-zinc-500">Location: </span><strong className="text-zinc-900">{asset.location_name || 'Unassigned'}</strong></div>
          <div><span className="text-zinc-500">Custodian: </span><strong className="text-zinc-900">{asset.custodian_name || 'In stock'}</strong></div>
        </div>

        <div className="mt-4 flex flex-col items-center border-t border-dashed border-zinc-300 pt-3">
          <BarcodeBars code={asset.asset_number} />
          <span className="mt-1 font-mono text-[11px] tracking-widest text-zinc-600">{asset.asset_number}</span>
        </div>
      </div>

      <div className="no-print mt-5 flex justify-end gap-2">
        <button className="btn" onClick={onClose}>Close</button>
        <button className="btn btn-primary" onClick={() => window.print()}>
          <PrintIcon className="size-4" />
          <span>Print label</span>
        </button>
      </div>
    </Modal>
  );
}
