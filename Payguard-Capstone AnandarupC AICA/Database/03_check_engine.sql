-- =====================================================================
-- PayGuard check engine: 7 compliance rules as SQL functions.
-- Run AFTER 01_schema.sql and 02_seed_data.sql. Safe to re-run.
--
--   select run_checks(42);                      -- one invoice, returns green/amber/red
--   select run_all_checks('2026-11-29');        -- all invoices, as on that date
--
-- Rules   result  meaning
--   R01 GSTIN      fail  invalid format/checksum, or differs from vendor master
--   R02 GSTR-2B    fail  not in 2B (ITC at risk) | warn value mismatch / ITC blocked
--   R03 DUPLICATE  fail  same vendor + same normalised invoice number, earlier id exists
--   R04 PO match   fail  invoice exceeds PO by >2%, or PO belongs to another vendor
--                  warn  PO required but none quoted
--   R05 GRN match  fail  GRN missing, or received value short by >2%
--   R06 MSME       fail  unpaid and past due | warn due in 7 days, or paid late
--   R07 TDS        fail  not deducted | warn wrong section/rate/amount
-- Band: any fail -> red, else any warn -> amber, else green.
-- =====================================================================

-- ---------- GSTIN checksum (official mod-36 algorithm) ---------------
create or replace function gstin_is_valid(g text) returns boolean
language plpgsql immutable as $$
declare
  chars text := '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ';
  s int := 0; v int; i int;
begin
  if g is null or g !~ '^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$' then
    return false;
  end if;
  for i in 1..14 loop
    v := (position(substr(g, i, 1) in chars) - 1) * (case when i % 2 = 1 then 1 else 2 end);
    s := s + v / 36 + v % 36;
  end loop;
  return substr(chars, ((36 - s % 36) % 36) + 1, 1) = substr(g, 15, 1);
end $$;

-- ---------- helper: upsert one rule result ---------------------------
create or replace function _put_check(p_inv bigint, p_rule text, p_result text,
                                      p_msg text, p_flag text default null)
returns void language sql as $$
  insert into invoice_checks (invoice_id, rule_code, result, message, details, checked_at)
  values (p_inv, p_rule, p_result, p_msg,
          case when p_flag is null then null else jsonb_build_object('flag', p_flag) end, now())
  on conflict (invoice_id, rule_code) do update
    set result = excluded.result, message = excluded.message,
        details = excluded.details, checked_at = excluded.checked_at;
$$;

-- ---------- main: run all 7 rules for one invoice --------------------
create or replace function run_checks(p_invoice_id bigint, p_as_on date default current_date)
returns text language plpgsql as $$
declare
  i invoices%rowtype;  v vendors%rowtype;  g gstr2b_entries%rowtype;
  po purchase_orders%rowtype;  gr grn%rowtype;
  n_fail int;  n_warn int;  band text;
