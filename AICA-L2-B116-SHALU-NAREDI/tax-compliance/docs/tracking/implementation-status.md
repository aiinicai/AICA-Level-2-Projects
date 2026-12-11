# Implementation status

**Baseline date:** 2026-12-09  
**Status scope:** Current repository implementation, not a release commitment.

## Capability status

| Area | Status | Evidence / notes |
|------|--------|------------------|
| Web application | Implemented baseline | Next.js routes for dashboard, clients, MSME, GST, TDS, and settings. |
| Authentication and tenant scope | Implemented baseline | JWT bearer authentication, organization-scoped client access, and selected role checks. |
| Relational and object storage | Implemented for local use | PostgreSQL plus MinIO S3-compatible object storage. |
| Asynchronous processing | Partial | Celery tasks use Redis and the `default` queue; API commits before dispatch, workers expose terminal failures, but retry/idempotency remain undefined. |
| MSME payables workflow | Implemented demo path | CSV/XLSX ingest, vendor matching, threshold analysis, dashboard, workbook export, reminder draft endpoints. |
| MSME Udyam ingestion | Partial | Text extraction from PDF; no OCR or official certificate validation. |
| GST matter workflow | Partial | Heuristic text extraction/classification and allegation detection; limited statute corpus and lexical/fuzzy retrieval. |
| GST LLM integration | Optional | Uses configured chat-completions endpoint; template fallback is available. |
| TDS/AIS/TIS workflow | Partial | Selected matching and exception checks; TIS is counted but not reconciled into exceptions. |
| Audit events | Partial | Events exist for selected operations, not a complete audit guarantee. |
| Docker Compose local environment | Implemented for development | Compose configuration validated; MinIO uses frozen Bitnami legacy images; explicit gates control external LLM/email use. |

## Smoke evidence

- `fixtures/sample_payables.csv` contains 18 synthetic payables.
- The seeded local demo includes matching fictional vendors.
- Local end-to-end run: 18 rows ingested and 7 exposure lines produced.
- `tests/test_msme_rules.py` is the focused MSME rules test file. Test execution
  depends on development dependencies, including pytest.

## Latest verification

**Run date:** 2026-12-09

- Full Python suite: 18 passed, 1 skipped. The skipped RLS integration test
  requires `RUN_INTEGRATION_TESTS=1` and a seeded database.
- Python compile check and focused Ruff checks passed.
- All 79 requirement IDs in the baseline have a corresponding tracker row.
- Markdown relative links and `git diff --check` passed.
- Web production build could not run because Node.js/npm are not installed in
  this environment; browser/device UX verification remains outstanding.

## Requirement-level tracking

This table tracks each parent requirement and every child requirement in the
[requirements baseline](../requirements/high-level-requirements.md). "Done"
means the stated behavior is present in the current implementation; it is not
domain, security, or product acceptance. "Partial" means implementation or
verification is incomplete. "Blocked" means a stakeholder/domain decision is
needed before the requirement can be finalized. "Pending" means not yet
implemented.

