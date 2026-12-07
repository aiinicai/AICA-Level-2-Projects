-- MSME Compliance Hub · reference data (safe to re-run)

insert into public.app_setting (key, value, description) values
  ('part_month_basis', '"CALENDAR"', 'Monthly rests: CALENDAR = calendar-month anniversaries, part month = days ÷ days in month (agreed). DAYS_30 = 30-day rests, part month = days ÷ 30 (used in the reference FAQs).'),
  ('interest_base', '"GROSS_LESS_TDS"', 'Interest principal: invoice value incl. GST less TDS (GROSS_LESS_TDS) or full invoice value (GROSS). Applies to invoices loaded after a change.'),
  ('default_credit_days', '15', 'Credit days when the PO/contract states none (MSMED Act Sec 15).'),
  ('max_credit_days', '45', 'Ceiling on agreed credit days (Sec 15).'),
  ('alert_window_days', '7', 'Items due within this many days are DUE_SOON.'),
  ('exclude_pre_registration', 'true', 'Supplies dated before the Udyam registration date are not MSE supplies (pending NBCC reference).'),
  ('medium_protection_years', '3', 'Years an enterprise keeps MSE benefits after moving up to medium (S.O. 4926(E)).'),
  ('round_to_rupee', 'true', 'Round interest totals to the nearest rupee.'),
  ('tax_rate', '25.168', 'Tax rate (%) for the deferred tax asset on 43B(h) disallowance.')
on conflict (key) do nothing;

insert into public.reason_code (code, description) values
  ('GRN_PENDING', 'GRN / service entry pending'),
  ('QC_HOLD', 'Quality inspection hold'),
  ('DISPUTE', 'Quantity/price dispute with supplier'),
  ('INVOICE_ISSUE', 'Invoice error or missing documents'),
  ('BUDGET', 'Funds / budget constraint'),
  ('BANK', 'Bank / payment run failure'),
  ('VENDOR_BANK', 'Supplier bank details not updated'),
  ('MSME_STATUS', 'MSME status under review'),
  ('APPROVAL', 'Awaiting internal approval'),
  ('OTHER', 'Other (see comment)')
on conflict (code) do nothing;

insert into public.escalation_rule (level, min_days_overdue, notify_role, description) values
  (1, 1, 'AP', 'Overdue: AP to clear or record reason'),
  (2, 15, 'PLANT', 'Overdue 15+ days: plant head to resolve'),
  (3, 30, 'APPROVER', 'Overdue 30+ days: CFO / Financial Controller')
on conflict (level) do nothing;

-- RBI policy rates (bank rate = MSF = repo + 0.25%). VERIFY against RBI MPC statements before go-live.
insert into public.rate_master (effective_from, repo_rate, msf_spread, bank_rate, multiplier, reference, status, approved_at) values
  ('2023-02-08', 6.50, 0.25, 6.75, 3, 'MPC 8 Feb 2023 (seed – verify)', 'APPROVED', now()),
  ('2025-02-07', 6.25, 0.25, 6.50, 3, 'MPC 7 Feb 2025 (seed – verify)', 'APPROVED', now()),
  ('2025-04-09', 6.00, 0.25, 6.25, 3, 'MPC 9 Apr 2025 (seed – verify)', 'APPROVED', now()),
  ('2025-06-06', 5.50, 0.25, 5.75, 3, 'MPC 6 Jun 2025 (seed – verify)', 'APPROVED', now()),
  ('2025-12-05', 5.25, 0.25, 5.50, 3, 'MPC 5 Dec 2025 (seed – verify)', 'APPROVED', now()),
  ('2026-10-07', 5.50, 0.25, 5.75, 3, 'MPC 7 Oct 2026 (seed – verify)', 'APPROVED', now())
on conflict (effective_from) do nothing;

insert into public.compliance_event (code, title, law, due_date, owner_role, status) values
  ('MSME1_H1', 'Form MSME-1 for Apr–Sep 2026', 'Specified Companies (MSE) Order 2019', '2026-10-31', 'AP', 'DONE'),
  ('AC_PACK', 'Audit Committee MSE overdue pack – Q3 FY 2026-27', 'Internal governance', '2027-01-15', 'AP', 'PLANNED'),
  ('MSME1_H2', 'Form MSME-1 for Oct 2026–Mar 2027', 'Specified Companies (MSE) Order 2019', '2027-04-30', 'AP', 'PLANNED'),
  ('REVERIFY', 'Annual Udyam re-verification of all MSME vendors', 'Internal control', '2027-04-30', 'MDM', 'PLANNED'),
  ('YEAR_END', 'Year-end: Sec 22 note, Schedule III ageing, 43B(h) schedule, DTA', 'MSMED Act Sec 22 / Schedule III / IT Act', '2027-04-30', 'AP', 'PLANNED'),
  ('AC_PACK', 'Audit Committee MSE overdue pack – Q4 FY 2026-27', 'Internal governance', '2027-05-15', 'AP', 'PLANNED'),
  ('BRSR', 'BRSR MSME sourcing and payable days', 'SEBI LODR Reg 34(2)(f)', '2027-07-31', 'AP', 'PLANNED'),
  ('TAX_AUDIT', 'Form 3CD clauses 22 & 26 (tax audit)', 'Income-tax Act', '2027-09-30', 'AP', 'PLANNED')
on conflict (code, due_date) do nothing;
