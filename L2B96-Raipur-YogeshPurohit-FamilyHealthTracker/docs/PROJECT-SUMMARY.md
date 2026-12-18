# Project Summary / प्रोजेक्ट सारांश

**Project:** Family Health Tracker (फैमिली हेल्थ ट्रैकर)
**Student:** Yogesh Purohit (individual project)
**Course / Batch:** ICAI AICA Level 2, AICA - L2B96 – RAIPUR
**Type:** Android mobile app (Capstone, Module C)

## 1. Problem
Families keep health records on paper. Reports get lost, insurance premium dates are forgotten, and in an emergency the history (blood group, allergy, medicines, old readings) is not at hand. Most health apps solve this by uploading data to a company server, which is a privacy and legal risk.

## 2. Solution
A bilingual (Hindi / English) mobile app where every family member's records live together, **only on the user's own phone**. The developer never receives any data, not even a name.

Main features: family members with profile (age, gender, height, weight, BMI as information), reports as photo/PDF (many photos merged into one PDF), sugar, BP and fever readings with graphs, medicines, notebook, insurance and mediclaim policies with due dates and agent numbers, a reminders tab for all household due dates (with on-device notifications), doctors and appointments, vaccination, important documents, weight graph, an emergency card, PDF/Excel/file sharing for the doctor, optional-password backup and restore, PIN lock.

## 3. Technology used
| Part | Tool |
|---|---|
| App code | HTML, CSS, JavaScript (one self-contained file) |
| Storage | IndexedDB on the phone |
| PDF / Excel | pdf-lib, SheetJS (bundled inside the file) |
| Backup security | Web Crypto, AES-GCM |
| Android packaging | Capacitor 8 (Filesystem, Share, Local Notifications) |
| Build and signing | Gradle, signed APK and AAB |
| Testing | Playwright automated tests (sample data only) |
| Built with | An AI coding agent (Claude), directed by my prompts (see AI-USAGE.md) |

## 4. Privacy and legal design
- No server, login, ads, analytics or install tracking.
- No INTERNET permission. Requested: CAMERA, POST_NOTIFICATIONS and SCHEDULE_EXACT_ALARM (on-time reminder alarms). Android auto-backup is off.
- Content-Security-Policy blocks all network connections.
- Not a medical device: the app says it does not diagnose or treat.
- Play Store plan: Organisation account, Health apps declaration, Data safety form, public privacy policy, lawyer review. DPDP Rules main duties start 13 May 2027.
- Only sample data was used for testing. No real person's data is in this project.

## 5. How AI was used
AI was used as a **builder**: an AI coding agent wrote and tested the code from my instructions, and helped with research, icons, documents and the presentation. No AI runs inside the app, which is a deliberate privacy choice, because sending health data to an AI service would break the "data stays on the phone" promise. Details: `AI-USAGE.md`, `PROMPTS.md`.

## 6. Testing done
Automated browser tests checked add/edit/remove of members, reports, policies, reminders, doctors, vaccines, documents and weight; height/weight validation; backup and restore (with and without password); share/remove flows; and that the file has no network calls. The signed Android build was checked for package name, signature and permissions. **Not yet done:** testing on several real phones, which is the next step.

## 7. Learning from the 5 days of AICA Level 2
Used AI agent based development (Day 1), Python and scripts for build and icon generation (Day 3), a full web app in HTML/JS (Day 4), and Android APK development (Day 4-5). Tell this in your own words in the video.

## 8. Limits and next steps
- Real-phone testing is pending (camera, share sheet, notifications).
- Play Store launch needs an Organisation account and a lawyer's review.
- Ideas not built: expense tracker, medicine stock, claim tracking.
