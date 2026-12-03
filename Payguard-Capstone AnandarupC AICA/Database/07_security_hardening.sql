-- =====================================================================
-- PayGuard security hardening. Run once, after 01-06. Safe to re-run.
-- Why: views are created by the database owner, so by default they ignore
-- Row Level Security. Anyone holding the PUBLIC anon key could read them
-- through the Supabase API. This makes each view obey the caller's rights.
-- =====================================================================
alter view v_invoice_summary    set (security_invoker = true);
alter view v_msme_aging         set (security_invoker = true);
alter view v_gstr2b_unmatched   set (security_invoker = true);
alter view v_check_scoring      set (security_invoker = true);

-- The public (anon) key should reach nothing in this project.
revoke all on all tables    in schema public from anon;
revoke all on all sequences in schema public from anon;
