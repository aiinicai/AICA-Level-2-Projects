import { today } from '../config.js';
import { createParams, insertRow, updateRow } from '../lib/db.js';
import { conflict, invalid, notFound } from '../lib/errors.js';
import { withNames } from './audit.js';
import { checkCustomValues } from './customFields.js';

export const PAGE_SIZE = 25;

/* ---- Reading ---- */

/** Shared by the asset list and the CSV export, so both always show the same assets. */
export async function findAssets({ db, config }, filters, { all = false } = {}) {
  const params = createParams();
  const where = [];
  for (const column of ['type_id', 'location_id', 'custodian_id', 'vendor_id', 'status']) {
    if (filters[column]) where.push(`${column} = ${params.add(filters[column])}`);
  }
  if (filters.q) {
    const term = params.add(`%${filters.q.replace(/[\\%_]/g, '\\$&')}%`);
    where.push(`(asset_number ilike ${term} or make ilike ${term} or model ilike ${term}
      or concat_ws(' ', make, model) ilike ${term}
      or serial_number ilike ${term} or custodian_name ilike ${term} or custodian_code ilike ${term})`);
  }
  if (filters.warranty_days) {
    const now = params.add(today(config));
    where.push(`lifecycle = 'active' and warranty_end between ${now}::date and ${now}::date + ${params.add(filters.warranty_days)}::integer`);
  }
  const condition = where.length ? `where ${where.join(' and ')}` : '';
  const count = await db.query(`select count(*)::integer as total from asset_overview ${condition}`, params.values);
  const limit = all ? '' : `limit ${PAGE_SIZE} offset ${(filters.page - 1) * PAGE_SIZE}`;
  const { rows } = await db.query(
    `select * from asset_overview ${condition} order by ${filters.sort} ${filters.dir} nulls last, id ${limit}`,
    params.values,
  );
  return { rows, total: count.rows[0].total, page: filters.page, page_size: PAGE_SIZE };
}

export async function getAsset(client, id) {
  const { rows } = await client.query('select * from asset_overview where id = $1', [id]);
  if (!rows[0]) throw notFound('Asset');
  return rows[0];
}

export async function getAssetDetail({ db }, id) {
  const asset = await getAsset(db, id);
  const [assignments, moves, maintenance, attachments] = await Promise.all([
    db.query(`select s.*, p.full_name, p.employee_code, p.department from assignments s
              join people p on p.id = s.person_id where s.asset_id = $1 order by s.issued_on desc, s.id desc`, [id]),
    db.query(`select m.*, f.name as from_name, t.name as to_name from location_moves m
              left join location_names f on f.id = m.from_location_id
              join location_names t on t.id = m.to_location_id
              where m.asset_id = $1 order by m.moved_on desc, m.id desc`, [id]),
    db.query(`select m.*, v.name as vendor_name from maintenance m left join vendors v on v.id = m.vendor_id
              where m.asset_id = $1 order by m.opened_on desc, m.id desc`, [id]),
    db.query(`select id, category, file_name, mime_type, size_bytes, uploaded_by, created_at
              from attachments where asset_id = $1 order by id desc`, [id]),
  ]);
  return {
    ...asset,
    assignments: assignments.rows,
    moves: moves.rows,
    maintenance: maintenance.rows,
    attachments: attachments.rows,
  };
}

export async function getAssetHistory({ db }, id) {
  await getAsset(db, id);
  const { rows } = await db.query('select * from audit_log where asset_id = $1 order by id desc limit 200', [id]);
  return withNames(db, rows);
}

/* ---- Helpers for changes ---- */

/** Locks the asset so two people cannot change its custody or state at the same moment. */
async function lockAsset(tx, id) {
  const { rows } = await tx.query('select * from assets where id = $1 for update', [id]);
  if (!rows[0]) throw notFound('Asset');
  return rows[0];
}

export async function lockActiveAsset(tx, id) {
  const asset = await lockAsset(tx, id);
  if (asset.lifecycle !== 'active') throw conflict(`This asset is marked as ${asset.lifecycle}. Restore it first.`);
  return asset;
}

async function openAssignment(tx, assetId) {
  const { rows } = await tx.query(
    `select s.*, p.full_name from assignments s join people p on p.id = s.person_id
     where s.asset_id = $1 and s.returned_on is null`, [assetId]);
  return rows[0];
}

export function notInFuture(config, field, value) {
  if (value && value > today(config)) throw invalid({ [field]: 'The date cannot be in the future.' });
}

async function requireActive(tx, table, id, field, label) {
  const { rows } = await tx.query(`select * from ${table} where id = $1`, [id]);
  if (!rows[0]) throw invalid({ [field]: `This ${label} no longer exists.` });
  if (!rows[0].active) throw invalid({ [field]: `This ${label} is inactive.` });
  return rows[0];
}

/* ---- Create and edit ---- */

