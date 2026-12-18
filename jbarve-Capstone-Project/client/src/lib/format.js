let locale = 'en-IN';
let currency = 'INR';
let timeZone = 'Asia/Kolkata';

export function setFormats(config) {
  ({ locale, currency, timezone: timeZone } = config);
}

export const money = (value) =>
  (value === null || value === undefined
    ? '–'
    : new Intl.NumberFormat(locale, { style: 'currency', currency, maximumFractionDigits: value % 1 ? 2 : 0 }).format(value));

export const shortMoney = (value) =>
  new Intl.NumberFormat(locale, { style: 'currency', currency, notation: 'compact', maximumFractionDigits: 1 }).format(value);

/** Plain dates have no time, so they are shown without any time zone shift. */
export const date = (value) =>
  (value ? new Intl.DateTimeFormat(locale, { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }).format(new Date(value)) : '–');

export const dateTime = (value) =>
  new Intl.DateTimeFormat(locale, { dateStyle: 'medium', timeStyle: 'short', timeZone }).format(new Date(value));

/** "2026-12-31 18:05:00", which spreadsheets can sort. */
export const timestamp = (value) => new Intl.DateTimeFormat('sv-SE', { dateStyle: 'short', timeStyle: 'medium', timeZone }).format(new Date(value));

export const month = (value) =>
  new Intl.DateTimeFormat(locale, { month: 'short', year: '2-digit', timeZone: 'UTC' }).format(new Date(`${value}-01`));

export const today = () => new Intl.DateTimeFormat('en-CA', { timeZone }).format(new Date());

export const plural = (count, word) => `${count} ${word}${count === 1 ? '' : 's'}`;

export const STATUS = {
  in_stock: 'In stock', assigned: 'Assigned', under_repair: 'Under repair', retired: 'Retired', lost: 'Lost',
};
export const CONDITIONS = { new: 'New', good: 'Good', fair: 'Fair', poor: 'Poor' };
export const ROLES = { admin: 'Admin', it_staff: 'IT Staff', viewer: 'Viewer' };
export const REPAIR_TYPES = { repair: 'Repair', preventive: 'Preventive service', upgrade: 'Upgrade' };
export const SERVICE_TYPES = { both: 'Supplier and service', supplier: 'Supplier', service: 'Service' };

/** { a: 'A' } becomes [{ value: 'a', label: 'A' }] for a dropdown. */
export const toOptions = (labels) => Object.entries(labels).map(([value, label]) => ({ value, label }));
