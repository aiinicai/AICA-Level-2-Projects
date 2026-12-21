# Entity Relationship Design

Version 0.1 (draft) · 15-12-2026

Diagrams are split into four areas to stay readable. Common columns on most tables (`id`, `created_at`, `created_by`, `updated_at`, `updated_by`, `is_active`) are omitted from the diagrams.

## 1. Masters and people

```mermaid
erDiagram
    USER ||--o| STAFF : "is"
    STAFF ||--o| PARTNER : "may be"
    USER {
        int id PK
        string username UK
        string role "ADMIN|PARTNER|SENIOR|JUNIOR|READONLY"
        int failed_logins
        datetime locked_until
    }
    STAFF {
        int id PK
        int user_id FK
        string name
        string designation "SENIOR|JUNIOR|PARTNER"
        string email
    }
    PARTNER {
        int id PK
        int staff_id FK
    }
    SUBSTITUTE {
        int id PK
        int principal_staff_id FK
        int substitute_staff_id FK
        date from_date
        date to_date
        string scope "ALL|GROUP"
        int group_id FK "nullable"
    }
    STAFF ||--o{ SUBSTITUTE : "is substituted"
    GROUP ||--o{ ASSESSEE_GROUP : ""
    ASSESSEE ||--o{ ASSESSEE_GROUP : ""
    GROUP {
        int id PK
        string code UK
        string name
        int accountable_partner_id FK
    }
    ASSESSEE {
        int id PK
        string pan UK
        string name
        string status "Individual|HUF|Firm|Company|AOP|Trust|..."
        int primary_group_id FK
    }
    ASSESSEE_GROUP {
        int assessee_id FK
        int group_id FK
        bool is_primary
    }
    ASSESSEE ||--o{ ASSESSEE_ALIAS : ""
    ASSESSEE_ALIAS {
        int id PK
        int assessee_id FK
        string name
        string kind "ALIAS|HISTORICAL"
        date valid_to "nullable"
    }
    ASSESSEE ||--o{ ASSESSEE_EMAIL : ""
    ASSESSEE_EMAIL {
        int id PK
        int assessee_id FK
        string email
    }
    PARTNER ||--o{ GROUP : "accountable for"
    VISIBILITY_GRANT {
        int id PK
        int user_id FK
        int group_id FK "nullable"
        int assessee_id FK "nullable"
    }
    USER ||--o{ VISIBILITY_GRANT : ""
    PROCEEDING_TYPE {
        int id PK
        string code UK
        string name
        string period_kind "AY|TAX_YEAR|BLOCK|SEARCH_DATE"
    }
    SECTION {
        int id PK
        string act "IT1961|IT2025"
        string number
        string title
        date effective_from
        date effective_to
    }
    AUTHORITY {
        int id PK
        string name
        string designation
        string ward
        string email
    }
    TASK_TYPE {
        int id PK
        string name
        bool is_compliance
    }
    PRIORITY {
        int id PK
        string name
        int rank
    }
    DOCUMENT_TYPE {
        int id PK
        string name
        string vault_category
    }
    HOLIDAY {
        int id PK
        date date UK
        string name
    }
    WORKFLOW ||--o{ WORKFLOW_STATE : ""
    WORKFLOW ||--o{ WORKFLOW_TRANSITION : ""
    WORKFLOW {
        int id PK
        string name
        bool is_default
    }
    WORKFLOW_STATE {
        int id PK
        int workflow_id FK
        string code
        string label
        int order
        bool is_terminal
    }
    WORKFLOW_TRANSITION {
        int id PK
        int from_state_id FK
        int to_state_id FK
        string required_role
        bool needs_reason
        bool needs_evidence
    }
```

## 2. Cases, notices, tasks

