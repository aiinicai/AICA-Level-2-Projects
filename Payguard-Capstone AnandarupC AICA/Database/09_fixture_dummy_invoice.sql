-- Supporting records for PayGuard_Dummy_Vendor_Invoice.pdf. Safe to re-run.
begin;
insert into purchase_orders (po_number, vendor_id, po_date, po_value, status) values ('PO/26-27/9008', 14, '2026-11-18', 64000.0, 'open') on conflict do nothing;
insert into grn (grn_number, po_number, grn_date, received_value) values ('GRN/26-27/9508', 'PO/26-27/9008', '2026-11-27', 64000.0) on conflict do nothing;
insert into gstr2b_entries (return_period, supplier_gstin, supplier_name, invoice_number, invoice_date, taxable_value, igst, cgst, sgst, itc_available)
values ('2026-11', '27AABFG1414P1ZE', 'Gaurav Repro & Printers', '014/26-27/T108', '2026-11-28', 64000.0, 0, 3840.0, 3840.0, true) on conflict do nothing;
commit;
