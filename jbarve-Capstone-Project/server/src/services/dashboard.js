import { today } from '../config.js';

/** "In use" means not retired and not lost. Status counts include every asset. */
export async function getDashboard({ db, config }) {
  const now = today(config);
  const [totals, byStatus, byType, byLocation, warranties, openRepairs, spend] = await Promise.all([
    db.query(`select count(*)::integer as assets, coalesce(sum(total), 0) as value from asset_overview where lifecycle = 'active'`),
    db.query('select status, count(*)::integer as count from asset_overview group by status'),
    db.query(`select type_id as id, type_name as label, count(*)::integer as count from asset_overview
              where lifecycle = 'active' group by 1, 2 order by 3 desc, 2`),
    db.query(`select location_id as id, coalesce(location_name, 'No location') as label, count(*)::integer as count
              from asset_overview where lifecycle = 'active' group by 1, 2 order by 3 desc, 2`),
    db.query(`select id, asset_number, make, model, custodian_name, warranty_end, warranty_end - $1::date as days_left
              from asset_overview where lifecycle = 'active' and warranty_end between $1::date and $1::date + 90
              order by warranty_end, id`, [now]),
    db.query(`select m.id, m.asset_id, a.asset_number, a.make, a.model, m.issue, m.opened_on, $1::date - m.opened_on as days_open
              from maintenance m join assets a on a.id = m.asset_id where m.closed_on is null order by m.opened_on, m.id`, [now]),
    db.query(`select to_char(month, 'YYYY-MM') as month,
                (select coalesce(sum(cost), 0) from maintenance
                 where opened_on >= month and opened_on < month + interval '1 month') as cost
              from generate_series(date_trunc('month', $1::date::timestamp) - interval '11 months',
                                   date_trunc('month', $1::date::timestamp), interval '1 month') as month
              order by month`, [now]),
  ]);

  return {
    ...totals.rows[0],
    by_status: Object.fromEntries(byStatus.rows.map((row) => [row.status, row.count])),
    by_type: byType.rows,
    by_location: byLocation.rows,
    warranties: warranties.rows,
    open_repairs: openRepairs.rows,
    repair_spend: spend.rows,
  };
}
