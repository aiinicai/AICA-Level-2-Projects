import { useQuery } from "@tanstack/react-query";
import { getRouteApi } from "@tanstack/react-router";
import { useState } from "react";

import { Field } from "@/components/app/ui";
import { ConfirmButton } from "@/components/organiser/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { supabase } from "@/integrations/supabase/client";
import { must, useSave } from "@/lib/organiser";

const organiserRoute = getRouteApi("/_authenticated/organiser");

/** Who can sign in as an organiser. Only the admin can invite or remove the helper. */
export function OrganisersCard() {
  const { role, userEmail } = organiserRoute.useRouteContext();
  const isAdmin = role === "admin";
  const [email, setEmail] = useState("");
  const [asHost, setAsHost] = useState(false);
  const data = useQuery({
    queryKey: ["org", "organisers"],
    queryFn: async () => {
      const [roles, allowlist] = await Promise.all([
        supabase.from("user_roles").select("*").order("created_at"),
        supabase.from("organiser_allowlist").select("*").order("created_at"),
      ]);
      return { roles: must(roles), allowlist: must(allowlist) };
    },
  });

  const invite = useSave(async (value: string) => {
    must(
      await supabase
        .from("organiser_allowlist")
        .insert({ email: value.trim().toLowerCase(), role: asHost ? "host" : "organiser" }),
    );
    setEmail("");
  }, "Email added. They get their access when they create an account and sign in.");
  const uninvite = useSave(
    async (value: string) => must(await supabase.from("organiser_allowlist").delete().eq("email", value)),
    "Email removed.",
  );
  const removeHelper = useSave(async (target: { id: string; email: string }) => {
    must(await supabase.from("organiser_allowlist").delete().eq("email", target.email));
    must(await supabase.from("user_roles").delete().eq("id", target.id));
  }, "Organiser removed.");

  const roles = data.data?.roles ?? [];
  const joined = new Set(roles.map((r) => r.email));
  const waiting = (data.data?.allowlist ?? []).filter((a) => !joined.has(a.email));

  return (
    <section className="panel space-y-4 p-5">
      <div>
        <h2 className="text-2xl font-semibold">Organisers</h2>
        <p className="text-muted-foreground">You are signed in as {userEmail}. Organisers have the same rights; only the admin manages this list.</p>
      </div>
      <ul className="divide-y divide-border">
        {roles.map((r) => (
          <li key={r.id} className="grid min-h-14 grid-cols-[minmax(0,1fr)_auto] items-center gap-3 py-2">
            <span className="min-w-0">
              <span className="block truncate font-semibold">{r.email}</span>
              <span className="block text-sm text-muted-foreground">{r.role === "admin" ? "Admin" : r.role === "host" ? "Host (updates, songbook, messages; accounts read-only)" : "Organiser"}</span>
            </span>
            {isAdmin && r.role !== "admin" ? (
              <ConfirmButton
                label={`Remove ${r.email}`}
                title="Remove this organiser?"
                description={`${r.email} will lose access to the organiser area.`}
                confirmLabel="Remove"
                onConfirm={() => removeHelper.mutate({ id: r.id, email: r.email })}
              />
            ) : null}
          </li>
        ))}
        {waiting.map((a) => (
          <li key={a.email} className="grid min-h-14 grid-cols-[minmax(0,1fr)_auto] items-center gap-3 py-2">
            <span className="min-w-0">
              <span className="block truncate font-semibold">{a.email}</span>
              <span className="block text-sm text-muted-foreground">
                {a.role === "host" ? "Host" : "Organiser"}, invited, has not signed in yet
              </span>
            </span>
            {isAdmin ? (
              <ConfirmButton
                label={`Remove ${a.email}`}
                title="Remove this email?"
                description={`${a.email} will not be able to become an organiser.`}
                confirmLabel="Remove"
                onConfirm={() => uninvite.mutate(a.email)}
              />
            ) : null}
          </li>
        ))}
      </ul>
      {isAdmin ? (
        <form
          className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-end"
          onSubmit={(e) => {
            e.preventDefault();
            if (email.trim()) invite.mutate(email);
          }}
        >
          <Field label="Add an organiser's email">
            <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="helper@example.com" required />
          </Field>
          <label className="flex min-h-11 items-center gap-2 sm:col-span-2">
            <input type="checkbox" className="h-5 w-5" checked={asHost} onChange={(e) => setAsHost(e.target.checked)} />
            <span>
              Host only. Can post, edit and delete Updates and Songbook items, reply to guest messages, and see Accounts (read-only). Nothing else.
            </span>
          </label>
          <Button type="submit" disabled={invite.isPending}>
            Add email
          </Button>
        </form>
      ) : null}
    </section>
  );
}
