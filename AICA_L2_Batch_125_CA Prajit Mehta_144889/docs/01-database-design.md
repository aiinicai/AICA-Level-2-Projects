# Paper 01: Database design

"Q" numbers refer to paper 03. **Phase 2 and 3 tables are built** (sections 3.2 to 3.9, shifts, roster, attendance, overtime and leave). The rest are still a design.

**Where the built tables differ from this design.** The exact columns are in `src/payroll/db/models.py`.

| Design | Built | Why |
|---|---|---|
| `client_setting` | Columns on `client` | Few settings so far. Dated settings come with payroll, when the date matters |
| `employee_code_register` | A leaver's row is kept and the code is unique for each client | Same result with one table less |
| `document_review`, `upload_batch` | Decision kept on `document_reading`; bulk results shown at once | Nothing else needed them |
| `reveal_event` | Kept in `access_log` with kind `reveal` | One log to review |
| `statutory_option` | Columns on `salary_revision` | They change together and are approved together |
| `*_last4` | `*_mask`, the masked text | Produced once by the masking function |
| `rule`, `rule_pack` | Signed files in the `rules` folder | Client copies accept only files signed by the firm |
| Exclusion constraints on dates | One current row, enforced by a partial unique index | Simpler, and prevents two current values |

Columns `retention_until` and `legal_hold` exist on documents, but there is no screen or automatic deletion for them yet (Phase 5).

## 1. Design rules
1. Every client-owned table carries `client_id`. PostgreSQL row-level security (RLS) checks it, in addition to the application, so a missed filter in code cannot leak another client's data. The application's database login cannot bypass RLS.
2. Internal keys are random UUIDs, so web addresses cannot be guessed by counting.
3. Money is `NUMERIC(14,2)`; rates and unrounded working figures are `NUMERIC(18,6)`.
4. Anything that changes over time (salary, department, location, IDs, bank) is a dated row, never overwritten. A PostgreSQL exclusion constraint stops two rows overlapping.
5. Sensitive values are never plain columns. They are three columns: `*_enc` (encrypted), `*_last4`, `*_hash` (keyed hash for duplicate checks, separate for each client so people cannot be matched across clients).
6. Approved payroll, audit log and access log are append-only: the application login has no UPDATE or DELETE right on them, and triggers refuse changes.
7. Common columns, not repeated below: `id`, `created_at`, `created_by`, `updated_at`, `version`.

## 2. Main links

```mermaid
erDiagram
  CLIENT ||--o{ LOCATION : has
  CLIENT ||--o{ PERSON : has
  PERSON ||--o{ EMPLOYMENT : "one per service period"
  PERSON ||--o{ ID_NUMBER : has
  PERSON ||--o{ BANK_ACCOUNT : has
  PERSON ||--o{ DOCUMENT : has
  EMPLOYMENT ||--o{ SALARY_REVISION : has
  EMPLOYMENT ||--o{ ATTENDANCE_DAY : has
  EMPLOYMENT ||--o{ LEAVE_LEDGER : has
  LOCATION }o--|| STATE : in
  STATE ||--o{ RULE : has
  PAYROLL_RUN ||--o{ PAYSLIP : contains
  EMPLOYMENT ||--o{ PAYSLIP : receives
  PAYSLIP ||--o{ PAYSLIP_LINE : has
  PAYROLL_RUN ||--|| RULE_SNAPSHOT : freezes
  PAYMENT_BATCH ||--o{ PAYMENT : contains
  PAYSLIP ||--o{ PAYMENT : "paid by"
```

## 3. Tables

### 3.1 Rules (not client-owned)
| Table | Main columns | Controls |
|---|---|---|
| `state` | code, name | `IN` is the central scope |
| `rule_key` | key, value_type, required_for_complete_pack, description | Decides whether a state pack is "complete" |
| `rule_pack` | scope, version, file_hash, imported_by, approved_by | Import is reviewed before use |
| `rule` | scope, key, qualifier (e.g. zone, skill, scheduled employment, establishment type), effective_from, value (JSON), source_type, source_ref, source_url, review_by, verified, verified_by, verified_on | Unique on scope + key + qualifier + effective_from. An edit adds a new version |
| `rule_snapshot` | payroll_run_id, rules (JSON), hash | Written on submission, never changed |

