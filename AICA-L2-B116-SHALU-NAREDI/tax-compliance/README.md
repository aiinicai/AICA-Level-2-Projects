# Tax & Statutory Compliance Platform

Multi-tenant SaaS for CA firms and enterprise finance: MSME Section 43B(h) tracking, GST notice reply drafting (RAG), and 26AS/AIS/TIS reconciliation.

## Stack

- **Web:** Next.js (App Router), TypeScript
- **API:** FastAPI, SQLAlchemy 2, JWT authentication
- **Background work:** Celery workers, with Redis as the broker and result backend
- **Data:** PostgreSQL for application records; MinIO for uploaded files

## How the application works

The web app is the user interface for a multi-tenant workflow. Users sign in,
select a client, upload source files, and start analyses. FastAPI checks the
user and organization scope, stores file metadata and work records, and either
returns a result immediately or queues longer work for a Celery worker.

PostgreSQL stores users, organizations, clients, document metadata, jobs,
analysis results, and audit events. Original uploaded files are stored in
MinIO, using organization-scoped object keys. Redis carries queued Celery
tasks. Workers read the source files from MinIO, run the module's parsers and
rules, and save results and job status back to PostgreSQL.

See the [high-level architecture diagram](docs/architecture/high-level-architecture.md)
for the complete component map, optional integrations, and data boundaries.

```mermaid
flowchart LR
    user["CA or finance user"] --> web["Next.js web app"]
    web -->|"REST API and JWT"| api["FastAPI"]
    api -->|"users, clients, jobs, results, audit"| pg[("PostgreSQL")]
    api -->|"source file upload/download"| s3[("MinIO object storage")]
    api -->|"enqueue task"| redis[("Redis")]
    redis --> worker["Celery worker"]
    worker -->|"read source files"| s3
    worker -->|"save parsed data and job results"| pg
    api -->|"results, alerts, job status"| web
```

### Request and background-job lifecycle

1. The browser sends an API request with the user's bearer token. File uploads
   use multipart form data; other requests generally use JSON.
2. The API validates the user and checks access to the selected organization
   and client. It stores original files in MinIO and document/job metadata in
   PostgreSQL.
3. For queued work, the API publishes a task to Redis and returns a job ID.
   The Celery worker consumes the task, processes the file, and updates the
   job and its results in PostgreSQL.
4. The browser can request module results or query `GET /api/v1/jobs/{job_id}`
   for the saved job state.

```mermaid
sequenceDiagram
    actor User
    participant UI as Next.js
    participant API as FastAPI
    participant DB as PostgreSQL
    participant Files as MinIO
    participant Queue as Redis
    participant Worker as Celery worker

    User->>UI: Upload file and start analysis
    UI->>API: Request with JWT
    API->>API: Check user, role, organization, and client
    API->>Files: Store original file
    API->>DB: Save document metadata and job
    API->>Queue: Enqueue task
    API-->>UI: Return job ID
    Queue->>Worker: Deliver task
    Worker->>Files: Read original file
    Worker->>DB: Save parsed records and results
    Worker->>DB: Mark successful job complete
    Worker->>DB: Mark failed jobs with a safe failure message
    UI->>API: Poll job status and load module results
    API->>DB: Read saved status and results
    API-->>UI: Return JSON or downloadable workbook
```

## Business workflows

### MSME Section 43B(h)

Upload an aged-payables CSV/XLSX and, optionally, Udyam certificate PDFs.
Payables columns are inferred or supplied as a mapping. Vendor matching tries
PAN, then GSTIN, then a fuzzy name match. Analysis considers positive
outstanding amounts for matched micro and small enterprises, applies the
client's overdue basis and configured day threshold, and stores exposure
lines with an indicative disallowance estimate. The UI shows summary figures;
users can also export an Excel workbook or create a reminder draft for review.

