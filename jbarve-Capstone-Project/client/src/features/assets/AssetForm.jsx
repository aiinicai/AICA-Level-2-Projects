import { useState } from 'react';
import { ErrorNote } from '../../components/Feedback.jsx';
import FormField from '../../components/FormField.jsx';
import { basicFields, choices, customFields, purchaseFields } from './fields.js';

/** One form for adding and editing. Location and purchase are asked only for a new asset. */
export default function AssetForm({ asset, types, locations, vendors, onSave, onCancel }) {
  const [values, setValues] = useState(asset ?? { condition: 'new' });
  const [custom, setCustom] = useState(asset?.custom_values ?? {});
  const [purchase, setPurchase] = useState({});
  const [error, setError] = useState(null);
  const [saving, setSaving] = useState(false);
  const type = types.find((t) => t.id === Number(values.type_id));

  async function submit(event) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const hasPurchase = Object.values(purchase).some((value) => value !== '');
      await onSave({ ...values, custom_values: custom, ...(!asset && { purchase: hasPurchase ? purchase : null }) });
    } catch (problem) {
      setError(problem);
      setSaving(false);
    }
  }

  const fieldsFor = (fields, data, setData, prefix = '') => fields.map((field) => (
    <FormField key={prefix + field.name} field={field} value={data[field.name]} error={error?.fields?.[prefix + field.name]}
      onChange={(name, value) => setData((old) => ({ ...old, [name]: value }))} />
  ));

  return (
    <form onSubmit={submit} className="grid max-w-4xl gap-5">
      <Section title="Asset">
        {!asset && fieldsFor([
          { name: 'type_id', label: 'Asset type', type: 'select', required: true, options: choices(types, (t) => t.name), help: 'The asset number is created from this and cannot be changed later.', emptyHelp: 'No asset types yet. An Admin can add them in Settings.' },
          { name: 'location_id', label: 'Location', type: 'select', options: choices(locations, (l) => l.name), emptyHelp: 'No locations yet. An Admin can add them in Settings.' },
        ], values, setValues)}
        {fieldsFor(basicFields, values, setValues)}
        {fieldsFor([{ name: 'notes', label: 'Notes', type: 'textarea', wide: true, maxLength: 2000 }], values, setValues)}
      </Section>
      {type?.fields.length > 0 && <Section title={`${type.name} details`}>{fieldsFor(customFields(type.fields), custom, setCustom, 'custom_values.')}</Section>}
      {!asset && <Section title="Purchase (optional)">{fieldsFor(purchaseFields(vendors), purchase, setPurchase, 'purchase.')}</Section>}
      <ErrorNote error={error} />
      <div className="flex gap-2">
        <button className="btn btn-primary" disabled={saving}>{saving ? 'Saving…' : 'Save asset'}</button>
        <button type="button" className="btn" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

function Section({ title, children }) {
  return (
    <section className="panel overflow-hidden">
      <div className="section-head">
        <h2>{title}</h2>
      </div>
      <div className="grid gap-4 p-4 sm:grid-cols-2">{children}</div>
    </section>
  );
}
