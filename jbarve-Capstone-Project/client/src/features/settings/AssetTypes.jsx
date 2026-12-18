import { useState } from 'react';
import DataTable from '../../components/DataTable.jsx';
import ExportButton from '../../components/ExportButton.jsx';
import { ErrorNote, Loaded, PageHeader } from '../../components/Feedback.jsx';
import FormField from '../../components/FormField.jsx';
import { PlusIcon } from '../../components/Icons.jsx';
import Modal from '../../components/Modal.jsx';
import { api, useApi } from '../../lib/api.js';

const FIELD_TYPES = [
  { value: 'text', label: 'Text' }, { value: 'number', label: 'Number' }, { value: 'date', label: 'Date' }, { value: 'select', label: 'List of choices' },
];

const EXPORT_COLUMNS = [
  ['Type', (t) => t.name], ['Code', (t) => t.code], ['Extra fields', (t) => t.fields.map((f) => f.label).join('; ')],
  ['Assets', (t) => t.asset_count], ['Active', (t) => (t.active ? 'Yes' : 'No')],
];

export default function AssetTypes() {
  const types = useApi('/asset-types');
  const [editing, setEditing] = useState(null);
  return (
    <>
      <PageHeader title="Asset types" note="Each type has a prefix code (e.g. LAP) and optional custom fields.">
        <ExportButton name="asset-types" columns={EXPORT_COLUMNS} rows={types.data} />
        <button className="btn btn-primary" onClick={() => setEditing({ name: '', code: '', fields: [], active: true })}>
          <PlusIcon className="size-4" />
          <span>Add type</span>
        </button>
      </PageHeader>
      <Loaded source={types}>
        {(rows) => <DataTable label="Asset types" rows={rows} empty="Add your first asset type, such as Laptop." columns={[
          { key: 'name', label: 'Type', render: (t) => <span className="font-medium text-zinc-900">{t.name}</span> },
          { key: 'code', label: 'Code', render: (t) => <span className="asset-tag">{t.code}</span> },
          { key: 'fields', label: 'Extra fields', render: (t) => t.fields.map((f) => f.label).join(', ') || '–' },
          { key: 'asset_count', label: 'Assets', right: true, render: (t) => t.asset_count },
          {
            key: 'active',
            label: 'Status',
            render: (t) => (t.active
              ? <span className="inline-flex rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-800">Active</span>
              : <span className="inline-flex rounded-full border border-zinc-200 bg-zinc-100 px-2.5 py-0.5 text-xs font-medium text-zinc-600">Inactive</span>),
          },
          { key: 'edit', label: '', right: true, render: (t) => <button className="link" aria-label={`Edit ${t.name}`} onClick={() => setEditing(t)}>Edit</button> },
        ]} />}
      </Loaded>
      {editing && <TypeDialog type={editing} onSaved={types.reload} onClose={() => setEditing(null)} />}
    </>
  );
}

/** "Screen size" becomes "screen_size". The key never changes afterwards, so a field can be renamed safely. */
function makeKey(label, used) {
  const base = label.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^[^a-z]+|_+$/g, '').slice(0, 35) || 'field';
  let key = base;
  for (let n = 2; used.includes(key); n += 1) key = `${base}_${n}`;
  return key;
}

function TypeDialog({ type, onSaved, onClose }) {
  const [values, setValues] = useState(type);
  const [fields, setFields] = useState(() => type.fields.map((f, i) => ({ ...f, row: i, choices: (f.options ?? []).join(', ') })));
  const [error, setError] = useState(null);
  const [saving, setSaving] = useState(false);
  const change = (name, value) => setValues((old) => ({ ...old, [name]: value }));
  const changeField = (row, name, value) => setFields((old) => old.map((f) => (f.row === row ? { ...f, [name]: value } : f)));

  async function submit(event) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    const used = fields.map((f) => f.key).filter(Boolean);
    const body = {
      ...values,
      fields: fields.map(({ key, label, type: kind, required, choices }) => {
        const finalKey = key ?? makeKey(label, used);
        used.push(finalKey);
        const options = kind === 'select' ? [...new Set(choices.split(',').map((c) => c.trim()).filter(Boolean))] : [];
        return { key: finalKey, label, type: kind, required: Boolean(required), options };
      }),
    };
    try {
      if (type.id) await api.put(`/asset-types/${type.id}`, body);
      else await api.post('/asset-types', body);
      onSaved();
      onClose();
    } catch (problem) {
      setError(problem);
      setSaving(false);
    }
  }

  return (
    <Modal title={type.id ? `Edit ${type.name}` : 'Add asset type'} onClose={onClose}>
      <form onSubmit={submit} className="grid gap-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <FormField field={{ name: 'name', label: 'Name', required: true }} value={values.name} error={error?.fields?.name} onChange={change} />
          <FormField field={{ name: 'code', label: 'Code', required: true, maxLength: 5, disabled: type.asset_count > 0, help: type.asset_count > 0 ? 'Already used in asset numbers.' : '2 to 5 letters, such as LAP. Used in asset numbers.' }} value={values.code} error={error?.fields?.code} onChange={(name, value) => change(name, value.toUpperCase())} />
        </div>
        <h3 className="text-sm font-semibold">Extra fields</h3>
        {fields.map((field, index) => (
          <fieldset key={field.row} className="grid gap-3 rounded-lg border border-zinc-200 bg-zinc-50/50 p-3.5 sm:grid-cols-2">
            <FormField field={{ name: 'label', label: 'Field name', required: true, maxLength: 60 }} value={field.label} error={error?.fields?.[`fields.${index}.label`]} onChange={(name, value) => changeField(field.row, name, value)} />
            <FormField field={{ name: 'type', label: 'Kind', type: 'select', required: true, options: FIELD_TYPES }} value={field.type} onChange={(name, value) => changeField(field.row, name, value)} />
            {field.type === 'select' && <FormField field={{ name: 'choices', label: 'Choices', required: true, wide: true, help: 'Separate with commas.' }} value={field.choices} error={error?.fields?.[`fields.${index}.options`]} onChange={(name, value) => changeField(field.row, name, value)} />}
            <FormField field={{ name: 'required', label: 'Must be filled in', type: 'checkbox' }} value={field.required} onChange={(name, value) => changeField(field.row, name, value)} />
            <button type="button" className="link justify-self-end text-sm" onClick={() => setFields((old) => old.filter((f) => f.row !== field.row))}>Remove field</button>
          </fieldset>
        ))}
        <button type="button" className="btn justify-self-start" onClick={() => setFields((old) => [...old, { row: Math.max(-1, ...old.map((f) => f.row)) + 1, label: '', type: 'text', required: false, choices: '' }])}>Add field</button>
        <FormField field={{ name: 'active', label: 'Active', type: 'checkbox', help: 'An inactive type cannot be used for new assets.' }} value={values.active} onChange={change} />
        <ErrorNote error={error} />
        <div className="flex justify-end gap-2">
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button className="btn btn-primary" disabled={saving}>{saving ? 'Saving…' : 'Save'}</button>
        </div>
      </form>
    </Modal>
  );
}
