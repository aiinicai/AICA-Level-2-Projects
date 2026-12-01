# Wasool Oman

AICA Level 2 Capstone Project - Sandeep Deora

## Overview
Wasool Oman is a multi-tenant, bilingual (English / Arabic with RTL support), AI-powered accounts receivable and payment collection web application for small businesses in Oman. It was built in Google AI Studio (Build mode) as the Module C Capstone Project of the AICA Level 2 Certificate Course.

## Key Features
- Oman localisation: English/Arabic switch with automatic RTL layout, OMR 3-decimal formatting (integer baisa arithmetic), +968 phone normalisation, Asia/Muscat time zone, configurable business hours, quiet hours and weekends.
- Multi-tenant authentication and role-based access control (owner, admin, accountant, collector, viewer), business onboarding wizard, team invitations, subscription plans (Starter / Growth / Business) with usage limits.
- Dashboard and reports: outstanding, overdue and collected KPIs, overdue ageing buckets, collector performance, promise tracking, collection trends and forecasts, CSV/PDF exports.
- Customers, invoices and CSV import wizard, credit notes, approval queue for write-offs/discounts, attachments, PDF customer statements and receipts.
- WhatsApp reminders with bilingual templates, eligibility checks, duplicate-send protection and a background scheduler (Simulation Mode when live credentials are absent).
- Follow-ups, payments, payment allocation, bank statement matching, disputes and an expiring customer self-service portal.
- Grounded Gemini AI assistant (server-side @google/genai): Q&A with invoice citations, EN/AR reminder drafting, pre-call customer briefs and reply classification.

## Tech Stack
- Frontend: React + TypeScript + Vite
- Backend: Express + TypeScript (server.ts) with Node built-in SQLite
- AI: Google Gemini API via @google/genai (server side)

## Project Structure
- src/ - React frontend (components, utils, api, i18n, types)
- server/ - backend routes and service adapters
- data/ - SQLite database location
- server.ts - Express server entry point
- package.json, tsconfig.json, vite.config.ts - build configuration
- .env.example - environment variable template

## How to Run
1. Install dependencies: npm install
2. Copy .env.example to .env and set GEMINI_API_KEY
3. Start the app: npm run dev (runs on port 3000), or npm run build followed by npm start
4. Open http://localhost:3000 and use the Demo Sandbox Accounts panel on the sign-in screen.

## Project Deliverables (Module C)
- Project Summary Document
- Prompt file(s)
- Example file(s)
- Executable / source files (this folder)
- Supporting documents and data
- Project video (link submitted through the Google Form)

## Author
Sandeep Deora - AICA Level 2 Certificate Course
