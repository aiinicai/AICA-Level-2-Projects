# Project analysis

Document Finder is a standalone 64-bit Windows desktop application. The current executable carries the product name, and the source declares no app version. v1.0.0 is a proposed distribution tag.

The app addresses the time spent reopening documents to find a remembered citation, contractual term or file reference. Practising CAs, articled assistants and review teams can use it to shortlist evidence in local engagement folders.

## Actual software

`Case_Law_Finder.py` is the entry point. The existing Windows launcher invokes it with Python. The packaged GUI EXE bundles Tcl/Tk, the Python runtime and application libraries. Search controls accept a folder, phrases, matching mode, file types, recursion, filename matching and per-file extract limit. The worker enumerates eligible files, extracts text and uses escaped regular expressions that tolerate case and some punctuation variation. The GUI shows progress and uses shared result data for its four tabs and Excel export. The separate demo tool creates fictional PDF, DOCX and TXT files.

Inputs are PDF with selectable text, DOCX, DOC through Microsoft Word, and TXT with optional form-feed sections. Outputs are an in-app result view, optional XLSX, and generated demo documents. The workspace had an MP4 recording and the original basic usage notes. No application database, separate settings file, existing Git remote, automated testing suite or recorded semantic model was found.

## Stack and AI

Python, Tkinter, PyMuPDF, python-docx, openpyxl, pywin32 and PyInstaller. Codex made evidenced changes to the UI, demo generator, supported formats and packaging. The application performs local rule-based text retrieval. It has no runtime model, OCR, RAG, external API or accounting calculation.

## Constraints and possible next steps

Image-only PDF content is skipped. PDF page references reflect physical pages. DOCX and DOC report structural positions. Extract limits affect displayed excerpts while mention counts continue across the file. The search does not establish legal authority or applicability. Reviewers should read the underlying documents. Possible future work includes indexing, user-defined aliases and shareable export paths.