```mermaid
erDiagram
    ASSESSEE ||--o{ CASE : ""
    PROCEEDING_TYPE ||--o{ CASE : ""
    CASE {
        int id PK
        string case_code UK
        int assessee_id FK
        int group_id FK
        int proceeding_type_id FK
        string assessment_year "nullable"
        string tax_year "nullable"
        string block_period "nullable"
        date search_date "nullable"
        int authority_id FK
        int accountable_partner_id FK
        bool is_restricted
        string status
    }
    CASE ||--o{ CASE_ACCESS : "restricted to"
    CASE_ACCESS {
        int case_id FK
        int user_id FK
    }
    CASE ||--o{ NOTICE : ""
    NOTICE {
        int id PK
        int case_id FK
        int section_id FK
        string din "indexed"
        date notice_date
        date service_date
        date receipt_date
        date stated_deadline
        datetime hearing_at
        int authority_id FK
        decimal demand_amount
        decimal penalty_amount
        string source "MAIL|FOLDER|MANUAL"
        int document_id FK
        int proposal_id FK "nullable"
    }
    NOTICE ||--o{ NOTICE_LINK : "from"
    NOTICE_LINK {
        int id PK
        int from_notice_id FK
        int to_notice_id FK
        string relation "REVISES|CORRECTS|ADJOURNS|FOLLOWS_UP"
    }
    NOTICE ||--o{ TASK : ""
    CASE ||--o{ TASK : ""
    TASK {
        int id PK
        int case_id FK
        int notice_id FK "nullable"
        int task_type_id FK
        int parent_task_id FK "nullable (subtask)"
        int blocked_by_task_id FK "nullable"
        string title
        int accountable_partner_id FK
        int executor_id FK
        int senior_id FK
        int junior_id FK
        int reviewer_id FK
        int priority_id FK
        int workflow_state_id FK
        date statutory_deadline
        date internal_deadline
        decimal estimated_hours
        decimal actual_hours
        text pending_info
        string closure_kind "ACK|PARTNER_AUTH|NA"
        text closure_reason
    }
    TASK ||--o{ TASK_HISTORY : ""
    TASK_HISTORY {
        int id PK
        int task_id FK
        string field
        text old_value
        text new_value
        int user_id FK
        datetime at
    }
    TASK ||--o{ TASK_EVIDENCE : ""
    TASK_EVIDENCE {
        int id PK
        int task_id FK
        int document_id FK
        string kind "ACK|DRAFT|OTHER"
    }
    TASK ||--o{ DEADLINE_REVISION : ""
    DEADLINE_REVISION {
        int id PK
        int task_id FK
        string kind "STATED|CONFIRMED_LIMITATION|HEARING|INTERNAL|ADJ_REQUESTED|ADJ_APPROVED"
        date old_date
        date new_date
        int confirmed_by_id FK
        text reason
        datetime at
    }
    NOTICE ||--o{ QUESTION_ITEM : ""
    QUESTION_ITEM {
        int id PK
        int notice_id FK
        string number
        text verbatim_text
        string status
        int owner_id FK
    }
```

Unique constraints:

- `CASE.case_code` unique.
- `TASK (notice_id, task_type_id)` unique where status is not terminal (partial index) to block duplicate tasks from repeated intake.
- `ASSESSEE.pan` unique.

## 3. Intake, vault, AI

