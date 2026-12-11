# ADR-0002: Celery and Redis for background jobs

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

CSV/XLSX/PDF parsing and reconciliation can take longer than a normal API
request. The application also needs a durable application-level record of
each job and its result.

## Decision

The FastAPI application creates a PostgreSQL `Job` record and publishes
long-running work to Celery. Redis is the Celery broker and result backend.
Workers consume the `default` queue, read source files from object storage,
and update job progress/status and domain results in PostgreSQL.

API routes commit the job and related records before publishing the Celery
task, so a worker cannot observe a task before its database records are
committed.

## Consequences

- The API and worker can scale independently from the web app.
- The PostgreSQL job record is the application-facing status/result source;
  Celery's task result is separate infrastructure state.
- Redis and a worker are required for queued processing. Development can use
  Celery eager mode when configured.
- Retry policy, idempotency guarantees, and terminal failed-job status
  propagation still need to be designed.
