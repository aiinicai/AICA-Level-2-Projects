# User guide

**Start.** Double-click `start_app.bat` in `04_Executable_Files`. The first screen asks you to upload a notice.

**Upload.** Drop a text PDF, choose a file, or paste the notice text. Choose "Built-in reader only" under Reading engine for client notices. Photos and scans need AI reading, which sends them to an AI service.

**Check the details bar.** Name, PAN, A.Y., section, notice date and addressee are read from the notice. Fill what is missing: date of hearing, signatory, and the optional Kind Attn officer name. The closing paragraph is editable.

**For each query card**
- *Applicable?* Applicable (reply now), Not applicable (a reason is required and goes into the reply), or Reply at the next hearing (the letter gets one sentence listing such queries).
- *How will it be answered?* "Details submitted in the reply" (type below) or "Details enclosed as annexure" (attach the document; fill the page numbers).
- *Proposed answer.* Edit freely. "Redraft from query" rebuilds the starter answer (with Undo). "Insert enclosure statement" writes the sentence from the attachments.
- *Table.* Use the columns from the notice, or insert a table, paste from Excel, or import a CSV. Use "Set headings" if a heading in the notice was wrapped over lines.
- *Attachments.* Add a document and it receives the next annexure number.
- *Research (optional).* Edit the issue text, check that it holds no client details, then search, or copy the research prompt.
- *Status.* Draft, Information required or Approved. Approval is blocked while a placeholder or a missing annexure or page number is open.

**Output.** "Save as Word (.docx)" (or "Download Word"), "Download text", "Copy full reply", "Save work (.json)". Files are named PAN_AssessmentYear_Section_NoticeDate.

**Keep your attachments.** The app keeps only file names. Keep the original documents to compile the annexures.
