-- MSME Compliance Hub · 0005 disclosure reports
-- Each app.rpt_* returns {report_code,title,params,generated_at,columns,rows,summary,notes}.

create or replace function app.rpt(p_code text, p_title text, p_params jsonb, p_columns jsonb, p_rows jsonb,
  p_summary jsonb, p_notes jsonb) returns jsonb
language sql immutable as $$
  select jsonb_build_object('report_code', p_code, 'title', p_title, 'params', p_params, 'generated_at', now(),
    'columns', p_columns, 'rows', coalesce(p_rows, '[]'::jsonb), 'summary', coalesce(p_summary, '{}'::jsonb),
    'notes', coalesce(p_notes, '[]'::jsonb))
$$;

create or replace function app.col(k text, l text, t text default 'text') returns jsonb
language sql immutable as $$ select jsonb_build_object('key', k, 'label', l, 'type', t) $$;

create or replace function app.vis_invoices(p_company text)
returns setof public.invoice language sql stable security definer set search_path = public as $$
  select * from public.invoice i where (p_company is null or i.company_code = p_company) and app.can_see(i.company_code, i.plant)
$$;

-- ───── Schedule III ageing (from due date) ─────
create or replace function app.rpt_ageing(p jsonb) returns jsonb
language plpgsql stable security definer set search_path = public as $$
declare d date := coalesce((p->>'as_on')::date, current_date); rows jsonb;
begin
  with o as (
    select case when i.in_scope then 'MSME (micro & small)' else 'Others' end cat, i.dispute_flag,
           app.age_bucket(i.appointed_day, d) b, app.outstanding_at(i.id, d) amt
    from app.vis_invoices(p->>'company_code') i where i.invoice_date <= d)
  select jsonb_agg(x order by cat, dispute_flag) into rows from (
    select cat, dispute_flag,
           jsonb_build_object('category', cat, 'disputed', case when dispute_flag then 'Disputed' else 'Undisputed' end,
             'unbilled', 0,
             'not_due', coalesce(sum(amt) filter (where b = 'Not due'), 0), 'lt_1', coalesce(sum(amt) filter (where b = '< 1 yr'), 0),
             'y1_2', coalesce(sum(amt) filter (where b = '1-2 yrs'), 0), 'y2_3', coalesce(sum(amt) filter (where b = '2-3 yrs'), 0),
             'gt_3', coalesce(sum(amt) filter (where b = '> 3 yrs'), 0), 'total', sum(amt)) x
    from o where amt > 0.5 group by cat, dispute_flag) g;
  return app.rpt('AGEING', 'Trade payables ageing schedule (Schedule III)', p,
    jsonb_build_array(app.col('category','Category'), app.col('disputed','Disputed?'), app.col('unbilled','Unbilled','amount'),
      app.col('not_due','Not due','amount'), app.col('lt_1','Less than 1 year','amount'), app.col('y1_2','1-2 years','amount'),
      app.col('y2_3','2-3 years','amount'), app.col('gt_3','More than 3 years','amount'), app.col('total','Total','amount')),
    rows,
    jsonb_build_object('as_on', d, 'msme_total', (select coalesce(sum((r->>'total')::numeric), 0) from jsonb_array_elements(coalesce(rows,'[]')) r
                                                    where r->>'category' like 'MSME%')),
    jsonb_build_array('Ageing is from the due date (appointed day) as required by Schedule III.',
      'MSME row is restricted to micro and small enterprises (and medium within the 3-year window) so it agrees with the Sec 22 note.',
      'Unbilled dues (GR/IR) are not loaded into the Hub; take them from SAP.',
      '"Others" covers only the non-MSME invoices loaded into the Hub.'));
end $$;

-- ───── MSMED Act Sec 22 note ─────
create or replace function app.rpt_sec22(p jsonb) returns jsonb
language plpgsql stable security definer set search_path = public as $$
declare
  fe date := coalesce((p->>'fy_end')::date, (app.fy_start_of(current_date) + interval '1 year' - interval '1 day')::date);
  fs date := (fe - interval '1 year' + interval '1 day')::date;
  c text := p->>'company_code';
  p_unpaid numeric; i_unpaid numeric; i_paid numeric; paid_late numeric; i_delay numeric; i_total numeric; i_paid_all numeric;
  rows jsonb;
