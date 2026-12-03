-- =====================================================================
-- PayGuard weekly MIS: one function that returns the management summary as JSON.
-- Run after 07. Safe to re-run. n8n calls it every Monday (see guide).
--   select weekly_mis('2026-11-29');
-- Figures come from the latest check results, so run_all_checks() first.
-- =====================================================================
create or replace function weekly_mis(p_as_on date default current_date) returns jsonb
language sql stable as $$
select jsonb_build_object(
  'as_on', p_as_on,
  'invoices_total', (select count(*) from invoices),
  'by_band', (select coalesce(jsonb_object_agg(b, c), '{}'::jsonb)
                from (select coalesce(risk_band,'unchecked') b, count(*) c from invoices group by 1) x),
  'itc_at_risk', (select coalesce(sum(i.cgst + i.sgst + i.igst), 0)
                    from invoices i join invoice_checks c on c.invoice_id = i.id
                   where c.rule_code = 'R02_GSTR2B' and c.result = 'fail'),
  'msme_overdue_count', (select count(*) from invoices i join vendors v on v.id = i.vendor_id
                          where v.is_msme and i.payment_status = 'unpaid' and i.msme_due_date < p_as_on),
  'msme_overdue_amount', (select coalesce(sum(i.total_amount), 0) from invoices i join vendors v on v.id = i.vendor_id
                           where v.is_msme and i.payment_status = 'unpaid' and i.msme_due_date < p_as_on),
  'msme_due_7d_count', (select count(*) from invoices i join vendors v on v.id = i.vendor_id
                         where v.is_msme and i.payment_status = 'unpaid'
                           and i.msme_due_date between p_as_on and p_as_on + 7),
  'msme_due_7d_amount', (select coalesce(sum(i.total_amount), 0) from invoices i join vendors v on v.id = i.vendor_id
                          where v.is_msme and i.payment_status = 'unpaid'
                            and i.msme_due_date between p_as_on and p_as_on + 7),
  'tds_exceptions', (select count(*) from invoice_checks where rule_code = 'R07_TDS' and result <> 'pass'),
  'duplicates', (select count(*) from invoice_checks where rule_code = 'R03_DUPLICATE' and result = 'fail'),
  'top_vendors', (select coalesce(jsonb_agg(t), '[]'::jsonb) from (
                    select v.name as vendor, count(*) as exceptions
                      from invoice_checks c join invoices i on i.id = c.invoice_id
                      join vendors v on v.id = i.vendor_id
                     where c.result <> 'pass'
                     group by v.name order by 2 desc, 1 limit 5) t)
);
$$;
revoke all on function weekly_mis(date) from public, anon, authenticated;
grant execute on function weekly_mis(date) to service_role;
notify pgrst, 'reload schema';
