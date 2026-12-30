import { useQuery } from "@tanstack/react-query";
import { useServerFn } from "@tanstack/react-start";
import { Copy, KeyRound, UserPlus } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Field } from "@/components/app/ui";
import { ConfirmButton } from "@/components/organiser/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { supabase } from "@/integrations/supabase/client";
import { resetContributorDevices } from "@/lib/contributor.functions";
import { generateFamilyCode } from "@/lib/family";
import { must, useSave } from "@/lib/organiser";

type Contributor = { id: string; guest_name: string; family: string; access_code: string };

async function copyMessage(c: Contributor): Promise<void> {
  const text = `Your personal songbook code for the Sean & Karen wedding app is ${c.access_code}. Open wedding.elimullil.com, go to More, then Programme & Songbook, open "Songbook helper" and type this code. It lets you add and edit songs and readings. Please keep it private.`;
  try {
    await navigator.clipboard.writeText(text);
    toast.success("Message copied. Paste it into WhatsApp.");
  } catch {
    toast.error(`Could not copy. The code is ${c.access_code}.`);
  }
}

/** Organisers choose guests who may add and edit songbook items, and can take that away again. */
export function ContributorsCard() {
  const [search, setSearch] = useState("");
  const reset = useServerFn(resetContributorDevices);
  const people = useQuery({
    queryKey: ["org", "contributors"],
    queryFn: async () => must(await supabase.from("contributors").select("*").order("created_at")),
  });
  const guests = useQuery({
    queryKey: ["org", "contributor-guests"],
    queryFn: async () => must(await supabase.from("guests").select("id, known_name, official_name, family").order("known_name")),
  });

  const add = useSave(async (guest: { known_name: string; family: string }) => {
    must(
      await supabase
        .from("contributors")
        .insert({ guest_name: guest.known_name, family: guest.family, access_code: generateFamilyCode() }),
    );
    setSearch("");
  }, "Added. Send them their code.");
  const newCode = useSave(async (c: Contributor) => {
    must(await supabase.from("contributors").update({ access_code: generateFamilyCode() }).eq("id", c.id));
  }, "New code made.");
  const signOut = useSave(async (c: Contributor) => {
    await reset({ data: { contributorId: c.id } });
  }, "Their phones were signed out.");
  const revoke = useSave(async (c: Contributor) => {
    must(await supabase.from("contributors").delete().eq("id", c.id));
  }, "Access removed. Their phones can no longer edit.");

  const list = people.data ?? [];
  const query = search.trim().toLowerCase();
  const matches =
    query.length < 2
      ? []
      : (guests.data ?? [])
          .filter((g) => `${g.known_name} ${g.official_name ?? ""} ${g.family ?? ""}`.toLowerCase().includes(query) && !list.some((c) => c.guest_name === g.known_name))
          .slice(0, 6);

  return (
    <section className="panel space-y-4 p-5">
      <div>
        <h2 className="text-xl font-semibold">Songbook helpers</h2>
        <p className="text-sm text-muted-foreground">
          People you choose can add and edit songs and readings from their own phone, and nothing else. Each gets a personal
          code, usable on two phones.
        </p>
      </div>
      {list.length === 0 ? (
        <p className="text-sm text-muted-foreground">No helpers yet.</p>
      ) : (
        <ul className="divide-y divide-border">
          {list.map((c) => (
            <li key={c.id} className="space-y-2 py-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span>
                  <span className="block font-semibold">{c.guest_name}</span>
                  {c.family ? <span className="block text-sm text-muted-foreground">{c.family}</span> : null}
                </span>
                <span className="rounded-xl bg-soft px-3 py-1 font-mono text-lg font-bold tracking-widest" aria-label="Personal code">
                  {c.access_code}
                </span>
              </div>
              <div className="flex flex-wrap gap-2">
                <Button size="sm" variant="outline" onClick={() => void copyMessage(c)}>
                  <Copy aria-hidden /> Copy code message
                </Button>
                <ConfirmButton
                  label={`New code for ${c.guest_name}`}
                  title="Make a new code?"
                  description="The old code stops working. Phones that are already open stay open; use Sign out phones to close them."
                  confirmLabel="Make a new code"
                  onConfirm={() => newCode.mutate(c)}
                  trigger={
                    <Button size="sm" variant="outline">
                      <KeyRound aria-hidden /> New code
                    </Button>
                  }
                />
                <ConfirmButton
                  label={`Sign out phones for ${c.guest_name}`}
                  title="Sign out their phones?"
                  description="They will need to type the code again to edit."
                  confirmLabel="Sign out phones"
                  onConfirm={() => signOut.mutate(c)}
                  trigger={
                    <Button size="sm" variant="ghost">
                      Sign out phones
                    </Button>
                  }
                />
                <ConfirmButton
                  label={`Remove ${c.guest_name}`}
                  title={`Remove ${c.guest_name}?`}
                  description="Their phones lose the right to edit straight away. What they added stays."
                  confirmLabel="Remove access"
                  onConfirm={() => revoke.mutate(c)}
                />
              </div>
            </li>
          ))}
        </ul>
      )}
      <Field label="Add a helper" hint="Type at least two letters of their name from the guest list.">
        <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Start typing a name" />
      </Field>
      {guests.isError ? (
        <p className="text-sm text-destructive">Could not load the guest list. Refresh the page, or sign in again.</p>
      ) : guests.isSuccess && (guests.data ?? []).length === 0 ? (
        <p className="text-sm text-muted-foreground">
          No guests are visible to this account. Only organisers and admins can add helpers, so check you are signed in as one.
        </p>
      ) : query.length >= 2 && matches.length === 0 && guests.isSuccess ? (
        <p className="text-sm text-muted-foreground">No guest matches that. Try a different part of the name.</p>
      ) : null}
      {matches.length > 0 ? (
        <ul className="space-y-1">
          {matches.map((g) => (
            <li key={g.id}>
              <Button
                variant="outline"
                className="w-full justify-start"
                disabled={add.isPending}
                onClick={() => add.mutate(g)}
              >
                <UserPlus aria-hidden /> {g.known_name}
                {g.family ? <span className="text-muted-foreground"> · {g.family}</span> : null}
              </Button>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}