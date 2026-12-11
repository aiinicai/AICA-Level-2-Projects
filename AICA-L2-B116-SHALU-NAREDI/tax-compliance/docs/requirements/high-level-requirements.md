# High-level requirements baseline

**Status:** Inferred from the implementation; pending product-owner and domain
expert confirmation  
**Baseline date:** 2026-12-09  
**Source of truth for current behavior:** the application code and tests

## 1. Purpose

Provide CA firms and enterprise finance teams with a multi-tenant workspace to
organize client records and assist with three compliance workflows:

1. MSME payables monitoring related to Section 43B(h).
2. GST notice analysis and reply drafting.
3. TDS / Form 26AS / AIS / TIS reconciliation.

The software provides analysis aids and draft outputs. It does not replace
professional judgment, provide legal or tax advice, or file returns or replies
on the user's behalf.

## 2. Users and access

| User type | Current capability |
|-----------|--------------------|
| Organization admin | Manage organization users/settings and perform operations permitted to the organization-admin role |
| Manager | Perform manager-approved operations, including reminder approval and sending |
| Analyst | Upload client documents and use analysis workflows |
| Platform admin | Bypass role checks where explicitly supported |

Users authenticate with email and password, with optional OIDC single sign-on
for an organization identity provider. The API issues a JWT bearer token and
scopes client and business records to the user's organization. Some actions
also require a specific role. OIDC is limited to active, pre-provisioned users
matched by verified email; the exact production role matrix, invitation and
account recovery flows, and identity-provider policies remain to be confirmed.

## 3. Functional requirements

The status column describes what is present in code; it is not acceptance
sign-off.

| ID | Requirement | Current implementation status |
|----|-------------|--------------------------------|
| FR-001 | Users can sign in and access organization-scoped application functions. | Implemented baseline: password login and optional OIDC SSO issue application JWTs; organization checks exist. |
| FR-002 | Users can create and select clients within their organization. | Implemented baseline: client list, create, and detail API routes; client records are tenant-scoped. |
| FR-003 | Users can upload source files and retain them with client/document metadata. | Implemented baseline: files are stored in MinIO and metadata in PostgreSQL. |
| FR-004 | Long-running ingestion and analysis work can run asynchronously and expose a job record. | Implemented baseline: API creates job records, publishes tasks to Redis/Celery, and workers update jobs, results, and terminal failures in PostgreSQL. |
| FR-005 | Users can import aged payables in CSV/XLSX form. | Implemented baseline: column aliases are inferred; a supplied mapping is also supported by the API. |
| FR-006 | The MSME workflow can match payables to vendors and identify qualifying overdue exposures. | Implemented baseline: PAN, GSTIN, then fuzzy-name matching; positive balances for matched micro/small MSMEs are evaluated against client thresholds. |
| FR-007 | The MSME workflow can ingest Udyam certificates and support follow-up actions. | Partial: text-based PDF extraction creates vendor details; dashboards, Excel export, reminder drafts, and approval/send endpoints exist. OCR and full certificate validation are not implemented. |
| FR-008 | Users can create GST matters, upload notices, identify allegations, and produce reply drafts. | Partial: PDF text extraction, heuristic classification/allegation extraction, statute matching, optional LLM phrasing, template fallback, and draft locking exist. |
| FR-009 | Users can reconcile a books ledger with Form 26AS and AIS/TIS files. | Partial: supported file formats are normalized; selected ledger/26AS and AIS checks produce summaries and exceptions. TIS currently contributes a row count only. |
| FR-010 | Users can inspect dashboard alerts, jobs, and module results and export reports. | Implemented baseline: dashboard, recent-job list, per-job status polling, module results, and authenticated Excel exports are available. |
| FR-011 | Material user actions can be reviewed through audit events. | Partial: audit events are written for selected login, upload, create, approval, job, and export actions. |

### 3.1 Lower-level functional requirements

The child requirements below decompose the FRs above. Status describes
observed implementation, not acceptance. "Pending" items identify behavior
needed to fully satisfy the parent requirement but not established in the
current implementation.

