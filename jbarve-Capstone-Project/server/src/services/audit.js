import { createParams } from '../lib/db.js';

const PAGE = 50;

export async function findAudit({ db }, { table, page, all }) {
  const params = createParams();
  const condition = table ? `where l.table_name = ${params.add(table)}` : '';
  const count = await db.query(`select count(*)::integer as total from audit_log l ${condition}`, params.values);
  const { rows } = await db.query(
    `select l.*, a.asset_number from audit_log l left join assets a on a.id = l.asset_id ${condition}
     order by l.id desc ${all ? '' : `limit ${PAGE} offset ${(page - 1) * PAGE}`}`, params.values);
  return { rows: await withNames(db, rows), total: count.rows[0].total, page, page_size: PAGE };
}

// Which list each stored id refers to.
const REFERENCES = {
  person_id: ['person', 'select id, full_name as name from people'],
  vendor_id: ['vendor', 'select id, name from vendors'],
  type_id: ['type', 'select id, name from asset_types'],
  location_id: ['location', 'select id, name from location_names'],
  from_location_id: ['from', 'select id, name from location_names'],
  to_location_id: ['to', 'select id, name from location_names'],
};

/** Shows names in place of ids, so a change reads "person: Asha" and not "person_id: 3". */
export async function withNames(db, rows) {
  const names = {};
  for (const [column, [, sql]] of Object.entries(REFERENCES)) {
    if (rows.some((row) => row.old_data?.[column] || row.new_data?.[column])) {
      names[column] = new Map((await db.query(sql)).rows.map((row) => [row.id, row.name]));
    }
  }
  const translate = (data) => data && Object.fromEntries(Object.entries(data).map(([key, value]) => (
    REFERENCES[key] ? [REFERENCES[key][0], value === null ? null : names[key]?.get(value) ?? value] : [key, value]
  )));
  return rows.map((row) => ({ ...row, old_data: translate(row.old_data), new_data: translate(row.new_data) }));
}
