# High-level architecture

The diagram shows the current application boundaries and the primary data
flows. Docker Compose describes the local deployment; the external identity
provider, optional LLM, and SMTP server are configured separately.

```mermaid
flowchart TB
    User["CA / finance user"]
    Browser["Browser"]
    IdP["OIDC identity provider<br/>Optional SSO"]
    LLM["External LLM<br/>Optional; explicit opt-in"]
    SMTP["SMTP server<br/>Approved reminder delivery"]

    subgraph Compose["Docker Compose application stack"]
        Web["Next.js web app<br/>Dashboard · clients · MSME · GST · TDS"]
        API["FastAPI API<br/>Authentication · tenant checks · REST endpoints"]
        Worker["Celery worker<br/>Ingestion · analysis · job status"]
        Redis[("Redis<br/>Celery broker / results")]
        Postgres[("PostgreSQL<br/>Users · organizations · clients · documents<br/>jobs · analysis results · audit events")]
        MinIO[("MinIO<br/>Uploaded source files")]
        Logic["Python application packages<br/>MSME rules · GST drafting / retrieval<br/>TDS reconciliation · shared core"]
    end

    User --> Browser
    Browser -->|"Web interface"| Web
    Browser <-->|"OIDC authorization redirect<br/>and verified identity"| IdP
    Web -->|"REST API requests<br/>JWT bearer token"| API
    API -->|"Read / write tenant-scoped records"| Postgres
    API -->|"Store / retrieve uploaded objects"| MinIO
    API -->|"Queue background jobs"| Redis
    Redis -->|"Deliver jobs"| Worker
    Worker -->|"Read source files"| MinIO
    Worker -->|"Persist progress, results, failures"| Postgres
    API -->|"Job status, results, downloads"| Web
    API --> Logic
    Worker --> Logic
    Logic -.->|"Optional GST wording assistance<br/>template fallback remains available"| LLM
    API -.->|"Send approved reminders only<br/>when SMTP and opt-in are configured"| SMTP
```

## Trust and data boundaries

- The browser talks to the web app and API. API requests carry the application's
  JWT; the API enforces user and organization access.
- With OIDC configured, the identity provider authenticates the user. Sign-in
  is limited to active users already provisioned in the application with a
  matching verified email. Password login remains available.
- PostgreSQL stores relational application records. MinIO stores uploaded
  source-file bytes; Redis carries Celery work.
- The worker processes queued work using the same Python domain packages as
  the API, then saves job state and results to PostgreSQL.
- LLM use is optional and disabled by default. Reminder email requires an
  approved action, SMTP configuration, and explicit opt-in.
- The application produces analysis and draft material; it does not file
  returns or send GST replies.
