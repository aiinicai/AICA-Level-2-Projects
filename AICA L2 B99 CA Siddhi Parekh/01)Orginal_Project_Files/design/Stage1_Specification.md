# PeerLens Assurance

**Stage 1 | Software Requirement Specification & Regulatory Blueprint**  
Version 0.1 • 30 November 2026 • AICA Level 2 Capstone Project  
*Precision in Selection. Privacy in Processing.*

## 1. Executive decision and scope

The approved design is a native, local Windows 10/11 application for an appointed peer reviewer to import original partner/year UDIN spreadsheets, reconcile the population, propose defensible assurance engagement samples, obtain reviewer approval and produce local reports. Preserve the Lovable appearance. No n8n, internet dependency, cloud database, external AI runtime, telemetry, webhooks, automatic mail, server or browser framework. Python/PySide6 Widgets/QSS are the implementation baseline. This stage freezes a design baseline; it does not certify regulatory compliance or provide a functioning desktop application.

**Capstone release gate:** use synthetic data only. Demonstrate import, reconciliation, classification, rule-based selection, reviewer decisions and export. Professional Mode remains locked until applicable regulatory interpretations, authorization, security, production parser validation, Windows deployment and professional acceptance are completed. No arbitrary limit on partners, branches, files or assignments; enforce technical resource limits for safe imports, with transparent messages.

## 2. Source register and design audit

| Reference | Scope inspected / role |
|---|---|
| Lovable ZIP; core/complete TXT | 101 original files; route inventory, navigation, demo data, CSS, key UI implementations and remote dependency/error hooks. ZIP integrity check passed. TXT references accessible. |
| GUI SCREENSHOTS.docx | Three pages, seven preview screens: dashboard, PU, partners, branches, financials, import, import status. |
| Sample Selection Criteria PDF | All five pages. A checklist, B minimum, ten criteria, C suggested format and counting notes. Primary rule baseline. |
| Form 1 (.doc) | Application, Part A profile, clauses 11, 14, 16, 17, 19, 21, 22 and A–K; Part B(II) 14. |
| Form 2 (.docx) | Confidentiality, conflict, qualification/assistant declaration (clause 6(7)). |
| Form 6 (.docx) | Clause 7(3): questionnaire reference, information requested, reason and due date. |
| Handbook, Jan 2023 | 142 PDF pages; pp. 68–70 (printed 58–60), guidance on receipts, concentration, tenders, UDIN reconciliation. |
| Guidelines 2022 | 112 PDF pages; pp. 14–24 (printed 1–11), 44–45 (printed 31–32), definitions, coverage, process and confidentiality. |
| Peer Reviewer Portal User Manual | 13 pages; pp. 3–5, Form 2/2A, Form 1 correction, Form 5 selection workflow. |

Page numbers in this specification are PDF page numbers unless expressly identified as printed pages. The supplied criteria remain listed on ICAI's public formats/annexures page (https://www.icai.org/post/prb-formats-annexures-mfr-its-cpr). This is a limited public-source cross-check, not a complete amendment or case-specific verification. The forms page (https://www.icai.org/post/18671) separately lists AQMM v2.0 material for initiation on/after 01-04-2025. Review current directions and the actual appointment before live use. The official publications should not be redistributed in a product without permission.

### 2.1 Prototype audit and screen mapping

The existing React/TypeScript application uses TanStack Router, Tailwind, Recharts, Lucide icons, seeded demonstration data and mock toast responses. It contains 17 sidebar screens plus login. Main references: `src/components/shell/nav.ts`, `AppShell.tsx`, `src/styles.css`, `src/lib/demo-data.ts`, `src/routes/*.tsx`. Its actual demo firm is a fictional five-partner LLP with Mumbai HO, Pune and Bengaluru branches, FY 2022-23 to 2024-25. Keep that presentation fixture as the initial demo; allow any confirmed review period. No preset real review year. Screenshot values are illustrative, not selection evidence.

