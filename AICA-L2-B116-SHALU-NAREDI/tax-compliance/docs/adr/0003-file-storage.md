# ADR-0003: Separate relational data from uploaded objects

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

The application needs relational queries for organizations, clients,
documents, jobs, and compliance results, while user-uploaded source files can
be larger binary objects.

## Decision

Use PostgreSQL for structured application data and MinIO's S3-compatible API
for original uploaded files. Store an object key and file metadata in
PostgreSQL; prefix object keys with the organization ID.

## Consequences

- Relational records and source objects have separate persistence and backup
  requirements.
- The application accesses storage through the S3 API, allowing compatible
  object-store implementations.
- Local demo credentials are not production-safe. Production requires
  credential management, bucket policy, encryption, retention, and backup
  decisions.
