# AI-assisted development record

**Tool:** OpenAI Codex. Scope: selected instructions visible in the development chat. Descriptions below paraphrase the owner's actual requests. Earlier authoring history and independent sign-offs were not supplied.

| Recorded instruction | Intended outcome | Observed implementation and review |
| --- | --- | --- |
| Remove OCR and separate search from in-app findings, including the data previously available in Excel. | Simpler search form and separate results. | Search and Results pages now share report data with the Excel export. OCR UI and installer references were removed. |
| Improve the visual design, show the running process, and make the results fill the screen. | Visible status and more result space. | Search shows progress and counts. Results maximizes and supports F11. This was a correction from the owner after reviewing the first layout. |
| Create demo files with user-entered file, page and folder counts and a destination path. | Repeatable demonstrations without real client files. | A demo dialog creates and locates a dedicated folder and can load it into Search. |
| Name the app Document Finder, add the chosen tagline, and generate Word and text files alongside PDFs with varied content. | General-purpose search and multi-format demos. | The current UI and generator support PDF, DOCX and TXT. The capstone run verified those formats and three pages or sections per example. |
| Make a double-click Windows EXE named Document Finder. | Simplified launch. | A single-file, windowed PyInstaller executable was built. Startup was checked without running document search in that EXE. |

The delivered app uses deterministic text matching. It has no runtime prompt file or model integration. This record preserves the available development evidence without reconstructing missing historical prompts.
