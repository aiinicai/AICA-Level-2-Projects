# Document Finder

**Find any word or phrase in your documents.**

Individual ICAI AICA Level 2 capstone project, Batch 118, by **CA Varun Gupta**. Contact: varunmukeshgupta96@gmail.com.

Document Finder helps a practice locate references spread across local correspondence, submissions and supporting files. Search a folder for known text, then inspect the document locations and excerpts before opening the original files.

## How to run

On 64-bit Windows, open `04_Executable/Document Finder.exe` from the submission or extract the Windows ZIP from GitHub Releases when published. The EXE bundles Python. Microsoft Word is required for legacy .doc search.

To run the source, use the [source and build guide](03_Source_Code/BUILD.md).

## What it does

- Searches selectable PDF text, DOCX, legacy DOC through Microsoft Word, and TXT. Filename matching and recursive folder search are optional.
- Supports any or all phrases and any or all words. Displays live progress and preserves completed matches when cancelled.
- Shows matching files, extracts, run settings and errors. Exports the four views to XLSX.
- Creates synthetic PDF, Word and TXT demo files with configurable counts and folders.

## How it works

Tkinter collects search criteria. A Python worker extracts text using PyMuPDF, python-docx, Word COM or Python's text reader. Normalized regular expressions match terms and record locations. The results page displays findings and openpyxl writes the optional workbook. PyInstaller bundles the Windows executable.

Codex assisted with requirements, implementation, testing and packaging. Runtime search is deterministic and processes files locally. See [recorded AI instructions](02_AI_Prompts/AI_Prompts.md).

## Try an example

Open [the example instructions](05_Example_Inputs/README.md), search for **Mira Sen v. Cedar Finance**, then compare the findings with the [example Excel output](06_Example_Outputs/Example_Search_Report.xlsx). The recorded source-GUI run found 3 matching files and 9 extracts across 6 files.

![Document Finder results](08_Screenshots/04_Matching_Files.png)

## Documentation and demonstration

- [Project summary](01_Project_Summary/Project_Summary.md)
- [User manual](07_User_Manual/User_Manual.md)
- [Technical documentation](11_Technical_Documentation/Technical_Documentation.md)
- [Software test report](10_Testing/03_SOFTWARE_TEST_REPORT.md)
- [Demonstration video link](09_Demo_Video/Video_Link.txt)

PDF scans require a selectable text layer. Word locations are structural references. Search quality depends on extractable text and the phrases supplied. Possible future improvements include saved searches, a local index and portable relative links in exports.
