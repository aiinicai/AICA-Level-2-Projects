# Travel Doc | Travel CRM & Accounts
**AICA Level 2 Capstone Project — Batch 96 — CA Prateek Tayal**

Travel Doc is a prototype travel agency CRM and accounting application developed using Google AI Studio. It brings the enquiry-to-booking and finance workflow into one dashboard.

## Features
- Customer and vendor master records, enquiries, follow-up tracking and quotation preparation
- Booking management, itinerary building, pictorial itineraries and tour calendar
- Customer invoices, receipts and PDF generation
- Vendor bill inbox, approval workflow, payment queue and payment history
- Double-entry accounting views, illustrative GST JSON export, and audit logs
- Customer feedback and employee KRA dashboard

## Run locally
Prerequisites: Node.js and npm.

```bash
npm install
npm run dev
```

Open the URL printed by Vite (normally http://localhost:3000). For a production bundle, use `npm run build`; to preview it, use `npm run preview`.

## Technology
React, TypeScript, Vite, Tailwind CSS, Lucide React, jsPDF, and browser localStorage.

## Public submission and limitations
This public submission is a demonstration copy. Customer, vendor, employee, company, GST, banking and transaction identifiers have been replaced with illustrative placeholders. Monetary amounts and dates are retained as example workflow data; they are not statements about the named author or any business. The original business logo and GST registration certificate image, AI Studio project link and unused Firebase configuration have been removed. No live API secrets are included.

Data is stored in the current browser's localStorage; role selection is a demonstration of workflow roles, not secure production authentication. The prototype is not a filing-ready GST tool, audited accounting system, payment integration, or production-ready multi-user service. Configure and validate applicable tax rules, access controls, data protection and accounting controls before real-world use. Do not upload real customer records or credentials to GitHub.
