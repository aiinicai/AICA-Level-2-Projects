# AICA Level 2 – Learning Mapping

This table maps features actually implemented in DocVault AI 1.0.0 to learning concepts relevant to the ICAI AICA
Level 2 programme. "Implemented" means the feature exists in the code and is exercised by tests or the demonstration.
"Related only" marks a concept that the project touches but does not substantially implement. It does not claim to
cover every course topic.

| Concept | Status | Evidence in this project |
|---|---|---|
| Prompt engineering | Implemented (development process) | A single structured master prompt (persona, scope, constraints, acceptance criteria, honesty rules) directed the AI-assisted build. Preserved in `docs/PROMPTS_USED.md`. |
| AI-assisted software development | Implemented (development process) | Claude Code generated and iteratively corrected the code, ran tests, and fixed defects that the tests found, such as a date-rule false positive and a path-normalisation bug. The developer remains responsible for review and approval. |
| Python automation | Implemented | Recursive scanning, hashing, extraction, rule-based renaming, verified copying, scheduled reconciliation, report generation and backup scheduling (`src/docvault/core`). |
| Computer vision and OCR | Implemented (optional dependency) | Local Tesseract OCR for images and scanned PDFs (`core/ocr.py`, `core/extract.py`). In the demonstration, `scan0001.png` was OCR-read and classified as a Tax invoice. No custom vision model is trained. |
| Machine learning | Implemented | TF-IDF and logistic regression trained locally with scikit-learn. The project uses held-out evaluation, per-class precision, recall and F1, candidate versus active comparison, and approval-gated activation with rollback (`core/classifier.py`, Learning Centre). |
| Local processing | Implemented | No network client in the source (test T-SEC-03). The full workflow passes with sockets disabled (T-SEC-02). |
| Workflow automation | Implemented | Audit → review → organise (preview → approve → execute → undo) → monitor → alert → acknowledge. Optional auto-organisation of new files in monitored folders. |
| Data extraction | Implemented | Text from PDF, DOCX, XLSX, CSV and TXT. Regex extraction of PAN, GSTIN (with check character), TAN, FY, AY, invoice numbers, reference numbers, notice sections and return periods, and client matching against a client master (`core/metadata.py`). |
| Database management | Implemented | SQLite schema of 22 tables (including the FTS index) with versioned migrations, foreign keys, partial unique index, WAL mode, FTS5 full-text search, integrity checks, append-only triggers (`core/db.py`). |
| Cybersecurity | Implemented | SHA-256 integrity, path-traversal and root restrictions, no link following, AES-256-GCM encrypted backups with scrypt, DPAPI secret storage, formula-injection protection in exports, identifier masking, hash-chained activity log, safe model format (no pickle). |
| Human-in-the-loop controls | Implemented | Review queue for low scores, manual correction, approval of organisation plans, approval of model activation, acknowledgement of alerts, exception resolution notes. |
| GUI development | Implemented | PySide6 desktop interface with 10 screens, background workers with progress and cancellation, system tray, dark and light themes, sortable and filterable tables, charts, print preview. |
| Version control | Related only | The submission folder is prepared for Git and GitHub (`.gitignore`, clean structure). Git was not installed on the development machine, so no repository history was created, and nothing has been pushed to GitHub. |
| Information systems audit (CA domain) | Implemented | Read-only audit with findings by severity, duplicate and integrity reports, expected-document checklists, exception register, and audit-trail verification. |
| Generative AI inside the product | Not implemented (by design) | The application deliberately uses no LLM at runtime, to stay offline and deterministic. |
