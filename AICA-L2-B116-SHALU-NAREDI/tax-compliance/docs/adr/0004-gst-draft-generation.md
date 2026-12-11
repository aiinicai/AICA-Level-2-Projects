# ADR-0004: Review-only GST draft generation

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

GST notice assistance needs to extract notice context, select relevant
statutory references, and create a draft while keeping professional review
central to the workflow.

## Decision

Extract text from machine-readable PDFs, identify allegations with
implementation-level heuristics, and rank a small bundled statute corpus
using keyword and fuzzy-text scoring. If an OpenAI-compatible LLM endpoint is
configured, use it to phrase draft responses. Otherwise, or if the endpoint
cannot be used, use the built-in template.

Every response remains a draft and must be reviewed by a qualified
professional. The current implementation does not use vector embeddings.

## Consequences

- Drafting is available without an external LLM service.
- The bundled corpus and heuristic extraction are limited; outputs must not
  be treated as authoritative legal analysis.
- External LLM use requires organizational approval and appropriate data
  handling controls.
- OCR, broader source-grounding, corpus versioning, and citation validation
  remain future decisions.
