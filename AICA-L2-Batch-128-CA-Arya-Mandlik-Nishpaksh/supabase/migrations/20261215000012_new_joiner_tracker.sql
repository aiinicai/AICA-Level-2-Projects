-- Nishpaksh migration 12: new joiner tracker on the Admin dashboard (Arya, 15 Dec 2026).
--
-- For every person who joined recently or arrived from Microsoft 365, the Admin sees whether a
-- new joiner declaration was sent (R28), whether the welcome email went out, and whether the
-- person has declared. Read-only; Admin only.

create or replace function public.new_joiner_tracker(p_days int default 90) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare v_fy text := private.current_fy();
begin
  if not private.is_admin() then raise exception 'Only the Admin sees the new joiner tracker.' using errcode = '42501'; end if;
  return coalesce((
    select jsonb_agg(x order by (x ->> 'added_at') desc, x ->> 'name')
    from (
      select jsonb_build_object(
        'user_id', p.id, 'name', p.full_name, 'email', p.email, 'designation', p.designation,
        'source', p.auth_source, 'joined_on', p.joined_on, 'added_at', p.created_at,
        'request_id', r.id, 'request_kind', r.kind, 'sent_at', r.created_at, 'due_on', r.due_on,
        'request_status', r.status, 'last_reminded_on', r.last_reminded_on,
        'submitted_at', (select max(d.submitted_at) from public.declarations d where d.request_id = r.id),
        'email_status', e.status, 'email_sent_at', e.sent_at, 'email_error', e.error
      ) as x
      from public.profiles p
      left join lateral (
        select q.* from public.declaration_requests q
        where q.user_id = p.id and q.fy = v_fy and q.kind in ('new_joiner', 'annual') and q.status <> 'cancelled'
        order by (q.kind = 'new_joiner') desc, q.created_at desc limit 1
      ) r on true
      left join lateral (
        select m.status, m.sent_at, m.error from public.email_log m
        where m.related_entity = 'declaration_request' and m.related_id = r.id::text
          and m.template = 'new_joiner_request'
        order by m.created_at desc limit 1
      ) e on true
      where p.status = 'active'
        and (p.auth_source = 'entra'
             or p.joined_on > (now() at time zone 'Asia/Kolkata')::date - p_days
             or r.kind = 'new_joiner')
    ) s
  ), '[]'::jsonb);
end $$;

revoke all on function public.new_joiner_tracker(int) from public, anon;
grant execute on function public.new_joiner_tracker(int) to authenticated;
