-- 002: automatic asset numbers, the audit trail and the combined asset view.

-- Asset numbers look like LAP-0001. The counter only goes up, so numbers are never reused.
create function assign_asset_number() returns trigger
language plpgsql set search_path = public as $$
declare
  type_code text;
  next_number integer;
begin
  update asset_types set last_number = last_number + 1
    where id = new.type_id
    returning code, last_number into type_code, next_number;
  new.asset_number := type_code || '-' || lpad(next_number::text, greatest(4, length(next_number::text)), '0');
  return new;
end $$;
create trigger assets_number before insert on assets
  for each row execute function assign_asset_number();

create function protect_asset() returns trigger
language plpgsql set search_path = public as $$
begin
  if new.asset_number <> old.asset_number or new.type_id <> old.type_id then
    raise exception 'The asset number and type cannot be changed' using errcode = 'check_violation';
  end if;
  new.updated_at := now();
  return new;
end $$;
create trigger assets_protect before update on assets
  for each row execute function protect_asset();

create function protect_type_code() returns trigger
language plpgsql set search_path = public as $$
begin
  if new.code <> old.code and old.last_number > 0 then
    raise exception 'The code cannot be changed after assets have used it' using errcode = 'check_violation';
  end if;
  return new;
end $$;
create trigger asset_types_protect before update on asset_types
  for each row execute function protect_type_code();

-- Audit trail. The server tells the database who is acting at the start of each change.
create function log_change() returns trigger
language plpgsql set search_path = public as $$
declare
  o jsonb;
  n jsonb;
  r jsonb;
begin
  if tg_op <> 'INSERT' then o := to_jsonb(old) - 'updated_at' - 'last_number'; end if;
  if tg_op <> 'DELETE' then n := to_jsonb(new) - 'updated_at' - 'last_number'; end if;
  if tg_op = 'UPDATE' and o = n then return null; end if;
  r := coalesce(n, o);
  insert into audit_log (actor_id, actor_name, table_name, record_id, asset_id, action, old_data, new_data)
  values (
    nullif(current_setting('app.actor_id', true), '')::uuid,
    coalesce(nullif(current_setting('app.actor_name', true), ''), 'System'),
    tg_table_name,
    r ->> 'id',
    case when tg_table_name = 'assets' then (r ->> 'id')::integer else (r ->> 'asset_id')::integer end,
    tg_op, o, n
  );
  return null;
end $$;

do $$
declare t text;
begin
  foreach t in array array['profiles', 'asset_types', 'locations', 'vendors', 'people', 'assets',
                           'purchases', 'assignments', 'location_moves', 'maintenance', 'attachments']
  loop
    execute format('create trigger %I after insert or update or delete on %I
                    for each row execute function log_change()', t || '_audit', t);
  end loop;
end $$;

create function protect_audit_log() returns trigger
language plpgsql set search_path = public as $$
begin
  raise exception 'The audit log cannot be changed';
end $$;
create trigger audit_log_protect before update or delete on audit_log
  for each row execute function protect_audit_log();

create view location_names with (security_invoker = true) as
select id, concat_ws(' / ', site, nullif(building, ''), nullif(floor, ''), nullif(room, '')) as name
from locations;

-- One row per asset with its current status, custodian, purchase and repair totals.
create view asset_overview with (security_invoker = true) as
select
  a.id, a.asset_number, a.type_id, t.name as type_name, t.code as type_code, t.fields as type_fields,
  a.make, a.model, a.serial_number, a.condition, a.custom_values, a.notes,
  a.location_id, l.name as location_name,
  a.lifecycle, a.lifecycle_date, a.lifecycle_note, a.created_at, a.updated_at,
  s.id as assignment_id, s.issued_on, s.person_id as custodian_id,
  p.full_name as custodian_name, p.employee_code as custodian_code, p.department,
  u.vendor_id, v.name as vendor_name, u.po_number, u.invoice_number, u.purchase_date,
  u.cost, u.tax, u.total, u.warranty_start, u.warranty_end,
  coalesce(m.open_repairs, 0) as open_repairs,
  coalesce(m.repair_cost, 0) as repair_cost,
  case
    when a.lifecycle = 'retired' then 'retired'
    when a.lifecycle = 'lost' then 'lost'
    when m.open_repairs > 0 then 'under_repair'
    when s.id is not null then 'assigned'
    else 'in_stock'
  end as status
from assets a
join asset_types t on t.id = a.type_id
left join location_names l on l.id = a.location_id
left join assignments s on s.asset_id = a.id and s.returned_on is null
left join people p on p.id = s.person_id
left join purchases u on u.asset_id = a.id
left join vendors v on v.id = u.vendor_id
left join (
  select asset_id, count(*) filter (where closed_on is null)::integer as open_repairs, sum(cost) as repair_cost
  from maintenance group by asset_id
) m on m.asset_id = a.id;
