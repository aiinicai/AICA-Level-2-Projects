# MCA Secretarial & Board Resolution Generator — v3.0

**Capstone project — ICAI "AI in Practice", AICA Level II**
**Author:** CA Himansu Sekhar Pati, Odisha, India

A Python + Streamlit tool that drafts Board and General Meeting documents for five common
MCA / Companies Act events. **Company information never goes to any AI.** The AI only writes
anonymous templates containing `{{PLACEHOLDERS}}`; the real company, director and capital
details are filled in on your own computer.

---

## 1. The problem

Drafting notice, board resolution, shareholders' resolution, minutes and e-form checklists for
each event is repetitive, error-prone, and sensitive: a professional cannot paste a client's
CIN, PAN, DIN or director names into a public AI chatbot.

## 2. The idea — "Rules decide, AI drafts, CA approves"

| Who | What it does |
|---|---|
| **Rule engine (Python code)** | Decides the legal route: board vs. shareholders, resolution type, notice period, forms, filing deadlines. The law is never left to an AI guess. |
| **AI (optional)** | Reviews the roadmap and drafts *anonymous* template wording with `{{PLACEHOLDERS}}`. |
| **Local filler** | Replaces placeholders with the real company details, entirely offline. |
| **The CA** | Reviews and signs. The output is a draft, not legal advice. |

## 3. Privacy guard (zero data leakage)

* The AI payload contains only the event name, the company *classification* (private / public /
  small company / listed) and the placeholder list.
* A **privacy guard** blocks any prompt containing a CIN, PAN, e-mail, mobile number, 8-digit DIN,
  or any name you have typed into the app.
* An **AI log** shows exactly what was sent, so the data flow can be demonstrated and audited.
* Tested with fake Gemini / Sarvam servers: no company data appears in any request.

## 4. The five events (v3 scope)

1. Appointment of Director(s)
2. Resignation of Director(s)
3. Increase in Authorised Share Capital
4. Allotment of Shares on Rights Issue
5. Alteration of Object Clause

Each event produces notice, board resolution, shareholders' resolution, explanatory statement,
minutes and a filing checklist, as applicable to the company type.

## 5. Six-step workflow

1. **Event** — pick what you want to do (and the route question, e.g. appointment route).
2. **Roadmap** — rule-engine roadmap of approvals, forms and deadlines (optional AI review).
3. **Templates** — local or AI-drafted anonymous templates.
4. **Company details** — import from MCA file or type; choose who signs / is authorised.
5. **Preview** — placeholders filled locally; unresolved fields are flagged.
6. **Download** — Word (.docx) documents: Times New Roman, A4, justified.

## 6. Key features

* **MCA master-data import** — upload the `AllMDSData.xlsx` file downloaded from MCA. The app reads
  the *MasterData* and *Director Details* sheets, pads DINs to 8 digits, drops ceased directors and
  maps the class / listed / small-company flags to the classification automatically.
* **Who signs / who is authorised** — resolutions need not name a fixed person. Choose:
  * *Any Director of the Company (severally)*
  * *Selected director(s) — severally*
  * *Selected directors — jointly*

  and pick the signatories for each document from the imported director list. The resolution
  wording ("...be and is hereby severally / jointly authorised...") adjusts automatically.
* **Share certificates** under rights-issue allotment are drafted as signed by two Directors, or
  a Director and the Company Secretary (Rule 5(3) of the Share Capital Rules).
* **Number-to-words** for amounts and share counts, Indian numbering.
* **Six AI engines**, all optional: Off (fully offline), **Gemini** (default), **Sarvam AI**,
  Claude, OpenAI, Ollama (local).

## 7. Installation (Windows / any OS with Python 3.10+)

```
pip install -r requirements.txt
streamlit run mca_resolution_generator_v3.py
```

On Windows, simply double-click **`Start MCA Tool v3 (Windows).bat`**. It installs the libraries
the first time (marker file `.installed_v3`) and opens the app in your browser at
`http://localhost:8501`.

## 8. AI API keys

The tool works fully **without** any key (built-in local templates). To use AI drafting:

* **Gemini** — create a key in Google AI Studio.
* **Sarvam AI** — create a key in the Sarvam dashboard.

Paste the key in the sidebar, or set the environment variable
(`GEMINI_API_KEY`, `SARVAM_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`), or fill the blank
constants in PART 2 of the `.py` file. Click **Test connection** in the sidebar to verify.
Keys are never written into the generated documents.

## 9. Building a Windows .exe

Double-click **`Build EXE (Windows).bat`**. It creates a virtual environment, installs the
libraries and PyInstaller, and produces `dist\MCA_Resolution_Generator_v3\`. Double-click
`MCA_Resolution_Generator_v3.exe` inside that folder. (The .exe can only be built on Windows.)

## 10. Package contents

| File | Purpose |
|---|---|
| `mca_resolution_generator_v3.py` | The complete application (single file) |
| `requirements.txt` | Python libraries |
| `Start MCA Tool v3 (Windows).bat` | One-click launcher |
| `Build EXE (Windows).bat` | One-click .exe builder |
| `run_app.py` | Launcher bundled inside the .exe |
| `Sample_Output_Increase_in_Authorised_Capital.docx` | Example generated document |
| `README.md` | This file |

## 11. Testing done

* End-to-end tests for all five events, in private / public / small-company variants: no unresolved
  placeholders in any output.
* Privacy tests with simulated AI servers: no company identifier in any AI request.
* All three authorisation modes tested.
* MCA import tested on a real MCA master-data export.
* **Not tested in the build environment:** live calls to Gemini / Sarvam / other AI services
  (network blocked there) — please use **Test connection** on your own computer.

## 12. Roadmap (planned, not part of v3)

* **Gmail integration** — send the finished resolution directly to the company's registered e-mail
  ID (Gmail API with OAuth), after the CA's approval click; the e-mail address stays local and is
  never sent to the AI.
* **SQL database** (SQLite → PostgreSQL / MySQL) — keep a company master and a register of
  resolutions drafted, with date, event, signatories and status; reuse company data without
  re-importing.
* More events (borrowing powers, change of registered office, auditor appointment, etc.).
* Digital-signature / DSC workflow and board-meeting calendar.

## 13. Disclaimer

The tool produces **draft** documents for a qualified professional to review. Statutory
provisions, thresholds and time limits must be verified against the current Companies Act, 2013,
the Rules and the applicable Articles of Association before use. The author accepts no liability
for filings made without professional review.

---
*Developed as part of the ICAI AI in Practice — AICA Level II capstone.*