`qualifier` lets one key hold many values, such as minimum wages by zone, skill and scheduled employment, with no code change.

### 3.2 Users and access
| Table | Main columns |
|---|---|
| `app_user` | login, password_hash (Argon2id), must_change_password, failed_count, locked_until, totp_secret_enc, photo_document_id, is_active, waiting (signed up, not accepted; is_active stays false), code_login (may log in with the one-time code alone) |
| `user_role` | user_id, role, client_id (blank only for firm-wide roles), location_id (supervisor), person_id (employee) |
| `user_session` | user_id, token_hash, expires_at, last_step_up_at |
| `reveal_event` | user_id, client_id, person_id, field, reason, at, expires_at |
| `audit_log` | at, user_id, client_id, entity, entity_id, action, old_masked, new_masked, prev_hash, row_hash |
| `access_log` | at, user_id, role, client_id, kind (view / reveal / download / export), object, count, reason |

Roles: firm administrator, client administrator, payroll preparer, approver, site supervisor, employee, and **HR user (proposed, see Q-B1)**.
Each audit row holds the hash of the previous one, so removing or editing a row is detectable.

### 3.3 Clients
| Table | Main columns |
|---|---|
| `client` | name, legal_type, agreement_ref, tally_company, is_active |
| `client_setting` | key, value, effective_from (special allowance is wages, PF basis, Aadhaar storage, photo approval, overtime divisor, leave policy, code format, variance limit) |
| `location` | state_code, min_wage_zone, establishment_type (factory / shop / other), weekly_off_default, address, employee_code_format |
| `department`, `cost_centre` | code, name |
| `employer_registration` | client_id, location_id, type (PF, ESI, TAN, PT, LWF, LIN, factory/shop), number, valid_from, valid_to |
| `holiday` | location_id, date, name, type |

### 3.4 People and employment
| Table | Main columns | Controls |
|---|---|---|
| `person` | client_id, person_no, name, father_name, dob_enc, dob_year, gender, mobile_enc, mobile_last4, email_enc, address_enc, city, state, disability_flag, international_worker | `person_no` permanent, never reused. A person working for two clients is two unlinked records |
| `person_relation` | person_id, kind (nominee / family), name_enc, relation, dob_enc, share_percent, purpose | Masked like the employee |
| `employment` | person_id, employment_no, employee_code, category (staff / worker / fixed-term / apprentice / contract), skill, joined_on, left_on, exit_reason, contract_end, contractor_id | One open employment at a time |
| `employee_code_register` | client_id, code, employment_id | Unique for ever, so a leaver's code cannot be reused |
| `employment_assignment` | employment_id, location, department, cost_centre, supervisor, from, to | No overlap |

### 3.5 ID numbers (brief section 12)
| Table | Main columns |
|---|---|
| `id_type` | code, label, format_regex, checksum (none / Verhoeff), mandatory_for (JSON), expiry_required, masked, cardinality (one current / many), filing_use |
| `id_number` | person_id, employment_id (if tied to service), id_type, value_enc, last4, hash, status, issue_date, expiry_date, registration_id (for Member ID), document_id, verified_by, verified_on, valid_from, valid_to |
| `uan_detail` | person_id, prior_member, prior_member_id, name_per_epfo_enc, dob_per_epfo_enc, kyc_aadhaar, kyc_pan, kyc_bank, problem_reason |
| `id_change_request` | id_number, new_value_enc, reason, document_id, requested_by, decided_by, decision |
| `attendance_device_id` | device_group, device_user_id, employment_id, from, to |

- Unique on client + type + hash among current values. PAN duplicates warn rather than block, as the brief says.
- e-Shram has `filing_use = none`; the ECR builder accepts only the type `UAN_EPF`.
- The permitted values of `kyc_*` await the missing part of the brief (Q-B2).

