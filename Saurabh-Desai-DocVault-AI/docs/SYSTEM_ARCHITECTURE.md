# DocVault AI – System Architecture

DocVault AI is a single-user Windows desktop application written in Python 3 with a PySide6 (Qt 6) interface.
All processing runs on the local computer. The diagrams below are Mermaid (editable text) and render on GitHub
and in most Markdown viewers.

## 1. Component architecture

```mermaid
flowchart TB
    subgraph UI["Presentation layer – PySide6 (src/docvault/gui)"]
        MW[MainWindow<br/>sidebar, status pills, tray icon]
        P1[Dashboard] --- P2[Audit] --- P3[Organise] --- P4[Continuous Monitor] --- P5[Document Register]
        P6[Exception Centre] --- P7[Learning Centre] --- P8[Reports] --- P9[Backup and Restore] --- P10[Settings]
        TM[TaskManager<br/>QThreadPool workers, cancel + progress]
    end
    subgraph CORE["Application services (src/docvault/core)"]
        CTX[AppContext]
        AUD[audit.py<br/>read-only audit]
        ORG[organiser.py<br/>plan → approve → verified copy/move → undo]
        MON[monitor.py<br/>watchdog + reconciliation]
        PIPE[pipeline.py<br/>hash → extract → metadata → classify → register]
        CLS[classifier.py<br/>rules + local TF-IDF/LogReg]
        REP[reports.py<br/>PDF / XLSX / CSV / print]
        BAK[backup.py<br/>AES-256-GCM archives]
        DEMO[demo.py<br/>synthetic sandbox]
    end
    subgraph INFRA["Infrastructure"]
        SCAN[scanner.py + pathsafe.py<br/>no link following, root checks]
        HASH[hashing.py<br/>SHA-256, stability]
        EXT[extract.py + ocr.py<br/>pypdf, python-docx, openpyxl, Tesseract]
        META[metadata.py<br/>PAN/GSTIN/TAN/FY/AY rules]
        LOG[audit_log.py<br/>hash-chained activity log]
        SET[settings.py]
        DB[(SQLite + FTS5<br/>WAL mode)]
        FS[(Local / network / external folders)]
        MOD[(models/*.json<br/>validated weights)]
    end
    MW --> TM --> CORE
    P1 & P2 & P3 & P4 & P5 & P6 & P7 & P8 & P9 & P10 --> CTX
    AUD --> SCAN & PIPE
    MON --> PIPE
    ORG --> HASH
    PIPE --> HASH & EXT & META & CLS
    CLS --> MOD
    CORE --> DB
    CORE --> LOG --> DB
    SCAN --> FS
    ORG --> FS
    MON --> FS
    BAK --> DB & MOD
```

Layers (as implemented): presentation (`gui/`), background workers (`gui/workers.py`), application context
(`core/context.py`), audit, organisation, monitoring, document pipeline, extraction and OCR, metadata rules,
classification and learning, reporting, backup/restore, settings, activity log, path-safety, and persistence (`core/db.py`).

## 2. Data flow

```mermaid
flowchart LR
    F[Document file] -->|read-only open| H[SHA-256 + size + mtime]
    H --> X{Extractable?}
    X -->|PDF/DOCX/XLSX/CSV/TXT| T[Text]
    X -->|image / scanned PDF| O[Local Tesseract OCR<br/>if installed]
    X -->|empty / corrupt / protected / unsupported| E[Exception finding]
    O --> T
    T --> M[Metadata rules<br/>client, PAN, GSTIN, FY, AY, refs]
    T --> C[Rule layer + local model]
    M & C --> R[(documents, document_metadata,<br/>document_versions, audit_findings)]
    C -->|score < threshold| RV[Manual review queue]
    RV -->|user correction| TS[(training_samples,<br/>classification_corrections)]
    TS -->|manual retrain| CAND[Candidate model] -->|user approval| ACT[Active model]
```

Extracted text is used in memory for classification and is only stored when the user enables full-text indexing
(Audit option) or the "store extracted text" setting.

## 3. Document lifecycle

```mermaid
stateDiagram-v2
    [*] --> Discovered: scan / watchdog event / reconciliation
    Discovered --> Registered: hashed + classified
    Registered --> PendingReview: low score / no text / unclassified
    PendingReview --> Registered: approved or corrected by user
    Registered --> Planned: included in organisation preview
    Planned --> Approved: user approves plan
    Approved --> Organised: copy verified by hash (Copy Mode default)
    Organised --> Registered: undo (verified copies removed)
    Registered --> Modified: content hash changed (previous hash kept as version)
    Modified --> Registered
    Registered --> Renamed_Moved: same hash at new path
    Renamed_Moved --> Registered
    Registered --> Missing: not found at re-audit / reconciliation
    Missing --> Registered: reappears at same path
    Registered --> Deleted: delete event observed (not labelled unauthorised)
```

## 4. Database overview

