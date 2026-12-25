alter table public.clients add column if not exists prev_year_turnover numeric, add column if not exists turnover_fy text;
comment on column public.clients.complexity is 'DEPRECATED: size is computed by client_size(prev_year_turnover)';
insert into public.settings(key, value) values ('size_slabs', '{"small_below": 50000000, "big_above": 150000000}'::jsonb) on conflict (key) do nothing;
create or replace function public.client_size(_turnover numeric) returns text language sql stable security definer set search_path = public as $$
  select case when _turnover is null then 'small'
    when _turnover < coalesce((select (value->>'small_below')::numeric from settings where key='size_slabs'), 50000000) then 'small'
    when _turnover > coalesce((select (value->>'big_above')::numeric from settings where key='size_slabs'), 150000000) then 'large'
    else 'medium' end $$;
grant execute on function public.client_size(numeric) to authenticated, service_role;
CREATE OR REPLACE FUNCTION public.engine_insert(_ci uuid, _label text, _due date) RETURNS integer LANGUAGE plpgsql SECURITY DEFINER SET search_path TO 'public' AS $function$
declare c int; f jsonb := coalesce((select value from public.settings where key = 'complexity_factors'), '{}'::jsonb);
begin
  insert into public.tasks(client_id, compliance_item_id, period_label, title, team_id, status, task_type, statutory_due_date, standard_hours, fee, source, is_demo)
  select cs.client_id, ci.id, _label, _label, ci.team_id, 'in_queue', ci.task_type, _due,
    coalesce(cs.standard_hours_override, round(ci.standard_hours * coalesce((f ->> public.client_size(cl.prev_year_turnover))::numeric, 1) * 4) / 4),
    cs.fixed_fee, 'engine', cl.is_demo
  from public.client_services cs join public.clients cl on cl.id = cs.client_id join public.compliance_items ci on ci.id = cs.compliance_item_id
  where cs.compliance_item_id = _ci and cs.active and cl.active
  on conflict (client_id, compliance_item_id, period_label) where compliance_item_id is not null do nothing;
  get diagnostics c = row_count;
  return c;
end $function$;
update public.clients c set prev_year_turnover = v.t, turnover_fy = '2025-26' from (values
 ('Shree Ambika Textiles', 32000000), ('Laxmi Saree Emporium', 85000000), ('Krishna Fabrics', 48000000), ('Om Synthetics', 120000000),
 ('Navkar Diamonds', 110000000), ('Ratnadeep Gems', 65000000), ('Shubh Labh Diamonds', 30000000),
 ('Sunrise Exports LLP', 140000000), ('Vraj Logistics LLP', 80000000),
 ('Suryoday Weaving Pvt Ltd', 220000000), ('Tapi Infra Projects Pvt Ltd', 400000000)) v(n, t) where c.name = v.n;