begin
  select coalesce(sum(app.outstanding_at(i.id, fe)), 0),
         coalesce(sum(app.invoice_interest_total(i.id, fe)) filter (where i.appointed_day < fe), 0)
    into p_unpaid, i_unpaid
    from app.vis_invoices(c) i where i.in_scope and i.invoice_date <= fe and app.outstanding_at(i.id, fe) > 0.5;

  select coalesce(sum(ip.amount), 0) into i_paid from public.interest_payment ip
   where ip.paid_on between fs and fe
     and (c is null or exists (select 1 from public.invoice i where i.bp_number = ip.bp_number and i.company_code = c));

  select coalesce(sum(a.amount), 0) into paid_late from public.payment_allocation a
   join app.vis_invoices(c) i on i.id = a.invoice_id
   where i.in_scope and a.clearing_date between fs and fe and a.clearing_date > i.appointed_day;

  -- interest for the year on items paid late and fully settled during the year
  select coalesce(sum(app.invoice_interest_total(i.id, i.last_payment_date)
                    - app.invoice_interest_total(i.id, least(fs - 1, i.last_payment_date))), 0) into i_delay
    from app.vis_invoices(c) i
   where i.in_scope and i.status = 'PAID_LATE' and i.last_payment_date between fs and fe;

  select coalesce(sum(app.invoice_interest_total(i.id, least(fe, coalesce(case when app.outstanding_at(i.id, fe) > 0.5 then null else i.last_payment_date end, fe)))), 0)
    into i_total from app.vis_invoices(c) i where i.in_scope and i.appointed_day < fe;
  select coalesce(sum(ip.amount), 0) into i_paid_all from public.interest_payment ip where ip.paid_on <= fe
     and (c is null or exists (select 1 from public.invoice i where i.bp_number = ip.bp_number and i.company_code = c));

  rows := jsonb_build_array(
    jsonb_build_object('line', '(i)(a)', 'particulars', 'Principal amount remaining unpaid to suppliers at the end of the year', 'amount', p_unpaid),
    jsonb_build_object('line', '(i)(b)', 'particulars', 'Interest due thereon remaining unpaid at the end of the year', 'amount', round(i_unpaid, 2)),
    jsonb_build_object('line', '(ii)(a)', 'particulars', 'Interest paid under Sec 16 during the year', 'amount', i_paid),
    jsonb_build_object('line', '(ii)(b)', 'particulars', 'Amount of payments made to suppliers beyond the appointed day during the year', 'amount', paid_late),
    jsonb_build_object('line', '(iii)', 'particulars', 'Interest due and payable for the period of delay (paid beyond the appointed day during the year) without adding the interest specified under the Act', 'amount', round(i_delay, 2)),
    jsonb_build_object('line', '(iv)', 'particulars', 'Interest accrued and remaining unpaid at the end of the year', 'amount', round(greatest(i_total - i_paid_all, 0), 2)),
    jsonb_build_object('line', '(v)', 'particulars', 'Further interest remaining due and payable in succeeding years until paid (disallowed u/s 23)', 'amount', round(greatest(i_total - i_paid_all, 0), 2)));
  return app.rpt('SEC22', 'MSMED Act Sec 22 disclosure', p,
    jsonb_build_array(app.col('line','Line'), app.col('particulars','Particulars'), app.col('amount','Amount (₹)','amount')),
    rows, jsonb_build_object('fy_start', fs, 'fy_end', fe, 'principal_unpaid', p_unpaid),
    jsonb_build_array('Population: suppliers that were micro or small (or medium within the 3-year window) on the supply date.',
      'Includes capital creditors; add any MSE dues not loaded into the Hub.',
      'Line (v) shows the cumulative unpaid interest carried forward for the Sec 23 disallowance; agree presentation with the statutory auditors.',
      'Interest per Sec 16: compound, monthly rests, 3 × bank rate in force for each period (rate master).'));
end $$;

-- ───── Form MSME-1 (half-yearly) ─────
create or replace function app.rpt_msme1(p jsonb) returns jsonb
language plpgsql stable security definer set search_path = public as $$
declare
  h text := coalesce(p->>'half', to_char(current_date, 'YYYY') || '-H1');
  y int := left(h, 4)::int;
  pf date := case when right(h, 2) = 'H1' then make_date(y, 4, 1) else make_date(y, 10, 1) end;
  pt date := case when right(h, 2) = 'H1' then make_date(y, 9, 30) else make_date(y + 1, 3, 31) end;
  rows jsonb;
