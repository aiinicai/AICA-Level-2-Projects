import { useId } from 'react';

/**
 * field: { name, label, type?, options?, required?, help?, wide? }
 * type: text (default), email, password, number, date, textarea, select or checkbox
 */
export default function FormField({ field, value, onChange, error }) {
  const id = useId();
  const { name, label, type = 'text', options = [], required, help: usualHelp, emptyHelp, wide, ...rest } = field;
  const empty = type === 'select' && options.length === 0;
  const help = (empty && emptyHelp) || usualHelp;
  const common = {
    id, name, required,
    'aria-invalid': error ? true : undefined,
    'aria-describedby': error || help ? `${id}-note` : undefined,
    onChange: (event) => onChange(name, type === 'checkbox' ? event.target.checked : event.target.value),
    ...rest,
  };
  const note = (error || help) && (
    <p id={`${id}-note`} className={`mt-1 text-xs ${error ? 'text-rose-700' : 'text-zinc-500'}`}>{error || help}</p>
  );

  if (type === 'checkbox') {
    return (
      <div className={wide ? 'sm:col-span-2' : ''}>
        <label className="flex items-center gap-2 py-2 text-sm"><input type="checkbox" className="size-4 accent-zinc-900" checked={Boolean(value)} {...common} />{label}</label>
        {note}
      </div>
    );
  }
  return (
    <div className={wide ? 'sm:col-span-2' : ''}>
      <label htmlFor={id} className="mb-1 block text-sm font-medium">
        {label}{required && <span className="text-rose-600" aria-hidden="true"> *</span>}
      </label>
      {type === 'textarea' && <textarea rows={3} className="input" value={value ?? ''} {...common} />}
      {type === 'select' && (
        <select className="input" value={value ?? ''} {...common}>
          <option value="">{empty ? 'Nothing to choose yet' : required ? 'Choose…' : 'None'}</option>
          {options.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
        </select>
      )}
      {type !== 'textarea' && type !== 'select' && (
        <input type={type} className="input" value={value ?? ''} {...(type === 'number' && { step: 'any' })} {...common} />
      )}
      {note}
    </div>
  );
}