begin
  select * into i from invoices where id = p_invoice_id;
  if not found then raise exception 'invoice % not found', p_invoice_id; end if;
  select * into v from vendors where id = i.vendor_id;

  -- R01 GSTIN ---------------------------------------------------------
  if not gstin_is_valid(i.gstin_on_invoice) then
    perform _put_check(i.id,'R01_GSTIN','fail',
      'GSTIN on invoice is invalid (format or checksum): ' || i.gstin_on_invoice, 'R01_GSTIN');
  elsif i.gstin_on_invoice <> v.gstin then
    perform _put_check(i.id,'R01_GSTIN','fail','GSTIN differs from vendor master','R01_GSTIN');
  else
    perform _put_check(i.id,'R01_GSTIN','pass','GSTIN valid and matches vendor master');
  end if;

  -- R02 GSTR-2B -------------------------------------------------------
  select * into g from gstr2b_entries e
   where e.supplier_gstin = v.gstin
     and regexp_replace(upper(e.invoice_number),'[^A-Z0-9]','','g') = i.invoice_number_norm
   limit 1;
  if not found then
    perform _put_check(i.id,'R02_GSTR2B','fail',
      'Invoice not found in GSTR-2B. ITC at risk: ' || (i.cgst+i.sgst+i.igst), 'R02_GSTR2B_MISSING');
  elsif abs(g.taxable_value - i.taxable_value) > 1 then
    perform _put_check(i.id,'R02_GSTR2B','warn',
      format('Taxable value differs: books %s vs 2B %s', i.taxable_value, g.taxable_value),
      'R02_GSTR2B_VALUE_MISMATCH');
  elsif not g.itc_available then
    perform _put_check(i.id,'R02_GSTR2B','warn','ITC marked not available in 2B','R02_ITC_BLOCKED');
  else
    perform _put_check(i.id,'R02_GSTR2B','pass','Found in GSTR-2B, values agree');
  end if;

  -- R03 Duplicate -----------------------------------------------------
  if exists (select 1 from invoices o
              where o.vendor_id = i.vendor_id
                and o.invoice_number_norm = i.invoice_number_norm
                and o.id < i.id) then
    perform _put_check(i.id,'R03_DUPLICATE','fail',
      'Same vendor and invoice number already booked earlier','R03_DUPLICATE');
  else
    perform _put_check(i.id,'R03_DUPLICATE','pass','No earlier invoice with same number');
  end if;

  -- R04 PO match ------------------------------------------------------
  if not v.po_required then
    perform _put_check(i.id,'R04_PO_MATCH','pass','PO not required for this vendor');
  elsif i.po_number is null then
    perform _put_check(i.id,'R04_PO_MATCH','warn','PO required but none quoted','R04_NO_PO');
  else
    select * into po from purchase_orders where po_number = i.po_number;
    if po.vendor_id <> i.vendor_id then
      perform _put_check(i.id,'R04_PO_MATCH','fail','PO belongs to a different vendor','R04_PO_VENDOR_MISMATCH');
    elsif i.taxable_value > po.po_value * 1.02 then
      perform _put_check(i.id,'R04_PO_MATCH','fail',
        format('Invoice %s exceeds PO value %s by more than 2%%', i.taxable_value, po.po_value),
        'R04_PO_EXCEEDED');
    else
      perform _put_check(i.id,'R04_PO_MATCH','pass','Within PO value');
    end if;
  end if;

  -- R05 GRN match -----------------------------------------------------
  if not v.grn_required then
    perform _put_check(i.id,'R05_GRN_MATCH','pass','GRN not required for this vendor');
  elsif i.po_number is null then
    perform _put_check(i.id,'R05_GRN_MATCH','pass','Skipped: no PO quoted (see R04)');
  elsif i.grn_number is null then
    perform _put_check(i.id,'R05_GRN_MATCH','fail','Goods receipt (GRN) not found','R05_GRN_MISSING');
  else
    select * into gr from grn where grn_number = i.grn_number;
    if gr.received_value * 1.02 < i.taxable_value then
      perform _put_check(i.id,'R05_GRN_MATCH','fail',
        format('Billed %s exceeds received value %s', i.taxable_value, gr.received_value),'R05_GRN_SHORT');
    else
      perform _put_check(i.id,'R05_GRN_MATCH','pass','GRN found, quantity value agrees');
    end if;
  end if;

  -- R06 MSME payment deadline ----------------------------------------
  if not v.is_msme then
    perform _put_check(i.id,'R06_MSME','pass','Vendor is not MSME');
  elsif i.payment_status = 'paid' then
    if i.payment_date > i.msme_due_date then
      perform _put_check(i.id,'R06_MSME','warn',
        format('Paid %s days after MSME due date', i.payment_date - i.msme_due_date),'R06_MSME_PAID_LATE');
    else
      perform _put_check(i.id,'R06_MSME','pass','Paid within MSME due date');
    end if;
  elsif i.msme_due_date < p_as_on then
    perform _put_check(i.id,'R06_MSME','fail',
      format('MSME payment overdue by %s days (due %s)', p_as_on - i.msme_due_date, i.msme_due_date),
      'R06_MSME_OVERDUE');
  elsif i.msme_due_date <= p_as_on + 7 then
    perform _put_check(i.id,'R06_MSME','warn',
      format('MSME payment due in %s days (%s)', i.msme_due_date - p_as_on, i.msme_due_date),
      'R06_MSME_DUE_SOON');
  else
    perform _put_check(i.id,'R06_MSME','pass','MSME payment not yet due');
  end if;

  -- R07 TDS -----------------------------------------------------------
  if v.default_tds_section is null then
    perform _put_check(i.id,'R07_TDS','pass','No TDS expected for this vendor type');
  elsif i.tds_section_applied is null or i.tds_amount = 0 then
    perform _put_check(i.id,'R07_TDS','fail',
      'TDS not deducted; expected ' || v.default_tds_section || ' @ ' || v.default_tds_rate || '%',
      'R07_TDS_NOT_DEDUCTED');
  elsif i.tds_section_applied <> v.default_tds_section or i.tds_rate_applied <> v.default_tds_rate then
    perform _put_check(i.id,'R07_TDS','warn',
      format('Applied %s @ %s%%, vendor default is %s @ %s%%', i.tds_section_applied,
             i.tds_rate_applied, v.default_tds_section, v.default_tds_rate),'R07_TDS_WRONG_SECTION');
  elsif abs(i.tds_amount - round(i.taxable_value * i.tds_rate_applied / 100, 2)) > 1 then
    perform _put_check(i.id,'R07_TDS','warn','TDS amount does not equal rate x taxable value','R07_TDS_AMOUNT_MISMATCH');
  else
    perform _put_check(i.id,'R07_TDS','pass','TDS section, rate and amount agree');
  end if;

  -- Band --------------------------------------------------------------
  select count(*) filter (where result = 'fail'), count(*) filter (where result = 'warn')
    into n_fail, n_warn from invoice_checks where invoice_id = i.id;
  band := case when n_fail > 0 then 'red' when n_warn > 0 then 'amber' else 'green' end;
  update invoices
     set risk_band = band,
         status = case when status = 'received' then 'checked' else status end
   where id = i.id;
  return band;
end $$;

-- ---------- run every invoice ----------------------------------------
create or replace function run_all_checks(p_as_on date default current_date)
returns table (band text, invoices bigint)
language plpgsql as $$
declare r record;
begin
  for r in select id from invoices order by id loop
    perform run_checks(r.id, p_as_on);
  end loop;
  return query select risk_band, count(*) from invoices group by risk_band order by risk_band;
end $$;
