-- Nishpaksh migration 11: keep only the 12 demo accounts and the 5 Microsoft 365 users.
--
-- Arya's decision (15 Dec 2026): the 35 extra seeded staff are not needed. This removes them
-- completely, with everything that belongs only to them: team places, declaration requests,
-- declarations (answers, holdings snapshots), drafts, holdings, and their conflicts with the
-- conflict history. Their sign-in accounts are deleted too.
--
-- The append-only guards on declarations, answers, snapshots and conflict history are switched
-- off only inside this migration and switched back on at the end. The audit triggers stay on,
-- so every deleted row is itself recorded in the audit log and the hash chain stays intact.
-- Past audit-log and email-log entries are not touched: they cannot be edited, by design.
--
-- On a database that never had these people (a fresh seed), it does nothing.

do $$
declare
  v_emails text[] := array[
    'shalaka.apte@sahyadriledger.example',
    'nikhil.bhosale@sahyadriledger.example',
    'rasika.phadke@sahyadriledger.example',
    'amol.jadhav@sahyadriledger.example',
    'swati.kale@sahyadriledger.example',
    'tejas.wagh@sahyadriledger.example',
    'gauri.limaye@sahyadriledger.example',
    'harshad.naik@sahyadriledger.example',
    'mrunal.deo@sahyadriledger.example',
    'siddharth.more@sahyadriledger.example',
    'ketaki.bhagwat@sahyadriledger.example',
    'prathamesh.karve@sahyadriledger.example',
    'isha.paranjape@sahyadriledger.example',
    'varun.chitale@sahyadriledger.example',
    'ankita.shinde@sahyadriledger.example',
    'rohan.gadgil@sahyadriledger.example',
    'mansi.joglekar@sahyadriledger.example',
    'yash.dandekar@sahyadriledger.example',
    'neeraj.sawant@sahyadriledger.example',
    'pallavi.thatte@sahyadriledger.example',
    'chinmay.oak@sahyadriledger.example',
    'shruti.mahajan@sahyadriledger.example',
    'aniket.pande@sahyadriledger.example',
    'rutuja.kelkar@sahyadriledger.example',
    'saurabh.gokhale@sahyadriledger.example',
    'vaishnavi.datar@sahyadriledger.example',
    'kunal.inamdar@sahyadriledger.example',
    'aarti.salunkhe@sahyadriledger.example',
    'devendra.mule@sahyadriledger.example',
    'priyanka.nene@sahyadriledger.example',
    'abhijit.pendse@sahyadriledger.example',
    'madhura.vaidya@sahyadriledger.example',
    'ganesh.kulkarni@sahyadriledger.example',
    'sayali.ghate@sahyadriledger.example',
    'omkar.bhave@sahyadriledger.example'
  ];
  v_ids   uuid[];
  v_reqs  uuid[];
  v_decls uuid[];
  v_confs uuid[];
begin
  select coalesce(array_agg(p.id), '{}') into v_ids
  from public.profiles p where p.email = any(v_emails);
  if cardinality(v_ids) = 0 then return; end if;

  -- Nothing else in the firm may depend on these people (they lead no client or engagement and
  -- made no decisions); stop rather than delete someone else's records.
  if exists (select 1 from public.clients where client_partner_id = any(v_ids) or created_by = any(v_ids))
     or exists (select 1 from public.engagements where engagement_partner_id = any(v_ids) or created_by = any(v_ids))
     or exists (select 1 from public.engagement_members where added_by = any(v_ids) and not (user_id = any(v_ids)))
     or exists (select 1 from public.declaration_requests where created_by = any(v_ids) and not (user_id = any(v_ids)))
     or exists (select 1 from public.overrides where user_id = any(v_ids) or by_user = any(v_ids))
     or exists (select 1 from public.questionnaire_versions where v_ids && array[drafted_by, submitted_by, approved_by, reviewed_by])
     or exists (select 1 from public.prospect_decisions where by_user = any(v_ids))
     or exists (select 1 from public.report_exports where by_user = any(v_ids))
     or exists (select 1 from public.api_keys where created_by = any(v_ids))
     or exists (select 1 from public.conflict_events e join public.conflicts c on c.id = e.conflict_id
                where e.by_user = any(v_ids) and not (c.user_id = any(v_ids))) then
    raise exception 'Some records of other people depend on the people being removed; nothing was deleted.';
  end if;

  select coalesce(array_agg(id), '{}') into v_reqs from public.declaration_requests where user_id = any(v_ids);
  select coalesce(array_agg(id), '{}') into v_decls from public.declarations where user_id = any(v_ids);
  select coalesce(array_agg(id), '{}') into v_confs from public.conflicts
  where user_id = any(v_ids) or declaration_id = any(v_decls);

  alter table public.conflict_events disable trigger conflict_events_append_only;
  alter table public.declaration_answers disable trigger declaration_answers_append_only;
  alter table public.holdings_snapshots disable trigger holdings_snapshots_append_only;
  alter table public.declarations disable trigger declarations_immutable;

  delete from public.conflict_events where conflict_id = any(v_confs);
  delete from public.conflicts where id = any(v_confs);
  delete from public.declaration_answers where declaration_id = any(v_decls);
  delete from public.holdings_snapshots where declaration_id = any(v_decls);
  delete from public.declarations where id = any(v_decls);
  delete from public.declaration_drafts where request_id = any(v_reqs) or user_id = any(v_ids);
  delete from public.declaration_requests where id = any(v_reqs);
  delete from public.engagement_members where user_id = any(v_ids);
  delete from public.holdings where user_id = any(v_ids);
  update public.quarterly_prompts set by_user = null where by_user = any(v_ids);
  update public.jobs_runs set by_user = null where by_user = any(v_ids);
  update public.settings set updated_by = null where updated_by = any(v_ids);

  alter table public.conflict_events enable trigger conflict_events_append_only;
  alter table public.declaration_answers enable trigger declaration_answers_append_only;
  alter table public.holdings_snapshots enable trigger holdings_snapshots_append_only;
  alter table public.declarations enable trigger declarations_immutable;

  delete from public.profiles where id = any(v_ids);
  delete from auth.users where id = any(v_ids);
end $$;
