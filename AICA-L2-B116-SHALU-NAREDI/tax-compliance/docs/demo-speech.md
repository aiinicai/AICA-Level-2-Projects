# Demo speech

**Estimated delivery:** about 9 minutes at a steady speaking pace, including
screen transitions. Bracketed notes are cues for the presenter, not spoken
text.

## Opening and problem

Good morning, and thank you for joining me. Today I’ll demonstrate the Tax and
Statutory Compliance application. It is designed to help finance teams and
chartered-accountancy practices bring several recurring compliance review
activities into one workspace.

The problem it addresses is familiar to many teams: information arrives in
different spreadsheets and documents, people have to compare those files,
identify exceptions, follow up with clients or vendors, and keep track of
what has been reviewed. When that work is spread across separate files and
manual checklists, it can be difficult to see what is outstanding or where a
particular analysis stands.

This application helps organize those steps. It accepts selected source files,
runs rule-based analysis, presents results and exceptions, and keeps track of
longer-running work. It is a decision-support tool, not a substitute for a
qualified professional. It does not file tax returns or send GST replies.

## Technologies used

I’ll explain what is behind the screens without getting into code. The website
uses Next.js and TypeScript. It sends requests to a Python API—the service
desk that checks a user’s organization and client access, then starts work.

PostgreSQL stores user, client, job, result, and selected audit records; MinIO
stores uploaded file contents. Redis queues longer tasks for Celery workers,
which process files and save progress and results. Docker Compose starts the
local demo services together. Optional OIDC sign-in, limited LLM wording
assistance, and SMTP reminders require separate configuration and are disabled
unless explicitly enabled.

## Walkthrough of the application

[Show the dashboard.]

After signing in, the dashboard summarizes MSME exposure lines, GST drafts
ready for review, recent TDS exceptions, and jobs still in progress. It gives
the reviewer one place to see what may need attention.

Every result shown here is a prompt for review, not a conclusion that a
filing or payment is correct. The application displays that reminder on the
relevant screens as well.

[Open Clients.]

Work is organized by client or entity. I’ll use a seeded demonstration client
so its fictional vendor records match the sample file. In normal use, users
should see only records their organization is allowed to access.

[Open the MSME tracker.]

First is the MSME Section 43B(h) workflow. I’ll upload the synthetic
`fixtures/demo/acme-industries/aged_payables.csv`, which contains fictional vendors and invoices.
A Udyam certificate PDF can also be added where available.

I’ll start the analysis. The page shows progress while the job runs. When it
finishes, we can review vendor counts, overdue exposure lines, and an
indicative disallowance estimate, then download an Excel workbook.

In the seeded demonstration, this sample has produced seven exposure lines
from eighteen payable rows. That is an example of how the tool helps focus
attention; it is not a legal determination. The page can also prepare a
vendor reminder draft. Where the user’s role and configuration permit, a
manager can approve it and send it through configured SMTP. I will not send
an email during this demonstration.

[Open GST Matters.]

Next is the GST notice workflow. We create a client matter, enter the notice
reference and tax period if known, and upload a notice PDF. The application
extracts available text and uses its current classification and retrieval
logic to help identify allegations and relevant material. Then we can request
a reply draft.

The result is a draft for a qualified reviewer to check against the original
notice and supporting records. The reviewer can lock a draft after review.
This feature does not submit a response to the tax authority, and its
suggestions should not be treated as legal advice.

[Open TDS / AIS Reconciliation.]

The third workflow compares a books ledger with Form 26AS. Both are required;
AIS and TIS are optional. We upload the files and start reconciliation. The
application reports a summary and detected exceptions, with a workbook
available for follow-up.

It is important to be clear about the current scope: the TIS file is counted
in the summary, but it is not yet fully reconciled into exceptions. The
results also depend on the supplied data and configured rules.

[Return to Settings or the navigation.]

Across workflows, the recent jobs list shows whether work is processing,
complete, or failed, and helps us return to its results.

## Security features and boundaries

The application requires sign-in. It supports email and password, and can
offer OIDC single sign-on when an identity provider is configured. SSO uses
standard protections such as state, nonce, and PKCE, and accepts only active
users who already have an account and a matching verified email. It does not
automatically create users or infer an organization from an email domain.

The API applies organization and client access checks to supported operations.
Some actions also require particular roles—for example, reminder approval and
sending are restricted. Uploaded files are stored separately from database
records, and selected actions are recorded as audit events.

There are limits to what I’m claiming here. Role checks and audit coverage are
not yet complete for every possible operation, and the configured retention
period does not currently run an automatic deletion process. Production
configuration checks require secure database, Redis, and object-storage
connections and reject known demo credentials. External LLM and email use
require explicit opt-in. The local Docker demonstration uses development
settings and demo accounts, so it must not be used with real client tax data.

## Scope for enhancements and closing

There is a clear path for improving the application. We can expand document
processing with OCR and stronger certificate validation; have tax
professionals validate and approve the analysis rules; and complete TIS
reconciliation. We can also add more comprehensive role controls and audit
coverage, automated retention and deletion workflows, and defined backup and
recovery procedures.

On the operations side, safe retry and recovery for background jobs, clearer
production monitoring, and organization-specific identity-provider setup
would make the service more resilient. Each of these changes should be tested
with representative data and reviewed by the people responsible for tax
policy, security, and operations.

To summarize: the application brings client records, document uploads,
selected compliance analyses, draft follow-ups, and job tracking into one
workspace. Its purpose is to make review work more organized and visible,
while keeping the final decision with the qualified professional.

Thank you. I’m happy to take questions.
