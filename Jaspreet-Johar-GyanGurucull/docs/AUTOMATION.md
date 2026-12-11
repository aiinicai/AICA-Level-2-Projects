# n8n automation (backend workflows)

All workflows run on n8n Cloud. Webhooks are protected with a header key (`X-GG-Key`), the same
secret stored in the website backend as `N8N_WEBHOOK_KEY`. The secret is never stored in this repository.

| Workflow | Trigger | What it does |
|---|---|---|
| New Booking Alert to Owner | Webhook | Saves a pending doubt-session booking, emails the owner |
| Bank Credit Alert Reader | Gmail (HDFC credit alerts) | Reads amount and 12-digit UPI reference from the alert email, saves it |
| Payment Matcher and Auto Approval | Every minute | Matches pending bookings to bank credits (UPI ref + amount), approves automatically |
| Approval Emails, GST Invoice and Meet Link | Webhook | Creates Google Meet, builds GST invoice PDF (CGST+SGST/IGST), emails client and owner |
| Rejection Email with Refund Assurance | Webhook | Tells the client the booking was not approved |
| MCQ Purchase Intake | Webhook | Saves a pending Rs 499 course purchase, emails the owner |
| MCQ Payment Matcher and Unlock | Every minute | Matches purchases to bank credits, unlocks the course for 15 days via the website endpoint, emails student and owner |
| MCQ Test Result Emails | Webhook | Computes chapter/subject weak areas (below 60 percent), emails full review to student and owner |
| Send Update to Subscribers | Webhook | Sends update emails with optional attachment in BCC batches |
| Failure Alert to Owner | Error trigger | Emails the owner when any workflow fails |

Payment flow: student pays by UPI QR, enters the UPI reference, the bank credit email is matched
automatically, then access/approval happens with no human step.