| Route/screen | Native PySide6 conversion / functional gap |
|---|---|
| /login | Two-column brand/login screen; prototype form only navigates, no real credential validation. |
| / | Dashboard KPI cards, partner/year chart, opinion mix, exceptions and selection status; replace fixture statistics with computed data. |
| /practice-unit | PU profile and summary; save verified local assignment details. |
| /partners | Partner cards and table; add/remove is in-memory demo behavior; implement historic membership and controlled edit/retire. |
| /branches | Office cards and add control; real branch records, partner-location history. |
| /financials | Receipts chart/year summary; exact monetary input and basis evidence. |
| /udin-import | Mock file picker and progress; implement safe local import workers, cancel and progress. |
| /import-status | Partner-year receipt matrix; computed from expected, received, NIL, partial and verified states. |
| /column-mapping | Simulated re-detection; preview and approved mapping. |
| /register | Fixture engagement table; distinct UDIN and engagement tabs, searchable, traceable. |
| /validation | Fixture exceptions; true reconciliation, classification and resolution queue. |
| /additional-info | Mock pending fields; evidence-based exception requests and Form 6 draft. |
| /criteria | Demo criteria checkboxes; replace with read-only mandatory rule catalog and status. |
| /sampling | Fixed 28 demo engagements; real rule-driven proposed selection and explanations. |
| /approval | Simulated approval; immutable revisions and validated approval/replacement. |
| /reports | Simulated downloads; native local Excel/PDF, Annexure C and reconciliation. |
| /security | Simulated encryption/offline switches; real controls and honest verification status. |
| /audit-trail | Fictional event list; actual sanitized append-only event stream. |

Other required modules are nested in existing routes: classification in register/validation; Form 1 reconciliation in validation; Annexure C in reports; project and mode isolation in login/shell. Add assignment selector and review prerequisites without redesigning sidebar. Preserve navy sidebar, pale blue-gray background, white cards, teal/emerald status accents, restrained gold CTA and serif display headings. Use locally bundled or system fonts; original Fraunces/Inter/JetBrains Mono may be bundled only after license verification. Remove Google Fonts URLs and Lovable error hooks (`src/routes/__root.tsx`, `src/lib/lovable-error-reporting.ts`), web stack and external assets. Use Qt layouts, model/view tables, high-DPI automatic scaling and test 100/125/150/200% scale. Do not copy demo claims like zero network calls/AES protection until implemented and tested.

### 2.2 Prototype regulatory errors to replace

The mock catalog calls modified opinions mandatory, groups bank/NBFC audits, uses a fixed ₹500 crore turnover risk threshold, requires two samples per partner and preassigns 28 rows. None is the equivalent of the supplied ten selection criteria. Do not import demo sample flags into the rule engine. Modified opinions and other risks may inform additional discretionary sampling, not substitute for mandatory rules. Also fix the default demo data by generating consistent client IDs, real relationships and coherent signing dates; no random conflicting entity type for the same client.

## 3. Inputs, workflow and data definitions

**Assignment:** PU name/FRN (or individual membership number), constitution, establishment date, application/appointment dates, review reference, review cycle, confirmed start/end, selected scope HO/branches, reviewer ID, authorization and Form 2/2A status. For branch-only review record Board-appointed scope and handoff, not automatically firm-wide completeness. Form 1 Part A 11,14: historical signing partners, membership IDs (strings), join/leave, assurance status, branches, assurance status and dated partner-location relationships. Form 1 Part A 16/17: total PU receipts, assurance-function receipts and revenue from assurance-service clients as distinct measures, financial year, evidence; client/group concentration data only when required. Avoid double-counting central billing. No blanket requirement for 25 fields per UDIN.

**Original files:** XLS, XLSX and CSV; allow multi-select and folder import (show recursive preview, exclude unsupported file types and links). Treat workbooks as read-only data, not executable content. Scan plausible header rows and normalize aliases (UDIN/document description/signing date/generated date/client name/PAN/MRN/FY/status), score candidates, present manual mapping for uncertain matches, save approved mappings per format fingerprint. Do not claim these are official export fields until representative files arrive. Preserve exact source, sheet, row, hash and mapping version; avoid storing unnecessary raw data beyond retention needs. Deduplicate identical file hashes; retain all row lineage for duplicate UDIN; quarantine conflicting fields. Support multi-sheet and multi-partner files, several files per partner/year, declared NIL, partial data, conflicting mapping, encoding/decimal/date ambiguity. Distinguish blank from confirmed NIL. Limit decompression ratio, file size/rows and processing time safely, not hard-coded practice size restrictions; allow documented batch processing. Do not evaluate formulas or external links; formula-derived values require confirmation. No macros.

**Identity and engagement model:** Normalize reliable PAN only locally, HMAC with project-specific secret for stable token; no plain PAN hashes; retain optional encrypted identity mapping only if needed. Missing or invalid PAN creates provisional code; never merge solely on similar name. Confirm conflicts, branches or units sharing PAN, group relations and client identity. Unique UDIN is separate from raw row. One engagement may have multiple documents/UDINs and one UDIN may require verification against multiple records. Revoked UDIN remains traceable; confirm replacement or underlying engagement. Keep original and canonical descriptions, signing date, generation date, signing FY, underlying engagement FY, signing partner, engagement location, type, eligibility and evidence. No automatic exclusion merely because a UDIN is revoked or missing.

