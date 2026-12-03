-- PayGuard test fixtures: POs, GRNs and GSTR-2B lines for the sample invoices in sample_invoices/.
-- Safe to re-run. Run after 05_ingest_function.sql.
begin;
insert into purchase_orders (po_number, vendor_id, po_date, po_value, status) values ('PO/26-27/9001', 4, '2026-11-14', 120000.0, 'open') on conflict do nothing;
insert into grn (grn_number, po_number, grn_date, received_value) values ('GRN/26-27/9501', 'PO/26-27/9001', '2026-11-24', 120000.0) on conflict do nothing;
insert into gstr2b_entries (return_period, supplier_gstin, supplier_name, invoice_number, invoice_date, taxable_value, igst, cgst, sgst, itc_available) values ('2026-11', '27AABCB4404D1ZA', 'Bharat Lubricants & Chemicals Ltd', '004/26-27/T101', '2026-11-24', 120000.0, 0.0, 10800.0, 10800.0, true) on conflict do nothing;
insert into purchase_orders (po_number, vendor_id, po_date, po_value, status) values ('PO/26-27/9002', 5, '2026-11-15', 250000.0, 'open') on conflict do nothing;
insert into grn (grn_number, po_number, grn_date, received_value) values ('GRN/26-27/9502', 'PO/26-27/9002', '2026-11-25', 250000.0) on conflict do nothing;
insert into gstr2b_entries (return_period, supplier_gstin, supplier_name, invoice_number, invoice_date, taxable_value, igst, cgst, sgst, itc_available) values ('2026-11', '24AABCO5505E1ZX', 'Orion Steel Traders Pvt Ltd', '005/26-27/T102', '2026-11-25', 250000.0, 45000.0, 0.0, 0.0, true) on conflict do nothing;
insert into purchase_orders (po_number, vendor_id, po_date, po_value, status) values ('PO/26-27/9004', 2, '2026-09-10', 180000.0, 'open') on conflict do nothing;
insert into grn (grn_number, po_number, grn_date, received_value) values ('GRN/26-27/9504', 'PO/26-27/9004', '2026-09-20', 180000.0) on conflict do nothing;
insert into gstr2b_entries (return_period, supplier_gstin, supplier_name, invoice_number, invoice_date, taxable_value, igst, cgst, sgst, itc_available) values ('2026-09', '29AABFK2202B1Z3', 'Kaveri Precision Components LLP', '002/26-27/T104', '2026-09-20', 180000.0, 32400.0, 0.0, 0.0, true) on conflict do nothing;
insert into purchase_orders (po_number, vendor_id, po_date, po_value, status) values ('PO/26-27/9005', 6, '2026-11-16', 170000.0, 'open') on conflict do nothing;
insert into grn (grn_number, po_number, grn_date, received_value) values ('GRN/26-27/9505', 'PO/26-27/9005', '2026-11-26', 200000.0) on conflict do nothing;
insert into gstr2b_entries (return_period, supplier_gstin, supplier_name, invoice_number, invoice_date, taxable_value, igst, cgst, sgst, itc_available) values ('2026-11', '07AABCD6606F1ZY', 'Delta Electricals India Pvt Ltd', '006/26-27/T105', '2026-11-26', 200000.0, 36000.0, 0.0, 0.0, true) on conflict do nothing;
insert into gstr2b_entries (return_period, supplier_gstin, supplier_name, invoice_number, invoice_date, taxable_value, igst, cgst, sgst, itc_available) values ('2026-11', '27AABCV9909J1ZT', 'Vertex Security & Facility Services Pvt Ltd', '009/26-27/T107', '2026-11-27', 95000.0, 0.0, 8550.0, 8550.0, true) on conflict do nothing;
commit;
