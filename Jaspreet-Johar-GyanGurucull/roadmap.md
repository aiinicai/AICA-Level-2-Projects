# Build roadmap

- [x] Set up Lovable Cloud, authentication, database schema, roles, and private storage.
- [x] Build the branded responsive shell, home page, carousel, and editable contact configuration.
- [x] Build doubt-session booking with slot locking, UPI payment, and notifications.
- [x] Build subscriptions and duplicate handling.
- [x] Build chapter-wise MCQs, paid access, quiz timer, palette, and results.
- [x] Build the admin dashboard, booking approvals, exports, updates, and Google Calendar connection.
- [x] Add focused rule tests and run non-browser verification only; the user will do all user testing.
- [ ] Owner configuration needed: replace the placeholder WhatsApp number in the shared site configuration with the real number.

## Booking State and n8n approvals

- [x] Add required Indian State/UT selection, save it, and include it in owner booking notifications.
- [x] Replace approval Calendar/email work with an authenticated server-only n8n webhook and visible failure/retry handling; preserve rejection.
- [x] Add focused non-browser rule checks; leave all user testing to the owner.
- [x] Configure the shared N8N_WEBHOOK_KEY secret.

## Rejection popup and n8n

- [x] Add optional reason with Confirm and Cancel, and a red notification-failure message.
- [x] Reject pending bookings before the private n8n call; remove local rejection email delivery.
- [x] Run focused non-browser checks and request publishing of the update.

## Booked-slot availability

- [x] Refresh occupied slots automatically, disable overlapping selections, and recheck availability before booking.
- [x] Run focused non-browser rule checks and confirm the existing database locking protection.

## Required payment reference

- [x] Remove the Pay with UPI app button and require a nonblank payment reference before Done activates.
- [x] Enforce the payment-reference requirement in the booking database function; submissions remain pending for admin approval.

## New-booking n8n alerts

- [x] Send one server-only n8n alert with the complete Pending booking payload and shared-key header.
- [x] Remove owner booking email delivery and keep webhook failures silent and non-blocking for clients.
- [x] Run focused non-browser checks, save the changes, and request publishing of the update.

## Subscriber updates through n8n

- [x] Replace local subscriber emails with an admin-authorized n8n call containing all subscribers and a two-hour attachment link.
- [x] Show green acceptance and red failure messages, run focused non-browser checks, and request publishing of the update.
- [x] Return and log n8n HTTP status and response text without exposing the shared secret; run nine focused checks and request publishing of the error-detail update.

## Twelve-digit UPI reference and n8n approval callback

- [x] Require exactly 12 digits in the booking form and booking database function.
- [x] Preserve the complete server-only Pending booking alert and non-blocking failure behavior.
- [x] Add the shared-key-protected POST mark-booking-approved endpoint, with no email delivery.
- [x] Run focused non-browser checks, save the changes, and request publishing of the update.

## Confirmed 15-day MCQ access

- [x] Extend purchases safely and add private attempt history and result delivery tracking.
- [x] Add pending payment, duplicate-reference protection, server access checks, and secure n8n grant endpoint.
- [x] Add repeat attempts, option shuffling, elapsed time, and non-blocking n8n result emails.
- [x] Update MCQ payment/result screens and only the admin MCQ Purchases tab.
- [x] Run focused non-browser checks, save changes, and report exact endpoint and webhook URLs.
