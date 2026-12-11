# Requirements traceability

This map connects the inferred high-level requirements in
[`requirements/high-level-requirements.md`](../requirements/high-level-requirements.md)
to current code evidence. A code reference indicates implementation presence,
not complete acceptance.

| Requirement | Primary implementation evidence | Verification evidence / limitation |
|-------------|---------------------------------|------------------------------------|
| FR-001, FR-001.1-FR-001.7 Authentication and OIDC SSO | `apps/api/routers/auth.py`; `apps/api/oidc.py`; `packages/core/src/tax_core/auth.py`; `packages/core/src/tax_core/config.py`; `apps/web/app/login/page.tsx`; `apps/web/app/auth/callback/page.tsx` | `tests/test_oidc.py` covers ID-token signature/claim validation, PKCE, and configuration. OIDC uses state, nonce, discovery, and JWKS validation, and matches existing users by verified email. Requires provider configuration; role checks remain selective. Sign-out remains client-side. |
| FR-002, FR-002.1-FR-002.3 Client management | `apps/api/routers/clients.py`; `apps/api/deps.py` | Client routes check organization ownership. |
| FR-003, FR-003.1-FR-003.3 File storage | `packages/core/src/tax_core/storage.py`; `apps/api/routers/msme.py`; `apps/api/routers/gst.py`; `apps/api/routers/tds.py` | S3-compatible upload/download; MinIO required by local Compose. |
| FR-004, FR-004.1-FR-004.4 Background jobs | `workers/celery_app.py`; `workers/tasks.py`; `apps/api/routers/jobs.py`; task-starting module routers | `tests/test_worker_failures.py`; failure status is persisted, job list/detail APIs are organization-scoped. Retry/idempotency remain open. |
| FR-005 / FR-006, FR-005.1-FR-006.5 MSME ingest and analysis | `packages/msme/src/tax_msme/parsers.py`; `matching.py`; `rules.py`; `workers/tasks.py`; `apps/api/routers/msme.py` | `tests/test_msme_rules.py`; synthetic end-to-end fixture produces 7 exposures from 18 rows in seeded demo; batch ownership checked before analysis. |
| FR-007, FR-007.1-FR-007.4 Udyam and reminders | `packages/msme/src/tax_msme/parsers.py`; `export.py`; `apps/api/routers/msme.py`; `apps/api/email_service.py` | PDF text extraction; sending requires manager/admin approval, SMTP, and `ALLOW_EXTERNAL_EMAIL=true`; OCR remains absent. |
| FR-008, FR-008.1-FR-008.5 GST drafting | `packages/gst_rag/src/tax_gst/ingest.py`; `retrieval.py`; `draft.py`; `apps/api/routers/gst.py`; `workers/tasks.py` | `tests/test_gst_draft.py`; scoped document ingestion, async draft retrieval, small lexical corpus, no vector search; LLM requires explicit opt-in. |
| FR-009, FR-009.1-FR-009.5 TDS reconciliation | `packages/tds_recon/src/tax_tds/normalizers.py`; `matcher.py`; `apps/api/routers/tds.py`; `workers/tasks.py` | `tests/test_tds_matcher.py`; reconciliation requires ledger and 26AS documents scoped to the selected client; TIS is counted only. |
| FR-010, FR-010.1-FR-010.4 Dashboard, jobs, exports | `apps/api/routers/dashboard.py`; `apps/api/routers/jobs.py`; module routers; `apps/web/app/components/RecentJobs.tsx`; `JobProgress.tsx`; `apps/web/lib/api.ts` | Recent jobs refresh, module pages poll status, and workbook downloads include bearer auth. |
| FR-011, FR-011.1-FR-011.2 Audit events | `packages/core/src/tax_core/audit.py`; module routers | Only selected action paths are audited; completeness requires verification. |
| NFR-001, NFR-001.1-NFR-001.2 Tenant isolation | `packages/core/src/tax_core/auth.py`; `apps/api/deps.py`; module routers | `tests/test_tenant_guards.py` covers client/job lookups and GST/TDS document scope; expand to every resource route. |
| NFR-002, NFR-002.1-NFR-002.2 Role authorization | `apps/api/deps.py`; module routers | Checks exist for selected operations; complete role matrix and route coverage require confirmation. |
| NFR-003, NFR-003.1-NFR-003.2 Data separation | `packages/core/src/tax_core/storage.py`; database models; `infra/compose.yml` | PostgreSQL and MinIO are separate; production retention and lifecycle policy are undefined. |
| NFR-004, NFR-004.1-NFR-004.2 Local deployment | `infra/compose.yml`; `infra/compose.deps.yml`; `infra/Containerfile.*`; `infra/docker.md` | Compose config validated; local-only credentials and frozen MinIO images. |
| NFR-005, NFR-005.1-NFR-005.3 Background job reliability | `workers/celery_app.py`; `workers/tasks.py`; `apps/api/routers/jobs.py`; web job components | `tests/test_worker_failures.py`; terminal status and safe message persist and display; retry/idempotency/recovery remain incomplete. |
| NFR-006, NFR-006.1-NFR-006.4 Data protection | `packages/core/src/tax_core/config.py`; `.env.example`; `apps/api/email_service.py`; `packages/gst_rag/src/tax_gst/draft.py` | `tests/test_production_config.py`; production mode validates demo secrets/TLS URLs; external services require opt-in. Backups and organization-level approvals remain open. |
| NFR-007, NFR-007.1-NFR-007.2 Draft-only output | `apps/api/routers/gst.py`; web module screens; application disclaimers | Disclaimers exist; verify every output surface and confirm the no-filing boundary. |
| UX-001, UX-001.1-UX-001.2 India-inspired accessible visual system | `apps/web/app/globals.css`; `apps/web/app/components/Shell.tsx`; `apps/web/app/login/page.tsx` | Shared saffron/green/blue palette, responsive navigation and layouts, and visible keyboard focus; browser/device verification remains. |

## Verification policy

- Add focused automated tests for behavior changed by code updates.
- Record manual smoke runs separately from automated test results.
- Keep unresolved or partially implemented requirements visible; do not mark
  them accepted solely because a route or function exists.
