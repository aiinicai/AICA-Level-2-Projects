-- MSME Compliance Hub · 0016 rate history back to April 2016 + refresh that survives one bad invoice
-- Cause: an invoice due on 14-Jan-2023 had no approved rate (history started 8-Feb-2023), and the error
-- stopped the whole refresh. Bank rate = MSF rate. VERIFY against RBI MPC statements before relying on it.

insert into public.rate_master (effective_from, repo_rate, msf_spread, bank_rate, multiplier, reference, status, approved_at) values
  ('2016-04-05', 6.50, 0.50, 7.00, 3, 'MPC 2016-04-05 (seed – verify)', 'APPROVED', now()),
  ('2016-10-04', 6.25, 0.50, 6.75, 3, 'MPC 2016-10-04 (seed – verify)', 'APPROVED', now()),
  ('2017-04-06', 6.25, 0.25, 6.50, 3, 'MPC 2017-04-06 (seed – verify)', 'APPROVED', now()),
  ('2017-08-02', 6.00, 0.25, 6.25, 3, 'MPC 2017-08-02 (seed – verify)', 'APPROVED', now()),
  ('2018-06-06', 6.25, 0.25, 6.50, 3, 'MPC 2018-06-06 (seed – verify)', 'APPROVED', now()),
  ('2018-08-01', 6.50, 0.25, 6.75, 3, 'MPC 2018-08-01 (seed – verify)', 'APPROVED', now()),
  ('2019-02-07', 6.25, 0.25, 6.50, 3, 'MPC 2019-02-07 (seed – verify)', 'APPROVED', now()),
  ('2019-04-04', 6.00, 0.25, 6.25, 3, 'MPC 2019-04-04 (seed – verify)', 'APPROVED', now()),
  ('2019-06-06', 5.75, 0.25, 6.00, 3, 'MPC 2019-06-06 (seed – verify)', 'APPROVED', now()),
  ('2019-08-07', 5.40, 0.25, 5.65, 3, 'MPC 2019-08-07 (seed – verify)', 'APPROVED', now()),
  ('2019-10-04', 5.15, 0.25, 5.40, 3, 'MPC 2019-10-04 (seed – verify)', 'APPROVED', now()),
  ('2020-03-27', 4.40, 0.25, 4.65, 3, 'MPC 2020-03-27 (seed – verify)', 'APPROVED', now()),
  ('2020-05-22', 4.00, 0.25, 4.25, 3, 'MPC 2020-05-22 (seed – verify)', 'APPROVED', now()),
  ('2022-05-04', 4.40, 0.25, 4.65, 3, 'MPC 2022-05-04 (seed – verify)', 'APPROVED', now()),
  ('2022-06-08', 4.90, 0.25, 5.15, 3, 'MPC 2022-06-08 (seed – verify)', 'APPROVED', now()),
  ('2022-08-05', 5.40, 0.25, 5.65, 3, 'MPC 2022-08-05 (seed – verify)', 'APPROVED', now()),
  ('2022-09-30', 5.90, 0.25, 6.15, 3, 'MPC 2022-09-30 (seed – verify)', 'APPROVED', now()),
  ('2022-12-07', 6.25, 0.25, 6.50, 3, 'MPC 2022-12-07 (seed – verify)', 'APPROVED', now())
on conflict (effective_from) do nothing;

alter table public.invoice add column if not exists interest_note text;

create or replace function app.refresh_invoices(p_as_of date default current_date, p_ids bigint[] default null,
  p_with_interest boolean default true)
returns int language plpgsql security definer set search_path = public as $$
declare
  def_days int := app.setting_int('default_credit_days', 15);
  max_days int := app.setting_int('max_credit_days', 45);
  win int := app.setting_int('alert_window_days', 7);
  fy0 date := app.fy_start_of(p_as_of);
  n int; r record; msg text;