begin
  with it as (
    select i.*, i.acceptance_date + 45 as d45, bp.udyam_no, bp.pan, coalesce(v.enterprise_name, bp.vendor_name) vname,
           (select rc.description from public.action_task t left join public.reason_code rc on rc.code = t.reason_code
             where t.invoice_id = i.id and t.reason_code is not null order by t.updated_at desc limit 1) reason
    from app.vis_invoices(p->>'company_code') i
    left join public.vendor_bp bp on bp.bp_number = i.bp_number
    left join public.vendor v on v.udyam_no = bp.udyam_no
    where i.in_scope and i.acceptance_date is not null and i.acceptance_date + 45 < pt
      and app.outstanding_at(i.id, greatest(i.acceptance_date + 45, pf)) > 0.5)
  select jsonb_agg(jsonb_build_object('supplier', vname, 'pan', pan, 'udyam_no', udyam_no, 'doc_no', doc_no,
           'invoice_date', invoice_date, 'acceptance_date', acceptance_date,
           'amount_due', app.outstanding_at(id, greatest(d45, pf)),
           'due_from', appointed_day, 'over_45_from', d45 + 1,
           'paid_on', case when outstanding <= 0.5 then last_payment_date end,
           'outstanding_at_half_end', app.outstanding_at(id, pt),
           'reason', coalesce(reason, case when dispute_flag then 'Dispute' else hold_reason end)) order by vname, invoice_date)
    into rows from it;
  return app.rpt('MSME1', 'Form MSME-1: dues to micro & small suppliers pending beyond 45 days', p,
    jsonb_build_array(app.col('supplier','Supplier'), app.col('pan','PAN'), app.col('udyam_no','Udyam no.'),
      app.col('doc_no','Document'), app.col('invoice_date','Invoice date','date'), app.col('acceptance_date','Acceptance','date'),
      app.col('amount_due','Amount due','amount'), app.col('due_from','Date from which due','date'),
      app.col('over_45_from','Pending > 45 days from','date'), app.col('paid_on','Paid on','date'),
      app.col('outstanding_at_half_end','Outstanding at half-year end','amount'), app.col('reason','Reason for delay')),
    rows,
    jsonb_build_object('period_from', pf, 'period_to', pt, 'filing_due', case when right(h,2) = 'H1' then make_date(y, 10, 31) else make_date(y + 1, 4, 30) end,
      'suppliers', (select count(distinct r->>'udyam_no') from jsonb_array_elements(coalesce(rows,'[]')) r),
      'total_amount', (select coalesce(sum((r->>'amount_due')::numeric), 0) from jsonb_array_elements(coalesce(rows,'[]')) r)),
    jsonb_build_array('Covers MSE items that were pending more than 45 days from acceptance at any time in the half-year.',
      'Nil return still required? Check the MCA order; file only if any item is listed.',
      'Fill "Reason for delay" in the action queue before filing.'));
end $$;

