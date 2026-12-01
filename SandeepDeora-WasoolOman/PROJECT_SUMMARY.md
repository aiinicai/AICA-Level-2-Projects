# Project Summary - Wasool Oman

Participant: Sandeep Deora
Course: AICA Level 2 Certificate Course - Module C (Capstone Project)
Tool used: Google AI Studio (Build mode, Gemini)
Live app: https://wasool-oman.ai.studio

## 1. Problem Statement
Small and medium businesses in Oman lose time and cash chasing late customer payments. Invoices are tracked in spreadsheets, reminders are sent manually on WhatsApp, promises to pay are forgotten, and there is no single view of who owes what in Omani Rial (OMR, three decimal places).

## 2. Solution
Wasool Oman is a subscription-based, multi-tenant, bilingual (English / Arabic with RTL layout) accounts receivable and payment collection workspace for Omani businesses. It combines invoice and customer management, consent-checked WhatsApp reminders, promise-to-pay tracking, payment reconciliation, a customer self-service portal and a grounded Gemini AI assistant.

## 3. Target Users
- Business owners and administrators
- Accountants (payments, credit notes, reconciliation, CSV import)
- Collectors (follow-ups, promises, reminders)
- Read-only viewers
- End customers (self-service portal)

## 4. Key Features
- Oman localisation: English / Arabic switch with automatic RTL, OMR 3-decimal formatting using integer baisa (1 OMR = 1000 baisa), +968 phone normalisation, Asia/Muscat time zone, business hours, quiet hours, Friday/Saturday weekends and public holidays.
- Multi-tenant authentication with role-based access control (owner, admin, accountant, collector, viewer), onboarding wizard, team invitations and Starter / Growth / Business subscription plans with usage limits.
- Dashboard and reports: outstanding, overdue, collected and due-soon KPIs, overdue ageing (1-30, 31-60, 61-90, 90+ days), collector performance, promise tracking, weekly collection trend, 14-day forecast scenarios and CSV / PDF exports.
- Customers and invoices: customer directory, WhatsApp consent governance, manual invoice entry, CSV import wizard (template, column mapping, validation, duplicate detection), credit notes, approval queue for write-offs and discounts, attachments, PDF customer statements and receipts.
- WhatsApp reminders: bilingual templates, pre-send eligibility screen that blocks paid, disputed, paused, opted-out, quiet-hour and frequency-capped accounts, duplicate-send protection and a background scheduler. Runs in clearly labelled Simulation Mode when no live credentials are configured.
- Follow-ups, payments and disputes: shared customer timeline, daily task list, promise calendar, payment allocation, bank statement CSV matching, reversals, and disputes that automatically pause reminders.
- Customer self-service portal: expiring, revocable links for receipt upload, dispute submission, promise proposal, callback request and WhatsApp opt-out.
- Grounded Gemini AI assistant: server-side Gemini calls limited to the signed-in business records for Q&A with invoice citations, polite English / Arabic reminder drafting, pre-call customer briefs and classification of customer replies (staff confirmation required).

## 5. Architecture and Technology
- Frontend: React + TypeScript + Vite (src/)
- Backend: Express + TypeScript (server.ts, server/) with Node built-in SQLite stored in data/
- Strict tenant isolation using a business_id on every record
- Service adapters for WhatsApp, payment gateway billing and accounting exports, so live providers can be plugged in later
- AI: @google/genai called only from the server; the API key is never exposed to the browser

## 6. How the Project Was Built
The application was generated and refined in Google AI Studio using Gemini. The first build produced the full application (34 files edited, dependencies installed and a successful build). Follow-up prompts then refined sign-in behaviour (sign in with a username or work email, password show/hide toggle) and verified the login, session, dashboard and settings endpoints against the running server. The full list of prompts is in the prompts folder.

## 7. Outcome
A working, published web application with demo workspaces for two separate businesses, demo accounts for every role, and a public customer portal preview, all available from the sign-in screen of the live app.

## 8. Limitations and Next Steps
- WhatsApp messaging and subscription billing run in Simulation / Demo Mode until live credentials are connected.
- Password recovery and team invitation emails are token-simulated until an SMTP provider is connected.
- Before commercial launch: connect an authorised Omani payment gateway, complete Meta WhatsApp Business verification and template approval, and obtain legal review under Oman's Personal Data Protection Law and an Oman-qualified accountant's review of VAT and invoice formats.

## 9. Files in This Folder
- README.md - overview and run instructions
- PROJECT_SUMMARY.md - this document
- prompts/ - prompts used with Google AI Studio
- examples/ - usage walkthroughs
- Source code and executable files - project source exported from Google AI Studio
