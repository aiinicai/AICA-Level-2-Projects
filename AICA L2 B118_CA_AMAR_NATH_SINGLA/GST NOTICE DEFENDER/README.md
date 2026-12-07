# GST Notice Defender

**An Android-based GST show-cause notice analysis and defence-dossier drafting application**  
**Concept / professional attribution:** CA Amar Nath Singla  

> This README has been prepared from a static inspection of the supplied Android APK (`GST Notice Defender.apk`). It describes capabilities and workflows identifiable in the application binary. It is not a certification that every feature, legal proposition, calculation, citation or output has been functionally tested or legally validated.

---

## 1. Overview

GST Notice Defender is designed as a professional assistance tool for analysing GST show-cause notices (SCNs), particularly disputes involving the choice between the non-fraud and fraud provisions, statutory limitation, allegations of suppression or wilful misstatement, and the resulting tax, interest and penalty exposure.

The application contains dedicated components for:

- GST notice / allegation analysis;
- statutory date and limitation assessment;
- legal issue and burden-of-proof assessment;
- financial exposure comparison;
- a verified-judgment library with search and filters;
- generation of structured SCN replies and legal submissions; and
- HTML dossier export / sharing.

The internal application package namespace identified in the binary is `com.example.gstdefender`.

## 2. Technology identified

| Item | Finding from APK inspection |
|---|---|
| Application format | Android APK |
| Primary implementation | Kotlin / Android |
| UI framework | Jetpack Compose (Compose classes and UI components are present) |
| Application package namespace | `com.example.gstdefender` |
| Android Gradle Plugin metadata | 9.1.1 |
| Gradle APK metadata version | 1.1 |
| DEX files | Eight DEX files (`classes.dex` through `classes8.dex`) |

The above is based on binary metadata and class/string inspection. The original Gradle project, source repository, build configuration and signing configuration were not supplied.

## 3. Main functional modules

### 3.1 Notice and case analyzer

The APK contains a `CaseAnalyzerScreen` and a `DefenderViewModel`. The identified input and analysis concepts include:

- Financial year / tax period;
- date of the impugned show-cause notice;
- statutory annual-return (GSTR-9) due date;
- actual GSTR-9 filing date (optional);
- provision invoked in the notice;
- nature of mistake and departmental allegations;
- allegations of fraud, wilful misstatement or suppression;
- evidentiary and procedural deficiencies; and
- legal analysis / defence-strength outcome.

The binary includes allegation toggles and issue categories such as:

- ITC mismatch (GSTR-2A / GSTR-2B);
- bona fide ITC / mismatch;
- classification interpretation dispute;
- alleged fake or paper invoices without movement of goods;
- suppression and mens rea;
- burden of proof;
- extended limitation; and
- vague SCN / natural justice.

**Intended output:** an issue-wise analysis of the notice and potential legal objections. The exact scoring or decision algorithm should be checked against the source code and tested with controlled cases before professional reliance.

### 3.2 Statutory limitation and jurisdiction analysis

The application contains a statutory-date / limitation engine (`GstLegalEngine`) and date-related models. Identified concepts include:

- Section 73 SCN limitation;
- Section 74 SCN limitation;
- Section 74A SCN limitation;
- Section 168A extension notifications;
- annual-return due-date and filing-date inputs;
- the COVID-19 limitation-exclusion period;
- the Section 75(2) consequence where the fraud-related ingredients are not established; and
- comparison of the notice date with the relevant statutory cut-off.

The application also contains labels for outcomes such as `WITHIN_LIMITATION`, `TIME_BARRED_ABSOLUTE`, `TIME_BARRED_IF_168A_INVALIDATED`, `DEADLINE_BREACHED` and `DEADLINE_SAFE`.

The binary includes references to Section 74A and the FY 2024-25 transition. These rules are date-sensitive and must be validated against the law applicable to the relevant tax period, commencement provisions, notifications and binding judgments. Do not treat a displayed limitation result as a legal opinion without checking the underlying dates and applicable law.

