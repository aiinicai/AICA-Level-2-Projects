import { createParams, insertRow, updateRow } from '../lib/db.js';
import { notFound } from '../lib/errors.js';
import { lockActiveAsset, notInFuture, PAGE_SIZE } from './assets.js';

export async function findMaintenance({ db }, filters) {
  const params = createParams();
  const where = [];
  if (filters.state) where.push(`m.closed_on is ${filters.state === 'open' ? 'null' : 'not null'}`);
  if (filters.vendor_id) where.push(`m.vendor_id = ${params.add(filters.vendor_id)}`);
  if (filters.from) where.push(`m.opened_on >= ${params.add(filters.from)}`);
  if (filters.to) where.push(`m.opened_on <= ${params.add(filters.to)}`);
  const condition = where.length ? `where ${where.join(' and ')}` : '';
  const totals = await db.query(
    `select count(*)::integer as total, coalesce(sum(m.cost), 0) as cost from maintenance m ${condition}`, params.values);
  const { rows } = await db.query(
    `select m.*, a.asset_number, a.make, a.model, v.name as vendor_name
     from maintenance m join assets a on a.id = m.asset_id left join vendors v on v.id = m.vendor_id
     ${condition} order by m.closed_on is not null, m.opened_on desc, m.id desc
     ${filters.all ? '' : `limit ${PAGE_SIZE} offset ${(filters.page - 1) * PAGE_SIZE}`}`, params.values);
  return { rows, ...totals.rows[0], page: filters.page, page_size: PAGE_SIZE };
}

export async function createMaintenance(tx, config, assetId, input) {
  await lockActiveAsset(tx, assetId);
  notInFuture(config, 'opened_on', input.opened_on);
  notInFuture(config, 'closed_on', input.closed_on);
  return insertRow(tx, 'maintenance', { asset_id: assetId, ...input });
}

export async function updateMaintenance(tx, config, id, input) {
  const { rows } = await tx.query('select asset_id from maintenance where id = $1', [id]);
  if (!rows[0]) throw notFound('Repair');
  // A repair may be edited on a retired asset, but not left open on one.
  if (!input.closed_on) await lockActiveAsset(tx, rows[0].asset_id);
  notInFuture(config, 'opened_on', input.opened_on);
  notInFuture(config, 'closed_on', input.closed_on);
  return updateRow(tx, 'maintenance', id, input);
}
