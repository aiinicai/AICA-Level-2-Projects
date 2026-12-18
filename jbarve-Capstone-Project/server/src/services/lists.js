import { insertRow, updateRow } from '../lib/db.js';
import { conflict, notFound } from '../lib/errors.js';

/** The four simple lists. "adminOnly" marks those that only an Admin may change. */
export const LISTS = {
  'asset-types': {
    table: 'asset_types',
    adminOnly: true,
    select: `select t.id, t.name, t.code, t.fields, t.active,
      (select count(*)::integer from assets a where a.type_id = t.id) as asset_count
      from asset_types t order by t.name`,
  },
  locations: {
    table: 'locations',
    adminOnly: true,
    select: `select l.*, n.name,
      (select count(*)::integer from assets a where a.location_id = l.id and a.lifecycle = 'active') as asset_count
      from locations l join location_names n on n.id = l.id order by n.name`,
  },
  vendors: {
    table: 'vendors',
    select: `select v.*,
      (select count(*)::integer from purchases p where p.vendor_id = v.id) as asset_count,
      (select coalesce(sum(total), 0) from purchases p where p.vendor_id = v.id) as purchase_total,
      (select coalesce(sum(cost), 0) from maintenance m where m.vendor_id = v.id) as repair_total
      from vendors v order by v.name`,
  },
  people: {
    table: 'people',
    select: `select p.*,
      (select count(*)::integer from assignments s where s.person_id = p.id and s.returned_on is null) as asset_count
      from people p order by p.full_name`,
  },
};

const toRow = (input) => (input.fields ? { ...input, fields: JSON.stringify(input.fields) } : input);

export const readList = async (db, list) => (await db.query(list.select)).rows;

export const createItem = (tx, list, input) => insertRow(tx, list.table, toRow(input));

export async function updateItem(tx, list, id, input) {
  if (list.table === 'people' && !input.active) {
    const { rows } = await tx.query('select count(*)::integer as held from assignments where person_id = $1 and returned_on is null', [id]);
    if (rows[0].held) throw conflict(`This person still holds ${rows[0].held} asset(s). Return or transfer them first.`);
  }
  const row = await updateRow(tx, list.table, id, toRow(input));
  if (!row) throw notFound('Record');
  return row;
}
