DOCUMENT FINDER - WINDOWS
========================

FIRST TIME ONLY
---------------
1. Install Python 3 from https://www.python.org/downloads/ and select the
   option to add python.exe to PATH.
2. Double-click 01_INSTALL_ONCE.bat. Setup requires internet access.
3. Searching older .doc files also requires Microsoft Word installed locally.

PAGE 1 - SEARCH
---------------
1. Double-click 02_OPEN_CASE_LAW_FINDER.bat.
2. Choose the folder containing your files. Leave "Include subfolders"
   selected to search within it recursively.
3. Enter a case name, citation or keyword. Use one phrase per line.
   For example, enter Ramoji Rao, Gian Chand Jain and 271D on separate lines.
   Use "Any phrase (OR)" to find files with any phrase or "All phrases" to
   require every phrase in the same file. The word modes split phrases into
   individual words.
4. Select the desired file types and search options, then click "Start search".
   The progress panel shows the current file and counts as the search runs.
   Cancelling preserves the matches found up to that point.

CREATE DEMO FILES
-----------------
Use "Create demo files" on the Search page. Enter the total files, pages per
file, and number of subfolders. Select PDF, Word (.docx), or TXT, then choose a destination and click "Generate files".
The total files are shared across the subfolders. Use 0 subfolders to save the
files directly inside the new demo folder. TXT files use page-break characters to mark sections.

The dialog shows the generated folder path. Use "Open folder" to inspect the
files or "Use demo in Search" to load the path and a sample case name. Then
click "Start search".

PAGE 2 - RESULTS
----------------
- Results opens automatically in a maximized window. Use F11 for full
  screen and Esc to exit it. Switch between pages with Search and Results
  in the top bar.
- Matching Files shows one row per document, with terms, mention counts,
  locations, an excerpt, folder and path information, and file metadata.
- Matching Extracts shows the exact words found, their location and context.
- Search Summary shows the search settings and totals.
- Skipped or Errors lists files or folders the app could not read.
- Filter rows using the box above the table. Click a column header to sort.
  Select a row to read its full details below the table. Use Previous and Next
  if there are multiple pages of rows. Use "Hide details" for more table space.
- Select a match to open its document or folder. From Matching Files, use
  "View file extracts" to see only that document's extracts. Use "Clear"
  on the extracts tab to restore all rows.
- Use "Export to Excel" to save all four tabs, including document and folder
  links. Export includes all results even when a tab is filtered. Select
  "Open after export" if you want the workbook to open when ready.
- Select "Search" in the top bar to adjust the original search settings.

SEARCH DETAILS
--------------
- Search ignores case and most punctuation and line breaks. For example,
  ABC v. CIT can match ABC vs CIT.
- PDF locations are physical page numbers. Word locations identify paragraphs,
  tables or other searchable sections.
- Mention counts include every hit. The extract limit defaults to 100 per
  matching file and can be adjusted on the search page.
- PDF text must be selectable. Image-only scans may still match by filename
  when "Also search file names" is selected.
- Search runs locally and leaves your source documents intact. Cloud-only
  files may need to be downloaded before searching.

TROUBLESHOOTING
---------------
- If double-clicking fails, install Python and run 01_INSTALL_ONCE.bat.
- For a .doc error, install Microsoft Word and pywin32 or save the file as .docx.
- For a PDF error, check whether the file is password protected or damaged.
- If an existing workbook is open in Excel, close it before replacing it.
- For zero matches, try a shorter phrase, check the file types, or turn on
  filename searching.