**Population:** Guidelines 2(2), pp. 14–15, define assurance and exclude management consulting, representation, tax returns/advice, compilation, specified assistance, expert testimony/opinion, due diligence and other non-prescribed services. Guidelines 2(15), p. 16, define ordinary three-year period before selection year or Board-specified period; 4(1), p. 19, uses engagements signed during that period. Confirm actual scope from appointment and Form 1 rather than infer from today's date, filename, UDIN generation or underlying audit year. Differentiate signing-period and engagement-FY labels for reconciliation and coverage. Clause 7(5), p. 22, requires consideration of controls, size/nature, methodology, partner/location and fees; 7(7) permits enlarging sample.

**Five counts:** (1) imported raw rows; (2) distinct UDIN records, with status breakdown; (3) confirmed distinct clients, plus provisional separately; (4) distinct in-scope assurance engagement instances; (5) distinct countable client/service groups. A sample group may include multiple selected years, signers or branches; preserve each selected engagement instance and do not credit unselected instances. Separately show unresolved records and excluded non-assurance/out-of-scope items. Maintain signed date and financial period even if different.

**Reconciliation:** Handbook p. 70/printed 60 requires obtaining partner-wise, year-wise UDIN lists and checking with Form 1; Form 1 Part A 22 signed reports/certificates and Annexure A; criteria checklist p. 1 items 6,9 and compliance item 3 require matching relevant population/selected counts with final-report Annexure I and Form 1 22 A–K. Use a bridge from raw UDIN counts to confirmed service instances and Form 1 rows rather than forcing equality by dropping records. Reviewer explains differences (e.g., duplicate, revoked, multiple UDIN, excluded service, omitted engagement, different count basis). Import or enter only required Form 1 details and add non-UDIN engagements with verified source evidence. A–K are classification codes, not the same as engagement services. Unknown data blocks final approval where material.

**Workflow states:** Create assignment -> prerequisites -> enter masters/financials -> import -> map -> identity/service validation -> reconcile with Form 1 -> resolve mandatory facts -> proposed sample -> coverage checks -> reviewer approval -> controlled export -> retain or purge under approved policy. Use Form 6 draft when input missing, capturing clause/reference, information requested, reason, due date and response. Portal manual pp. 3–4: track Form 2 confidentiality and Form 2A eligibility separately. Page 5: Form 5 includes visit date and client selections, some preselected by portal; reviewer must compare and include portal-mandated clients where applicable. No portal credentials, scraping, automatic submission or integration. Provide local Form 5 selection schedule and Form 6 draft; statutory submission remains manual. Guidelines 7(1)–(4), pp. 21–22: confidentiality acknowledgment, Form 5 notice, Form 6 additional clarification and sample intimation within stated timings. Track dates locally, no automated email.

## 4. Verified regulatory catalog and implementation mapping

### 4.1 Minimum and sample counting

Annexure B p. 3 A (more than 3 financial years): average annual gross receipts/revenue from assurance service clients for the review period. Use exact INR/paise, not rounded display values. Calculate arithmetic average for verified annual figures over applicable period; short/stub period basis requires confirmation. Boundaries are lower inclusive, upper exclusive.

| Revenue (crore) | Minimum |
|---|---:|
| <5 | 10 |
| 5 to <10 | 15 |
| 10 to <20 | 20 |
| 20 to <30 | 25 |
| 30 to <50 | 30 |
| 50 or more | 50 |

A note (1): if total population below the prescribed minimum, select 100%, record Board intimation and indicate 18-month certificate guidance. B (1–3 financial years): <5 assurance clients select 100% and Board intimation, 18-month guidance; 5–9 clients select 100% and Board intimation, three-year guidance; >=10 use the table (three-year guidance). Subsequent cycles incomplete three-year period: 18-month guidance until full period. If young firm has >=10 clients but insufficient countable population against revenue table, require reviewer/Board confirmation of overlap and validity; never silently reduce. New Unit under Guidelines 2(12), 5(iv), 8 is a distinct procedure (less than 12 months before application or existing >12 months with no assurance services); do not equate it to 1–3 financial years. No-engagement/special case/age ambiguity: hold for specific instructions. The Board issues certificates; app displays guidance only.