### 3.6 Aadhaar vault (separate schema `vault`, separate database login)
| Table | Main columns |
|---|---|
| `vault.aadhaar` | ref (random), client_id, value_enc, hash, key_version |
| `vault.legal_basis` | client_id, basis, purpose, consent_text, switched_on_by, from, to |

`person` keeps only `aadhaar_ref` and `aadhaar_last4`. When storage is OFF the vault holds no row and **no hash**, because anyone holding the key could recover a 12-digit number from its hash by trial.

### 3.7 Documents and photos
| Table | Main columns |
|---|---|
| `document` | person_id, type, version, storage_name (random), sha256, mime, size, enc_key_version, uploaded_by, scan_result, retention_until, legal_hold, deleted_at |
| `document_reading` | document_id, field, value_enc, value_masked, confidence, method (QR / OCR), qr_signature_valid |
| `document_review` | reading_id, decision (accept / correct / reject), decided_by, needs_admin |
| `upload_batch`, `upload_batch_item` | file, match_status (matched / unclear / failed), match_basis |

### 3.8 Bank details
| Table | Main columns | Controls |
|---|---|---|
| `bank_account` | person_id, account_enc, last4, hash, ifsc, bank_name, holder_name, status, cheque_document_id, entered_by, uploaded_by, verified_by, rejected_reason, valid_from, valid_to | Check: `verified_by` differs from `entered_by` and `uploaded_by`. A change adds a new row with status Pending |

### 3.9 Salary
| Table | Main columns |
|---|---|
| `pay_component` | client_id, code, type (earning / deduction / reimbursement / employer cost), in_wages, in_fifty_percent_test, taxable, tally_ledger_key |
| `salary_revision` | employment_id, basis (monthly / daily / hourly / piece), effective_from, reason, approved_by |
| `salary_line` | revision_id, component_id, amount or formula |
| `piece_rate`, `piece_entry` | item, rate, from; employment_id, date, quantity |
| `statutory_option` | employment_id, pf_basis (ceiling / full), eps_member, esi_covered, from, to |

### 3.10 Time, overtime and leave
| Table | Main columns |
|---|---|
| `shift` | type, start, end, crosses_midnight, break_min, grace_min, half_day_min, full_day_min, allowance |
| `shift_segment` | shift_id, start, end (split shifts) |
| `roster` | employment_id, date, shift_id, is_weekly_off |
| `punch_raw` | device, device_user_id, at, import_id (append-only) |
| `attendance_day` | employment_id, date, status, in_at, out_at, worked_min, source, photo_seen | 
| `attendance_correction` | day_id, old, new, reason, requested_by, approved_by |
| `attendance_lock` | location_id, month, locked_by |
| `overtime_entry` | employment_id, date, minutes, basis (daily / weekly), consent_at, consent_by, approved_by, settle_as (pay / comp-off) |
| `leave_type`, `leave_application` | policy JSON; dates, status, approver, refused flag |
| `leave_ledger` | employment_id, leave_type, date, movement (earn / take / refuse / encash / lapse / opening), days (append-only) |

**Phase 3 design (this replaces the table above where they differ):**

| Table | Main columns | Controls |
|---|---|---|
| `location.default_shift_id`, `client.week_start`, `client.comp_off_allowed`, `employment.no_overtime` | Usual shift; first day of the week; compensatory off (off by default); reason for no overtime | Every change is logged |
| `attendance_day` | employment, day, location, shift, status, times, worked_min, source, leave | One row a day. A database trigger refuses any change in a locked month |
| `attendance_correction` | day, old and new status, times, reason, decided_by | Decider differs from the person asking |
| `attendance_lock` | location, month, ended_at, reason | One live lock for a location and month |
| `punch_raw` | device group, device ID, employment, at | Append-only. The same punch is kept once |
| `overtime_entry` | employment, day, minutes, consent (who, how, when), settle_as, approved_by | No approval without consent. Approver differs from the person who recorded the consent and the attendance |
| `leave_type` | code, paid, how it is earned, amount, carry_limit, encashable, needs_balance | |
| `leave_application` | type, start, end, half_day, days, status, decided_by | Decider differs from the person who applied |
| `leave_ledger` | type, day, kind, days, reason, year_end, refused_carried | Append-only. The balance is always the sum |
| `leave_opening` | employment, year, days worked before the suite was used | Needed for the 180-day test |

