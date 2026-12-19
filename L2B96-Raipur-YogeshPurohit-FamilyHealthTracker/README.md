<div align="center">

<img src="screenshots/app-icon.png" width="120" alt="Family Health Tracker icon"/>

# Family Health Tracker
### फैमिली हेल्थ ट्रैकर

**पूरे परिवार की सेहत का रिकॉर्ड, सिर्फ़ आपके फ़ोन में।**
*Your family's health records, only on your phone.*

![Platform](https://img.shields.io/badge/platform-Android-3DDC84?logo=android&logoColor=white)
![Version](https://img.shields.io/badge/version-1.41-0F766E)
![Languages](https://img.shields.io/badge/language-Hindi%20%7C%20English-F59E0B)
![Privacy](https://img.shields.io/badge/data-stays%20on%20phone-16A34A)
![Internet](https://img.shields.io/badge/internet%20permission-none-E11D48)

**AICA Level 2 – Capstone Project**
Individual project by **Yogesh Purohit**
Batch: **AICA - L2B96 – RAIPUR**

Demo video: https://drive.google.com/file/d/1YMUxwUJHvez_5LXmg73WAJ-kohJQ4pDG/view?usp=sharing

</div>

---

## 🩺 The problem

Families lose paper pathology reports, forget insurance premium dates, and cannot show a doctor the full history when it matters, especially in an emergency.

## 💡 The solution

One simple, bilingual app where every family member's records live together: reports, readings, medicines, policies, doctors, vaccines and due-date reminders. A clean PDF for the doctor is one tap away.

## 🔒 Privacy first (the key design decision)

| | |
|---|---|
| 📱 **Data stays on the phone** | Nothing, not even a name, ever reaches the developer. |
| 🚫 **No server, no login** | No ads, no analytics, no install tracking. |
| 🌐 **No INTERNET permission** | The app physically cannot send data out. Requested: `CAMERA`, `POST_NOTIFICATIONS` and `SCHEDULE_EXACT_ALARM` (for on-time reminder alarms). |
| ☁️ **No hidden cloud copy** | Android auto-backup is switched off. The user makes their own backup file. |
| 🛡️ **Strict web-view policy** | Content-Security-Policy `connect-src 'none'`. |

## ✨ Features

| | Feature | What it does |
|---|---|---|
| 👨‍👩‍👧 | **Family members** | Profile with age, gender, height, weight (BMI for information only), blood group, allergy, history, emergency contacts |
| 📁 | **Records** | Reports as photo or PDF (many photos → one PDF), sugar, BP and fever with graphs, medicines, notebook |
| 🛡️ | **Policies** | Mediclaim, cashless mediclaim, life and other insurance: policy file, premium, due date, agent number, helpline, cashless hospital list |
| 🔔 | **Reminders** | Bills, tax, EMI, vehicle, rent, plus policy dates, doctor visits and vaccine doses. Notifications are created on the device |
| 🩺 | **Doctors & appointments** | Name, phone, next visit |
| 💉 | **Vaccination** | Date given and next dose |
| 🗂️ | **Documents** | ID cards and papers with photo or PDF |
| ⚖️ | **Weight & BMI** | Weight log with a graph |
| 🚨 | **Emergency card** | Blood group, allergy and contacts in one tap |
| 📤 | **Send to doctor** | Coloured PDF with graphs, Excel, or any saved file as it is |
| 💾 | **Backup & restore** | A file on the phone, optional password |
| 🔐 | **PIN lock** | With recovery code; themes, text size, Hindi / English |

## 🤖 How AI was used

The app was **built with an AI coding agent (Claude)** from my prompts in Hindi/English, and every step was tested. **No AI runs inside the app**, on purpose: health data never goes to any AI service. See `docs/AI-USAGE.md` and `docs/PROMPTS.md`.

## 📸 Screenshots

_All screenshots use sample data only._

<div align="center">

| Menu | Health (Home) | Policies | Reminders |
|:--:|:--:|:--:|:--:|
| <img src="screenshots/1_menu.png" width="180"/> | <img src="screenshots/2_home.png" width="180"/> | <img src="screenshots/3_policy.png" width="180"/> | <img src="screenshots/4_reminders.png" width="180"/> |

| Weight & BMI | Emergency card | Send to doctor |
|:--:|:--:|:--:|
| <img src="screenshots/5_weight.png" width="180"/> | <img src="screenshots/6_emergency.png" width="180"/> | <img src="screenshots/7_send.png" width="180"/> |

</div>

## 🏗️ How it works

```mermaid
flowchart LR
    A[Family Health Tracker<br/>HTML + JavaScript] --> B[(IndexedDB<br/>on the phone)]
    A --> C[pdf-lib<br/>PDF report]
    A --> D[SheetJS<br/>Excel file]
    A --> E[Local notifications<br/>reminders]
    A --> F[Capacitor<br/>Android app]
    B -. "no network" .- G[(Any server)]
```

- One self-contained file: `source/health-file.html`, stored in the phone's IndexedDB.
- PDF with **pdf-lib** and Excel with **SheetJS**, both bundled inside the file (no network use).
- Packaged as an Android app with **Capacitor 8** (Filesystem, Share, Local Notifications).

## 📂 Folder contents

| Path | What it is |
|---|---|
| `source/health-file.html` | Application source |
| `source/build_standalone.py` | Script that bundles the app into one offline file |
| `app/FamilyHealthTracker.html` | The built single-file app (opens in any browser, for demo) |
| `android/FamilyHealthTracker-v1.41.apk` | Signed Android build (version 1.41) for testing |
| `screenshots/` | App screens (sample data only) |
| `docs/LEGAL-NOTES.md` | Privacy, legal and Play Store notes |
| `docs/PROJECT-SUMMARY.md` | One-page project summary |
| `docs/AI-USAGE.md` | How AI was used (and not used) |
| `docs/PROMPTS.md` | Main prompts I gave |
| `docs/VIDEO-SCRIPT.md` | Guide for the 5-minute video |
| `docs/SUBMISSION-CHECKLIST.md` | Steps to submit |

## ▶️ Try it

**📱 On a phone:** install the APK (allow install from this source).
To update later, install over the old app. Do **not** uninstall, because uninstalling removes the data on the phone. Take a backup first.

**💻 In a browser:** open `app/FamilyHealthTracker.html`, go to *Settings* and tap *Add sample data* to see the app filled.

## ⚠️ Disclaimer

This app is a record-keeping tool. It is **not a medical device** and does not diagnose or treat any condition. BMI and any other number shown is information only. All data in this repository and in the screenshots is **sample data**; no real person's health information is included.

---

<div align="center">

Made with ❤️ for families · **Yogesh Purohit** · AICA Level 2 Capstone

</div>