Annexure C p. 5 notes 1–3: one client/service across years counts once; different service types count separately. Example: ABC statutory audit for three FYs plus tax audit = two countable samples, with four selected instances if all four are actually selected. Count coverage at the instance level. Annexure C has illustrative 25 rows, not a maximum. Keep Others service types distinct, specify nature; separate repeated rows when partner/branch changes, with grouped totals on a supplemental sheet to prevent double counting.

### 4.2 Rules (source: Sample Selection Criteria PDF)

| ID / source | Inputs and rule implementation | Validation / uncertainty |
|---|---|---|
| R01 p.4 cl.1 | Representative population; consider actual service, year, partner, location and risk mix. | Reviewer confirms distribution and rationale, no invented fixed quotas. |
| R02 p.4 cl.2 | Highest comparable turnover among statutory audit assignments, supported by evidence. | Missing figures require verified highest-client declaration or additional data; ties and comparable period/basis reviewed. |
| R03 p.4 cl.3 | At least five collectively from listed entities, central/state PSU and central cooperative society statutory audit cohort; all when fewer. | Confirm entity flags and service, count distinct groups, retain selected instances. Do not restrict to Form 1 category C thresholds. |
| R04 p.4 cl.4 | One each applicable bank and insurance CSA; substitute SBA if PU does not undertake CSA. | Distinguish bank, insurance, CSA and SBA; no generic NBFC substitute; reviewer confirms mixed/insurance substitution cases. |
| R05 p.4 cl.5 | Each assurance type, including tender-derived service. Form 1 21, 22. | Separate tender flag; confirmed service taxonomy; reviewer confirms breadth of tender coverage. |
| R06 p.4 cl.6 | Assurance clients contributing >=15% to total firm revenue; Form 1 Part A 17. | Exactly 15% included. Annual denominator and client/group receipts evidence; no double count. Conservative proposal includes all qualifying clients/groups; Handbook p.68 says at least one, confirm interpretation and group selection. |
| R07 p.4 cl.7 | Each location where PU renders assurance; include listed clients at branches. | Use engagement location at signing; verify branch listing status and assigned scope. |
| R08 p.4 cl.8 | At least one assurance sample from each relevant partner. | Historical signers included; confirm partner with no assurance services. Not two per partner. |
| R09 p.4 cl.9 | Each review year represented; same sample for three years counts once. | Selected instances only; clarify zero-engagement year or underlying FY mismatch. |
| R10 p.4 cl.10 | Include clients with FRRB/other regulator advisory. | Form 1 Part B II 14(ii)–(iv); distinguish general inspection from advisory; match affected engagements with reviewer. |
| R11 p.3 Annexure B A/B | Minimum band/full selection/age and validity as above. | Block if revenue, age, population or Board-specific basis unknown. |
| R12 p.5 Annexure C notes | Count client/service pairs, retain year/partner/location details. | Do not count raw UDINs, repeated years or repeated same-service records twice. |

Source cross-reference: p. 2 Sample Checklist corroborates R02–R11. Form 1 Part A 17 wording is >15% whereas criteria are >=15%; explicitly seek exact boundary data. Handbook p.68/printed 58 also uses >=15% for sample guidance. Form 1 16 permits alternative total receipts; Handbook p.68 indicates this clause relates to fee determination. Obtain and document Annexure B's actual revenue basis separately. Do not use total firm receipts or assurance-function revenue as automatic substitutes. Form 1 Part A 22 A–K and Handbook pp.69–70 support tenders/classifications; Part B II 14 is reproduced in Handbook p.30/printed 20.

### 4.3 Form 1 classification dictionary (Form 1 Part A 22, pp. 10–12)

| Code | Entity category (summary) |
|---|---|
| A | Bank or insurance company |
| B | NBFC with public deposits of ₹100 crore or above |
| C | Central/state PSU or central cooperative society with turnover >₹250 crore or net worth >₹5 crore |
| D | Listed enterprise in India/abroad as defined by SEBI LODR 2015 |
| E | Asset management company or mutual fund |
| F | Financial statements prepared under Ind AS |
| G | Body corporate including trusts covered under public interest entities |
| H | Funds raised from public, banks, FIs or donations/contributions >₹50 crore during period |
| I | Central/state government scheme funding >₹50 crore during period |
| J | Net worth >₹100 crore or turnover >=₹250 crore during period |
| K | Any other |