Overtime can never be refused, because hours worked must be paid. If the hours are wrong, the attendance is corrected.

An "unmarked" day has no `attendance_day` row. It is therefore visibly missing and never defaults to absent. A night shift belongs to the date on which it starts.

### 3.11 Payroll
| Table | Main columns | Controls |
|---|---|---|
| `payroll_run` | client_id, location_id, month, kind (regular / supplementary / full-and-final / bonus), status, prepared_by, submitted_at, approved_by, input_hash | Check: `approved_by` differs from `prepared_by` and from the submitter. One regular run per location and month |
| `payslip` | run_id, employment_id, paid_days, gross, reimbursement, deductions, net, wages_code, wages_added_back | Check: gross + reimbursement - deductions = net |
| `payslip_line` | payslip_id, component, amount, explanation (JSON) | `explanation` holds the working, for your review |
| `payslip_period` | payslip_id, from, to, days, pf_wages, eps_wages | Two rows for September 2026 |
| `payroll_issue` | run_id, employment_id, level (block / warn), code, message, acknowledged_by | |
| `statutory_line` | payslip_id, statute, wage_base, employee_share, employer_share | |
| `esi_cover_period` | employment_id, period_start, period_end, wages_at_start | Continuation rule |
| `arrear`, `loan`, `loan_instalment`, `variable_entry` | dated amounts, approver | |

**Phase 4 design (this replaces 3.11 to 3.14 where they differ):**

| Table | Main columns | Controls |
|---|---|---|
| `payroll_run` | location, month, kind (regular / supplementary), number, pay_month, status (draft / submitted / approved / cancelled), submitted_by, approved_by, rules (copy of the rules used), pf_admin | The database refuses an approver who prepared or submitted the run. One live regular run for a location and month |
| `payslip` | run, employment, all PF, ESI, PT, LWF and TDS figures, wages, paid days, `lines` (JSON), `working` (JSON), `issues` (JSON) | The database checks gross + reimbursement - deductions = net. A trigger refuses any change once the run is approved |
| `pay_entry` | month, kind (incentive, reimbursement, advance, canteen, fine, other deduction, pieces), treatment, amount, approved_by | Used only once approved. By a second person when the setting `two_people` is on |
| `loan`, `loan_recovery` | amount, instalment, first month; amount recovered by each payslip | Approved as `pay_entry`. Balance = loan less approved recoveries |
| `pay_opening` | tax year, up to which month, income, TDS, PF, PT, ESI cover | For a client joining mid-year |
| `tax_declaration` | tax year, regime, `declared` and `approved` figures (JSON), approved_by | Only approved figures reduce tax. Regime locks after the first submitted payroll of the tax year |
| `bank_template` | columns and separator (JSON) | |
| `payment_batch` | month, kind, status, template, approved_by, generated_by, ready_total, hold_total, paid_total, holds (JSON) | Approver and generator differ from the preparer |
| `payment` | batch or other mode, payslip, bank account, amount, status, reference, reviewed_by | One live payment (ready, sent, paid) for each payslip, enforced by the database |
| `made_file` | kind, name, purpose, employees, sha256, encrypted content, expires_at | Only the Admin who made it, for 15 minutes. The content is then removed and the record stays |
| `statutory_payment` | kind, month, registration, amount, paid_on, reference, BSR code | For Form 138 data now; the due date is worked out from the rule packs |
| `ledger_map`, `tally_export` | key and Tally ledger; run, voucher number, debit, credit | One live export for each run. The database checks debit = credit |

**How corrections work.** An approved payslip never changes. An Admin unlocks the month with a reason, the attendance or salary is corrected, and the month is locked again.
A supplementary run then recalculates the month and pays only the difference. A backdated salary works the same way, which is how arrears are paid.
A person who was overpaid is listed and left out. Recover the amount with an approved deduction in a later month.

**Phase 5 design (this replaces 3.14 and 3.15 for exits, bonus, contract labour and DPDP):**

