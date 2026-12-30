import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { Pencil, Search, Trash2, UserPlus, UsersRound } from "lucide-react";
import { useState } from "react";

import { EmptyState, Field, PageTitle, SkeletonCards } from "@/components/app/ui";
import { ConfirmButton, FormDialog, SampleTag } from "@/components/organiser/kit";
import { RoomFileUpload } from "@/components/organiser/RoomFileUpload";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { supabase } from "@/integrations/supabase/client";
import { must, useSave } from "@/lib/organiser";
import { NIGHTS, NOT_AT_RESORT, formatStays, notAtResort } from "@/lib/wedding";

export const Route = createFileRoute("/_authenticated/organiser/guests")({
  component: GuestsAdmin,
});

/** `id` is null while adding a new guest. */
type Draft = {
  id: string | null;
  known: string;
  official: string;
  family: string;
  room: string;
  room_type: string;
  stays: string[];
  /** Ticked for a guest who comes to the events but does not stay at the resort. */
  away: boolean;
};

const EMPTY_DRAFT: Draft = {
  id: null,
  known: "",
  official: "",
  family: "",
  room: "",
  room_type: "",
  stays: NIGHTS.map(() => ""),
  away: false,
};

function GuestsAdmin() {
  const list = useQuery({
    queryKey: ["org", "guests"],
    queryFn: async () => must(await supabase.from("guests").select("*").order("known_name")),
  });
  const [text, setText] = useState("");
  const [draft, setDraft] = useState<Draft | null>(null);

  const save = useSave(async (d: Draft) => {
    const known = d.known.trim();
    if (!known) throw new Error("Type the name the guest is known by.");
    const values = {
      known_name: known,
      official_name: d.official.trim(),
      family: d.family.trim(),
      room: d.away ? "" : d.room.trim(),
      room_type: d.away ? "" : d.room_type.trim(),
      stays: d.away ? NIGHTS.map(() => "") : d.stays.map((s) => s.trim()),
    };
    if (!d.away && !values.room && values.stays.every((s) => !s)) {
      throw new Error("Add a room and the nights, or tick Not staying at the resort.");
    }
    if (d.id) must(await supabase.from("guests").update(values).eq("id", d.id));
    else must(await supabase.from("guests").insert(values));
    setDraft(null);
  }, "Guest saved.");

  const remove = useSave(async (id: string) => {
    must(await supabase.from("guests").delete().eq("id", id));
  }, "Guest deleted.");

  const removeAll = useSave(async () => {
    must(await supabase.from("guests").delete().not("id", "is", null));
  }, "All guests deleted.");

  const rows = list.data ?? [];
  const q = text.trim().toLowerCase();
  const shown = q
    ? rows.filter((g) => g.known_name.toLowerCase().includes(q) || g.official_name.toLowerCase().includes(q) || g.family.toLowerCase().includes(q) || g.room.toLowerCase() === q)
    : rows;

  return (
    <div className="space-y-6">
      <PageTitle
        title="Guests"
        lead={list.data ? `${rows.length} guests on the list` : "Loading"}
        action={
          list.data ? (
            <div className="flex flex-wrap gap-2">
              <Button onClick={() => setDraft(EMPTY_DRAFT)}>
                <UserPlus aria-hidden />
                Add a guest
              </Button>
              {rows.length > 0 ? (
                <ConfirmButton
                  label="Delete all guests"
                  title="Delete all guests?"
                  description={`This removes all ${rows.length} guests from the list, so nobody can find their room until you upload the room file again. Family accounts and invoices are kept. This cannot be undone.`}
                  confirmLabel="Delete all guests"
                  onConfirm={() => removeAll.mutate(undefined)}
                  trigger={
                    <Button variant="outline" disabled={removeAll.isPending}>
                      <Trash2 aria-hidden />
                      Delete all
                    </Button>
                  }
                />
              ) : null}
            </div>
          ) : null
        }
      />
      {!list.data ? (
        <SkeletonCards />
      ) : (
        <>
          <RoomFileUpload existing={rows} />
          <section className="space-y-4">
            <div>
              <h2 className="text-2xl font-semibold">Change the guest list</h2>
              <p className="text-muted-foreground">Search for a guest, then change their details or delete them.</p>
            </div>
            <div className="relative">
              <Search className="pointer-events-none absolute left-4 top-1/2 h-5 w-5 -translate-y-1/2 text-muted-foreground" aria-hidden />
              <Input type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder="Name, family or room number" aria-label="Search guests" className="pl-12" />
            </div>
            {shown.length === 0 ? (
              <EmptyState icon={UsersRound} text={rows.length === 0 ? "No guests yet. Upload the room file, or add a guest." : "No guest matches that."} />
            ) : (
              <ul className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
                {shown.map((g) => (
                  <li key={g.id} className="panel grid min-w-0 grid-cols-[minmax(0,1fr)_auto] items-center gap-3 p-4">
                    <div className="min-w-0">
                      <p className="flex flex-wrap items-center gap-2 font-semibold">
                        <span className="truncate">{g.known_name}</span>
                        {g.is_sample ? <SampleTag /> : null}
                      </p>
                      <p className="truncate text-sm text-muted-foreground">{[g.official_name, g.family].filter(Boolean).join(" · ")}</p>
                      <p className="text-muted-foreground">
                        {notAtResort(g)
                          ? NOT_AT_RESORT
                          : `Room ${g.room || "none"} · ${g.room_type || "no type"} · ${formatStays(g.stays)}`}
                      </p>
                    </div>
                    <div className="flex">
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={`Edit ${g.official_name || g.known_name}`}
                        onClick={() =>
                          setDraft({
                            id: g.id,
                            known: g.known_name,
                            official: g.official_name,
                            family: g.family,
                            room: g.room,
                            room_type: g.room_type,
                            stays: NIGHTS.map((_, i) => g.stays[i] ?? ""),
                            away: notAtResort(g),
                          })
                        }
                      >
                        <Pencil aria-hidden />
                      </Button>
                      <ConfirmButton
                        label={`Delete ${g.official_name || g.known_name}`}
                        title={`Delete ${g.known_name}?`}
                        description="This removes the guest from the list. They will no longer be able to find their room. This cannot be undone."
                        confirmLabel="Delete guest"
                        onConfirm={() => remove.mutate(g.id)}
                      />
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}

      {draft ? (
        <FormDialog
          open
          onOpenChange={(open) => !open && setDraft(null)}
          title={draft.id ? `Edit ${draft.known || "guest"}` : "Add a guest"}
          description="Leave a night empty when the guest is not staying that night. The family name should match the others in the same family."
          saving={save.isPending}
          onSubmit={() => save.mutate(draft)}
        >
          <div className="grid grid-cols-2 gap-3">
            <Field label="Known as">
              <Input value={draft.known} onChange={(e) => setDraft({ ...draft, known: e.target.value })} maxLength={80} />
            </Field>
            <Field label="Full name">
              <Input value={draft.official} onChange={(e) => setDraft({ ...draft, official: e.target.value })} maxLength={120} />
            </Field>
          </div>
          <Field label="Family">
            <Input value={draft.family} onChange={(e) => setDraft({ ...draft, family: e.target.value })} maxLength={80} />
          </Field>
          <label className="flex min-h-11 items-center gap-2 font-semibold">
            <input
              type="checkbox"
              className="h-5 w-5"
              checked={draft.away}
              onChange={(e) => setDraft({ ...draft, away: e.target.checked })}
            />
            {NOT_AT_RESORT}
          </label>
          {draft.away ? (
            <p className="text-sm text-muted-foreground">
              For someone who comes to some of the events but has no room. They still get the songbook and all the other information.
            </p>
          ) : null}
          <div className={draft.away ? "hidden" : "grid grid-cols-2 gap-3"}>
            <Field label="Main room">
              <Input value={draft.room} onChange={(e) => setDraft({ ...draft, room: e.target.value })} maxLength={20} />
            </Field>
            <Field label="Room type">
              <Input value={draft.room_type} onChange={(e) => setDraft({ ...draft, room_type: e.target.value })} maxLength={60} />
            </Field>
          </div>
          <div className={draft.away ? "hidden" : "grid grid-cols-2 gap-3 sm:grid-cols-4"}>
            {NIGHTS.map((night, i) => (
              <Field key={night} label={`${night} Dec`}>
                <Input
                  value={draft.stays[i] ?? ""}
                  onChange={(e) => setDraft({ ...draft, stays: draft.stays.map((s, n) => (n === i ? e.target.value : s)) })}
                  maxLength={20}
                  placeholder="Room"
                />
              </Field>
            ))}
          </div>
        </FormDialog>
      ) : null}
    </div>
  );
}