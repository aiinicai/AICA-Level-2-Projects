# Gyan Gurucull: AI-Automated Coaching, Payments and Assessment Platform

**Group Project / Capstone, AICA Level 2 Certificate Course (ICAI)**

Submitted by: [Participant name], CA Membership No. [XXXXXX]
Repository: [paste your GitHub repository link here]
Live application: https://testmcqs.gyangurucull.in

## Declaration
We, the undersigned participant(s) of the AICA Level 2 Certificate Course, declare that the project submitted by us is our original work. We acknowledge that upon submission the project shall become the property of The Institute of Chartered Accountants of India (ICAI), and we consent to ICAI and AI in ICAI publishing it, in whole or in part, on their website or any other platform for knowledge sharing and reference.

## Project summary
Gyan Gurucull is a taxation coaching platform (CA Inter, CS Executive, CMA Inter) with doubt-session booking, chapter-wise MCQ practice, free subscriptions and an admin dashboard. Its core idea is a fully automatic UPI payment confirmation: the bank's credit-alert email is read by an automation, matched to the booking or purchase, and the customer is served without any human step.

## Introduction
Small professional practices and coaching centres collect payments by UPI QR code but have no gateway integration, so every payment must be checked by hand in the bank app. This project shows how AI-assisted design and workflow automation remove that manual work while keeping a clear audit trail.

## Problem statement
- Booking and course payments were verified manually, delaying confirmations.
- GST invoices, Google Meet links and confirmation emails were prepared by hand, with risk of errors and duplicate invoice numbers.
- Students received only a score from MCQ tests, with no analysis of weak chapters.
- Access to paid content could not be time-limited or re-sold automatically.

## Objectives
1. Study the limits of manual payment verification for UPI QR collections.
2. Design an automated verify-and-approve flow using the bank credit-alert email.
3. Generate compliant GST tax invoices (CGST+SGST or IGST) with consecutive numbering automatically.
4. Provide paid, time-limited (15 days) MCQ access with unlimited attempts.
5. Give every student and the owner a weak-area analysis after each attempt.
6. Deliver the same experience on web, Android/iOS and Windows.

## Technology used
- Frontend and server routes: TypeScript, React, TanStack Start, Tailwind CSS (built with Lovable).
- Database and authentication: Supabase (PostgreSQL, row-level security).
- Automation: n8n workflows (webhooks, schedule triggers, Gmail, Google Calendar/Meet, data tables, PDF generation).
- Mobile and desktop: Capacitor (Android, iOS), Electron (Windows EXE), GitHub Actions for builds.
- AI tools used in building: Claude (workflow design, code, testing support) and Lovable (application generation). Used for design and coding assistance; the weak-area analysis itself is rule-based (below 60 percent) so results are explainable.

## Methodology
1. Identified the manual steps in booking, payment and test feedback.
2. Mapped the payment problem: UPI QR payments are invisible to the website, but the bank emails a credit alert.
3. Built a reader that parses amount and 12-digit UPI reference from the HDFC alert (checking sender and DKIM/DMARC authentication).
4. Built a matcher that pairs reference and amount with pending bookings/purchases, then approves automatically.
5. Automated invoice generation with a reserve-first numbering scheme to prevent duplicates, and Meet link creation.
6. Added MCQ purchase, 15-day access control enforced on the server, shuffled unlimited attempts and result analysis emails.
7. Protected every webhook with a shared secret header, added a failure-alert workflow and retries on email steps.
8. Tested end to end with real UPI payments; packaged Android/iOS/Windows apps.

## Architecture
See README.md and docs/AUTOMATION.md. Flow: student pays by UPI QR, enters the UPI reference; website saves a pending record and notifies n8n; the bank alert arrives in Gmail; n8n matches it; the website is told to approve/unlock; emails (confirmation, invoice, Meet link, result review) go out automatically.

## Results and outcomes
- Doubt-session payments confirmed and invoiced automatically (about one to five minutes after the bank alert, depending on the check interval).
- Paid MCQ unlock for 15 days per course with automatic result emails and weak-area analysis after every attempt.
- Owner receives a copy of every confirmation and an alert if a payment cannot be matched or a workflow fails.

## Limitations and risk controls
- Confirmation depends on the bank alert email reaching the owner's Gmail; unmatched payments are escalated to the owner after 15 minutes for manual action.
- The mobile and desktop apps are wrappers around the live site and need internet access.
- Secrets (webhook key, database keys) are not stored in the repository.

## Conclusion
The project shows that a small practice can remove its manual payment-verification and document-preparation work using AI-assisted development and workflow automation, while keeping human oversight for exceptions.

## Screenshots to add before submission
Add images under docs/screenshots/ and reference them here: booking page, payment screen, n8n workflow canvases, confirmation and invoice emails, MCQ result email, admin dashboard.
