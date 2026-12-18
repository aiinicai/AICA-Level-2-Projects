import { Link } from 'react-router-dom';
import ListManager from '../components/ListManager.jsx';
import { useAuth } from '../context/AuthContext.jsx';
import { money, SERVICE_TYPES, toOptions } from '../lib/format.js';

export default function Vendors() {
  const { canEdit } = useAuth();
  return (
    <ListManager title="Vendors" noun="vendor" path="/vendors" editable={canEdit} defaults={{ service_type: 'both' }}
      searchText={(v) => `${v.name} ${v.contact_name} ${v.email}`}
      columns={[
        { key: 'name', label: 'Vendor', render: (v) => <>{v.name}<div className="text-zinc-500">{SERVICE_TYPES[v.service_type]}</div></> },
        { key: 'contact_name', label: 'Contact', render: (v) => <>{v.contact_name || '–'}<div className="text-zinc-500">{[v.phone, v.email].filter(Boolean).join(', ')}</div></> },
        { key: 'asset_count', label: 'Assets bought', right: true, render: (v) => (v.asset_count ? <Link className="link" to={`/assets?vendor_id=${v.id}`}>{v.asset_count}</Link> : 0) },
        { key: 'purchase_total', label: 'Purchases', right: true, render: (v) => money(v.purchase_total) },
        { key: 'repair_total', label: 'Repairs', right: true, render: (v) => (v.repair_total ? <Link className="link" to={`/repairs?vendor_id=${v.id}`}>{money(v.repair_total)}</Link> : money(0)) },
      ]}
      exportColumns={[
        ['Vendor', (v) => v.name], ['Provides', (v) => SERVICE_TYPES[v.service_type]], ['Contact person', (v) => v.contact_name],
        ['Phone', (v) => v.phone], ['Email', (v) => v.email], ['Assets bought', (v) => v.asset_count],
        ['Purchases', (v) => v.purchase_total], ['Repairs', (v) => v.repair_total], ['Notes', (v) => v.notes],
      ]}
      fields={[
        { name: 'name', label: 'Vendor name', required: true },
        { name: 'service_type', label: 'Provides', type: 'select', required: true, options: toOptions(SERVICE_TYPES) },
        { name: 'contact_name', label: 'Contact person' }, { name: 'phone', label: 'Phone' },
        { name: 'email', label: 'Email', type: 'email' }, { name: 'notes', label: 'Notes', type: 'textarea', wide: true },
      ]} />
  );
}
