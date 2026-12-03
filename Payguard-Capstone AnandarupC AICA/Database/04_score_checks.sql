-- =====================================================================
-- Score the check engine against the planted-error answer key.
-- Run after:  select run_all_checks('2026-11-29');
-- Query 1 = overall score. Query 2 = list of any invoices that disagree.
-- =====================================================================

create or replace view v_check_scoring as
with detected as (
  select invoice_id,
         string_agg(details->>'flag', ';' order by details->>'flag') as flags
  from invoice_checks
  where result <> 'pass'
  group by invoice_id
),
expected as (
  select invoice_id, expected_band,
         case when expected_rules = 'NONE' then null
              else (select string_agg(x, ';' order by x)
                    from unnest(string_to_array(expected_rules, ';')) x) end as flags,
         note
  from seed_expected_flags
)
select e.invoice_id,
       e.flags        as expected_flags,
       d.flags        as detected_flags,
       e.expected_band,
       i.risk_band    as detected_band,
       (e.flags is not distinct from d.flags) as rules_match,
       (e.expected_band = i.risk_band)        as band_match,
       e.note
from expected e
join invoices i on i.id = e.invoice_id
left join detected d on d.invoice_id = e.invoice_id;

-- 1) Overall score
select count(*)                                    as invoices,
       count(*) filter (where rules_match)         as rules_correct,
       count(*) filter (where band_match)          as band_correct,
       round(100.0 * count(*) filter (where rules_match and band_match) / count(*), 1) as pct_fully_correct
from v_check_scoring;

-- 2) Disagreements (empty result = perfect score)
select * from v_check_scoring
where not rules_match or not band_match
order by invoice_id;
