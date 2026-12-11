<!-- LOVABLE:BEGIN -->
> [!IMPORTANT]
> This project is connected to [Lovable](https://lovable.dev). Avoid rewriting
> published git history — force pushing, or rebasing/amending/squashing commits
> that are already pushed — as it rewrites history on Lovable's side and the
> user will likely lose their project history.
>
> Commits you push to the connected branch sync back to Lovable and show up in
> the editor, so keep the branch in a working state.

## What Lovable manages

Rules outside this block are the project's own. Change the pieces below in
Lovable, not by hand. With the [Lovable MCP](https://mcp.lovable.dev)
connected, `send_message` asks Lovable to do it; otherwise ask the user to
use the editor.

- **Database.** Do not add or edit `supabase/migrations/` or `drizzle/`.
  Ask Lovable to change the schema.
- **Generated files.** Do not edit a file whose header says it is automatically
  generated.
- **AI gateway.** Keep model calls on Lovable's gateway, and keep
  `LOVABLE_API_KEY` out of browser code.
- **Connectors.** Lovable provides native connectors. `list_connectors` shows
  which are enabled; `add_connector` only returns the dashboard link. When a
  connector is enabled, calls go through the connector gateway and need
  `LOVABLE_API_KEY`. When Lovable does not provide one, users can bring their
  own key and store it in Secrets.
- **Secrets.** Lovable manages them. Do not put secret values in the repo.
<!-- LOVABLE:END -->

## Application architecture

- Use TanStack Start server functions for private application logic and server routes for external OAuth and n8n callbacks; the hosted runtime is not a full Node server.
- Keep admin authorization and paid-MCQ checks on the server; client route guards and hidden buttons are presentation only.
- Return MCQ questions without answers until an attempt is submitted, and persist attempt ownership to prevent cross-account result access.
- Store uploaded media as Lovable CDN `.asset.json` pointers rather than committing binary copies.
- Keep booking prices, slot rules, UPI details and social links in small shared configuration or utility modules so business-rule changes stay consistent.
- Keep Indian State/UT options in a shared booking module and validate them in the booking RPC; new bookings require a real selection while historical records may remain blank.
- Approval server functions authorize the admin, persist approved status, then call the shared-key n8n webhook; track delivery for retries and never create approval emails or Calendar events locally.
- Rejection server functions authorize the admin and atomically reject only pending bookings before calling n8n; notification failure never rolls back status, and rejection emails are never sent locally.
- Refresh public booking availability every five seconds and before submission, disable unavailable slots and fail closed on read errors; the database's atomic overlap check remains authoritative for concurrent reservations.
- Require exactly 12 digits for the booking UPI Reference before enabling Done; once enabled, keep it clickable except while saving and show an inline reason for any other missing or invalid step.
- Send subscriber updates only through an admin-authorized n8n server call, paginate all recipients, and sign private attachments for two hours so n8n can retrieve them without local email delivery.
- Return subscriber webhook failures as typed results so production error sanitization cannot hide HTTP details; redact echoed shared credentials before showing or logging external responses.

- Keep MCQ purchases server-written and pending until a shared-key callback or authorized admin activation grants timed access; enforce expiry on every paid question fetch.
- Snapshot shuffled MCQ questions privately, save submissions and sequential attempt numbers atomically, and authorize result notifications by account ownership or an unguessable guest token so result emails cannot expose another attempt.
- Start MCQ result notification RPCs after saving a result without awaiting them in the UI; the server awaits n8n and logs failures without blocking results or using local email delivery.
