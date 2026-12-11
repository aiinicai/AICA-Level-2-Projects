# ADR-0001: Docker Compose v2 for local orchestration

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

The repository's original local startup scripts assumed Podman and
`podman-compose`. The project is now maintained for Docker, and contributors
need one Compose-based entry point for the API, worker, web app, PostgreSQL,
Redis, and S3-compatible storage.

## Decision

Use Docker Engine with Docker Compose v2. The canonical stack definitions are
`infra/compose.yml` and `infra/compose.deps.yml`; PowerShell helpers invoke
`docker compose`. The worker listens on the `default` queue used by the task
router.

The local MinIO service uses pinned Bitnami legacy server/client images because
the former `minio/minio` Docker Hub images are unavailable. This is a
development-only compatibility choice.

## Consequences

- Docker Desktop or another Docker Engine with Compose v2 is required for the
  local stack.
- Compose commands can also be run directly without PowerShell execution
  policy changes.
- The legacy MinIO images are frozen and are not recommended as a production
  storage deployment.
- Production deployment, image sourcing, secrets, persistence, TLS, and backup
  strategy require separate decisions.
