# Document Finder

Find any word or phrase in your documents.

**Individual ICAI AICA Level 2 capstone** | **CA Varun Gupta**

## Problem and objective

When supporting material is spread across a local engagement folder, locating a remembered phrase can involve reopening several files. Document Finder brings matching files and surrounding text into one view so a reviewer can identify and open the original source.

## Solution

Choose a folder, enter one or more terms, select a matching mode and run the search. The Windows interface reports progress and opens the results automatically. Use the four result tabs to check matching files, exact extracts, search settings and unreadable documents. Export to Excel when the search findings need to be retained. The separate demo generator creates fictional files.

## Architecture and AI methodology

A Tkinter interface sends search criteria to a Python worker. PyMuPDF extracts selectable PDF text, python-docx reads Word documents, optional Word COM handles legacy DOC, and Python reads TXT. Case-insensitive regular-expression matching yields file references, locations and excerpts. openpyxl creates the optional workbook. PyInstaller packages the Windows application.

Codex assisted with implementation and iteration on the owner's prompts. The app's searches use explicit text matching and do not send documents or prompts to an AI service.

## Evidence from the sample run

The source GUI searched six synthetic PDF, DOCX and TXT files across two folders. It reported three matching files, nine extracts and no errors for **Mira Sen v. Cedar Finance**. The optional Excel export contained four readable worksheets. A separate malformed PDF appeared in the errors view. The packaged EXE opened on Windows in a separate startup check. The test scope and limitations are documented in the test report.

![Sample results](../08_Screenshots/04_Matching_Files.png)

## Practice use and scope

A CA team can locate references in tax submissions, correspondence and supporting records, then review the source with its context. This sample confirms several formats can be searched together. It does not establish a general time saving or accuracy rate.

The current app requires selectable PDF text, provides structural Word references and does not assess the legal relevance of results. A local index, saved search profiles and improved link portability are possible extensions.