| ID | Lower-level requirement | Current status |
|----|-------------------------|----------------|
| FR-001.1 | The API shall authenticate users with email and password credentials. | Implemented baseline |
| FR-001.2 | On successful authentication, the API shall issue a JWT bearer token for subsequent authenticated requests. | Implemented baseline |
| FR-001.3 | Authenticated requests shall resolve the user's organization and role for access checks. | Implemented baseline; role enforcement is selective |
| FR-001.4 | The web application shall provide a sign-out action that removes the locally stored access token and returns the user to sign-in. | Implemented in the sidebar; server-side token revocation is not supported. |
| FR-001.5 | When configured, the application shall authenticate through OIDC authorization code flow using state, nonce, and PKCE, and validate the provider's issuer, audience, signature, and token claims. | Implemented baseline |
| FR-001.6 | OIDC sign-in shall be limited to active existing users whose email matches the provider's verified email claim; it shall not auto-provision users or infer organization from email domain. | Implemented baseline |
| FR-001.7 | Email/password sign-in shall remain available when OIDC is enabled. | Implemented baseline |
| FR-002.1 | A user shall be able to list clients belonging to their organization. | Implemented baseline |
| FR-002.2 | A user shall be able to create a client associated with their organization. | Implemented baseline |
| FR-002.3 | A user shall be able to retrieve a client record only when it belongs to their organization. | Implemented baseline |
| FR-003.1 | The application shall accept source-file uploads through supported workflow endpoints. | Implemented baseline |
| FR-003.2 | The application shall store uploaded file objects in S3-compatible object storage and their metadata in PostgreSQL. | Implemented baseline |
| FR-003.3 | Stored file metadata shall associate the object with the relevant organization, client, and workflow record where applicable. | Implemented baseline |
| FR-004.1 | Before dispatching asynchronous work, the API shall create and commit the related job and domain records. | Implemented baseline |
| FR-004.2 | The API shall publish asynchronous work to Celery through Redis, and the worker shall consume the configured task queue. | Implemented baseline; local worker uses the `default` queue |
| FR-004.3 | A worker shall process the job input and persist its domain results, progress/status, and terminal failure state. | Partial; successful results and failed status are persisted, but retry and recovery behavior is incomplete |
| FR-004.4 | An authenticated user shall be able to query job records and available results through the API. | Implemented baseline |
| FR-005.1 | The MSME workflow shall accept payables data in CSV or Excel form. | Implemented baseline |
| FR-005.2 | The parser shall recognize supported column aliases, and the API shall allow an explicit column mapping where needed. | Implemented baseline |
| FR-005.3 | The import shall normalize the vendor, invoice, balance, and due-date or overdue-days fields used by analysis. | Implemented baseline; input quality validation remains limited |
| FR-006.1 | Vendor matching shall try PAN first, GSTIN second, and fuzzy name similarity as a fallback. | Implemented baseline |
| FR-006.2 | Fuzzy-name matching shall use the current 0.85 similarity cutoff. | Implemented baseline; threshold is not a stakeholder-approved policy |
| FR-006.3 | Exposure analysis shall include only positive balances matched to a vendor classified as a micro or small MSME. | Implemented baseline |
| FR-006.4 | The analysis shall use supplied overdue days when available and otherwise derive overdue days from the due date, with invoice date as a fallback. | Implemented baseline |
| FR-006.5 | The analysis shall apply the client's configured overdue threshold and save exposure lines with an indicative estimate. | Implemented baseline; tax treatment requires domain confirmation |
| FR-007.1 | The application shall extract text from machine-readable Udyam certificate PDFs to obtain vendor details. | Partial; scanned-document OCR and official certificate validation are not implemented |
| FR-007.2 | The application shall provide MSME exposure summaries and an Excel export. | Implemented baseline |
| FR-007.3 | The application shall allow reminder content to be drafted for eligible exposures. | Implemented baseline |
| FR-007.4 | Reminder sending shall require the configured approval path and an available SMTP configuration. | Partial; production email behavior is not established |
| FR-008.1 | A user shall be able to create a GST matter with client and notice-reference or tax-period metadata. | Implemented baseline |
| FR-008.2 | The application shall extract text from machine-readable PDF notices and use heuristics to classify the notice and identify allegations. | Partial; scanned-document OCR and extraction accuracy criteria are not implemented |
| FR-008.3 | The application shall retrieve candidate statutory passages from the bundled corpus using lexical/fuzzy scoring. | Partial; corpus coverage and citation validation are limited |
| FR-008.4 | The application shall use explicitly enabled LLM phrasing when available and provide a template fallback otherwise. | Implemented baseline; external integration requires explicit `ALLOW_EXTERNAL_LLM=true` |
| FR-008.5 | The application shall save the generated draft and citations for review and provide a draft-locking action to authorized roles. | Implemented baseline; output correctness is not guaranteed |
| FR-009.1 | The reconciliation workflow shall accept ledger, Form 26AS, AIS, and TIS inputs in supported CSV, Excel, or JSON formats. | Implemented baseline |
| FR-009.2 | The workflow shall normalize supported source columns into common reconciliation fields. | Implemented baseline; source-format coverage is limited |
| FR-009.3 | The workflow shall match ledger lines to Form 26AS using PAN, section, quarter, and rounded amount. | Implemented baseline |
| FR-009.4 | The workflow shall report the currently implemented unmatched-credit, configured-rate difference, and selected AIS interest-like exceptions. | Partial; business-rule coverage requires validation |
| FR-009.5 | The workflow shall persist a run summary and exceptions and provide an Excel export; TIS shall be counted but is not currently matched into exceptions. | Partial |
| FR-010.1 | Users shall be able to view dashboard summaries and alerts exposed by the application. | Implemented baseline |
| FR-010.2 | Users shall be able to query job status and available module results through the API and corresponding module screens. | Partial; page-level progress and error visibility are limited |
| FR-010.3 | The application shall provide Excel exports for the currently supported MSME and TDS reports. | Implemented baseline |
| FR-010.4 | The interface shall expose progress, terminal job state, and a safe failure message for asynchronous jobs. | Implemented baseline; status polling and recent jobs are available, with generic failure text |
| FR-011.1 | The application shall write audit events for the selected login, upload, create, approval, job, and export actions currently instrumented. | Partial |
| FR-011.2 | Audit coverage shall be defined and verified for all actions designated material by the product owner. | Pending; the complete material-action set is not defined |