/** Runs inside a transaction so that the CSV import can create many assets at once. */
export async function createAsset(tx, config, input) {
  const type = await requireActive(tx, 'asset_types', input.type_id, 'type_id', 'asset type');
  if (input.location_id) await requireActive(tx, 'locations', input.location_id, 'location_id', 'location');
  const asset = await insertRow(tx, 'assets', {
    type_id: input.type_id,
    make: input.make,
    model: input.model,
    serial_number: input.serial_number,
    condition: input.condition,
    location_id: input.location_id,
    notes: input.notes,
    custom_values: JSON.stringify(checkCustomValues(type.fields, input.custom_values)),
  });
  if (input.location_id) {
    await insertRow(tx, 'location_moves', {
      asset_id: asset.id, to_location_id: input.location_id, moved_on: today(config), reason: 'Initial location',
    });
  }
  if (input.purchase) {
    notInFuture(config, 'purchase.purchase_date', input.purchase.purchase_date);
    await insertRow(tx, 'purchases', { asset_id: asset.id, ...input.purchase });
  }
  return asset;
}

export async function updateAsset(tx, id, input) {
  const asset = await lockAsset(tx, id);
  const { rows } = await tx.query('select fields from asset_types where id = $1', [asset.type_id]);
  return updateRow(tx, 'assets', id, {
    ...input,
    custom_values: JSON.stringify(checkCustomValues(rows[0].fields, input.custom_values, asset.custom_values)),
  });
}

export async function savePurchase(tx, config, id, input) {
  await lockAsset(tx, id);
  notInFuture(config, 'purchase_date', input.purchase_date);
  const { rows } = await tx.query('select id from purchases where asset_id = $1', [id]);
  return rows[0]
    ? updateRow(tx, 'purchases', rows[0].id, input)
    : insertRow(tx, 'purchases', { asset_id: id, ...input });
}

/* ---- Custody ---- */

export async function issueAsset(tx, config, id, input) {
  await lockActiveAsset(tx, id);
  const current = await openAssignment(tx, id);
  if (current) throw conflict(`This asset is already issued to ${current.full_name}.`);
  await requireActive(tx, 'people', input.person_id, 'person_id', 'person');
  notInFuture(config, 'issued_on', input.issued_on);
  const { rows } = await tx.query('select max(returned_on) as last from assignments where asset_id = $1', [id]);
  if (rows[0].last && input.issued_on < rows[0].last) {
    throw invalid({ issued_on: `This asset was with someone else until ${rows[0].last}.` });
  }
  await updateRow(tx, 'assets', id, { condition: input.issue_condition });
  return insertRow(tx, 'assignments', { asset_id: id, ...input });
}

async function closeAssignment(tx, config, id, { returned_on, return_condition, notes }, dateField) {
  const current = await openAssignment(tx, id);
  if (!current) throw conflict('This asset is not issued to anyone.');
  notInFuture(config, dateField, returned_on);
  if (returned_on < current.issued_on) throw invalid({ [dateField]: `It was issued on ${current.issued_on}. Use that date or later.` });
  await updateRow(tx, 'assignments', current.id, {
    returned_on, return_condition, notes: [current.notes, notes].filter(Boolean).join(' | '),
  });
  await updateRow(tx, 'assets', id, { condition: return_condition });
  return current;
}

export async function returnAsset(tx, config, id, input) {
  await lockAsset(tx, id);
  return closeAssignment(tx, config, id, input, 'returned_on');
}

/** Closes the old custody record and opens the new one in the same transaction. */
export async function transferAsset(tx, config, id, input) {
  await lockActiveAsset(tx, id);
  await requireActive(tx, 'people', input.person_id, 'person_id', 'person');
  const previous = await closeAssignment(tx, config, id, {
    returned_on: input.transferred_on, return_condition: input.condition, notes: '',
  }, 'transferred_on');
  if (previous.person_id === input.person_id) throw invalid({ person_id: 'This person already has the asset.' });
  return insertRow(tx, 'assignments', {
    asset_id: id,
    person_id: input.person_id,
    issued_on: input.transferred_on,
    issue_condition: input.condition,
    notes: [`Transferred from ${previous.full_name}`, input.notes].filter(Boolean).join(' | '),
  });
}

/* ---- Location and lifecycle ---- */

export async function moveAsset(tx, config, id, input) {
  const asset = await lockActiveAsset(tx, id);
  if (asset.location_id === input.to_location_id) throw invalid({ to_location_id: 'The asset is already at this location.' });
  await requireActive(tx, 'locations', input.to_location_id, 'to_location_id', 'location');
  notInFuture(config, 'moved_on', input.moved_on);
  await updateRow(tx, 'assets', id, { location_id: input.to_location_id });
  return insertRow(tx, 'location_moves', { asset_id: id, from_location_id: asset.location_id, ...input });
}

export async function retireAsset(tx, config, id, input) {
  await lockActiveAsset(tx, id);
  notInFuture(config, 'lifecycle_date', input.lifecycle_date);
  // A lost asset keeps its last custodian on record. A retired one must be returned first.
  if (input.lifecycle === 'retired') {
    const current = await openAssignment(tx, id);
    if (current) throw conflict(`Return the asset from ${current.full_name} before retiring it.`);
    const { rows } = await tx.query('select 1 from maintenance where asset_id = $1 and closed_on is null limit 1', [id]);
    if (rows[0]) throw conflict('Close the open repairs before retiring this asset.');
  }
  return updateRow(tx, 'assets', id, input);
}

export async function restoreAsset(tx, id) {
  const asset = await lockAsset(tx, id);
  if (asset.lifecycle === 'active') throw conflict('This asset is already active.');
  return updateRow(tx, 'assets', id, { lifecycle: 'active', lifecycle_date: null, lifecycle_note: '' });
}
