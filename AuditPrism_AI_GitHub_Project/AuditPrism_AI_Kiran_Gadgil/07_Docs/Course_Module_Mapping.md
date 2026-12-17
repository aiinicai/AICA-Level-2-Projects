# How the project uses the AICA Level 2 course

| Course module | Where it shows in AuditPrism AI |
|---|---|
| Module 1: AI Agents, concepts and prompt engineering | The whole tool was specified, built and corrected through structured prompts: role and constraints first, plan before build, stage-wise decomposition, feedback with screenshots (see 03_Prompts). |
| Module 2: Claude agentic work, data confidentiality and governance | Built with Claude working as an agent: writing code, building, running browser tests, packaging. Client data stays out of every AI tool: the tool runs fully offline and only synthetic data was ever shared with the AI. |
| Module 5: Offline AI and privacy | The analytics, including the machine-learning anomaly score (isolation forest), run inside the browser on the auditor's computer, with no internet and no online AI service. Confidential client data never leaves the laptop. |
| Module 6: Python for CAs | Python generates the synthetic test data and the answer key, and validates the app: a browser test compares every red flag with the answer key, and a Google Colab notebook re-computes the anomaly scores with scikit-learn (see 06_Validation). |
| Module 7: Full-stack web app and PWA, local hosting | A single-file HTML/JavaScript application with JSON configuration; installable as a Progressive Web App from the auditor's own computer (local hosting on http://localhost), working offline afterwards (see 01_App/PWA). |
| Module 10: Agentic AI | The development itself was agentic: Claude planned, built, tested in a headless browser, fixed and re-validated in loops, with the author approving each stage. |

Not used in this project: Computer Vision (Module 3; reading scanned documents was deliberately left out), Bricks / Apps Script (Module 4), Android APK (Module 8), n8n (Module 9).