Do not infer classifications from client names; support evidence and multiple possible flags, reviewer-confirmed Form 1 reporting category and avoid double counting in aggregate reports. Service columns CSA, SA (including branch audit), TA, IA and Others (specific type). Branch audit retains separate subtype. No fixed mandatory risk score. If data unavailable, display pending rather than false/N.A.

## 5. Proposed algorithm and auditability

1. Freeze normalized population and evidence snapshot; calculate a hash; verify rule pack version, applicable period, declared facts and reconciliation. Block professional final approval for unresolved required evidence. A draft can be clearly marked incomplete.
2. Build engagement-instance candidates and client/service groups. Lock mandatory items (including verified portal-mandatory selections). Generate coverage constraints for R02–R10, full population if applicable and distinct group minimum R11; R12 establishes counting. Record evidence for each required obligation and applicability.
3. Use local deterministic constraint optimization (OR-Tools CP-SAT optional) to satisfy required coverage while limiting redundant groups/instances, then select representative/risk-informed additional groups as necessary. Variables x_e (selected instance) and y_g (group selected), with x_e <= y_g and y_g <= sum(x_e) for instances in group. Sum(y_g) >= required minimum. Mandatory, coverage and full population constraints cannot be traded for risk scores. Risk criteria are discretionary; reviewer may enlarge target. Use seeded sampling within defined strata, stable input ordering and recorded versions. Do not optimize solely to the smallest legal sample; document representativeness and rationale.
4. If infeasible or incomplete, return unmet constraints and evidence requests, never a silent relaxation. If solver times out, mark outcome and only permit a reviewer-verified feasible proposal; use a deterministic greedy candidate generator plus independent validator as an MVP/fallback, not an assurance of optimality.
5. Verify sample with independent coverage checker; show mandatory reasons, additional selection reasons, eligible universe, per-rule counts, selected instance count and distinct group count. Any change to population, rule pack or material facts invalidates previous draft approval. Preserve earlier runs; replacement creates revision with reason and revalidation. Approval records reviewer/time and hashes; export current approved snapshot only, drafts clearly marked. Board-specific override requires documented direction and versioned exception, not arbitrary checkbox.

## 6. Architecture and logical database

Native Qt Widgets/QSS with QStackedWidget navigation, QTableView + models/proxies, QThreadPool workers with cancellable import and no UI blocking, local charts (Matplotlib QtAgg or QPainter) and local icon assets. Separate domain services from UI; UI never manipulates raw SQL or calls external providers. Structured exception codes. No embedded web engine, Python HTTP server, external process for data parsing, or runtime pip installs. Python 3.12 x64 proposed compatibility baseline; pin and test exact package builds on Windows.

```
peerlens/
  main.py                 # startup / local mode and login
  app/                    # controller, assignment lifecycle
  ui/                     # shell, pages, widgets, models, theme.qss
  domain/                 # typed records, dates, money, evidence
  services/               # import, map, identity, classify, reconcile
  rules/                  # versioned rule pack, selector, independent validator
  storage/                # in-memory repository, encrypted vault, migrations
  security/               # auth, keys, tokens, audit, export gate
  reporting/              # xlsx, pdf, annexure_c, form6 draft
  resources/              # local icons, approved fonts/licences
  demo/                   # synthetic fixtures only
  tests/                  # unit, integration, regression, security, Windows QA
  requirements.txt        # pinned after testing
  install_dependencies.bat / run_application.bat / build_exe.bat
```

Proposed storage: one in-memory SQLite database per open assignment, no default persistent raw DB. Optional authenticated encrypted project vault (SQLite serialize/deserialize on supported build, encrypt serialized bytes with AES-256-GCM, authenticated version/header, unique nonce, project-specific key; atomic encrypted write and encrypted backup). Alternative SQLCipher only if verified Windows packaging/license works. Use standard SQLite in memory for demo/tests, never plaintext persistent professional database. Separate account metadata stores Argon2id verifier with random salt; key wrapping via OS DPAPI and/or approved passphrase-derived key, with documented offline recovery policy. No hard-coded credentials or keys; a demo-only account is allowed in demo storage. Memory handling cannot promise guaranteed zero remnants; OS paging/crash/hibernation/backup settings are residual controls. Keep per-project paths away from sync directories and warn for network paths/reparse points; no logs containing filenames/identifiers where unnecessary.

**Logical schema:** supplied `schema.sql` is an executable, tested logical model, not a secure production database. Each isolated project DB contains one project; a nonconfidential local index stores opaque project IDs, not raw client data. Primary relationships:

