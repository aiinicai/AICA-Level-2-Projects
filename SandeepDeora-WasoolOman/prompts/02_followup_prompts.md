# Follow-up Prompts Used in Google AI Studio

The full original build prompt is in 01_original_build_prompt.txt. After the first build, the following prompts were used to refine the application. Login credentials mentioned in these prompts have been left out of this public copy.

## Prompt 2 - Admin sign-in
Prompt (as written):
create a admin user id and password

Outcome: Gemini added an administrator account to the database start-up routine and changed the sign-in so a user can sign in with either a username or a work email. The build and type checks passed.

## Prompt 3 - Check the credentials
Prompt (as written):
check again and provide correct workable password

Outcome: Gemini re-checked the database and the live login endpoint, added a show/hide password toggle to the sign-in form, and added automatic trimming and no auto-capitalisation on the username / email field.

## Prompt 4 - Full-access admin account
Prompt (summary): The sign-in still reported the username or password as incorrect. A specific username and password with full access were requested (the credentials are omitted here).

Outcome: Gemini provisioned the requested full-access owner account in the database on start-up, kept its password hash in sync, updated the sign-in form and login endpoint to accept a username or work email, and verified the login, session, dashboard and settings endpoints against the running server.

## Manual edit
The app description in metadata.json was edited by hand in AI Studio.

## Prompting approach
- One detailed specification prompt covering users, localisation, subscriptions, dashboard, customers and invoices, WhatsApp reminders, follow-ups, the AI assistant, payments, disputes, reports, user experience, security, implementation approach, delivery phases and validation.
- Short follow-up prompts to fix a specific problem, followed by verification of the result.
