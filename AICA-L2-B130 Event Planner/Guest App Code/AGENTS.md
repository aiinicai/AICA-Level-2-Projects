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
  which are enabled; `get_connector_setup_url` only returns the dashboard link. When a
  connector is enabled, calls go through the connector gateway and need
  `LOVABLE_API_KEY`. When Lovable does not provide one, users can bring their
  own key and store it in Secrets.
- **Secrets.** Lovable manages them. Do not put secret values in the repo.
<!-- LOVABLE:END -->

## Linting

The `lint` script runs Oxlint with the rules in `oxlint.config.ts`.
Run it after changing code and fix each finding in the code: do not disable a
rule, add an ignore or add a cast. Fix type errors first.

Common findings:

- Unhandled promise: `await` it, return it or give it a `.catch()`. Use `void`
  only when a failure needs no handling.
- `as` cast: check the value instead.
- `sort()` or `reverse()`: use `toSorted()` or `toReversed()`.
- Impure render: read the clock, random values and refs in an effect or a
  handler.
- Component defined inside a component: move it to module level.
- File over 600 lines: move a component, hook or helper into its own file.

## Wedding app architecture

- Guest pages share `GuestProvider`/`GuestShell` at the root; keep the provider mounted on bare pages too to avoid a context gap during redirects.
- Guest data goes only through `guest.functions.ts`; verify the random device pass before every read or write. Guest sessions have no Data API policies deliberately.
- `guest.server.ts` returns an explicit safe bundle, excludes wedding codes and other devices' WhatsApp numbers, and includes transport messages only for a device with a signup.
- Organiser routes live under `_authenticated/organiser`; database RLS and security-definer role checks enforce permissions even when UI guards are bypassed.
- Keep app-owned roles in `user_roles`, never in profiles or editable metadata. The first confirmed account claims admin; an allowlisted confirmed email claims organiser.
- Store all content in Cloud tables. Local storage holds only device pass, picked name, appearance, read marker and last guest bundle for offline display, not organiser content.
- Theme tokens live in `src/styles.css` (Tailwind v4); every colour has tokens for all four `data-theme` values. Do not add a v3 Tailwind config or duplicate stylesheet.
- PWA is manifest/icons only; do not add an app-shell service worker. The one exception is `public/sw.js`, a push-only worker for phone alerts: it has no fetch handler and caches nothing. Cached data is for a loaded app, not a guarantee of a fresh offline launch.
- Phone alerts: guests opt in on Home/More (`PushOptIn`); device addresses live in `push_subscriptions` (RLS on, no policies, service role only). Organisers send from the Announcements form via `sendPushBatch` in batches of 25. The private key is the `VAPID_PRIVATE_KEY` secret; the public key is in `src/lib/push-config.ts`. Only addresses on real push-service hosts are accepted (`push-url.ts`).
- Room file parsing and preview live in `room-file.ts`; replacement uses the atomic `replace_guests` RPC, with omitted room positions preserving saved pins.
- Keep nights, room changes, search, calendar and CSV rules in the pure helpers and their tests, so both guest and organiser views use the same rules.
