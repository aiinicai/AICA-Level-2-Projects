import { fromCsv } from '../lib/csv.js';
import { toCsv } from '../lib/toCsv.js';
import { AppError } from '../lib/errors.js';
import { describeError } from '../middleware/errorHandler.js';
import { assetCreateSchema } from '../validation/schemas.js';
import { createAsset } from './assets.js';

const MAX_ROWS = 1000;
const BASE = ['type_code', 'make', 'model', 'serial_number', 'condition', 'site', 'building', 'floor', 'room', 'notes'];
const PURCHASE = ['vendor', 'po_number', 'invoice_number', 'purchase_date', 'cost', 'tax', 'warranty_start', 'warranty_end'];

export async function importTemplate({ db }) {
  const { rows } = await db.query('select fields from asset_types where active');
  const custom = [...new Set(rows.flatMap((type) => type.fields.map((f) => f.key)))];
  return toCsv([...BASE, ...PURCHASE, ...custom].map((heading) => [heading, () => '']), []);
}

/**
 * Checks every row by really creating it in a transaction. The transaction is undone for a
 * preview, or if any row has a problem, so a file is imported completely or not at all.
 */
export async function importAssets({ db, config }, user, csv, commit) {
  const records = fromCsv(csv);
  if (!records.length) throw new AppError(400, 'The file has no rows.');
  if (records.length > MAX_ROWS) throw new AppError(400, `Import at most ${MAX_ROWS} rows at a time.`);
  const missing = ['type_code', 'make', 'model'].filter((heading) => !(heading in records[0]));
  if (missing.length) throw new AppError(400, `Missing columns: ${missing.join(', ')}. Use the template.`);

  const rows = [];
  const undo = new Error('undo');
  try {
    await db.tx(user, async (tx) => {
      const lookups = await loadLookups(tx);
      for (const [index, record] of records.entries()) {
        const result = { line: index + 2, make: record.make, model: record.model, serial_number: record.serial_number ?? '', errors: [] };
        rows.push(result);
        await tx.query('savepoint import_row');
        try {
          const asset = await createAsset(tx, config, assetCreateSchema.parse(toInput(record, lookups)));
          result.asset_number = asset.asset_number;
          await tx.query('release savepoint import_row');
        } catch (error) {
          await tx.query('rollback to savepoint import_row');
          const known = describeError(error);
          if (!known) throw error;
          result.errors = known.fields
            ? Object.entries(known.fields).map(([field, message]) => `${columnName(field)}: ${message}`)
            : [known.message];
        }
      }
      if (!commit || rows.some((row) => row.errors.length)) throw undo;
    });
  } catch (error) {
    if (error !== undo) throw error;
  }
  const failed = rows.filter((row) => row.errors.length).length;
  return { rows, failed, imported: commit && failed === 0 };
}

async function loadLookups(tx) {
  const types = await tx.query('select id, code from asset_types');
  const locations = await tx.query('select * from locations');
  const vendors = await tx.query('select id, name from vendors');
  return {
    types: new Map(types.rows.map((t) => [t.code, t.id])),
    locations: new Map(locations.rows.map((l) => [placeKey(l), l.id])),
    vendors: new Map(vendors.rows.map((v) => [v.name.toLowerCase(), v.id])),
  };
}

const placeKey = (place) =>
  ['site', 'building', 'floor', 'room'].map((part) => (place[part] ?? '').toLowerCase()).join('|');

function toInput(record, { types, locations, vendors }) {
  const typeId = types.get(record.type_code.toUpperCase());
  if (!typeId) throw new AppError(400, `type_code: "${record.type_code}" is not in Settings.`);
  const hasLocation = ['site', 'building', 'floor', 'room'].some((part) => record[part]);
  const locationId = hasLocation ? locations.get(placeKey(record)) : null;
  if (hasLocation && !locationId) throw new AppError(400, 'site: this site, building, floor and room are not in Settings.');
  const vendorId = record.vendor ? vendors.get(record.vendor.toLowerCase()) : null;
  if (record.vendor && !vendorId) throw new AppError(400, `vendor: "${record.vendor}" is not in Vendors.`);

  const known = new Set([...BASE, ...PURCHASE]);
  return {
    type_id: typeId,
    make: record.make,
    model: record.model,
    serial_number: record.serial_number,
    condition: record.condition?.toLowerCase() || undefined,
    notes: record.notes,
    location_id: locationId,
    purchase: PURCHASE.some((column) => record[column])
      ? { ...Object.fromEntries(PURCHASE.map((column) => [column, record[column]])), vendor_id: vendorId }
      : null,
    custom_values: Object.fromEntries(Object.entries(record).filter(([column]) => !known.has(column))),
  };
}

const columnName = (field) => field.replace(/^(purchase|custom_values)\./, '');