| Requirement | Status | Evidence / remaining work |
|-------------|--------|---------------------------|
| FR-001 | Partial | Authentication and organization scoping exist; full role matrix remains selective. |
| FR-001.1 | Done | Email/password authentication in `apps/api/routers/auth.py`. |
| FR-001.2 | Done | JWT bearer token is issued by the login route. |
| FR-001.3 | Partial | User organization and role are resolved; role checks are not universal. |
| FR-001.4 | Done | Sidebar sign-out removes the browser-stored access token and replaces the current page with `/login`; tokens are not server-revoked. |
| FR-001.5 | Done | OIDC authorization-code flow validates state, nonce, PKCE, issuer, audience, RS256 signature, and verified email claims; covered by `tests/test_oidc.py`. |
| FR-001.6 | Done | Only active pre-provisioned users matching a verified OIDC email can sign in; no automatic user or organization creation. |
| FR-001.7 | Done | Existing email/password login remains available alongside the configured OIDC option. |
| FR-002 | Done | Tenant-scoped client list, create, and detail routes are present. |
| FR-002.1 | Done | Client list filters by authenticated organization. |
| FR-002.2 | Done | Client create assigns the authenticated user's organization. |
| FR-002.3 | Done | Client detail hides foreign-organization records with 404. |
| FR-003 | Done | Original objects use S3-compatible storage; metadata is in PostgreSQL. |
| FR-003.1 | Done | Supported module upload endpoints accept source files. |
| FR-003.2 | Done | Object bytes and relational metadata use separate stores. |
| FR-003.3 | Done | Storage keys and document records retain organization/client context. |
| FR-004 | Done | Job records are committed before Celery dispatch; job endpoints exist. |
| FR-004.1 | Done | Task-start routes commit jobs and related records before enqueue. |
| FR-004.2 | Done | Celery uses Redis and the worker consumes the `default` queue. |
| FR-004.3 | Partial | Worker results/progress and failure status persist; retry/idempotency/recovery remain open. |
| FR-004.4 | Done | Organization-scoped job list and detail endpoints are available. |
| FR-005 | Done | Aged-payables CSV/Excel import path and mapping support are present. |
| FR-005.1 | Done | CSV, XLS, and XLSX parser paths exist. |
| FR-005.2 | Done | Column aliases and explicit API mapping are supported. |
| FR-005.3 | Partial | Core fields are normalized; malformed-input and quality feedback need expansion. |
| FR-006 | Partial | Matching and exposure behavior exists; tax/domain rule approval is outstanding. |
| FR-006.1 | Done | Match order is PAN, GSTIN, then fuzzy name. |
| FR-006.2 | Blocked | 0.85 cutoff is implemented, but the cutoff requires domain approval. |
| FR-006.3 | Done | Positive balances for matched micro/small vendors are selected. |
| FR-006.4 | Done | Supplied overdue days take precedence; due date and invoice-date fallback are implemented. |
| FR-006.5 | Blocked | Configured thresholds and indicative estimates are implemented; tax treatment requires qualified review. |
| FR-007 | Partial | Udyam extraction, summaries, export, reminder draft, and manager approval/send flow exist; OCR/validation and production email policy need work. |
| FR-007.1 | Partial | Machine-readable PDF text extraction exists; no OCR or official certificate validation. |
| FR-007.2 | Done | MSME summary and Excel export endpoints/UI are present. |
| FR-007.3 | Done | Reminder drafts can be generated for an analysis. |
| FR-007.4 | Partial | Role approval and SMTP are required; external email also requires explicit `ALLOW_EXTERNAL_EMAIL=true`. |
| FR-008 | Partial | Matter, extraction, retrieval, draft review, and role-protected locking exist; corpus and extraction quality remain limited. |
| FR-008.1 | Done | GST matters support client, reference, and tax-period metadata. |
| FR-008.2 | Partial | Text extraction and heuristics exist; OCR and measurable accuracy criteria do not. |
| FR-008.3 | Partial | Lexical/fuzzy statute retrieval exists; corpus and citation validation are limited. |
| FR-008.4 | Done | Template fallback is available; external LLM requires explicit `ALLOW_EXTERNAL_LLM=true`. |
| FR-008.5 | Done | Drafts/citations are persisted, latest draft can be retrieved, and authorized roles can lock. |
| FR-009 | Partial | Selected TDS/AIS checks exist; file formats and business-rule coverage need more validation. |
| FR-009.1 | Done | CSV, Excel, and JSON normalizers exist for the supported source types. |
| FR-009.2 | Partial | Common rows are normalized for recognized source columns; source coverage is finite. |
| FR-009.3 | Done | Ledger-to-26AS match uses PAN, section, quarter, and rounded amount. |
| FR-009.4 | Blocked | Selected mismatch/rate/AIS checks exist; expected tax rules require domain approval. |
| FR-009.5 | Partial | Summary, exceptions, and workbook export exist; TIS is counted but not matched. |
| FR-010 | Partial | Dashboard, module screens, job polling/list, and authenticated exports are available; polish remains. |
| FR-010.1 | Done | Dashboard summaries and alerts are available. |
| FR-010.2 | Done | Job list/status and module results are exposed in API and UI. |
| FR-010.3 | Done | MSME and TDS workbooks download through authenticated API requests. |
| FR-010.4 | Done | UI polls progress and displays terminal status/error; failure detail is intentionally generic. |
| FR-011 | Partial | Selected operations write events and authorized users can inspect them in Settings; complete coverage requires a product-defined action inventory. |
| FR-011.1 | Partial | Selected login, upload, create, approval, job, and export events are instrumented and available through the audit API/Settings view. |
| FR-011.2 | Blocked | Product owner must define which remaining actions are material before complete coverage can be verified. |
| NFR-001 | Partial | Principal routes are tenant-scoped; complete endpoint and cross-tenant test coverage remains. |
| NFR-001.1 | Partial | Client/module access derives organization from the authenticated user; systematic route review remains. |
| NFR-001.2 | Partial | Job/client checks and GST/TDS document ownership checks exist; expand cross-tenant tests to every resource route. |
| NFR-002 | Partial | Server-side role checks protect selected privileged actions. |
| NFR-002.1 | Partial | Upload, approval, send, and draft-lock actions have role dependencies. |
| NFR-002.2 | Partial | Unauthorized selected actions are rejected; complete role matrix/test coverage requires confirmation. |
| NFR-003 | Done | PostgreSQL and S3-compatible object storage are separated. |
| NFR-003.1 | Done | Structured records use PostgreSQL and original file bytes use object storage. |
| NFR-003.2 | Done | Document metadata stores object key and organization context; lifecycle policy remains open. |
| NFR-004 | Done | Docker Compose v2 provides the local development stack. |
| NFR-004.1 | Done | Compose definitions cover the application and its local dependencies. |
| NFR-004.2 | Done | Docker startup docs identify development-only credentials and frozen MinIO images. |
| NFR-005 | Partial | Job querying and status UI work; retry/idempotency/recovery are not yet designed. |
| NFR-005.1 | Done | PostgreSQL job status can be queried independently of Celery task results. |
| NFR-005.2 | Done | Workers update progress/status and persist successful results. |
| NFR-005.3 | Partial | Terminal failures are persisted and visible; retry, idempotency, and recovery policy remain open. |
| NFR-006 | Partial | Production configuration guards and external-service opt-ins exist; deployment controls remain. |
| NFR-006.1 | Partial | `APP_ENV=production` rejects known demo secrets and demo seeding is disabled; approved secret-management remains deployment-specific. |
| NFR-006.2 | Partial | Production requires TLS URLs for database, Redis, and object storage; API ingress TLS and least privilege remain deployment work. |
| NFR-006.3 | Pending | Backup, retention enforcement, and deletion policy need an approved operational design. |
| NFR-006.4 | Partial | LLM/email require deployment opt-in; organization-specific approval workflow is not implemented. |
| NFR-007 | Partial | Disclaimers and draft labels exist; verify all output surfaces and retain the no-filing boundary. |
| NFR-007.1 | Partial | Draft disclaimers appear in app outputs; consistency across all screens/exports needs review. |
| NFR-007.2 | Blocked | No filing path exists; product owner should confirm this is a permanent product boundary. |
| UX-001 | Done | India-inspired palette and responsive interface treatment are implemented. |
| UX-001.1 | Done | Shared CSS tokens apply saffron, green, and deep-blue colors across the web app. |
| UX-001.2 | Partial | Responsive layouts and visible focus are implemented; browser/device accessibility review remains. |

