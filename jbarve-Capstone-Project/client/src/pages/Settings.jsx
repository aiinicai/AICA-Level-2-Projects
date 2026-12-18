import { Navigate, NavLink, useParams } from 'react-router-dom';
import ListManager from '../components/ListManager.jsx';
import AssetTypes from '../features/settings/AssetTypes.jsx';
import AuditLog from '../features/settings/AuditLog.jsx';
import Users from '../features/settings/Users.jsx';

const Locations = () => (
  <ListManager title="Locations" noun="location" path="/locations" editable searchText={(l) => l.name}
    columns={[{ key: 'site', label: 'Site' }, { key: 'building', label: 'Building' }, { key: 'floor', label: 'Floor' }, { key: 'room', label: 'Room' }, { key: 'asset_count', label: 'Assets', right: true, render: (l) => l.asset_count }]}
    exportColumns={[['Site', (l) => l.site], ['Building', (l) => l.building], ['Floor', (l) => l.floor], ['Room', (l) => l.room], ['Assets', (l) => l.asset_count]]}
    fields={[{ name: 'site', label: 'Site', required: true }, { name: 'building', label: 'Building' }, { name: 'floor', label: 'Floor' }, { name: 'room', label: 'Room' }]} />
);

const TABS = { types: ['Asset types', AssetTypes], locations: ['Locations', Locations], users: ['Users', Users], audit: ['Audit log', AuditLog] };

export default function Settings() {
  const { tab = 'types' } = useParams();
  if (!TABS[tab]) return <Navigate to="/settings" replace />;
  const Section = TABS[tab][1];
  return (
    <>
      <nav aria-label="Settings" className="panel mb-4 flex overflow-x-auto bg-zinc-100/85">
        {Object.entries(TABS).map(([name, [label]]) => (
          <NavLink key={name} to={`/settings/${name}`} className={`tab ${tab === name ? 'border-orange-700 bg-white font-semibold text-zinc-950' : ''}`}>
            {label}
          </NavLink>
        ))}
      </nav>
      <Section />
    </>
  );
}
