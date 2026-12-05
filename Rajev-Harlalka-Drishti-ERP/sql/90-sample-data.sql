-- ============================================================
-- DRISHTI -- 90: SAMPLE DATA (fictional)
--
-- Run this LAST, and only if you want something to look at. It creates
-- five invented clients, two short audit checklists and one three-step
-- process so that every screen has content.
--
-- Every name, PAN and phone number below is invented. The real system runs
-- on a live client master which is NOT part of this public copy, for obvious
-- reasons: a chartered accountant's client list is confidential.
--
-- Safe to re-run. Delete the sample rows afterwards with the block at the
-- bottom of this file.
-- ============================================================

-- ---------- 1. CLIENTS ----------
insert into spk.groups (name)
select g from (values ('Sample Group One'), ('Sample Group Two')) as t(g)
where not exists (select 1 from spk.groups where name = t.g);

insert into spk.clients (name, pan, constitution, status, branch_code, email, phone, city, state, group_id)
select v.name, v.pan, v.constitution, v.status, 'KOL', v.email, v.phone, 'Kolkata', 'West Bengal',
       (select id from spk.groups where name = v.grp)
from (values
  ('Alpha Trading Private Limited', 'AAAPA1111A', 'Private Limited', 'active',
   'accounts@example.com', '9000000001', 'Sample Group One'),
  ('Beta Textiles LLP',             'AAAPB2222B', 'LLP',             'active',
   'finance@example.com',  '9000000002', 'Sample Group One'),
  ('Gamma Exports',                 'AAAPC3333C', 'Partnership Firm','active',
   'office@example.com',   '9000000003', 'Sample Group Two'),
  ('Delta Charitable Trust',        'AAAPD4444D', 'Trust',           'active',
   'trust@example.com',    '9000000004', 'Sample Group Two'),
  ('Epsilon Consulting',            'AAAPE5555E', 'Individual',      'prospect',
   'hello@example.com',    '9000000005', 'Sample Group Two')
) as v(name, pan, constitution, status, email, phone, grp)
where not exists (select 1 from spk.clients c where c.name = v.name);

-- ---------- 2. TWO SHORT CHECKLISTS ----------
-- The firm's real Vidhi library (25 templates, several hundred procedures)
-- is its own work product and is not published here. These two are written
-- for this sample so the checklist engine can be seen working.
insert into vdh.templates (code, name, service_id)
select 'SAMPLE-CASH', 'Sample -- Cash and Bank (Execution)',
       (select id from spk.services where code = 'STATAUD')
where not exists (select 1 from vdh.templates where code = 'SAMPLE-CASH');

insert into vdh.template_items (template_id, seq, phase, sr, procedure, standard, key_actions, watch_outs)
select (select id from vdh.templates where code = 'SAMPLE-CASH'), v.*
from (values
  (1, 'A -- Planning',  'A.1', 'Obtain the list of all bank accounts operated during the year and agree it to the prior year.',
      'SA 315', 'Ask for a fresh bank list signed by management.', 'Accounts opened and closed mid-year are the ones that get missed.'),
  (2, 'B -- Execution', 'B.1', 'Obtain bank confirmations directly from each bank and agree them to the ledger.',
      'SA 505', 'Send requests under the firm letterhead; follow up in writing.', 'A confirmation routed through the client is not an external confirmation.'),
  (3, 'B -- Execution', 'B.2', 'Verify the year-end bank reconciliation and trace material reconciling items to the subsequent period.',
      'SA 500', 'Check cheques issued but not presented for more than three months.', 'Long-outstanding entries that reverse in April are a classic window-dressing signal.'),
  (4, 'C -- Reporting', 'C.1', 'Confirm the cash on hand was physically verified and the count sheet is on file.',
      'SA 501', 'Attach the signed count sheet to the working paper.', 'Large cash balances at a year end need an explanation, not just a count.')
) as v(seq, phase, sr, procedure, standard, key_actions, watch_outs)
where not exists (select 1 from vdh.template_items ti
                  join vdh.templates t on t.id = ti.template_id
                  where t.code = 'SAMPLE-CASH');

insert into vdh.templates (code, name, service_id)
select 'SAMPLE-ACCEPT', 'Sample -- Client Acceptance',
       (select id from spk.services where code = 'STATAUD')
where not exists (select 1 from vdh.templates where code = 'SAMPLE-ACCEPT');

