-- ============================================================
-- DRISHTI — FIX 04: engagement code generator (FY segment)
-- Corrects substr positions: '2025-26' -> '2526'. Idempotent.
-- Run AFTER 03. The one-time pilot data repair is guarded below.
-- ============================================================
create or replace function kvy.set_eng_code() returns trigger
language plpgsql security definer set search_path = kvy, spk as $$
declare n int; b text; fyc text;
begin
  select branch_code into b from spk.clients where id = new.client_id;
  if new.code is null or new.code = '' then
    insert into kvy.eng_counters (branch_code, fy, last_no)
    values (b, new.fy, 1)
    on conflict (branch_code, fy) do update set last_no = kvy.eng_counters.last_no + 1
    returning last_no into n;
    fyc := substr(new.fy,3,2) || substr(new.fy,6,2);
    new.code := 'ENG/' || b || '/' || fyc || '/' || lpad(n::text,4,'0');
  end if;
  return new;
end $$;

-- one-time historical repair (safe: only touches the wrongly-coded pilot if present)
update kvy.engagements
set fy='2025-26', code='ENG/KOL/2526/0001'
where code='ENG/KOL/26/0001';