| Entity/table family | Key / contents |
|---|---|
| project, review_year | Review scope, dates, authorization; year roster. |
| partner, branch, partner_branch | Historical association and signing location. |
| source_file, mapping, raw_row | File digest, approved columns, row provenance. |
| file_group, file_group_source | Partner-year expected/NIL/received status; many files per group. |
| client, service_type, udin, udin_source | Tokenized identity, canonical service, distinct UDIN and source lineage. |
| engagement, engagement_udin | Confirmed engagement instance and many-to-many UDIN linkage. |
| form1_category, engagement_category | Entity/category evidence; reporting mapping. |
| fact, financial_fact, client_revenue | Tri-state evidence, three separate revenue measures, exact integer paise. |
| reconciliation, exception | Declared vs derived counts, reason and reviewer resolution. |
| rule_pack, selection_run | Rule provenance, population snapshot hash, seed/version, approvals/revisions. |
| sample_group, sample_instance | Unique client/service within run, selected instances; trigger rejects mismatches or ineligible instances. |
| sample_reason, rule_result | Explain selection, per-rule result incl. pending. |
| audit_event, export_log | Sanitized events, integrity digest, actor/time, report digest. |

Application services enforce business validation beyond SQL, including dates, authorizations, approval immutability, evidence integrity, and confirmed eligibility; audit history is tamper-evident (keyed chain) not tamper-proof against a privileged local attacker. Persist encrypted only, including evidence and backups. Schema version migration must preserve earlier encrypted versions and roll back on failure. Canonical source IDs/digests support reproducibility, not public disclosure.

## 7. Privacy, legal and threat model

**Regulatory baseline:** Guidelines 32, PDF p.44, imposes strict secrecy on participants; non-compliance constitutes professional misconduct. Clause 31 provides limited immunity for compliance, not carte blanche for disclosure. Form 2 pp.1–2 explicitly requires working-paper security including electronic access, restriction of disclosure and assistant declaration. Portal manual pp.3–4 adds Form 2A eligibility confirmation. Record required authorization and declarations before Professional Mode import. Local tool is not a separate legal data processor merely because it is software; reviewer/PU roles depend on actual processing and authority.

Indian IT Act sections 43/43A/66/66C/72A and applicable SPDI/CERT-In obligations require an applicability assessment; authorized local processing is not inherently prohibited but data handling can still breach law or confidentiality. DPDP Act 2023 definitions apply to digital processing, including offline personal data; corporate data may still be confidential. G.S.R. 843(E), 13-11-2025 (MeitY), schedules principal substantive DPDP provisions and IT Act section 43A omission under section 44(2) for 13-05-2027. DPDP Rules G.S.R. 846(E) also phase commencement. Verify subsequent changes before live deployment. Assess lawful basis, scope of section 17(1)(b) regulatory exemption and role of appointed reviewer rather than presume exemption or blanket consent; maintain confidentiality now. Obtain Board clarification on authorized local tools, retention and data sharing. Source: https://www.meity.gov.in/static/uploads/2025/11/c56ceae6c383460ca69577428d36828b.pdf and https://www.meity.gov.in/documents/act-and-policies/digital-personal-data-protection-rules-2025-gDOxUjMtQWa. This is design risk guidance, not legal opinion/certification.

| Risk / threat | Planned control and acceptance |
|---|---|
| Unauthorized access / theft | Local Windows user + app login, salted Argon2id, idle lock, rate limit, restricted ACL, full-disk encryption recommended; test wrong credentials and cross-project isolation. |
| Client identification | Project-specific HMAC, optional encrypted mapping; mask PAN/client names/UDIN by default, reveal only when necessary with recorded authorization; no identifier in ordinary logs. |
| Data at rest | Memory default; authenticated encrypted project files/backups, random nonce, secure key wrapping, atomic saves; tamper/wrong key tests, no plaintext DB/journal/temp files. |
| External transfer | No network code, web runtime, cloud, n8n, APIs, fonts/CDNs, telemetry; test offline with firewall and monitor outbound connections. User's OS and storage are outside app control. |
| Malicious input | Read-only parser, no formula execution, external links/macros rejected or ignored, zip/resource limits, safe CSV/XLSX output against formula injection, malformed input tests. |
| Export/retention | Masked by default, reviewer confirmation, watermark and destination check; output XLSX/PDF is sensitive even masked, not automatically encrypted; encrypted transfer/archive if required. Confirm retention with Board and preserve necessary working papers/legal holds before deletion. |
| Logs/crashes/backups | Redact errors, no client data in diagnostic telemetry, protect logs and evidence; avoid plaintext temp; document residual paging/crash/SSD recovery risk. |
| Development misuse | Synthetic data only in GitHub/AI tools/screenshots; private source repo, exclude secrets and databases; no actual client files in EXE. |

