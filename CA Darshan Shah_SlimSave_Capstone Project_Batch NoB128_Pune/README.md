# SlimSave – Offline Storage Saver for Mobile and PC

**AICA Level 2 Capstone Project (ICAI)**

| | |
|---|---|
| **Submitted by** | CA Darshan Shah |
| **Membership No.** | 600614 |
| **Batch** | AICA-L2-B128 · Pune (Online 5–6 Dec 2026, Offline 7–9 Dec 2026) |
| **Project type** | Individual capstone project |

## What SlimSave does

SlimSave is an installable, fully offline app that frees storage space on phones and PCs. It compresses photos, PDFs and videos, and finds files that can simply be deleted, all without any file leaving the device.

In testing, sample files came out **84% smaller** (5.7 MB reduced to 921 KB), and a 2.0 MB exact duplicate was found.

## The problem it solves

- Camera photos (2–5 MB each) and videos fill phones quickly.
- Professionals save client documents received on WhatsApp and email, often twice.
- Office PCs fill up with the same files in Downloads and WhatsApp Desktop folders.
- Free online compressors upload client files to unknown servers, a confidentiality risk under the DPDP Act, 2023.

## Features

- **Compression** of photos, PDFs and videos in three modes: Smart, Max saving, Best quality.
- **Smart analysis** tags each image as Photo, Document or Screenshot and picks the right setting.
- **Clean-up flags:** exact copies (SHA-256), similar photos (difference hash), blurry photos (variance of the Laplacian), old screenshots.
- **Storage report:** space used by type, largest files, space that can be freed.
- **Folder scan** on phone and PC (up to 5,000 files), with save-back, replace originals and delete exact copies, each only after the user confirms.
- **Share to SlimSave** from WhatsApp, Gallery or Email once installed.
- **Auto-save** when compression finishes.
- **Works offline** after installation.
- **Privacy panel** with a one-tap "Clear everything now".

## Privacy, security and the DPDP Act, 2023

| DPDP principle | How SlimSave applies it |
|---|---|
| Consent and transparency | Reads only the files the user picks, shares or grants folder access to |
| Purpose limitation | Files are used only to compress them and find clutter |
| Data minimisation | GPS and camera details removed from photos; no account or contacts collected |
| Accuracy | Originals are changed only after the user confirms |
| Storage limitation | Files are held in memory only and cleared on close |
| Security safeguards | The installed app blocks every network connection (Content Security Policy `connect-src 'none'`) |
| Accountability | Single readable source file; use of AI in building it is disclosed |

## Folder contents

| File | What it is |
|---|---|
| `README.md` | This description |
| `SlimSave_Project_Report.pdf` | Full project report (declaration, problem, objectives, methodology, DPDP Act, results, limitations, conclusion) |
| `SlimSave – AICA Level 2 Capstone.pdf` | Presentation slides (PDF) |
| `SlimSave – AICA Level 2 Capstone.pptx` | Presentation slides (PowerPoint) |
| `SlimSave_Demo_Video.mp4` | Project video: presentation and live demo |
| `SlimSave.html` | The app as one file – open it in Chrome or Edge to try it |
| `SlimSave_app_for_website/` | Installable version (PWA): `index.html`, `sw.js`, `manifest.json`, icons and setup steps in `README.txt` |

## How to run

- **Quick try:** open `SlimSave.html` in Chrome or Edge, then choose photos, videos or PDFs.
- **Install on a phone:** upload the files in `SlimSave_app_for_website/` to an https website folder, open it on the phone in Chrome and tap *Install* / *Add to Home screen*. Open it once online; after that it works in airplane mode.

## Technology

HTML, CSS and JavaScript (Progressive Web App) · HTML5 Canvas · MediaRecorder and Web Audio · Web Crypto (SHA-256) · File System Access API · Service worker and web app manifest · Content Security Policy · PDF.js, jsPDF, JSZip · tested with Playwright.

**Built with AI:** the code was designed, written and tested with Claude (Anthropic), an AI assistant, from plain-English instructions, then reviewed and tested by the author, who is not a programmer.

## Limitations

- Phones do not allow any web app to compress the gallery silently in the background; SlimSave works on shared files and granted folders. A native Android app is planned as Phase 2.
- The smart analysis is rule-based computer vision, not a trained model.
- Compressed photos lose hidden camera details, including the date taken.
- Compressed PDFs store pages as images, so text can't be selected; digitally signed PDFs should not be compressed.
- Video compression runs in real time and needs the screen kept on.

## Future scope

Native Android app with automatic overnight compression · on-device document-type model · OCR for searchable PDFs · scheduled cleaner for office PCs.