```mermaid
erDiagram
    SOURCE ||--o{ RECEIPT : ""
    SOURCE {
        int id PK
        string kind "MAIL|FOLDER|MANUAL"
        int email_account_id FK "nullable"
        string folder_path "nullable"
        bool enabled
    }
    NO_READ_ZONE {
        int id PK
        string kind "FOLDER|GMAIL_LABEL"
        string value
        int email_account_id FK "nullable"
        bool allow_hash
    }
    SENDER_ALLOW_RULE {
        int id PK
        string pattern "address or @domain"
        int email_account_id FK "nullable = all"
    }
    RECEIPT {
        int id PK
        int source_id FK
        string external_ref "UID / path / upload id"
        string original_name
        int size_bytes
        string sha256 "nullable when No-Read"
        string gate_result "PASSED|NO_READ_ZONE|NOT_NOTICE_SOURCE|NOT_A_NOTICE"
        string stage
        int document_id FK "nullable"
        int mail_message_id FK "nullable"
        datetime received_at
    }
    RECEIPT }o--|| DOCUMENT : "dedupes to"
    DOCUMENT {
        int id PK
        string sha256 UK
        string mime
        int size_bytes
        int page_count
        bool is_scanned
        bool is_encrypted
        string staging_path
    }
    DOCUMENT ||--o{ DOCUMENT_VERSION : "filed as"
    DOCUMENT_VERSION {
        int id PK
        int document_id FK
        int vault_folder_id FK
        string file_name
        int version_no
        string sha256_verified
    }
    VAULT_FOLDER {
        int id PK
        int group_id FK
        int assessee_id FK
        string period
        int proceeding_type_id FK
        string category
        string rel_path UK
    }
    DOCUMENT ||--o| DOCUMENT_TEXT : ""
    DOCUMENT_TEXT {
        int document_id PK
        text content
        string method "TEXT|OCR"
        tsvector search
    }
    DOCUMENT ||--o{ ACCESS_LOG : ""
    ACCESS_LOG {
        int id PK
        int document_id FK
        int user_id FK
        string action "VIEW|DOWNLOAD"
        datetime at
        string ip
    }
    DOCUMENT ||--o{ PROPOSAL : ""
    PROPOSAL {
        int id PK
        int document_id FK
        string status "PENDING|APPROVED|REJECTED|RECLASSIFIED|DEFERRED|UNCLASSIFIED"
        json rule_extraction
        int ai_run_id FK "nullable"
        json human_values
        int suggested_assessee_id FK
        int suggested_case_id FK
        string suggested_folder
        json warnings
        int decided_by_id FK
        datetime decided_at
    }
    AI_RUN {
        int id PK
        int document_id FK
        string provider "GEMINI|OLLAMA|OPENAI"
        string model
        string mode "LOCAL|CLOUD"
        string outcome "OK|SCHEMA_FAIL|TIMEOUT|ERROR|NOT_A_NOTICE"
        json output
        int latency_ms
    }
    AI_CATEGORY_SETTING {
        int id PK
        string notice_category UK
        string mode "OFF|LOCAL|CLOUD"
    }
    EMAIL_ACCOUNT ||--o{ MAIL_CHECKPOINT : ""
    EMAIL_ACCOUNT {
        int id PK
        string address UK
        bytes app_password_enc
        bool enabled
        int interval_min
        date sync_from
        datetime last_sync_at
        string last_error
    }
    MAIL_CHECKPOINT {
        int id PK
        int email_account_id FK
        string folder
        int uidvalidity
        int last_uid
    }
    EMAIL_ACCOUNT ||--o{ MAIL_MESSAGE : ""
    MAIL_MESSAGE {
        int id PK
        int email_account_id FK
        string message_id "RFC 5322, indexed"
        string gm_thrid
        string sender
        text recipients
        string subject
        datetime sent_at
        json attachments_meta
    }
```

Unique constraints:

- `DOCUMENT.sha256` unique (one Document per hash).
- `RECEIPT (source_id, external_ref)` unique (one Receipt per arrival; re-poll is a no-op).
- `MAIL_CHECKPOINT (email_account_id, folder, uidvalidity)` unique.
- `MAIL_MESSAGE (email_account_id, message_id)` unique; cross-account duplicates are linked through `message_id` and attachment hashes.

## 4. System tables

```mermaid
erDiagram
    AUDIT_LOG {
        bigint id PK
        datetime at
        int user_id FK
        string ip
        string action
        string object_type
        string object_id
        json diff
        text reason
        string prev_hash
        string row_hash
    }
    LOGIN_HISTORY {
        bigint id PK
        int user_id FK
        string username_tried
        datetime at
        string ip
        bool success
        string event "LOGIN|LOGOUT|TIMEOUT|LOCKED"
    }
    JOB {
        bigint id PK
        string kind
        json payload
        string status "QUEUED|RUNNING|DONE|FAILED"
        int attempts
        datetime next_run_at
        datetime heartbeat_at
        string idempotency_key UK
        string last_error
    }
    EMAIL_DELIVERY {
        bigint id PK
        string run_key UK "date+recipient+kind"
        int recipient_id FK
        string status
        int attempts
        datetime sent_at
    }
    APP_SETTING {
        string key PK
        json value
        bool is_secret
    }
```

## 5. Notes

- Extracted text is stored only in `DOCUMENT_TEXT`, and only for Documents whose Receipt passed the gate and which were not classified "not a notice". For a "not a notice" file, the text row is deleted and only name, hash, source and flag remain.
- AI output (`AI_RUN.output`), rule output (`PROPOSAL.rule_extraction`) and human corrections (`PROPOSAL.human_values`) are three separate columns so provenance is never lost.
- Soft-delete is used for masters; cases, notices, tasks and documents are never hard-deleted through the app.
