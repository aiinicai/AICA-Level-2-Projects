# Technical documentation

The single Python module has extraction routines, a background search worker, shared report tables, XLSX export, a two-page Tkinter application and a demo dialog. The UI remains responsive because filesystem traversal, extraction, generation and export use worker threads. A queue delivers progress and completion messages. Cancellation is cooperative.

```mermaid
flowchart TD
  A[Choose folder and search terms] --> B[Validate search options]
  B --> C[Enumerate supported files]
  C --> D[Extract text by format]
  D --> E[Match terms and collect excerpts]
  D --> F[Record unreadable files]
  E --> G[Build four result tables]
  F --> G
  G --> H[Display results]
  H --> I[Optionally produce XLSX]
  J[Set demo counts and destination] --> K[Write synthetic PDF DOCX and TXT]
  K --> A
```

| Component | Responsibility |
| --- | --- |
| `build_search_terms` and `scan_file` | Compile phrase or word matches, test document chunks and optional filenames, track counts and keep excerpts. |
| Format iterators | PDF pages, DOCX body/table/header/footer areas, Word COM paragraphs for DOC and form-feed TXT sections. |
| `do_search` and `build_report` | Enumerate candidates, route per-file errors, build four result tables and report cancellation. |
| `CaseLawApp` and `ResultsTable` | Search and progress, filtering, sorting, pagination, selected-row preview and local open actions. |
| `write_report` | Create XLSX tabs and document links, escape leading formula characters and write via a temporary destination file. |
| `DemoDialog` and `create_demo_files` | Create synthetic input files in a new destination folder; write each completed document before publishing it as a demo file. |

No database or project configuration is required. Ordinary exports contain file paths, matched text and search terms. Review those fields before sharing. The portable sample workbook in the capstone changes only path strings and hyperlink targets.