| Table | Main columns | Controls |
|---|---|---|
| `payroll_run` (changed, 0010) | status `approved` may become `cancelled`, nothing else | Only while `two_people` is off and no live payment uses it. Its payslips and recoveries stay locked as they were. A new run then takes the month |
| `payroll_run` (changed) | kind gains `settlement` | One person in each settlement run. Same draft, submit and approve steps and the same database triggers |
| `payslip` (changed) | `outside` (gratuity and leave encashment inside gross), `exempt` (the part free of income tax) | The database checks 0 <= exempt <= outside <= gross |
| `pay_entry` (changed) | kinds gain `bonus` and `encashment`, treatment gains `outside` | Cannot be typed by hand; made by the bonus and leave services |
| `exit_settlement` | run, employment, how the service ended, last day, due date, gratuity due date, exemptions used earlier, gratuity and leave workings (JSON) | One for each run |
| `bonus_year` | accounting year, surplus, sector, allocable surplus, percent, carry brought and left (JSON), typed adjustments (JSON), status, approved_by | One live row for a client and year. The database refuses an approver who prepared it |
| `bonus_line` | bonus year, employment, wages for bonus, days, amount, reason left out, pay entry | |
| `contractor` | code, name, PF and ESI codes | |
| `contract_licence` | contractor, number, from, to, headcount | |
| `contract_worker` | contractor, location, worker code, gate pass, UAN and ESI (encrypted and masked), skill, from, to | Not linked to `person` or `employment` |
| `contract_day` | worker, date, value (1 or 0.5) | One row for a worker and date |
| `contract_bill` | contractor, month, number, amount, man-days claimed, PF and ESI proof (reference, date, amount, workers, encrypted copy) or reason, status, approved_by | The database refuses approval without proof or reason, or by the person who entered it |
| `privacy_notice` | version, language, text | New version for each change |
| `consent` | person, purpose, ground, notice version, given_at, withdrawn_at | Withdrawn only where consent is the ground |
| `data_request` | person, kind, number, encrypted details and reply, due date, status, closed_by | Closed by someone other than the person who raised it |
| `retention_policy` | data type, years after leaving, law | |
| `legal_hold` | person, reason, ended_at | Blocks erasure and document deletion |

**How exits work.** The last month is worked out with gratuity and leave encashment added. If a payroll of that month is already approved for the person, only the difference is paid.
Once a settlement is submitted, that person's attendance is closed. The leave balance is cleared in the ledger when the settlement is approved.

**How bonus works.** When a bonus year is approved, one approved pay entry is made for each person, in the month chosen, or in the last month of service for a person who has left.
The payroll or supplementary payroll of that month then pays it once, and counts it in the 50% test.

### 3.12 Income tax
| Table | Main columns |
|---|---|
| `tax_profile` | person_id, tax_year, regime, locked_at, age_band |
| `tax_declaration`, `tax_proof` | Form 124 heads, declared, approved amount, document, approver |
| `previous_employer` | Form 122 figures |
| `perquisite` | Form 123 heads and values |
| `tax_opening` | year-to-date income and TDS for a client joining mid-year |
| `tax_projection` | payslip_id, annual estimate, tax, deducted, remaining months, working (JSON) |

### 3.13 Payments
| Table | Main columns | Controls |
|---|---|---|
| `bank_file_template` | client_id, bank, format (JSON) | |
| `payment_batch` | run_id, kind (main / supplementary), prepared_by, approved_by, generated_by, file_hash, ready_total, hold_total | Check: preparer differs from approver |
| `payment` | batch_id, payslip_id, bank_account_id, amount, status, utr, failure_reason, retry_reviewed_by | Partial unique index: one live payment (Ready, Sent, Paid) for each payslip |
| `payment_hold` | payslip_id, reason, opened_at, released_at | |
| `other_payment` | payslip_id, mode, approver, reason, reference | Counts as payment for the duplicate check |

