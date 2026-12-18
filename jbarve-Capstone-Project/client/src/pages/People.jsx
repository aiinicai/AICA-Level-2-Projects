import { Link } from 'react-router-dom';
import ListManager from '../components/ListManager.jsx';
import { useAuth } from '../context/AuthContext.jsx';

export default function People() {
  const { canEdit } = useAuth();
  return (
    <ListManager title="People" noun="person" path="/people" editable={canEdit}
      note="Everyone who can hold an asset. They do not need a login."
      searchText={(p) => `${p.full_name} ${p.employee_code} ${p.department} ${p.email}`}
      columns={[
        { key: 'full_name', label: 'Name' }, { key: 'employee_code', label: 'Employee code' },
        { key: 'department', label: 'Department' }, { key: 'email', label: 'Email' },
        { key: 'asset_count', label: 'Assets held', right: true, render: (p) => (p.asset_count ? <Link className="link" to={`/assets?custodian_id=${p.id}`}>{p.asset_count}</Link> : 0) },
      ]}
      exportColumns={[
        ['Name', (p) => p.full_name], ['Employee code', (p) => p.employee_code], ['Department', (p) => p.department],
        ['Email', (p) => p.email], ['Assets held', (p) => p.asset_count],
      ]}
      fields={[
        { name: 'full_name', label: 'Name', required: true }, { name: 'employee_code', label: 'Employee code', required: true },
        { name: 'department', label: 'Department' }, { name: 'email', label: 'Email', type: 'email' },
      ]} />
  );
}
