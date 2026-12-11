# Architecture decision records

ADRs capture the current architectural choices and their trade-offs. They
describe implemented decisions, not a guarantee that every choice is suitable
for production.

| ADR | Decision | Status |
|-----|----------|--------|
| [0001](0001-docker-compose.md) | Use Docker Compose v2 for local container orchestration. | Accepted |
| [0002](0002-async-jobs.md) | Use Celery and Redis for background tasks, with job records/results in PostgreSQL. | Accepted |
| [0003](0003-file-storage.md) | Keep relational records in PostgreSQL and uploaded file objects in MinIO. | Accepted |
| [0004](0004-gst-draft-generation.md) | Generate review-only GST drafts from lexical statute retrieval, with optional LLM phrasing and template fallback. | Accepted |

When a decision changes, add a superseding ADR and mark the earlier record
accordingly rather than silently rewriting its history.
