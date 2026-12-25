update public.teams set name = 'Income Tax' where code = 'IT';
insert into public.teams(code, name) values ('TDS','TDS') on conflict (code) do nothing;
update public.compliance_items set team_id = (select id from public.teams where code = 'TDS') where code in ('TDSDEP','TDSQ');
update public.tasks t set team_id = ci.team_id from public.compliance_items ci where ci.id = t.compliance_item_id and ci.code in ('TDSDEP','TDSQ');