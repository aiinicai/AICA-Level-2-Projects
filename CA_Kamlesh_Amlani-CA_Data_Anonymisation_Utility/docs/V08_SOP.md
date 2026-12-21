# v0.8 synthetic testing SOP
1. Run app.py with requirements and PDF dependencies installed locally.
2. For Office reconstruction select a synthetic DOCX/PPTX, inspect extracted text, enter confidential literals one per line, save to a new local file. Compare against original in native Office. Layout and omitted content are not preserved.
3. For visual PDF select synthetic PDF, enter password if needed, drag rectangles over confidential pixels, mark each page reviewed, navigate and repeat. Save to a new PDF. Reopen and inspect all pages at high zoom. OCR preview is optional and not proof of confidentiality.
4. Do not share outputs or use client documents. Standalone workflows do not participate in batch approval or mapping persistence.
