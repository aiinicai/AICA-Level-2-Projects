# CA PDF Pro v0.10.0 Windows smoke test

Tested on 4 December 2026 on Windows build 26200. The application was started from a fresh extraction of `CA_PDF_Pro_0.10.0_Windows.zip` with its bundled `_internal` directory. The test documents contain synthetic data.

| Check | Observed result |
| --- | --- |
| Launch the packaged executable | The workspace opened and displayed version 0.10.0. |
| Open a two-page PDF | The viewer rendered the synthetic invoice and reported two pages. |
| Search across pages | Searching for `DEMO-001` found two matches. The next-match control moved from page 1 to page 2. |
| Merge two PDFs | The organiser saved a three-page PDF. An independent PyMuPDF readback confirmed that the output contained the same page text in the same order as the two-page invoice followed by the one-page appendix. |

This smoke test covered the workflows listed above. Other workflows and security behavior were outside its scope.

## Application screenshots

### Home workspace

![CA PDF Pro v0.10.0 home workspace](screenshots/01-home.jpg)

### PDF viewer and keyword search

![First of two keyword matches in a synthetic invoice](screenshots/02-viewer-search.jpg)

### PDF organiser

![Three output pages from the synthetic invoice and appendix](screenshots/03-organise-merge.jpg)