-- ───── Sec 43B(h) / Sec 37(2)(g) ─────
create or replace function app.rpt_43bh(p jsonb) returns jsonb
language plpgsql stable security definer set search_path = public as $$
declare
  fe date := coalesce((p->>'fy_end')::date, (app.fy_start_of(current_date) + interval '1 year' - interval '1 day')::date);
  fs date := (fe - interval '1 year' + interval '1 day')::date;
  tax numeric := coalesce((app.setting('tax_rate') #>> '{}')::numeric, 25.168);
  rows jsonb; s jsonb;
begin
  with x as (
    select i.id, i.doc_no, i.invoice_date, i.appointed_day, i.msme_status, i.gl_type, bp.udyam_no,
           coalesce(v.enterprise_name, bp.vendor_name) vname, app.outstanding_at(i.id, fe) unpaid
    from app.vis_invoices(p->>'company_code') i
    left join public.vendor_bp bp on bp.bp_number = i.bp_number left join public.vendor v on v.udyam_no = bp.udyam_no
    where i.in_scope and i.appointed_day < fe and i.invoice_date <= fe)
  select jsonb_agg(jsonb_build_object('supplier', vname, 'udyam_no', udyam_no, 'doc_no', doc_no, 'invoice_date', invoice_date,
           'appointed_day', appointed_day, 'status', msme_status, 'gl_type', gl_type, 'unpaid_at_fy_end', unpaid,
           'treatment', case when gl_type = 'CAPITAL' then 'Capital – no 43B(h) effect'
                             when msme_status = 'MED-PROTECTED' then 'Medium in 3-year window – unsettled, review'
                             else 'Disallow; allow in year of payment' end) order by vname)
    into rows from x where unpaid > 0.5;

  select jsonb_build_object('fy_end', fe, 'tax_rate', tax,
    'disallowed', coalesce(sum((r->>'unpaid_at_fy_end')::numeric) filter (where r->>'gl_type' = 'REVENUE' and r->>'status' <> 'MED-PROTECTED'), 0),
    'review_medium_protected', coalesce(sum((r->>'unpaid_at_fy_end')::numeric) filter (where r->>'gl_type' = 'REVENUE' and r->>'status' = 'MED-PROTECTED'), 0),
    'capital_excluded', coalesce(sum((r->>'unpaid_at_fy_end')::numeric) filter (where r->>'gl_type' = 'CAPITAL'), 0))
    into s from jsonb_array_elements(coalesce(rows, '[]')) r;
  s := s || jsonb_build_object('deferred_tax_asset', round((s->>'disallowed')::numeric * tax / 100, 2),
    'allowable_this_year_prior_disallowance', (
      select coalesce(sum(a.amount), 0) from public.payment_allocation a join app.vis_invoices(p->>'company_code') i on i.id = a.invoice_id
       where i.in_scope and i.gl_type = 'REVENUE' and i.msme_status <> 'MED-PROTECTED'
         and i.appointed_day < fs - 1 and a.clearing_date between fs and fe),
    'sec16_interest_not_deductible', (
      select coalesce(sum(app.invoice_interest_total(i.id, least(fe, coalesce(i.last_payment_date, fe)))
                        - app.invoice_interest_total(i.id, least(fs - 1, coalesce(i.last_payment_date, fe)))), 0)
        from app.vis_invoices(p->>'company_code') i where i.in_scope and i.appointed_day < fe and i.status in ('OVERDUE','PAID_LATE')));
  return app.rpt('43BH', 'Sec 43B(h) / Sec 37(2)(g) disallowance and Form 3CD support', p,
    jsonb_build_array(app.col('supplier','Supplier'), app.col('udyam_no','Udyam no.'), app.col('doc_no','Document'),
      app.col('invoice_date','Invoice date','date'), app.col('appointed_day','Appointed day','date'), app.col('status','MSME status'),
      app.col('gl_type','Type'), app.col('unpaid_at_fy_end','Unpaid at year-end','amount'), app.col('treatment','Treatment')),
    rows, s,
    jsonb_build_array('Amounts owed to micro/small suppliers and unpaid beyond the Sec 15 date at year-end are deductible only when paid.',
      'Paying after year-end but before filing the return does not save the deduction.',
      'Form 3CD clause 22: Sec 16 interest is not allowable (see sec16_interest_not_deductible). Clause 26: 43B items.',
      'Deferred tax asset at the tax rate in settings (tax_rate).'));
end $$;

-- ───── BRSR MSME sourcing ─────
create or replace function app.rpt_brsr(p jsonb) returns jsonb
language plpgsql stable security definer set search_path = public as $$
declare v_fy text := coalesce(p->>'fy', public.fy_of(current_date)); fe date := (app.fy_start(v_fy) + interval '1 year' - interval '1 day')::date;
  rows jsonb; tot numeric; msme numeric; trd numeric; s jsonb;
begin
  with x as (
    select vp.bp_number, vp.amount, bp.udyam_no, coalesce(v.enterprise_name, bp.vendor_name) vname, d.status, d.class
    from public.vendor_purchase vp
    left join public.vendor_bp bp on bp.bp_number = vp.bp_number
    left join public.vendor v on v.udyam_no = bp.udyam_no
    left join lateral app.derive_status(bp.udyam_no, fe) d on true
    where vp.fy = v_fy and (p->>'company_code' is null or vp.company_code = p->>'company_code'))
  select jsonb_agg(jsonb_build_object('category', cat, 'vendors', n, 'purchases', amt) order by cat), sum(amt),
         sum(amt) filter (where cat like 'MSME%'), sum(amt) filter (where cat like 'Trader%')
    into rows, tot, msme, trd
  from (select case when status in ('MSE','MED-PROTECTED') or (status = 'UNVERIFIED' and class in ('Micro','Small')) then 'MSME – micro/small'
                    when status = 'MEDIUM' or (status = 'UNVERIFIED' and class = 'Medium') then 'MSME – medium'
                    when status = 'TRADER-PSL' then 'Trader (PSL only)' else 'Others' end cat,
               count(*) n, sum(amount) amt from x group by 1) g;
  s := jsonb_build_object('fy', v_fy, 'total_purchases', coalesce(tot, 0), 'msme_purchases', coalesce(msme, 0),
    'msme_percent', case when coalesce(tot, 0) > 0 then round(msme * 100 / tot, 2) end,
    'trader_purchases', coalesce(trd, 0));
  if p ? 'accounts_payable' and p ? 'procurement_cost' and (p->>'procurement_cost')::numeric > 0 then
    s := s || jsonb_build_object('payable_days', round((p->>'accounts_payable')::numeric * 365 / (p->>'procurement_cost')::numeric, 1));
  end if;
  return app.rpt('BRSR', 'BRSR: input sourcing from MSMEs and payable days', p,
    jsonb_build_array(app.col('category','Category'), app.col('vendors','Vendors','number'), app.col('purchases','Purchases (₹)','amount')),
    rows, s,
    jsonb_build_array('BRSR "MSMEs" includes medium enterprises; small producers (farmers, artisans, SHGs) are not in SAP vendor data — add manually.',
      'Traders registered for PSL only are shown separately; agree treatment with the assurance provider.',
      'Payable days = accounts payable × 365 ÷ cost of goods/services procured (pass both as parameters).',
      'Status is evaluated as at the financial year-end.'));
end $$;

-- ───── Interest register ─────
create or replace function app.rpt_interest_register(p jsonb) returns jsonb
language plpgsql stable security definer set search_path = public as $$
declare f date := coalesce((p->>'from')::date, app.fy_start_of(current_date)); t date := coalesce((p->>'to')::date, current_date); rows jsonb;
begin
  select jsonb_agg(jsonb_build_object('supplier', coalesce(v.enterprise_name, bp.vendor_name), 'udyam_no', bp.udyam_no,
           'doc_no', i.doc_no, 'plant', i.plant, 'principal', r.principal, 'appointed_day', r.appointed_day, 'end_date', r.end_date,
           'rates', r.rates, 'interest_period', r.interest_period, 'interest_cumulative', r.interest_cumulative) order by r.interest_period desc)
    into rows
    from app.interest_period_rows(p->>'company_code', f, t) r
    join public.invoice i on i.id = r.invoice_id and app.can_see(i.company_code, i.plant)
    left join public.vendor_bp bp on bp.bp_number = i.bp_number left join public.vendor v on v.udyam_no = bp.udyam_no;
  return app.rpt('INTEREST_REGISTER', 'Sec 16 interest register', p,
    jsonb_build_array(app.col('supplier','Supplier'), app.col('udyam_no','Udyam no.'), app.col('doc_no','Document'), app.col('plant','Plant'),
      app.col('principal','Principal','amount'), app.col('appointed_day','Appointed day','date'), app.col('end_date','Interest to','date'),
      app.col('rates','Rates'), app.col('interest_period','Interest in period','amount'), app.col('interest_cumulative','Cumulative interest','amount')),
    rows,
    jsonb_build_object('from', f, 'to', t, 'items', jsonb_array_length(coalesce(rows,'[]')),
      'interest_period', (select coalesce(sum((r->>'interest_period')::numeric), 0) from jsonb_array_elements(coalesce(rows,'[]')) r),
      'basis', app.setting_text('part_month_basis', 'CALENDAR')),
    jsonb_build_array('Compound interest with monthly rests at 3 × bank rate in force for each day (MSMED Act Sec 16).'));
end $$;

-- ───── Audit Committee pack ─────
create or replace function app.rpt_ac_pack(p jsonb) returns jsonb
language plpgsql stable security definer set search_path = public as $$
declare qe date := coalesce((p->>'quarter_end')::date, current_date); qs date := (date_trunc('quarter', qe))::date;
  rows jsonb; s jsonb;
begin
  with o as (select i.*, app.outstanding_at(i.id, qe) amt,
                    (select rc.description from public.action_task t join public.reason_code rc on rc.code = t.reason_code
                      where t.invoice_id = i.id order by t.updated_at desc limit 1) reason
               from app.vis_invoices(p->>'company_code') i
              where i.in_scope and i.invoice_date <= qe and i.appointed_day < qe)
  select jsonb_agg(x order by ord desc) into rows from (
    select jsonb_build_object('supplier', coalesce(v.enterprise_name, bp.vendor_name, o.bp_number), 'udyam_no', bp.udyam_no,
           'items', count(*), 'overdue_amount', sum(o.amt), 'max_days', max(qe - o.appointed_day),
           'main_reason', mode() within group (order by o.reason)) x, sum(o.amt) ord
    from o left join public.vendor_bp bp on bp.bp_number = o.bp_number left join public.vendor v on v.udyam_no = bp.udyam_no
    where o.amt > 0.5 group by coalesce(v.enterprise_name, bp.vendor_name, o.bp_number), bp.udyam_no
    order by sum(o.amt) desc limit 25) y;
  s := jsonb_build_object('quarter', to_char(qs, 'Mon YYYY') || ' – ' || to_char(qe, 'Mon YYYY'),
    'overdue_at_quarter_end', (select coalesce(sum((r->>'overdue_amount')::numeric), 0) from jsonb_array_elements(coalesce(rows,'[]')) r),
    'ageing', (app.rpt_ageing(jsonb_build_object('company_code', p->>'company_code', 'as_on', qe)))->'rows',
    'interest_in_quarter', (app.rpt_interest_register(jsonb_build_object('company_code', p->>'company_code', 'from', qs, 'to', qe)))->'summary'->'interest_period',
    'paid_late_in_quarter', (select coalesce(sum(a.amount), 0) from public.payment_allocation a join app.vis_invoices(p->>'company_code') i on i.id = a.invoice_id
                              where i.in_scope and a.clearing_date between qs and qe and a.clearing_date > i.appointed_day),
    'open_tasks_by_reason', (select coalesce(jsonb_object_agg(coalesce(reason_code, 'Not given'), n), '{}') from
                              (select reason_code, count(*) n from public.action_task where status <> 'CLOSED' group by 1) z));
  return app.rpt('AC_PACK', 'Audit Committee: MSE overdue report', p,
    jsonb_build_array(app.col('supplier','Supplier'), app.col('udyam_no','Udyam no.'), app.col('items','Items','number'),
      app.col('overdue_amount','Overdue at quarter end','amount'), app.col('max_days','Max days overdue','number'), app.col('main_reason','Main reason')),
    rows, s, jsonb_build_array('Top 25 suppliers by overdue amount at quarter end.'));
end $$;

-- ───── dispatcher & snapshots ─────
create or replace function public.report_run(p_report_code text, p_params jsonb) returns jsonb
language plpgsql stable security definer set search_path = public as $$
declare p jsonb := coalesce(p_params, '{}'::jsonb);
begin
  if not app.is_active_user() then raise exception 'Not signed in' using errcode = '42501'; end if;
  if p ? 'company_code' and p->>'company_code' is not null and not app.can_see(p->>'company_code', null) then
    raise exception 'Not allowed for company %', p->>'company_code' using errcode = '42501';
  end if;
  return case upper(p_report_code)
    when 'AGEING' then app.rpt_ageing(p) when 'SEC22' then app.rpt_sec22(p) when 'MSME1' then app.rpt_msme1(p)
    when '43BH' then app.rpt_43bh(p) when 'BRSR' then app.rpt_brsr(p)
    when 'INTEREST_REGISTER' then app.rpt_interest_register(p) when 'AC_PACK' then app.rpt_ac_pack(p)
    else null end;
end $$;

create or replace function public.report_freeze(p_report_code text, p_params jsonb) returns bigint
language plpgsql security definer set search_path = public as $$
declare v_id bigint; d jsonb;
begin
  perform app.require_role('APPROVER','ADMIN');
  d := public.report_run(p_report_code, p_params);
  if d is null then raise exception 'Unknown report %', p_report_code; end if;
  insert into public.report_snapshot (report_code, company_code, params, data, status, created_by, frozen_by, frozen_at)
  values (upper(p_report_code), p_params->>'company_code', p_params,
          d || jsonb_build_object('data_hash', md5(d::text)),
          case when app.has_role('APPROVER') then 'FROZEN' else 'DRAFT' end,
          auth.uid(),
          case when app.has_role('APPROVER') then auth.uid() end,
          case when app.has_role('APPROVER') then now() end)
  returning id into v_id;
  return v_id;
end $$;
