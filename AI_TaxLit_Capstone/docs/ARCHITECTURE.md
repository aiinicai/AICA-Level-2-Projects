# Technical Architecture

```text
User
  |
  v
Streamlit interface
  |-- PDF / DOCX / TXT upload
  |-- Text paste
  |
  v
Document extraction layer
  |-- pypdf (text-based PDF)
  |-- python-docx
  |-- UTF-8 text
  |
  v
Preliminary analysis layer
  |-- keyword-based issue flags
  |-- statutory reference signals
  |-- monetary reference extraction
  |
  +--------------------------+
  |                          |
  v                          v
Evidence checklist      Precedent register (CSV)
  |                          |
  +------------+-------------+
               |
               v
Drafting outline generator
               |
               v
Professional review and approval
```

## Design choices
- Streamlit provides a simple local browser interface.
- The prototype uses transparent rules rather than pretending that keyword matching is a legal conclusion.
- The precedent register starts empty. This prevents fabricated or unverified case citations from appearing as authorities.
- The workflow requires user confirmation of facts and assessment year.
- No client document is transmitted to a remote service by this local prototype.

## Proposed advanced RAG architecture (future phase)
A future version can use a curated corpus of official judgments and statutory materials. Each chunk should preserve document title, court, date, citation, paragraph number, source URL and retrieval timestamp. Answers should quote or paraphrase only retrieved passages and show source links. Retrieval confidence should not be presented as legal correctness.
