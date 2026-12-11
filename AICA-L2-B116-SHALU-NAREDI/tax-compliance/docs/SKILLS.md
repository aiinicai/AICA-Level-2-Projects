# Skills and contributor guidance

This guide describes the knowledge needed to work effectively on the current
codebase. It is a project skill matrix, not a certification or a substitute
for product/domain review.

## Skill matrix

| Skill area | Useful knowledge | Where it applies |
|------------|------------------|------------------|
| Indian tax and compliance domain | MSME Section 43B(h), vendor classification, due-date rules, TDS, Form 26AS, AIS/TIS, GST notices and review practice | Validate business rules, test examples, assess draft wording |
| Python backend | FastAPI, Pydantic, SQLAlchemy async/sync sessions, PostgreSQL, pytest | `apps/api`, `packages/*`, `tests` |
| Background processing | Celery task lifecycle, Redis queues, idempotency, retries, job-state persistence | `workers`, API task-starting routers, `workers/celery_app.py` |
| TypeScript and web UI | React, Next.js App Router, API integration, browser storage/auth flows | `apps/web` |
| Data parsing and reconciliation | pandas, CSV/Excel/JSON normalization, PDF text extraction, fuzzy matching | `packages/msme`, `packages/tds_recon`, `packages/gst_rag` |
| S3-compatible object storage | boto3, object keys, bucket policy, MinIO/S3 operations | `packages/core/src/tax_core/storage.py`, `infra/compose.yml` |
| Containers and local development | Dockerfiles/Containerfiles, Docker Compose v2, PowerShell on Windows | `infra`, repository quick-start instructions |
| Security and privacy | Tenant isolation, access control, secrets, sensitive financial/tax data, safe external integrations | Authentication, every API route, storage, LLM and SMTP configuration |

## Contributor workflow

1. Read the [requirements baseline](requirements/high-level-requirements.md)
   and confirm whether the requirement is inferred or stakeholder-approved.
2. Trace the behavior through the API route, domain package, persistence layer,
   worker task, and UI as appropriate.
3. Add focused tests for changed behavior. For asynchronous tasks, cover job
   persistence and task completion/failure behavior.
4. Update the [traceability map](tracking/requirements-traceability.md) and
   [implementation tracker](tracking/implementation-status.md) when scope or
   status changes.
5. Add or amend an [ADR](adr/README.md) when changing a durable architectural
   choice.
6. Treat fixtures and demo credentials as synthetic. Do not commit real tax
   records, credentials, or customer data.

## Domain review boundaries

- Have a qualified tax professional validate thresholds, calculations,
  reconciliation rules, statutory sources, and drafted text.
- Do not describe generated output as filed, approved, legally correct, or
  authoritative without explicit verification.
- Obtain organizational approval before sending client data to an external
  LLM or SMTP service.
