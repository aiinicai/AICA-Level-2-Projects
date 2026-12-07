-- MSME Compliance Hub · 0017 credit memos / debit notes
-- A credit memo against an invoice (mode DEBIT_NOTE) reduces the amount payable from the start: it is not
-- a late payment, so it carries no Sec 16 interest and does not set the payment date of the invoice.

create or replace function app.invoice_payments(p_invoice_id bigint) returns jsonb
language sql stable security definer set search_path = public as $$
  select coalesce(jsonb_agg(jsonb_build_object(
           'date', case when a.mode = 'DEBIT_NOTE' and i.appointed_day is not null
                        then least(a.clearing_date, i.appointed_day) else a.clearing_date end,
           'amount', a.amount) order by a.clearing_date), '[]'::jsonb)
  from public.payment_allocation a join public.invoice i on i.id = a.invoice_id
  where a.invoice_id = p_invoice_id
$$;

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
  left join lateral (select sum(a.amount) total,
                            max(a.clearing_date) filter (where a.mode <> 'DEBIT_NOTE') last_date   -- credit memos are not payments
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