## 8. Reports and acceptance criteria

All outputs local; DD-MM-YYYY display, FY labels, Indian number formatting and explicit units. Store dates ISO and money integer paise. Export as text-safe cells, numeric amounts as numbers, audit metadata and disclaimer. Use source-linked counts and confidentiality markings, not fixed KPI figures.

Annexure C p.5 columns: Sr No, Name/Code of client, HO/branch, signing partner, relevant clauses 21 & 22 (A–K), financial year(s), CSA, SA (including branch audit), TA, IA, Others (specified). Generate actual instance-level rows with group totals separately; preserve changing signing partner/branch; include source reference/selection reason on supplemental register rather than alter official layout. Allow more than 25 rows. Form 1 reconciliation report, Form 6 draft, Form 5 schedule, financial calculation, partner/year/branch/category counts, consolidated register, revoked/duplicate/exception reports, rule checklist, justification and reviewer audit trail. Export Excel/PDF and record hashes; draft with pending markers, approved with reviewer sign-off only. No auto submission or claim of peer-review certificate issuance.

| Module | Acceptance requirement (synthetic fixtures) |
|---|---|
| 1 Login | Wrong credentials denied; demo segregated; professional gate until verified. |
| 2 Dashboard | Recompute all KPIs from source model; no mock claims in professional mode. |
| 3 PU Master | New/reopen/close assignment; confirmed scope, dates, prerequisites; no cross-PU bleed. |
| 4 Partner Master | Dynamic add/edit/retire; historical signers remain in coverage. |
| 5 Branch Master | HO/branch and assurance location; dated associations. |
| 6 Financial | Exact units/amounts; distinguish revenue bases, guard zero denominator, confirm evidence. |
| 7 Bulk import | XLS/XLSX/CSV and folder; source hash unchanged, multi-sheet, cancel, errors. |
| 8 Import status | Expected/received/partial/verified/NIL matrix, reason for NIL; no missing treated NIL. |
| 9 Mapping | Shuffled headings/extra rows; ambiguous mapping requires confirmation. |
| 10 Register | Five separate counts; search, filter, masked identities, source-row drill-down. |
| 11 Classification | Explicit taxonomy, non-assurance exclusion, ambiguous descriptions flagged. |
| 12 Validation | Duplicate/revocation conflicts retained, Form 1 bridge reconciles; no silent plugs. |
| 13 Additional info | Tri-state and evidence, Form 6 draft with questionnaire clause/reason. |
| 14 Criteria | Version/source and approval, mandatory not editable/off; unknown displayed. |
| 15 Sampling | R01–R12 independently checked, exact count and reasons, seed, infeasible diagnostics. |
| 16 Approval | Replacement retains original; recheck all rules; block unresolved or stale approval. |
| 17 Reports | Real local Excel/PDF with masked defaults and totals verified. |
| 18 Annexure C | All prescribed fields, repeat/year/service treatment and >25 rows supported. |
| 19 Audit | Actor/time/event, sanitized values, revision/hash checks. |
| 20 Security | Wrong key/tamper tests, no plaintext persistence, no external traffic, export gating. |
| 21 Modes | Separate data and keys; switching closes prior workspace; no professional data in demo. |

## 9. Test strategy, dependencies and accelerated sequence

Create 15 synthetic partner-year file groups for five partners × three years, three locations, approximately 1,500 records, matching actual sanitized header examples once supplied. A separate intentionally broken fixture suite: duplicate imports, missing partner/year, revoked/reissued, conflicting PAN, same name/different PAN, multi-service and repeated FY, out-of-scope signing date, ambiguous date/currency, non-assurance, Form 1 mismatch, missing mandatory flags. Use human-authored ground truth independent of algorithm. Test five monetary boundaries one paise below and at each band; firm age 1–3 vs >3, 4/5/9/10 clients, population smaller than minimum, zero population and special New Unit; cohort count 0/4/5/6, CSA/SBA mixed, 14.99/15/15.01% concentration, branch listed, each partner/year/type, advisory, same group across different signers/years, high mandatory overlap, missing/unknown evidence, impossible constraints, manual removal, reproducible run. Stress test 20 partners, 10k+ rows and large file handling without arbitrary partner/file cap. Windows QA: clean Windows 10/11 x64, 100/125/150/200% DPI, standard user, offline firewall, EXE packaging, no runtime downloads, password/restore, outputs. Test report counts against manually computed fixture totals. Security QA includes key handling, disk remnants, formula injection, malware-like malformed inputs and network monitor. No real client data in development or logs.