insert into vdh.template_items (template_id, seq, phase, sr, procedure, standard, key_actions, watch_outs)
select (select id from vdh.templates where code = 'SAMPLE-ACCEPT'), v.*
from (values
  (1, 'A -- Acceptance', 'A.1', 'Evaluate the integrity of the prospective client and its principal owners.',
      'SQC 1', 'Search the public record and the regulator databases.', 'Reluctance to give basic information is itself information.'),
  (2, 'A -- Acceptance', 'A.2', 'Confirm the firm has the competence, time and resources to perform the engagement.',
      'SQC 1', 'Check partner and staff availability against the reporting deadline.', 'Taking work the firm cannot staff is how deadlines are missed.'),
  (3, 'A -- Acceptance', 'A.3', 'Communicate with the outgoing auditor and record the response.',
      'Code of Ethics', 'Write before accepting, not after.', 'Accepting before the predecessor replies is a professional misconduct risk.')
) as v(seq, phase, sr, procedure, standard, key_actions, watch_outs)
where not exists (select 1 from vdh.template_items ti
                  join vdh.templates t on t.id = ti.template_id
                  where t.code = 'SAMPLE-ACCEPT');

-- ---------- 3. ONE PROCESS FOR THE FMS ENGINE ----------
-- Three steps, each with a turnaround and a small field set. Raise a work
-- request against it in Kartavya - Work to watch the flow run.
insert into fms.processes (code, name, description, service_id)
select 'SAMPLE-ITR', 'Sample -- Individual Income Tax Return',
       'A deliberately simple three-step flow, written to demonstrate the engine.',
       (select id from spk.services where code = 'ITR')
where not exists (select 1 from fms.processes where code = 'SAMPLE-ITR');

insert into fms.steps (process_id, seq, name, instructions, doer_mode, doer_role, tat_value, tat_unit)
select (select id from fms.processes where code = 'SAMPLE-ITR'), v.*
from (values
  (1, 'Collect documents',
      'Form 16, interest certificates, capital gains statements, proof of deductions.',
      'role', 'staff',   3, 'days'),
  (2, 'Prepare and reconcile computation',
      'Prepare the computation and reconcile it with AIS and Form 26AS before review.',
      'role', 'staff',   2, 'days'),
  (3, 'Review and file',
      'Partner review, client confirmation, then file and record the acknowledgement number.',
      'role', 'partner', 2, 'days')
) as v(seq, name, instructions, doer_mode, doer_role, tat_value, tat_unit)
where not exists (select 1 from fms.steps s
                  join fms.processes p on p.id = s.process_id
                  where p.code = 'SAMPLE-ITR');

insert into fms.step_fields (step_id, seq, label, ftype, is_required, help_text)
select s.id, v.seq, v.label, v.ftype, v.is_required, v.help_text
from fms.steps s
join fms.processes p on p.id = s.process_id and p.code = 'SAMPLE-ITR'
join (values
  (1, 1, 'Form 16 received',          'checkbox', true,  null),
  (1, 2, 'Documents collected on',    'date',     true,  'The date the last document came in.'),
  (1, 3, 'Scanned file',              'file',     false, 'Attach the document set.'),
  (2, 1, 'Total income computed',     'number',   true,  'Rupees, no commas.'),
  (2, 2, 'Agrees with 26AS / AIS',    'passfail', true,  'Fail here routes the work back.'),
  (3, 1, 'Acknowledgement number',    'text',     true,  '15 digits from the filed return.'),
  (3, 2, 'Filed on',                  'date',     true,  null)
) as v(step_seq, seq, label, ftype, is_required, help_text) on v.step_seq = s.seq
where not exists (select 1 from fms.step_fields f where f.step_id = s.id);

-- ---------- PROOF IT RAN ----------
select (select count(*) from spk.clients   where name like 'Alpha%' or name like 'Beta%'
          or name like 'Gamma%' or name like 'Delta%' or name like 'Epsilon%') as sample_clients,
       (select count(*) from vdh.templates where code like 'SAMPLE-%')         as sample_checklists,
       (select count(*) from fms.steps s join fms.processes p on p.id = s.process_id
          where p.code = 'SAMPLE-ITR')                                         as sample_steps,
       (select count(*) from fms.step_fields f join fms.steps s on s.id = f.step_id
          join fms.processes p on p.id = s.process_id where p.code = 'SAMPLE-ITR') as sample_fields;
-- expect: 5, 2, 3, 7

-- ---------- TO REMOVE THE SAMPLE DATA ----------
-- delete from fms.processes where code = 'SAMPLE-ITR';          -- steps and fields cascade
-- delete from vdh.templates  where code like 'SAMPLE-%';        -- items cascade
-- delete from vdh.doc_templates where code = 'SAMPLE-EL';
-- delete from spk.clients where name in ('Alpha Trading Private Limited','Beta Textiles LLP',
--   'Gamma Exports','Delta Charitable Trust','Epsilon Consulting');
-- delete from spk.groups  where name in ('Sample Group One','Sample Group Two');
