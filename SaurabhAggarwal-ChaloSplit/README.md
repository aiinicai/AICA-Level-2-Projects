# ChaloSplit – Trip Expense Splitter

**AICA Level 2 – Capstone Project** · Submitted by **Saurabh Aggarwal**

**Live app:** https://our-tripsplit.netlify.app — open on any phone and use **Add to Home Screen**. No App Store or Play Store needed.

**Demo video:** https://drive.google.com/file/d/1gje15kvZsGr4VdfgSB3T-zMWQld1Yrkc/view?usp=sharing

---

## 1. The problem

When friends travel together, one person pays for the hotel, another for fuel, a third for dinner.
By the end of the trip, nobody is sure who owes whom. The usual answer is a notebook, a messy Excel sheet,
or an argument. Splits are rarely equal either: a couple may take two shares, someone may skip a meal,
or one person may have ordered more.

## 2. The solution

ChaloSplit is a mobile app that records every trip expense, splits it fairly, and tells the group
the **fewest payments** needed to settle up. Friends can share a trip, so everyone adds expenses
from their own phone and sees updates live.

It is a **Progressive Web App (PWA)**: it installs from a link like a normal app, opens full screen
from its own icon, and works offline, on both iPhone and Android.

## 3. Key features

| Feature | What it does |
|---|---|
| Three ways to split | **Equally** among chosen people, **by ratio** (e.g. a couple = 2 shares), or **exact ₹ amounts** (the app checks they add up to the total) |
| Minimal settle-up | Works out who pays whom in the fewest transactions. **Mark paid** records each settlement |
| Balances & summary | Each person's amount paid, share and balance, plus spending by category |
| Report | A table with Date, Nature of expense, Total amount, Amount paid by, and one column per person, with totals |
| Export | **Excel (CSV)** download, **PDF** (A4 landscape print), and a **WhatsApp** summary |
| Live sharing | Invite friends with a link. Expenses sync instantly across phones through a cloud database |
| Multiple trips | Keep separate trips; back up and restore any trip as a file |
| Works offline | Changes are saved on the phone and sync when the internet is back |
| Accurate money maths | All amounts are stored in paise (whole numbers), so rounding never loses a rupee |

## 4. Screenshots

Shown with a sample trip (fictional names and amounts).

| Home | Expenses | Balances | Report | Summary |
|---|---|---|---|---|
| ![Home](screenshots/01-home.png) | ![Expenses](screenshots/02-expenses.png) | ![Balances](screenshots/03-balances.png) | ![Report](screenshots/04-report.png) | ![Summary](screenshots/05-summary.png) |

## 5. Architecture (summary)

Full details, with a diagram, are in **[ChaloSplit - App Architecture.pdf](ChaloSplit%20-%20App%20Architecture.pdf)**.

| Layer | Technology used |
|---|---|
| Frontend | HTML, CSS and JavaScript as a PWA (web manifest + service worker for offline use) |
| Hosting | Netlify (free static hosting with HTTPS) |
| Backend | Serverless – Google Firebase services, no server of our own to maintain |
| Database | Cloud Firestore (Mumbai region, asia-south1), with offline persistence on the phone |
| Authentication | Firebase Anonymous Sign-in – no passwords or personal details collected |
| Security | Firestore security rules ([firestore.rules](firestore.rules)): trips can only be opened with their secret 22-character invite code, trips cannot be listed or searched, only the creator can delete a trip, and amounts are validated |

**Cost:** ₹0 – everything runs on free tiers (Netlify free plan, Firebase Spark plan).

## 6. How AI was used to build it

The app was built through **AI-assisted development** using **Claude (Anthropic)**, working as a coding agent
in the Claude desktop app. I described what I needed in plain English; the AI agent wrote the code,
tested it in a built-in browser, and fixed issues. My role was that of a product owner and reviewer:
deciding the features, checking the results, and asking for changes.

| Stage | What I asked for (in plain English) | What the AI agent did |
|---|---|---|
| Idea | "An app for iPhone (without App Store) or Android to split trip expenses among friends" | Suggested a PWA, and asked clarifying questions (split types, currency, data sharing) before building |
| Build | Exact amounts or ratio splits, settle-up, categories, multiple trips, export | Wrote the app, then tested each flow on a simulated phone screen |
| Report | A report with Date, Nature of expense, Total amount, Paid by, and one column per person | Added the Report tab with Excel and PDF export |
| Sharing | "How complicated would it be for multiple people to use it?" → "Go ahead" | Added Firebase live sync and security rules, and tested two phones against each other |
| Deployment | "Guide me on the next steps" | Gave step-by-step guidance for Firebase setup and Netlify deployment |
| Documentation | Architecture in 6 layers | Produced the architecture document and diagram (exported to PDF) |
| Branding | Found another app with a similar name | Renamed the app to ChaloSplit everywhere users see it |

## 7. Concepts from AICA Level 2 applied

| Course module | Where it shows up in this project |
|---|---|
| Module 1 – AI Agents & prompt engineering | The app was built by an AI agent working from plain-English prompts, iterating step by step |
| Module 2 – Claude, connectors & data governance | Built with Claude; architecture document created with Claude's Docs connector; no confidential or personal data used (anonymous sign-in, dummy data in demos) |
| Module 7 – Full-stack web app development | HTML front end connected to a cloud database (Firestore), built as a **PWA** and **deployed on the web** (Netlify) |

## 8. Folder contents

```
SaurabhAggarwal-ChaloSplit/
├── README.md                          ← this file
├── ChaloSplit - App Architecture.pdf  ← architecture document with diagram
├── FIREBASE_SETUP.md                  ← how the cloud database was set up
├── firestore.rules                    ← database security rules
├── screenshots/                       ← app screenshots
└── app/                               ← the complete app (deployed as-is to Netlify)
    ├── index.html                     ← app shell
    ├── app.js                         ← all app logic (splits, settle-up, report, sync)
    ├── styles.css                     ← design, dark mode, print layout
    ├── firebase-config.js             ← public Firebase project identifiers (not a secret)
    ├── manifest.webmanifest           ← makes it installable
    ├── sw.js                          ← service worker (offline support)
    └── icons/                         ← app icons
```

**About `firebase-config.js`:** it looks like it contains a key, but Firebase web settings are meant to be public.
They only identify the project; the data is protected by the security rules in `firestore.rules`.

## 9. How to try it

**On a phone (recommended):**
- **iPhone:** open the live link in **Safari** → **Share** → **Add to Home Screen**.
- **Android:** open the live link in **Chrome** → menu **⋮** → **Install app**.

Then tap **＋ New trip**, add a few names, and add expenses.

**On a computer:** run the app locally from this folder (needs Python):

```
python -m http.server 8765 --directory app
```

Then open http://localhost:8765

## 10. Limitations and future scope

- Single currency (₹ INR). Multi-currency for foreign trips could be added.
- Anyone holding a trip's invite link can edit that trip, so links should be shared only within the group.
- On iPhone, the home-screen app keeps its own storage, separate from Safari, so friends paste the invite link inside the app once.
- Possible next steps: receipt photo scanning with AI to fill in expenses automatically, UPI payment links for settling up, and an Android APK version.
