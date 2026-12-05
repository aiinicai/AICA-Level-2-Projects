-- ============================================================
-- DRISHTI — DOCUMENT ENGINE + LIBRARY (add-on to Vidhi)
-- Run ONCE in Supabase SQL Editor after kartavya-vidhi.sql
-- ============================================================

create table vdh.doc_templates (
  id         bigint generated always as identity primary key,
  code       text unique not null,
  name       text not null,
  body       text not null,
  is_active  boolean not null default true,
  updated_at timestamptz not null default now()
);

create table vdh.eng_documents (
  id            bigint generated always as identity primary key,
  engagement_id bigint not null references kvy.engagements(id) on delete cascade,
  title         text not null,
  body          text not null,
  created_by    uuid default auth.uid(),
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now()
);

create table vdh.library (
  id       bigint generated always as identity primary key,
  category text not null default 'General',
  title    text not null,
  url      text not null,
  seq      int not null default 0
);

alter table vdh.doc_templates enable row level security;
alter table vdh.eng_documents enable row level security;
alter table vdh.library       enable row level security;

create policy dt_read on vdh.doc_templates for select to authenticated
  using (app.my_role() not in ('pending','external'));
create policy dt_write on vdh.doc_templates for all to authenticated
  using (app.my_role() in ('super_admin','admin','partner'))
  with check (app.my_role() in ('super_admin','admin','partner'));

create policy ed_read on vdh.eng_documents for select to authenticated
  using (app.can_see_engagement(engagement_id));
create policy ed_write on vdh.eng_documents for insert to authenticated
  with check (app.can_see_engagement(engagement_id)
              and app.my_role() not in ('pending','external'));
create policy ed_edit on vdh.eng_documents for update to authenticated
  using (app.can_see_engagement(engagement_id)
         and app.my_role() not in ('pending','external'))
  with check (true);

create policy lib_read on vdh.library for select to authenticated
  using (app.my_role() not in ('pending','external'));
create policy lib_write on vdh.library for all to authenticated
  using (app.my_role() in ('super_admin','admin','partner'))
  with check (app.my_role() in ('super_admin','admin','partner'));

grant select, insert, update, delete on vdh.doc_templates to authenticated;
grant select, insert, update         on vdh.eng_documents to authenticated;
grant select, insert, update, delete on vdh.library       to authenticated;
grant usage on all sequences in schema vdh to authenticated;

-- ---------- SEED: Quick-links library ----------
insert into vdh.library (category, title, url, seq) values
 ('Government Portals','Income Tax e-Filing','https://www.incometax.gov.in',1),
 ('Government Portals','GST Portal','https://www.gst.gov.in',2),
 ('Government Portals','MCA','https://www.mca.gov.in',3),
 ('Government Portals','TRACES','https://www.tdscpc.gov.in',4),
 ('Government Portals','EPFO','https://www.epfindia.gov.in',5),
 ('Government Portals','E-Invoice / E-Way Bill','https://einvoice1.gst.gov.in',6),
 ('ICAI','ICAI e-Library','https://elibrary.icai.org',10),
 ('ICAI','Standards on Auditing','https://www.icai.org/post/standards-on-auditing',11),
 ('ICAI','CARO 2020 Guidance Note','https://www.icai.org',12),
 ('ICAI','UDIN Portal','https://udin.icai.org',13),
 ('Regulators','NFRA','https://nfra.gov.in',20),
 ('Regulators','IBBI','https://ibbi.gov.in',21),
 ('Regulators','SEBI','https://www.sebi.gov.in',22);

-- ---------- SEED: one sample document template ----------
-- The firm's own letter formats are not part of this public copy. This short
-- sample exists so the merge engine is demonstrable: every {{token}} below is
-- replaced from the engagement and the client record when the document is
-- generated, and the result is exported to Word on the firm's letterhead.
insert into vdh.doc_templates (code, name, body) values
('SAMPLE-EL','Sample Engagement Letter (demonstration only)',
$doc${{today}}

The Board of Directors
{{client_name}}
{{client_address}}
{{client_city}}

Dear Sir / Madam,

Sub: {{service_name}} for the financial year {{fy_start}} to {{fy_end}}

We refer to your appointment of {{firm_name}} to carry out the {{service_name}}
of {{client_name}} (PAN {{client_pan}}) for the year ended {{fy_end}}.

This engagement is recorded in our system under reference {{engagement_code}}.
{{partner_name}} is the engagement partner and {{manager_name}} will lead the
fieldwork. The scope, deliverables, timelines and fees agreed with you are set
out in the annexure to this letter.

Please confirm your agreement by signing and returning the duplicate copy.

Yours faithfully,
For {{firm_name}}
Chartered Accountants
Firm Registration No.: {{firm_frn}}


Signature
Name and Designation:
Date:
Place:$doc$)
on conflict (code) do nothing;