```mermaid
flowchart LR
    payables["Aged payables CSV/XLSX"] --> parse["Map columns and parse rows"]
    udyam["Udyam certificate PDF"] --> vendor["Vendor and MSME details"]
    parse --> match["Match PAN, GSTIN, then vendor name"]
    vendor --> match
    match --> rules["Apply overdue basis and client thresholds"]
    rules --> exposure["Save exposure lines and indicative estimate"]
    exposure --> outputs["Dashboard, Excel export, reminder draft"]
```

#### Try the included sample

The demo seed creates fictional vendors whose PANs match
[`fixtures/sample_payables.csv`](fixtures/sample_payables.csv). In the MSME
page, select **Acme Industries Pvt Ltd**, upload that CSV as aged payables, and
then run **43B(h) analysis** using the batch ID returned by the upload. The
file includes overdue and not-yet-due invoices, micro and small enterprises,
a non-MSME supplier, an unmatched supplier, and zero/negative balances so the
results demonstrate the matching and exclusion rules. Its `Overdue Days`
values are explicit, making the sample repeatable.

### GST notice analysis and reply drafting

Create a matter and upload a notice PDF. The ingestion task extracts text from
the PDF, classifies the notice, splits text into chunks, and identifies
allegations using text patterns. Reply drafting selects relevant entries from
the bundled statute corpus using keyword and fuzzy-text scoring. If an
OpenAI-compatible LLM endpoint is configured, it is used to phrase a draft;
otherwise the application uses a built-in template. A qualified professional
must review the resulting draft before use.

```mermaid
flowchart LR
    notice["GST notice PDF"] --> extract["Extract text and classify notice"]
    extract --> allegations["Split into chunks and identify allegations"]
    allegations --> retrieve["Select statute references by keyword and fuzzy score"]
    retrieve -->     config{"LLM explicitly enabled and configured?"}
    config -->|"Yes"| llm["Generate phrasing using configured LLM"]
    config -->|"No or unavailable"| template["Use built-in reply template"]
    llm --> draft["Save draft with citations"]
    template --> draft
    draft --> review["Professional review and optional lock"]
```

The current retrieval is lexical/fuzzy matching over statute text, not vector
embeddings or pgvector. External LLM use is opt-in: configure `LLM_API_BASE`,
`LLM_API_KEY`, and `LLM_MODEL`, then explicitly set `ALLOW_EXTERNAL_LLM=true`.
Otherwise draft generation uses the built-in template. Approved reminder
emails similarly require SMTP settings and `ALLOW_EXTERNAL_EMAIL=true`.

Both external-service flags default to `false`. A production deployment must
set `APP_ENV=production`; startup then rejects known demo credentials and
requires TLS-enabled database, Redis, and object-storage URLs. The local
Compose stack intentionally runs in development mode, and `scripts/seed.py`
refuses to create demo accounts when production mode is selected.

### TDS / AIS reconciliation

Upload the books ledger and the available Form 26AS, AIS, and TIS exports.
CSV, Excel, and JSON inputs are normalized into a common row format. The
reconciliation compares ledger entries with Form 26AS using PAN, section,
quarter, and rounded amount; it also checks applicable rates and flags
interest-like AIS amounts not found in the books. Results include a summary,
categorized exceptions, and an Excel workbook. TIS rows are included in run
totals but do not currently create matching exceptions.

```mermaid
flowchart LR
    files["Ledger, 26AS, AIS, and TIS files"] --> normalize["Parse and normalize rows"]
    normalize --> compare["Compare ledger with 26AS"]
    normalize --> ais["Check interest-like AIS amounts against ledger"]
    compare --> exceptions["Save missing credits, extra credits, and rate issues"]
    ais --> exceptions
    normalize -. "TIS contributes source totals" .-> summary["Summary"]
    exceptions --> summary
    summary --> export["Download Excel workbook"]
```

## Data access and API

- API routes are under `/api/v1`; the interactive FastAPI schema is at
  `http://localhost:8000/docs`, and health is at
  `http://localhost:8000/api/v1/health`.
