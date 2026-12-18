import { useState } from 'react';
import DataTable from '../../components/DataTable.jsx';
import ExportButton from '../../components/ExportButton.jsx';
import { ErrorNote, Loaded, PageHeader } from '../../components/Feedback.jsx';
import { CopyIcon, PlusIcon } from '../../components/Icons.jsx';
import Modal, { FormDialog } from '../../components/Modal.jsx';
import { RoleBadge } from '../../components/StatusBadge.jsx';
import { useAuth } from '../../context/AuthContext.jsx';
import { api, useApi } from '../../lib/api.js';
import { ROLES, timestamp, toOptions } from '../../lib/format.js';

const nameField = { name: 'full_name', label: 'Name', required: true };
const roleField = { name: 'role', label: 'Role', type: 'select', required: true, options: toOptions(ROLES) };

const EXPORT_COLUMNS = [
  ['Name', (u) => u.full_name], ['Email', (u) => u.email], ['Role', (u) => ROLES[u.role]],
  ['Active', (u) => (u.active ? 'Yes' : 'No')], ['Added', (u) => timestamp(u.created_at)],
];

export default function Users() {
  const { user } = useAuth();
  const users = useApi('/users');
  const [dialog, setDialog] = useState(null); // { invite: true } or { edit: user }
  const [link, setLink] = useState(null);
  const [error, setError] = useState(null);

  const reset = (person) => api.post(`/users/${person.id}/reset-link`)
    .then((result) => { setError(null); setLink({ name: person.full_name, url: result.link }); }, setError);

  return (
    <>
      <PageHeader title="Users" note="People who can sign in to this app via Supabase Auth.">
        <ExportButton name="users" columns={EXPORT_COLUMNS} rows={users.data} />
        <button className="btn btn-primary" onClick={() => setDialog({ invite: true })}>
          <PlusIcon className="size-4" />
          <span>Invite user</span>
        </button>
      </PageHeader>
      <ErrorNote error={error} />
      <Loaded source={users}>
        {(rows) => <DataTable label="Users" rows={rows} columns={[
          { key: 'full_name', label: 'Name', render: (u) => <><div className="font-medium text-zinc-900">{u.full_name}{u.id === user.id && <span className="ml-1.5 text-xs text-orange-700">(you)</span>}</div><div className="text-xs text-zinc-500">{u.email}</div></> },
          { key: 'role', label: 'Role', render: (u) => <RoleBadge role={u.role} /> },
          {
            key: 'active',
            label: 'Status',
            render: (u) => (u.active
              ? <span className="inline-flex rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-800">Active</span>
              : <span className="inline-flex rounded-full border border-zinc-200 bg-zinc-100 px-2.5 py-0.5 text-xs font-medium text-zinc-600">Disabled</span>),
          },
          { key: 'actions', label: '', right: true, render: (u) => (
            <span className="flex flex-wrap justify-end gap-x-4 gap-y-1">
              {u.active && <button className="link" aria-label={`Password link for ${u.full_name}`} onClick={() => reset(u)}>Password link</button>}
              <button className="link" aria-label={`Edit ${u.full_name}`} onClick={() => setDialog({ edit: u })}>Edit</button>
            </span>
          ) },
        ]} />}
      </Loaded>
      {dialog?.invite && (
        <FormDialog title="Invite user" saveLabel="Create invite link" initial={{ role: 'viewer' }} onClose={() => setDialog(null)}
          fields={[nameField, { name: 'email', label: 'Email', type: 'email', required: true }, roleField]}
          onSave={async (values) => {
            const result = await api.post('/users', values);
            users.reload();
            setLink({ name: values.full_name, url: result.link });
          }} />
      )}
      {dialog?.edit && (
        <FormDialog title="Edit user" initial={dialog.edit} onClose={() => setDialog(null)}
          fields={[nameField, roleField, { name: 'active', label: 'Can sign in', type: 'checkbox', wide: true }]}
          onSave={async (values) => { await api.put(`/users/${values.id}`, values); users.reload(); }} />
      )}
      {link && <LinkDialog link={link} onClose={() => setLink(null)} />}
    </>
  );
}

function LinkDialog({ link, onClose }) {
  const [copied, setCopied] = useState(false);
  const copy = () => navigator.clipboard.writeText(link.url).then(() => setCopied(true), () => {});
  return (
    <Modal title={`One-time link for ${link.name}`} onClose={onClose}>
      <p className="mb-3 rounded-lg bg-amber-50 px-3.5 py-2.5 text-sm text-amber-900">
        Send this only to <strong>{link.name}</strong>. Anyone who opens it can set their password. It works once and expires.
      </p>
      <input className="input font-mono text-xs" readOnly aria-label="One-time link" value={link.url} onFocus={(event) => event.target.select()} />
      <div className="mt-4 flex justify-end gap-2">
        <button className="btn btn-primary" onClick={copy}>
          <CopyIcon className="size-4" />
          <span>{copied ? 'Copied!' : 'Copy link'}</span>
        </button>
        <button className="btn" onClick={onClose}>Done</button>
      </div>
    </Modal>
  );
}
