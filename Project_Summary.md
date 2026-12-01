# Project summary: Artha Saathi

Name: Artha Saathi (अर्थ साथी), "money companion".

Problem. Most people in India handle money on a phone but have no simple tool that works without data, speaks their language and warns them about fraud. The RBI's Financial Inclusion Index rose to 67.0 from 64.2 the year before (RBI press release 2025-2026/759), which means accounts are common and the harder gap is everyday money management. The NSS Comprehensive Modular Survey on Telecom shows 16.7% of rural and 8.4% of urban households with no internet access (reported by CEDA, Ashoka University), so an app that needs a connection leaves those users out. Cyber-fraud is the other side: the I4C figures reported for 2025 put losses at Rs 19,812.96 crore across about 21.77 lakh complaints in one report, and Rs 22,495 crore across 24 lakh complaints in a Rajya Sabha reply from the Ministry of Home Affairs. The two figures cover different cuts of the data, so both are quoted.

Solution. One app, three delivery forms (single HTML file, installable web app, Android app) built from the same code. It records spending in plain language ("paid 450 for groceries yesterday", or the same in any of eight languages including native digits), sorts it into categories and learns from corrections, tracks budgets, forecasts month-end spend, scores money health out of 100, runs five calculators, and checks pasted messages for scam signs with the reasons shown in the user's language. Sign-in and sync through Supabase are optional.

AI used inside the app, all on the device: a Naive Bayes categoriser that retrains from the user's corrections, a multilingual entry parser, weighted-rule scam detection with readable reasons, a run-rate forecast and a rule-based money-health score. AI used to build it: Claude for specification, code, tests and documents.

Result. 6,116 automated checks pass, including an independent recheck of every calculator by month-by-month simulation, a row-level-security test of the Supabase schema on a real PostgreSQL 16, and a headless-Chrome test that runs the app offline in all eight languages.

Live tests by the author, 1 December 2026:
- Live Supabase project: sign-up and sign-in, rows in the table, a second browser, offline sync, a second user blocked from the first user's rows, backup, then cloud delete and restore. Email confirmation was switched off for the demo.
- Android: a 4 MB debug APK installed on two phones, a Samsung Galaxy S24 Ultra and a OnePlus 13, both on Android 17 with 12 GB RAM. Offline start, eight languages, entries, EMI, Scam Shield, sync between the phones, export and restore all passed, with no crash.
- Scam Shield on four real scam messages, labelled by a second person: three flagged, one missed, no false alarms reported. The miss was a link asking for card data; "card data" and "card information" are not in the card rule's word list. Four messages are too few for an accuracy figure (95% range for 3 of 4: 30% to 95%), and the gap is open.

Not done: a signed release build, older and low-memory phones, native-speaker review of six languages, a PIN lock and local encryption. See `6_Supporting/Limits_and_disclosures.md`.