- Authenticated requests use a JWT bearer token. Client lookups and protected
  operations are scoped to the user's organization; selected operations also
  require analyst, manager, or organization-admin roles.
- Use **Sign out** in the sidebar to clear the browser's stored access token
  and return to the sign-in page. The current stateless JWT setup does not
  revoke tokens server-side.
- Uploads, job starts, approvals, and exports generate audit events where
  implemented. Configure non-demo credentials and secrets before using real
  financial or tax data.
- GST reply drafting and MSME reminder emails are drafts. No filing or email
  should be treated as approved without professional review.

## Code map

| Path | Responsibility |
|------|----------------|
| `apps/web` | Next.js pages for the dashboard, clients, MSME, GST, TDS, and settings |
| `apps/api` | FastAPI routes, authentication, request validation, and job creation |
| `packages/core` | Shared database models, settings, auth, audit, and object storage |
| `packages/msme` | Payables parsing, vendor matching, exposure rules, and exports |
| `packages/gst_rag` | Notice extraction, statute retrieval, and reply drafting |
| `packages/tds_recon` | Statement normalization, reconciliation, and workbook export |
| `workers` | Celery tasks for file ingestion and longer-running analyses |
| `infra` | Docker Compose services and container build files |

## Project documentation

The [`docs/`](docs/README.md) folder contains the current requirements baseline,
architecture decision records (ADRs), implementation and traceability tracking,
and contributor skill guidance. Requirements are inferred from the current
implementation and are not yet stakeholder-approved.

## Quick start with Docker (recommended)

Install and start Docker Desktop, then run:

```powershell
docker compose -f infra/compose.yml up -d --build
```

The PowerShell helper is also available with `.\infra\up.ps1 -Build`.
Then open http://localhost:3000 (login `admin@demo.com` / `demo1234`). See
[infra/docker.md](infra/docker.md) for shutdown and troubleshooting commands.
The seeded demo contains Acme Industries, Bharat Components, and Narmada
Textiles clients. Per-client sample files and a walkthrough are in
[fixtures/demo/README.md](fixtures/demo/README.md).

## Quick start (hybrid — deps in Docker, app on host)

```powershell
docker compose -f infra/compose.deps.yml up -d
pip install -e ".[dev]"
python scripts/init_db.py
python scripts/seed.py
$env:CELERY_ALWAYS_EAGER="1"   # optional: run jobs in-process without Redis worker
uvicorn apps.api.main:app --reload --app-dir .   # from repo root
celery -A workers.celery_app worker -l info -Q default  # or use eager mode above
cd apps/web; .\install-deps.ps1; npm run dev
```

Default API: `http://localhost:8000`  
Default web: `http://localhost:3000`

Demo login: `admin@demo.com` / `demo1234` (seeded org **Demo CA Firm**).

### Optional OIDC single sign-on

The app supports OIDC authorization-code sign-in with PKCE. Configure an OIDC
application in your identity provider and register this callback URL:
`http://localhost:8000/api/v1/auth/oidc/callback`. Copy `.env.example` to
`.env`, then set `OIDC_ISSUER_URL`, `OIDC_CLIENT_ID`, and
`OIDC_CLIENT_SECRET` to the values from the provider. The optional redirect
settings are `OIDC_REDIRECT_URI` and `OIDC_FRONTEND_URL`; use externally
reachable HTTPS URLs for deployed environments. Set `CORS_ALLOWED_ORIGINS` to
the comma-separated web-app origins (HTTPS in production). Request the
`openid`, `email`, and `profile` scopes. ID tokens must use RS256 signing keys.

The SSO button appears when all three provider credentials are configured.
SSO only authenticates active users already present in the application whose
email matches the provider's verified email claim; it does not create users
or choose an organization from an email domain. Email/password sign-in remains
available. Keep client secrets only in environment configuration, never in the
web app or source control.

## Disclaimer

Outputs are drafts for professional review only—not legal or tax advice.