### 3.14 Statutory files, Tally, exits, contract labour
| Table | Main columns |
|---|---|
| `statutory_file` | kind, month, preview_hash, approved_by, generated_by (Admin), file_name, purpose, employee_count, download_expires_at |
| `statutory_payment` | statute, month, due_date, paid_date, challan_ref, employee_share, employer_share (tax audit, CARO) |
| `ledger_map` | client_id, location/cost centre, key, tally_ledger |
| `tally_export` | run_id, voucher_guid, total_dr, total_cr, exported_by. Unique per run; check Dr = Cr |
| `bonus_year`, `bonus_line`, `set_on_off` | surplus, rate, amounts, balance by year |
| `exit_settlement` | employment_id, last_day, due_date, gratuity, exemption, leave, recoveries |
| `contractor`, `contractor_licence`, `contractor_worker`, `contractor_attendance`, `contractor_bill` | licence validity, headcount, PF/ESI proof; a bill cannot be approved without proof |

### 3.15 DPDP
`notice` (language, version, text), `consent` (ground, given_at, withdrawn_at), `data_request` (access / correction / erasure / nominee / grievance, status, closed_at), `retention_policy` (data type, period, law), `legal_hold`, `breach`, `breach_person`, `service_provider`, `access_review` (monthly Admin report).

**Added in Phase 6** (migration 0006). All rows belong to one client. Rows marked * may be changed but never deleted.

| Table | Main columns | Controls |
|---|---|---|
| `breach` * | number, found_at, happened, data_types, consequences, action_taken, advice, board_told_at, board_report_at, client_told_at, closed_at, closed_by, close_note | The time limit comes from the rule pack (`privacy.breach`). Free text is masked before saving |
| `breach_person` * | breach_id, person_id, told_at, told_how | One row for each affected person |
| `access_review` * | month, note, figures (JSON), own_access | One for each client and month; made by an Admin; says if the reviewer's own access is in it |
| `access_check` * | user_id, day, seen, note | Closes one alert. Check: made by someone other than `user_id` |
| `service_provider` * | name, service, data_shared, country, agreement_ref, since, ended_on | List of processors |

New columns on `client`: `data_decider` (client or firm), `agreement_on`, `privacy_contact`, `access_limit` (full-detail views by one user in a day before an alert; 20 unless changed).

### 3.16 Shared services
| Table | Main columns | Use |
|---|---|---|
| `import_job` | kind, status, rows (encrypted, removed once accepted), row and error counts | Every upload from Excel: locations, departments and cost centres, registrations, holidays, shifts, leave types, salary components, contractors, employees, UAN, bank details, salaries, wages, opening leave, contract workers, attendance, punches and pay entries. Nothing is saved until the preview is accepted |
| `app_setting` | name, value | Settings of the whole program: theme, compulsory six-digit code for administrators, password reset from the icon. Everyone may read; only a firm administrator may write (row-level security). Every change is in the audit log |
| `app_user.recovery_hash`, `app_user.reset_asked_at` | hash; time | Recovery code for a forgotten password (hash only), and an open request for a new password |
| `report_run` | report, user, role, client, masked or full, reason, file, expires_at | Header details, 15-minute links, download only by the creator |
| `notification` | person or user, kind, channel, masked text, sent_at, read_at | Bank change notices, missing documents, licence and rule expiry |
| `identity_difference` | person_id, field, sources compared, reason, accepted_by | Recorded reason for name or date of birth differences |

## 4. Encryption and backups
- Envelope encryption (AES-256-GCM). Separate master keys for: general sensitive data, Aadhaar vault, documents, hashes.
- Master keys live in a file outside the database and its backup folder. A backup is refused if its folder is inside the data folder or holds the keys.
- A backup is a PostgreSQL dump plus the document files, licence and rules, sealed as one file with a key derived from the general key. It is useless without the `keys` folder. The dump itself also holds sensitive numbers only in encrypted form.
- **Losing the keys means losing the numbers permanently.** You will need a sealed offline copy of the keys, held separately from the backups.
- Each value records its key version, so keys can be rotated in the background.

## 5. Speed
The engine runs on plain Python data loaded in bulk, not one query for each employee. Payslips are written in bulk. This is the plan for 2,000 employees in 60 seconds; it is a target until measured.