## 4. Workflow details

### 4.1 MSME Section 43B(h)

- Accept aged-payables CSV/XLSX data with vendor, invoice, due date, balance,
  PAN/GSTIN, and optionally an overdue-days value.
- Match vendor identity in priority order: PAN, GSTIN, then fuzzy name
  similarity. The current fuzzy-name cutoff is 0.85.
- Consider only positive outstanding balances matched to a vendor marked as an
  MSME in the micro or small category.
- Use an explicit overdue-days value when provided; otherwise derive overdue
  days from the due date (or invoice date fallback).
- Apply the client's configured overdue policy/threshold and save exposure
  lines, including an indicative disallowance estimate.
- Provide dashboard totals, Excel export, and reminder-email drafting.
- Treat reminders as drafts until approved; email delivery requires SMTP
  configuration.

The default demo client is configured with 15 days for micro enterprises and
45 days as the default threshold. These demo settings are not a substitute for
review of applicable law and client-specific policy.

### 4.2 GST notice drafting

- Create a matter with client, reference, and tax-period metadata.
- Upload a machine-readable PDF notice; text is extracted from the PDF.
- Classify the notice using text patterns and extract allegations using
  heuristic patterns.
- Select statute passages from the bundled corpus using keyword and fuzzy-text
  scoring.
- Optionally call a configured OpenAI-compatible chat-completions endpoint to
  phrase the draft. If not configured or unavailable, use a built-in template.
- Save the draft and citations for review; a manager or organization admin can
  lock the latest draft through the API.

The current statute corpus is small and retrieval is lexical/fuzzy. No
embedding/vector database is used. Uploaded reconciliation chunks are not
currently a comprehensive evidence-grounding system. All generated text
requires professional review.

### 4.3 TDS / AIS reconciliation

- Accept ledger, Form 26AS, AIS, and TIS files in CSV, Excel, or JSON form.
- Normalize the source columns into common row fields.
- Match ledger lines to 26AS using PAN, section, quarter, and rounded amount.
- Flag unmatched credits and configured-rate differences; check certain
  interest-like AIS items against ledger gross amounts.
- Save a run summary and exceptions and provide an Excel workbook export.
- Include TIS rows in the source totals; TIS does not currently generate
  matching exceptions.

## 5. Quality and operational requirements

| ID | Requirement | Current baseline / gap |
|----|-------------|------------------------|
| NFR-001 | Enforce organization-level isolation for authenticated client data. | Implemented in principal client and module access paths; continue to review every route as it is added. |
| NFR-002 | Restrict sensitive actions by role where required. | Implemented for selected upload, approval, and send actions; the complete role matrix requires product confirmation. |
| NFR-003 | Keep original files separate from relational application data. | Implemented with MinIO for objects and PostgreSQL for records/metadata. |
| NFR-004 | Keep the local development stack reproducible. | Implemented with Docker Compose v2; development credentials and legacy MinIO images are not production configuration. |
| NFR-005 | Provide job visibility and recoverable background processing. | Job status and terminal failures are persisted and visible; robust retries, idempotency, recovery, and user-specific failure detail remain incomplete. |
| NFR-006 | Protect credentials and sensitive financial/tax information. | Production mode rejects demo secrets and requires encrypted Redis, database, and object-storage endpoints; backups, retention enforcement, deployment TLS, and external-service policy still need production decisions. |
| NFR-007 | Outputs must be clearly presented as drafts for professional review. | Implemented through application disclaimers; organizational review/approval policy remains to be defined. |

