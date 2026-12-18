import { CONDITIONS, REPAIR_TYPES, toOptions } from '../../lib/format.js';

// Field definitions shared by the asset form and the pop-up forms.

/** Active entries, plus the one already chosen even if it is now inactive. */
export const choices = (rows, label, selected) =>
  (rows ?? []).filter((row) => row.active || row.id === selected).map((row) => ({ value: row.id, label: label(row) }));

export const personLabel = (person) => `${person.full_name} (${person.employee_code})`;

export const conditionField = (name = 'condition', label = 'Condition') =>
  ({ name, label, type: 'select', required: true, options: toOptions(CONDITIONS) });

export const basicFields = [
  { name: 'make', label: 'Make', required: true, maxLength: 100 },
  { name: 'model', label: 'Model', required: true, maxLength: 150 },
  { name: 'serial_number', label: 'Serial number', maxLength: 100 },
  conditionField(),
];

export const customFields = (definitions) => definitions.map((field) => ({
  name: field.key,
  label: field.label,
  type: field.type,
  required: field.required,
  options: field.options?.map((option) => ({ value: option, label: option })),
}));

export const purchaseFields = (vendors, selected) => [
  { name: 'vendor_id', label: 'Vendor', type: 'select', options: choices(vendors, (v) => v.name, selected), emptyHelp: 'No vendors yet. Add them on the Vendors page.' },
  { name: 'purchase_date', label: 'Purchase date', type: 'date' },
  { name: 'po_number', label: 'PO number' },
  { name: 'invoice_number', label: 'Invoice number' },
  { name: 'cost', label: 'Cost before tax', type: 'number', min: 0 },
  { name: 'tax', label: 'Tax', type: 'number', min: 0 },
  { name: 'warranty_start', label: 'Warranty start', type: 'date' },
  { name: 'warranty_end', label: 'Warranty end', type: 'date' },
];

export const repairFields = (vendors, selected) => [
  { name: 'type', label: 'Type', type: 'select', required: true, options: toOptions(REPAIR_TYPES) },
  { name: 'vendor_id', label: 'Vendor', type: 'select', options: choices(vendors, (v) => v.name, selected), emptyHelp: 'No vendors yet. Add them on the Vendors page.' },
  { name: 'issue', label: 'Issue or work needed', type: 'textarea', required: true, wide: true },
  { name: 'opened_on', label: 'Opened on', type: 'date', required: true },
  { name: 'closed_on', label: 'Closed on', type: 'date', help: 'Leave empty while the repair is open.' },
  { name: 'parts', label: 'Parts used' },
  { name: 'cost', label: 'Cost', type: 'number', min: 0 },
  { name: 'resolution', label: 'Result', type: 'textarea', wide: true },
];