### 3.3 Allegation and burden-of-proof assessment

The application has a dedicated `AllegationChecklist` / burden-of-proof analysis model. It is designed to examine whether the notice records material supporting allegations such as fraud, wilful misstatement or suppression, rather than merely stating conclusions.

The identified legal themes include:

- mens rea / intent to evade tax;
- full disclosure in statutory returns or audited financial statements;
- absence of corroborative evidence;
- invoice and movement-of-goods issues;
- procedural lapses and natural justice; and
- whether the department's case is based on a reconciliation or interpretation difference.

The factual checklist must be completed from the SCN, relied-upon documents (RUDs), returns, books and evidence. The app cannot establish the truth of facts that the user has not supplied.

### 3.4 Financial exposure calculator

The APK contains a `FinancialExposureScreen`, `FinancialExposureResult` and exposure-scenario components. Its stated purpose is to compare tax, interest and penalty exposure across the provisions / scenarios represented in the application, including Sections 73, 74, 74A and 75(2).

Identifiable output concepts include:

- proposed tax demand;
- interest;
- penalty;
- total impugned SCN exposure;
- comparative exposure scenarios; and
- potential relief scenarios based on the legal analysis.

The binary contains scenario descriptions for different penalty outcomes and statutory closure windows. Exact formulae, interest periods, rates, rounding, payment adjustments and scenario assumptions have not been independently verified from source code or execution. Validate every computation separately before using it in a client matter.

### 3.5 Verified judgment library

The APK contains a `VerifiedJudgmentRepository` and `JudgmentLibraryScreen`. The library is designed to present precedents with court filters and issue filters, including Supreme Court and High Court material.

Identified subject areas include:

- ITC mismatch / GSTR-2A vs GSTR-3B;
- bona fide ITC;
- burden of proof;
- classification disputes;
- suppression and mens rea;
- extended limitation;
- Section 168A notifications;
- vague SCNs and natural justice; and
- Section 75(2).

The code contains a verification-status concept (`VERIFIED` / `UNVERIFIED`) and references to judgment details and verified principles. A label in the application is not independent proof that a citation is accurate, current, correctly quoted or applicable to the facts. Verify the full judgment, case number, date, subsequent history and relevant paragraph from an authoritative source before citing it in a filing.

### 3.6 SCN reply and legal-submission generator

The APK contains a `ScnReplyGenerator` and `ScnReplyScreen`. The identified drafting functionality includes a structured reply / defence dossier with sections such as:

- noticee and SCN details;
- preliminary objections;
- limitation and jurisdiction;
- mens rea and Section 74 analysis;
- evidentiary and procedural deficiencies;
- case-law compilation;
- legal submissions and alternative pleas; and
- relief / prayer clauses.

The binary identifies more than one drafting mode, including a full SCN reply. It also contains draft language referring to Sections 73, 74, 74A, 75(2), 75(4), 75(6), 107 and 112, among other provisions.

Generated language is a draft only. It must be adapted to the actual notice, taxpayer facts, jurisdiction, applicable GST law, procedural stage and current judicial position. Delete any proposition or factual statement that is not supported by the case record.

### 3.7 HTML dossier export and sharing

The APK contains a `ReportExportHelper` with functions named for printing and sharing an HTML dossier. The binary includes HTML report content and a share intent for `text/html`.

This indicates that the application is designed to produce a formatted HTML defence dossier and make it available through Android sharing / printing workflows. The exact behaviour and compatibility of the export on different Android versions and devices require runtime testing.

---

## 4. Indicative end-to-end workflow

1. Open the notice analyzer.
2. Enter the taxpayer / notice particulars and relevant financial year.
3. Enter the SCN date, statutory GSTR-9 due date and, where applicable, actual filing date.
4. Select the provision invoked in the notice (Section 73, Section 74, or the Section 74A options represented in the app).
5. Record the nature of the dispute and each allegation made by the department.
6. Review the limitation, jurisdiction, allegation and burden-of-proof analysis.
7. Review the financial exposure scenarios and independently verify the workings.
8. Search the judgment library using relevant court and issue filters.
9. Select the required reply / drafting mode and prepare the SCN defence dossier.
10. Review, edit and verify the HTML output before printing, sharing or filing.