### 5.1 Lower-level quality and operational requirements

| ID | Lower-level requirement | Current status |
|----|-------------------------|----------------|
| NFR-001.1 | Data-access operations shall scope client and business records to the organization resolved from the authenticated user. | Implemented in principal paths; route-by-route verification remains necessary |
| NFR-001.2 | A user from one organization shall not be able to read or modify another organization's records through client-, job-, or file-related identifiers. | Partially established; cross-tenant coverage needs systematic tests |
| NFR-002.1 | The API shall enforce role checks server-side for operations designated privileged. | Partial; checks exist for selected operations |
| NFR-002.2 | Requests lacking the role required for a privileged operation shall be rejected without performing that operation. | Partial; complete role matrix and route coverage require confirmation |
| NFR-003.1 | Structured application records and uploaded file bytes shall be stored separately in PostgreSQL and S3-compatible object storage, respectively. | Implemented baseline |
| NFR-003.2 | File metadata shall retain a reference to its stored object and organization context. | Implemented baseline; production lifecycle and retention policy are undefined |
| NFR-004.1 | The local development environment shall be defined by Docker Compose v2 configuration for the required application and dependency services. | Implemented baseline |
| NFR-004.2 | Local startup and shutdown instructions shall use Docker Compose v2 and identify demo-only credentials and images. | Implemented baseline |
| NFR-005.1 | The application shall persist job records and expose job status independently of Celery's task-result state. | Implemented baseline |
| NFR-005.2 | Workers shall update job progress/status and persist successful domain results. | Implemented baseline |
| NFR-005.3 | The system shall define retry, idempotency, and recovery behavior and persist and expose terminal failures to users. | Partial; failures are persisted and surfaced, but retry/idempotency/recovery policy remains pending |
| NFR-006.1 | Production credentials and secrets shall not rely on the repository's demo defaults and shall be managed through an approved secret-management process. | Partial; production startup rejects known demo secrets and demo seeding is disabled, while secret management remains deployment-specific |
| NFR-006.2 | Production deployment shall define transport protection, access controls, and least-privilege storage permissions for sensitive records and files. | Partial; production startup requires TLS URLs for database, Redis, and object storage; API ingress TLS and least-privilege policies remain deployment-specific |
| NFR-006.3 | Production deployment shall define backup, retention, and deletion policies for relational data and uploaded objects. | Pending |
| NFR-006.4 | Sending sensitive data to external LLM or SMTP services shall require explicit organizational approval and documented configuration. | Partial; both integrations require explicit environment opt-in; organization-specific approval workflow remains undefined |
| NFR-007.1 | Generated compliance analysis and reply content shall be visibly identified as draft or indicative output requiring professional review. | Implemented baseline; verify consistently across all output surfaces |
| NFR-007.2 | The application shall not submit or file a return, notice reply, or other compliance response on the user's behalf. | No filing path exists in the current implementation; confirm this product boundary |

### 5.2 User experience requirement

| ID | Requirement | Current implementation status |
|----|-------------|--------------------------------|
| UX-001 | The web interface shall use a vibrant India-inspired visual palette while remaining readable, keyboard-accessible, and responsive. | Implemented baseline: shared saffron, green, and deep-blue tokens, visible focus states, and responsive navigation/layout are present. |

| ID | Lower-level requirement | Current status |
|----|-------------------------|----------------|
| UX-001.1 | The interface shall apply a consistent saffron/green/blue palette through shared design tokens rather than isolated page colors. | Implemented baseline |
| UX-001.2 | Text, controls, focus indicators, and navigation shall remain legible across desktop and mobile layouts. | Implemented baseline; verify with browser/device testing |

## 6. Out of scope or unconfirmed

The current code does not establish requirements for production SSO, automated
filing, OCR for scanned documents, comprehensive statutory coverage, an
embedding-based GST RAG system, regulatory certification, production email
delivery, or formal service-level objectives. Confirm these with stakeholders
before treating them as committed scope.

## 7. Acceptance evidence

The included synthetic MSME fixture at
[`fixtures/sample_payables.csv`](../../fixtures/sample_payables.csv) contains
18 rows and is designed to exercise matching, overdue thresholds, and
exclusions. In the seeded local demo, an end-to-end run ingested all 18 rows
and generated 7 exposure lines. This is a local smoke result, not a substitute
for an automated regression test or legal validation.
