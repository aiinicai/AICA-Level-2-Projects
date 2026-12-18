import { z } from 'zod';
import { AppError } from '../lib/errors.js';

const emptyToNull = (value) => (value === '' || value === undefined ? null : value);

const text = (max = 200) => z.string().trim().max(max, `Use ${max} characters or fewer`).default('');
const requiredText = (max = 200) =>
  z.string('Required').trim().min(1, 'Required').max(max, `Use ${max} characters or fewer`);
const requiredId = z.preprocess(emptyToNull, z.coerce.number('Required').int().min(1, 'Required'));
const optionalId = z.preprocess(emptyToNull, z.coerce.number().int().positive().nullable()).default(null);
const date = z.iso.date('Enter a valid date');
const optionalDate = z.preprocess(emptyToNull, date.nullable()).default(null);
const money = z.preprocess(
  (value) => emptyToNull(value) ?? 0,
  z.coerce.number('Enter a number').min(0, 'Cannot be negative').max(999_999_999_999, 'Too large'),
).default(0);
const optionalEmail = z.union([z.literal(''), z.email('Enter a valid email')], 'Enter a valid email').default('');
const condition = z.enum(['new', 'good', 'fair', 'poor'], 'Choose a condition');
const active = z.boolean().default(true);

/* ---- Assets ---- */
export const purchaseSchema = z.object({
  vendor_id: optionalId,
  po_number: text(100),
  invoice_number: text(100),
  purchase_date: optionalDate,
  cost: money,
  tax: money,
  warranty_start: optionalDate,
  warranty_end: optionalDate,
}).refine((p) => !p.warranty_start || !p.warranty_end || p.warranty_end >= p.warranty_start, {
  path: ['warranty_end'], message: 'The warranty end cannot be before its start.',
});

const assetBase = {
  make: requiredText(100),
  model: requiredText(150),
  serial_number: text(100),
  condition: condition.default('good'),
  notes: text(2000),
  custom_values: z.record(z.string(), z.unknown()).default({}),
};
export const assetUpdateSchema = z.object(assetBase);
export const assetCreateSchema = z.object({
  type_id: requiredId,
  location_id: optionalId,
  purchase: purchaseSchema.nullish(),
  ...assetBase,
});

export const issueSchema = z.object({
  person_id: requiredId, issued_on: date, issue_condition: condition, notes: text(500),
});
export const returnSchema = z.object({ returned_on: date, return_condition: condition, notes: text(500) });
export const transferSchema = z.object({
  person_id: requiredId, transferred_on: date, condition, notes: text(500),
});
export const moveSchema = z.object({ to_location_id: requiredId, moved_on: date, reason: text(500) });
export const retireSchema = z.object({
  lifecycle: z.enum(['retired', 'lost'], 'Choose a reason'), lifecycle_date: date, lifecycle_note: requiredText(500),
});

const maintenanceObject = z.object({
  type: z.enum(['repair', 'preventive', 'upgrade'], 'Choose a type'),
  issue: requiredText(1000),
  vendor_id: optionalId,
  parts: text(500),
  cost: money,
  opened_on: date,
  closed_on: optionalDate,
  resolution: text(1000),
});
export const maintenanceSchema = maintenanceObject.refine((m) => !m.closed_on || m.closed_on >= m.opened_on, {
  path: ['closed_on'], message: 'The closing date cannot be before the opening date.',
});

/* ---- Lists ---- */
const customField = z.object({
  key: z.string().regex(/^[a-z][a-z0-9_]{0,39}$/, 'Invalid field name'),
  label: requiredText(60),
  type: z.enum(['text', 'number', 'date', 'select']),
  options: z.array(requiredText(60)).max(50).default([]),
  required: z.boolean().default(false),
}).refine((f) => f.type !== 'select' || f.options.length > 0, { path: ['options'], message: 'Add at least one choice' });

export const listSchemas = {
  'asset-types': z.object({
    name: requiredText(60),
    code: z.string('Required').trim().toUpperCase().regex(/^[A-Z]{2,5}$/, 'Use 2 to 5 letters'),
    fields: z.array(customField).max(30).default([])
      .refine((fields) => new Set(fields.map((f) => f.key)).size === fields.length, 'Each extra field needs a different name'),
    active,
  }),
  locations: z.object({ site: requiredText(100), building: text(100), floor: text(100), room: text(100), active }),
  vendors: z.object({
    name: requiredText(150),
    service_type: z.enum(['supplier', 'service', 'both']).default('both'),
    contact_name: text(100), phone: text(40), email: optionalEmail, notes: text(1000), active,
  }),
  people: z.object({
    employee_code: requiredText(40), full_name: requiredText(120),
    email: optionalEmail, department: text(100), active,
  }),
};

/* ---- Users ---- */
const role = z.enum(['admin', 'it_staff', 'viewer'], 'Choose a role');
export const inviteSchema = z.object({ email: z.email('Enter a valid email').toLowerCase(), full_name: requiredText(120), role });
export const userUpdateSchema = z.object({ full_name: requiredText(120), role, active: z.boolean() });

/* ---- Addresses and filters ---- */
export function parseId(value) {
  const id = Number(value);
  if (!Number.isInteger(id) || id < 1 || id > 2147483647) throw new AppError(404, 'Record not found');
  return id;
}

const page = z.coerce.number().int().min(1).catch(1);
export const assetQuerySchema = z.object({
  q: z.string().trim().max(100).catch(''),
  type_id: optionalId.catch(null),
  location_id: optionalId.catch(null),
  custodian_id: optionalId.catch(null),
  vendor_id: optionalId.catch(null),
  status: z.enum(['in_stock', 'assigned', 'under_repair', 'retired', 'lost']).nullable().catch(null),
  warranty_days: z.coerce.number().int().min(1).max(3650).nullable().catch(null),
  sort: z.enum(['asset_number', 'type_name', 'make', 'location_name', 'custodian_name', 'warranty_end', 'total', 'updated_at']).catch('updated_at'),
  dir: z.enum(['asc', 'desc']).catch('desc'),
  page,
});
// "all=1" returns every match in one go, for the CSV exports.
const all = z.literal('1').transform(() => true).catch(false);

export const maintenanceQuerySchema = z.object({
  state: z.enum(['open', 'closed']).nullable().catch(null),
  vendor_id: optionalId.catch(null),
  from: date.nullable().catch(null),
  to: date.nullable().catch(null),
  page,
  all,
});
export const auditQuerySchema = z.object({ table: z.string().regex(/^[a-z_]+$/).nullable().catch(null), page, all });