| Proposed dependency | Function / indicative licensing (verify exact versions and bundled dependencies) |
|---|---|
| Python 3.12 x64 / sqlite3 | PSF / SQLite public domain; in-memory storage. |
| PySide6 Essentials / Qt | LGPLv3/GPLv3/commercial depending on component; review dynamic distribution, notices and replacement/relink rights; avoid GPL-only components unless acceptable. |
| openpyxl / xlrd / defusedxml | XLSX, legacy XLS, safe XML; MIT / BSD-style / PSF respectively. |
| pandas (optional) / RapidFuzz | BSD-3-Clause / MIT; prefer standard library + model/view if adequate. |
| cryptography / argon2-cffi | Apache-2.0/BSD and MIT (verify transitive bindings); encryption and password hashing. |
| OR-Tools (optional) | Apache-2.0; offline optimization; license inventory of transitive solvers. |
| Matplotlib | Matplotlib license (PSF-derived); local chart backend. |
| ReportLab | BSD-style; PDF reporting. |
| pytest (dev) | MIT; testing. |
| PyInstaller (build) | GPL with bootloader exception; review redistribution requirements. |

Qt for Python licensing: https://doc.qt.io/qtforpython-6/licenses.html. Pin compatible versions and hashes after Windows test, verify all license notices, fonts/icon assets and source redistribution rights. One-folder portable distribution preferred for transparency, startup reliability and dependency replacement. Build on Windows with a clean venv and offline wheelhouse; installer optional. No runtime package installation. Windows EXE not compiled here. Use private source-control repository and immutable tagged release backups; exclude professional data, secrets, project databases and confidential outputs. Development setup may require initial package download; professional runtime must not.

| Stage / version | Deliverable and gate |
|---|---|
| 1 / v0.1 | Specification, source inventory, logical schema, mapped rule JSON, design smoke test. Ready as baseline with listed unresolved items. |
| 2 / v0.2 | Native GUI, working demo login, assignment/masters and local navigation; synthetic only; reproduce visual design; security service interfaces built from start. |
| 3 / v0.5 | Safe import/mapping/classification, reconciliation, draft engine and independent coverage validation; synthetic tests and professional rule approval. |
| 4 / v0.9 | Encrypted vault/authentication, approval, reports, audit and full security/regulatory/functional QA. Professional release remains locked until gates met. |
| 5 / v1.0 | Windows build package, offline clean-machine test, user manual, capstone deck and synthetic demonstration; professional approval separate. |

## 10. Open decisions and release readiness

**Ready now:** approved GUI design and 18 screen map; core architecture; master-data fields; file-intake workflow; exact revenue bands and general R01–R12 rule mapping; source provenance; in-memory logical schema and synthetic testing plan. Stage 2 can start immediately in Demo Mode.

**Pending professional inputs:** one or more representative sanitized UDIN exports (preserve real headings/layout, replace all identities, free text and financial confidential details); signed-date vs engagement-FY mapping and actual review appointment scope; confirm age band computation, zero-population/New Unit and short-cycle cases; minimum revenue definition/denominator where Form 1 gives alternatives; concentration selection breadth vs Handbook's at-least-one wording; CSA/SBA mixed cases, turnover ties, tender breadth, zero-engagement year and branch-listed client treatment for special scopes; actual portal mandatory selections and latest Form 2A/Form 5/Annexure C requirements. Obtain Board guidance on authority, confidentiality and retention before live use. Form 2A and Form 5 standalone forms are not among supplied documents (portal manual describes them). Current applicable amendments and case-specific directions require reviewer confirmation.

**Stage 1 actual verification:** original ZIP `testzip()` returned no corrupt member. The logical schema executed in SQLite memory, foreign keys enabled and integrity check returned ok. Rules JSON validates 12 unique enabled mandatory entries and all five revenue boundary pairs. Tests reject duplicate client/service group, orphan client, mismatched or pending engagement instance. These are design checks, not a complete selection engine test. The application, GUI, cryptography, parsing, reports, Windows EXE and no-network assertion have not yet been implemented or validated. No professional live use is authorized by this design. No actual UDIN files were supplied; no client data has been fabricated as if real.
