-- =====================================================================
-- PayGuard ingestion: ONE function that n8n calls for every invoice.
-- Run after 03_check_engine.sql. Safe to re-run.
--
-- n8n sends the fields the AI read from the invoice; this function:
--   1. identifies the vendor from the PAN inside the printed GSTIN
--      (so a mistyped GSTIN still maps to the right vendor and is then
--       caught by rule R01, instead of the invoice being lost)
--   2. links PO and latest GRN, applies the vendor's default TDS
--   3. inserts the invoice, runs all 7 checks, returns the verdict as JSON
-- =====================================================================

create or replace function ingest_invoice(p jsonb) returns jsonb
language plpgsql as $$
declare
  v vendors%rowtype;
  v_pan text;  g text;  inv_no text;
  taxable numeric; cg numeric; sg numeric; ig numeric; tot numeric;
  idate date;  as_on date;
  po text;  grn_no text;  po_note text;
  tsec text;  trate numeric;  tamt numeric := 0;
  inv_id bigint;  band text;  issues jsonb;
begin
  as_on  := coalesce(nullif(p->>'as_on','')::date, current_date);  -- as_on is for testing only
  g      := upper(regexp_replace(coalesce(p->>'gstin',''), '\s', '', 'g'));
  inv_no := btrim(coalesce(p->>'invoice_number',''));

  if inv_no = '' or g = '' or nullif(p->>'invoice_date','') is null
     or nullif(p->>'taxable_value','') is null then
    return jsonb_build_object('status','extraction_incomplete',
      'message','Could not read invoice number, GSTIN, date or taxable value from the document');
  end if;

  begin
    idate   := (p->>'invoice_date')::date;
    taxable := (p->>'taxable_value')::numeric;
    cg      := coalesce(nullif(p->>'cgst','')::numeric, 0);
    sg      := coalesce(nullif(p->>'sgst','')::numeric, 0);
    ig      := coalesce(nullif(p->>'igst','')::numeric, 0);
    tot     := coalesce(nullif(p->>'total_amount','')::numeric, taxable + cg + sg + ig);
  exception when others then
    return jsonb_build_object('status','extraction_incomplete',
      'message','A date or amount could not be read: ' || sqlerrm);
  end;

  if taxable <= 0 or abs(tot - (taxable + cg + sg + ig)) > 0.05 then
    return jsonb_build_object('status','extraction_mismatch',
      'message', format('Total %s does not equal taxable %s + taxes %s. Check the extraction.',
                        tot, taxable, cg + sg + ig));
  end if;

  v_pan := substr(g, 3, 10);
  select * into v from vendors where vendors.pan = v_pan and vendors.active limit 1;
  if not found then
    return jsonb_build_object('status','vendor_not_found',
      'message', format('No vendor in the master matches PAN %s (GSTIN printed: %s, supplier: %s). Not booked.',
                        v_pan, g, coalesce(p->>'supplier_name','unknown')));
  end if;

  -- PO and GRN
  po := nullif(btrim(coalesce(p->>'po_number','')), '');
  if po is not null and not exists (select 1 from purchase_orders where po_number = po) then
    po_note := 'PO ' || po || ' is quoted on the invoice but not in the PO register';
    po := null;
  end if;
  if po is not null then
    select grn_number into grn_no from grn where po_number = po order by grn_date desc limit 1;
  end if;

  -- TDS as the system would apply it (vendor default). Check R07 then verifies.
  tsec := v.default_tds_section;  trate := v.default_tds_rate;
  if tsec is not null then tamt := round(taxable * trate / 100, 2); end if;

  insert into invoices (invoice_number, vendor_id, gstin_on_invoice, invoice_date, received_date,
                        due_date, hsn_sac, description, taxable_value, cgst, sgst, igst, total_amount,
                        po_number, grn_number, tds_section_applied, tds_rate_applied, tds_amount,
                        status, payment_status, source)
  values (inv_no, v.id, g, idate, current_date, idate + v.payment_terms_days,
          coalesce(nullif(p->>'hsn_sac',''), v.hsn_sac),
          coalesce(nullif(p->>'description',''), 'Ingested from email'),
          taxable, cg, sg, ig, tot, po, grn_no, tsec, trate, tamt,
          'received', 'unpaid', 'email')
  returning id into inv_id;

  band := run_checks(inv_id, as_on);

  select coalesce(jsonb_agg(jsonb_build_object('rule', rule_code, 'result', result, 'message', message)
                            order by rule_code), '[]'::jsonb)
    into issues
    from invoice_checks where invoice_id = inv_id and result <> 'pass';

  return jsonb_build_object('status','ok','invoice_id',inv_id,'vendor',v.name,
                            'invoice_number',inv_no,'total_amount',tot,'band',band,
                            'issues',issues,'note',po_note);
end $$;

-- ---------- Lock the functions: only n8n (service_role) may call them ----
-- Supabase exposes public-schema functions over the API. Without this, anyone
-- holding the public anon key could call them.
revoke all on function ingest_invoice(jsonb)              from public, anon, authenticated;
revoke all on function run_checks(bigint, date)           from public, anon, authenticated;
revoke all on function run_all_checks(date)               from public, anon, authenticated;
revoke all on function gstin_is_valid(text)               from public, anon, authenticated;
revoke all on function _put_check(bigint,text,text,text,text) from public, anon, authenticated;
grant execute on function ingest_invoice(jsonb)           to service_role;
grant execute on function run_checks(bigint, date)        to service_role;
grant execute on function run_all_checks(date)            to service_role;
grant execute on function gstin_is_valid(text)            to service_role;
grant execute on function _put_check(bigint,text,text,text,text) to service_role;

notify pgrst, 'reload schema';   -- make the new API endpoint visible immediately