This is an indicative workflow inferred from the screens, models and functions identified in the APK. It is not a claim that the workflow has been executed end-to-end on a device.

## 5. Legal and professional-use safeguards

GST law is amendment-sensitive and litigation-sensitive. In particular, the applicable statutory regime may depend on the financial year, tax period, date of commencement of an amendment, notifications, circulars and binding judicial decisions.

Before relying on an analysis or generated draft:

- verify the current text of the CGST Act and applicable SGST / IGST provisions;
- verify the relevant rules, notifications, circulars and commencement dates;
- independently compute limitation from the correct statutory trigger and applicable extensions / exclusions;
- verify the legal ingredients and evidentiary basis of each allegation;
- verify all case-law citations against the original judgments and subsequent history;
- reconcile tax, interest and penalty calculations with the underlying records; and
- obtain professional review and taxpayer approval before submission.

**This application is an analytical and drafting aid. It is not a substitute for professional judgment, legal advice, factual verification or review by the authorised practitioner.** No outcome should be represented as guaranteed, and no generated draft should be filed without review.

## 6. Technical review status and known limitations

This documentation was prepared by static inspection of the supplied APK. The following activities were **not** completed as part of this review:

- installing and executing the APK on a physical Android device or emulator;
- testing every screen, field, button, navigation path and validation rule;
- independently reproducing every limitation calculation;
- independently validating financial calculation formulae;
- opening and verifying each judgment against the original court record;
- testing HTML export / print / share on multiple Android versions;
- completing a malware, penetration, privacy or permissions audit; and
- reviewing the original Kotlin source code or build project.

Accordingly, this README documents identifiable design and code-level functionality, not a QA certification, security certification or legal audit.

## 7. Suggested GitHub repository structure

```text
GST-Notice-Defender/
├── README.md
├── app/                    # Android source project (if separately available)
├── docs/                   # User guide, screenshots and legal notes
├── screenshots/            # Screenshots captured from tested app builds
├── releases/               # Versioned APK releases, if distribution is intended
└── LICENSE                 # Add only after ownership and licensing are confirmed
```

The supplied APK alone is not a complete Android source project. To enable contributors to build and maintain the app, publish the original Android Studio / Gradle project separately, subject to ownership and third-party licence checks.

## 8. Release and repository recommendations

- Add a version number, release date and change log for each APK release.
- Publish SHA-256 checksums for released APKs.
- Do not commit API keys, signing keys, keystores, passwords, taxpayer records or confidential SCNs.
- Include a privacy notice explaining what information is stored, where it is stored and whether any information is transmitted externally. Confirm the actual data flow before making privacy claims.
- Add screenshots and a tested installation guide.
- Include a test suite covering date boundaries, financial-year transitions, Sections 73 / 74 / 74A, Section 75(2), interest and penalty scenarios.
- Maintain a citation register recording court, case title, case number, decision date, source URL, relevant paragraph, verification date and subsequent history.
- Identify the legal reviewer and last date on which the legal content was checked.
- Confirm the right to distribute the APK, branding, embedded images, fonts and third-party libraries before making the repository public.

## 9. APK integrity reference

| Property | Value |
|---|---|
| Inspected file | `GST Notice Defender.apk` |
| File size | Approximately 18 MB |
| SHA-256 | `e86edb7e50c667c4cde0fd68cdefc7f138b1737d8a09c5bf425b11675e1fa148` |

The checksum identifies the exact APK inspected in this documentation. Recalculate it whenever the APK is replaced.

---

## 10. Credits

**GST Notice Defender**  
Professional concept / attribution: **CA Amar Nath Singla**

For issues, corrections, legal-content updates or feature requests, please use the GitHub repository's Issues section.