SQLite database `%LOCALAPPDATA%\DocVaultAI\data\docvault.db` (WAL journal, foreign keys on, versioned migrations
in `schema_version`). Tables:

| Area | Tables |
|---|---|
| Configuration | `app_settings`, `schema_version`, `clients`, `checklist_items`, `registered_folders` |
| Audit | `audit_sessions`, `audit_findings`, `duplicate_groups` |
| Documents | `documents` (unique active path), `document_versions`, `document_metadata`, `processing_history`, `doc_fts` (FTS5) |
| Organisation | `organisation_plans`, `organisation_operations` |
| Monitoring | `monitoring_events`, `exceptions` |
| Learning | `classification_corrections`, `training_samples`, `model_versions` |
| Governance | `backup_history`, `activity_log` (append-only triggers + SHA-256 hash chain) |

The database is **not encrypted at rest**; it relies on Windows account and folder permissions. Backups are encrypted.

## 5. Monitoring architecture

```mermaid
sequenceDiagram
    participant OS as Windows (ReadDirectoryChangesW)
    participant WD as watchdog Observer thread
    participant Q as Pending queue (coalesce + debounce)
    participant W as Processing thread
    participant H as Health thread
    participant DB as SQLite
    OS->>WD: create / modify / move / delete
    WD->>Q: enqueue(path, kind) – temp & excluded paths dropped
    Q->>W: after debounce (default 2 s) and size/mtime stability check
    W->>W: hash → compare with registered hash
    W->>DB: monitoring_events (new / modified / renamed / moved / deleted / reappeared / duplicate_added)
    W->>DB: alerts for modification, deletion, duplicates
    H->>H: folder availability every 10 s
    H->>W: periodic reconciliation (default 30 min) and at start-up
    W->>DB: reconciliation summary (finds offline changes, no real-time timestamps)
```

Monitoring runs only while the application process is running (window open or minimised to the tray).
Optional per-folder auto-organisation is copy-only and applies only to confident classifications.

## 6. Classification architecture

```mermaid
flowchart LR
    TXT[Text + filename] --> RL[Deterministic keyword rules<br/>18 categories]
    TXT --> VEC[TF-IDF 1–2 grams<br/>fixed vocabulary from JSON]
    VEC --> LR[Multinomial logistic regression<br/>weights from JSON]
    RL -->|strong rule| D{Combine}
    LR -->|uncalibrated score| D
    D -->|agree| A[rule+ml]
    D -->|rule only strong| B[rule]
    D -->|model only| C[ml]
    D -->|score below threshold 0.60| REV[Review queue]
```

Training uses scikit-learn locally. The trained model is exported as JSON (vocabulary, idf, coefficients,
intercepts) and validated on load; no pickle/joblib artefacts are loaded, so a restored backup cannot execute code
through the model file. Every model version keeps its metrics, training sample counts and activation history.

## 7. Backup and restore workflow

```mermaid
flowchart TB
    S[Create backup] --> SNAP[SQLite online backup API snapshot]
    SNAP --> ZIP[ZIP: database + models + manifest.json with SHA-256 of each entry]
    ZIP --> ENC[scrypt key derivation<br/>AES-256-GCM authenticated encryption]
    ENC --> OUT[New .dvbak file – opened exclusively, never overwrites]
    R[Restore] --> DEC[Decrypt + authenticate<br/>wrong password / tampering rejected]
    DEC --> CHK[Check entry names, hashes, schema version,<br/>SQLite integrity_check, model JSON validation]
    CHK --> PRE[Automatic pre-restore backup of current state]
    PRE --> REP[Replace database + models, reopen]
```

Source documents are not included in backups. The optional automatic backup stores its password using Windows DPAPI
(current-user scope), never in plaintext.

## 8. Security boundaries

```mermaid
flowchart TB
    subgraph PC["User's Windows computer – trust boundary"]
        subgraph APP["DocVault AI process (user's account)"]
            G[GUI] --> SVC[Services]
        end
        SVC -->|read-only| SRC[Approved source folders]
        SVC -->|write only after approval| DST[Approved destination folder]
        SVC --> DATA[%LOCALAPPDATA%\DocVaultAI<br/>DB, models, logs, reports, backups]
        SVC -.->|blocked| SYS[Windows, Program Files,<br/>ProgramData, app data folders]
        SVC -->|optional| TES[Tesseract executable]
    end
    NET[Internet / cloud APIs]
    APP -.->|no network client in source code| NET
```

* Path validation rejects system folders, the application data folder, destinations inside sources and sources
  inside destinations; links/junctions are never followed.
* Audit Mode opens files read-only. Organisation writes only into the approved destination, via temporary file →
  hash verification → atomic rename, never overwriting.
* The activity log is append-only (SQLite triggers) and hash-chained, which makes after-the-fact edits detectable
  (tamper-evident, not tamper-proof: someone with full file access could rebuild the chain).