begin
  -- 1 acceptance, appointed day, MSME status at supply date, payments
  update public.invoice i set
    acceptance_date = x.acc_date,
    acceptance_source = x.acc_src,
    credit_days = least(coalesce(i.agreed_credit_days, def_days), max_days),
    appointed_day = x.acc_date + least(coalesce(i.agreed_credit_days, def_days), max_days),
    msme_status = s.status, msme_class = s.class,
    in_scope = app.in_scope(s.status, s.class),
    paid_amount = coalesce(pay.total, 0),
    outstanding = i.net_payable - coalesce(pay.total, 0),
    last_payment_date = pay.last_date,
    updated_at = now()
  from public.invoice i2
  left join public.vendor_bp bp on bp.bp_number = i2.bp_number
  cross join lateral (
    select case
             when i2.objection_date is not null
                  and i2.objection_date <= coalesce(i2.delivery_date, i2.invoice_date) + 15
               then i2.defect_cleared_date
             else coalesce(i2.delivery_date, i2.invoice_date) end as acc_date,
           case
             when i2.objection_date is not null
                  and i2.objection_date <= coalesce(i2.delivery_date, i2.invoice_date) + 15
               then case when i2.defect_cleared_date is null then null else 'DEFECT_CLEARED' end
             when i2.delivery_date is not null then 'DELIVERY'
             else 'INVOICE_DATE_FALLBACK' end as acc_src) x
  cross join lateral app.derive_status(bp.udyam_no, coalesce(i2.delivery_date, i2.invoice_date)) s
  left join lateral (select sum(a.amount) total, max(a.clearing_date) last_date
                       from public.payment_allocation a where a.invoice_id = i2.id) pay on true
  where i.id = i2.id and (p_ids is null or i.id = any(p_ids));

  -- 2 status and day counts
  update public.invoice i set
    status = case
      when not i.in_scope then 'OUT_OF_SCOPE'
      when i.appointed_day is null then 'NO_ACCEPTANCE'
      when i.outstanding <= 0.5 then case when i.last_payment_date is null or i.last_payment_date <= i.appointed_day
                                          then 'PAID_ON_TIME' else 'PAID_LATE' end
      when p_as_of > i.appointed_day then 'OVERDUE'
      when i.appointed_day - p_as_of <= win then 'DUE_SOON'
      else 'NOT_DUE' end,
    days_overdue = case
      when i.appointed_day is null then 0
      when i.outstanding > 0.5 then greatest(p_as_of - i.appointed_day, 0)
      when i.last_payment_date > i.appointed_day then i.last_payment_date - i.appointed_day
      else 0 end,
    days_to_due = case when i.appointed_day is null then null else i.appointed_day - p_as_of end
  where (p_ids is null or i.id = any(p_ids));
  get diagnostics n = row_count;

  -- 3 cached interest (to date and up to the start of the FY) for delayed items
  if not p_with_interest then return n; end if;
  update public.invoice set interest_to_date = 0, interest_before_fy = 0, interest_note = null
   where (p_ids is null or id = any(p_ids)) and status not in ('OVERDUE','PAID_LATE')
     and (interest_to_date <> 0 or interest_before_fy <> 0);
  for r in select id, outstanding, last_payment_date from public.invoice
            where (p_ids is null or id = any(p_ids)) and status in ('OVERDUE','PAID_LATE') loop
    begin
      update public.invoice set
        interest_to_date = round(app.invoice_interest_total(r.id,
                             case when r.outstanding > 0.5 then p_as_of else r.last_payment_date end), 2),
        interest_before_fy = round(app.invoice_interest_total(r.id,
                             least(fy0 - 1, case when r.outstanding > 0.5 then p_as_of else r.last_payment_date end)), 2),
        interest_note = null
      where id = r.id;
    exception when others then
      -- one bad invoice (e.g. no approved rate for its period) must not stop the refresh of all others
      get stacked diagnostics msg = message_text;
      update public.invoice set interest_note = msg where id = r.id;
    end;
  end loop;
  return n;
end $$;

select app.request_refresh();