## Candidate follow-up tracker

These are observed gaps to triage with product, engineering, and compliance
owners; priorities and dates are not yet committed.

| ID | Follow-up | Suggested evidence of completion |
|----|-----------|----------------------------------|
| GAP-001 | Define production secrets, roles, TLS, storage policy, retention, backups, and deployment image sources. | Reviewed production deployment/security checklist and configuration. |
| GAP-002 | Define safe retry, idempotency, and recovery behavior without duplicating domain writes. | Automated tests cover worker success, failure, retry, and duplicate delivery. |
| GAP-003 | Decide whether to add cancellation/retry controls and more specific worker failure guidance. | Approved user workflow plus tests for each supported job action. |
| GAP-004 | Confirm MSME/TDS business rules and calculation assumptions with qualified domain experts. | Approved rule catalog, versioning, and representative test cases. |
| GAP-005 | Decide OCR and validation needs for scanned Udyam certificates and GST notices. | Supported input formats and extraction accuracy criteria are agreed. |
| GAP-006 | Define whether TIS should contribute matching exceptions, beyond run totals. | Product decision and tests for the agreed reconciliation behavior. |
| GAP-007 | Expand GST statute corpus, review source/versioning, and citation validation. | Approved corpus governance and reviewed retrieval/draft evaluation set. |
| GAP-008 | Review MinIO replacement for production and the frozen local legacy images. | Supported, maintained storage deployment selected and tested. |
| GAP-009 | Define full audit coverage and organization-specific external-service approvals. | Approved material-action inventory and documented approval/configuration flow. |
| GAP-010 | Perform browser/device accessibility and visual review of the India-inspired theme. | Reviewed desktop/mobile screenshots and keyboard/contrast acceptance results. |
