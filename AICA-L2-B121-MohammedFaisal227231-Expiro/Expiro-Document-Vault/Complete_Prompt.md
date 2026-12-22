> Act as a Professional Program developer.
> Build a free, installable **PWA** called **Expiro** — a document & compliance
> vault for a family *or* a company department.
>
> **Documents:** store records (passport, QID, visa, licence, trade licence, CR,
> tax card, insurance, contracts) with holder, number, issue & expiry dates and
> file attachments. Organise them in a **nested folder tree** (like Dropbox).
> Show status tiles (Expired / ≤30 days / ≤90 days / Valid) that filter the list.
> Add **search**, **renewal that keeps old copies as history**, editable
> **document types**, and multiple file attachments per document.
>
> **People & access:** members sign in with **email + password verified on the
> server**; passwords are hashed server-side so sharing the link is safe.
> **Admins edit everything; Members are read-only** except their own chat
> messages and their own reminders. Enforce this both in the UI and on the server.
>
> **Collaboration:** reminders/tasks assigned to members with due dates, repeat
> options and completion; one-to-one and group **chat** between members.
>
> **Automation & trust:** a **daily email reminder** before expiry (with catch-up,
> no repeats), **auto-backup** to Drive (weekly/monthly), and an **audit log**
> (who changed what).
>
> **Branding:** a styled sign-in page with an editable organisation/family name
> and a photo collage the admin can upload.
>
> **Stack (free):** Google **Apps Script** as the backend API, Google **Sheets**
> as the database, Google **Drive** for files, **Firebase Hosting** to publish.
> Deliver the PWA as one self-contained HTML file and the backend as one
> Apps Script file, with clear deploy steps.

---

Example follow-up prompts (iteration)

- "Add a folder tree like OneDrive/Dropbox with breadcrumbs and move/drag."
- "The baked-in token means anyone with the link can read the data — replace it
  with proper server-side login so the link is safe to share."
- "My wife (a Member) can still change 'Visible to' — make Members fully
  read-only, enforced on the server too."
- "Deleting a document leaves the file in Drive — add a delete-file action."
- "Reminder emails can repeat or be missed — make them catch up without repeating."
- "Redesign the sign-in page to match this mockup, with a logo, editable family
  name and a photo collage."
