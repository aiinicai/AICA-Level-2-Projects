import { useEffect, useId, useRef, useState } from 'react';
import { ErrorNote } from './Feedback.jsx';
import FormField from './FormField.jsx';
import { CloseIcon } from './Icons.jsx';

export default function Modal({ title, onClose, children, printArea = false }) {
  const ref = useRef(null);
  const titleId = useId();
  useEffect(() => {
    const dialog = ref.current;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return (
    <dialog ref={ref} aria-labelledby={titleId} onCancel={(event) => { event.preventDefault(); onClose(); }}
      className={`m-auto max-h-[90dvh] w-[min(42rem,calc(100vw-2rem))] overflow-y-auto rounded-xl border border-zinc-200 bg-white p-6 shadow-2xl ${printArea ? 'print-area' : ''}`}>
      <div className="no-print mb-5 flex items-start justify-between gap-4 border-b border-zinc-100 pb-3.5">
        <h2 id={titleId} className="text-lg font-semibold text-zinc-950">{title}</h2>
        <button className="rounded-lg border border-zinc-200 p-1.5 text-zinc-500 transition-colors hover:bg-zinc-100 hover:text-zinc-900" aria-label="Close" onClick={onClose}>
          <CloseIcon className="size-4" />
        </button>
      </div>
      {children}
    </dialog>
  );
}

/** A pop-up form. onSave sends the values. The form closes if that succeeds. */
export function FormDialog({ title, note, fields, initial = {}, saveLabel = 'Save', onSave, onClose }) {
  const [values, setValues] = useState(initial);
  const [error, setError] = useState(null);
  const [saving, setSaving] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await onSave(values);
      onClose();
    } catch (problem) {
      setError(problem);
      setSaving(false);
    }
  }

  return (
    <Modal title={title} onClose={onClose}>
      {note && <p className="mb-4 rounded-lg bg-zinc-50 px-3.5 py-2.5 text-sm text-zinc-600">{note}</p>}
      <form onSubmit={submit}>
        <div className="grid gap-4 sm:grid-cols-2">
          {fields.map((field) => (
            <FormField key={field.name} field={field} value={values[field.name]} error={error?.fields?.[field.name]}
              onChange={(name, value) => setValues((old) => ({ ...old, [name]: value }))} />
          ))}
        </div>
        <ErrorNote error={error} />
        <div className="mt-6 flex justify-end gap-2 border-t border-zinc-100 pt-4">
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button className="btn btn-primary" disabled={saving}>{saving ? 'Saving…' : saveLabel}</button>
        </div>
      </form>
    </Modal>
  );
}
