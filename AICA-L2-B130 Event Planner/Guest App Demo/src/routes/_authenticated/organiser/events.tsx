import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { CalendarX, Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";

import { EmptyState, Field, PageTitle, SkeletonCards, selectClass } from "@/components/app/ui";
import { DeleteEventDialog } from "@/components/organiser/DeleteEventDialog";
import { FormDialog, SampleTag } from "@/components/organiser/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { supabase } from "@/integrations/supabase/client";
import { must, useSave } from "@/lib/organiser";
import { WEDDING_DAY, dayLongLabel, timeRange } from "@/lib/wedding";

export const Route = createFileRoute("/_authenticated/organiser/events")({
  component: EventsAdmin,
});

type Draft = {
  id: string | null;
  day: string;
  start_time: string;
  end_time: string;
  title: string;
  place: string;
  notes: string;
  map_url: string;
  /** A place on the resort map, or empty when the event is not at Nihari or has no pin. */
  map_place_id: string;
};

const BLANK: Draft = { id: null, day: WEDDING_DAY, start_time: "", end_time: "", title: "", place: "", notes: "", map_url: "", map_place_id: "" };

function EventsAdmin() {
  const list = useQuery({
    queryKey: ["org", "events"],
    queryFn: async () => must(await supabase.from("events").select("*").order("day").order("start_time")),
  });
  const mapPlaces = useQuery({
    queryKey: ["org", "map-places"],
    queryFn: async () => must(await supabase.from("map_places").select("id, label").order("label")) ?? [],
  });
  const [draft, setDraft] = useState<Draft | null>(null);
  const [deleting, setDeleting] = useState<{ id: string; title: string } | null>(null);

  const save = useSave(async (d: Draft) => {
    const { id, ...fields } = d;
    const values = {
      ...fields,
      title: d.title.trim(),
      start_time: d.start_time.slice(0, 5),
      end_time: d.end_time.slice(0, 5),
      map_place_id: d.map_place_id || null,
    };
    if (id) must(await supabase.from("events").update(values).eq("id", id));
    else must(await supabase.from("events").insert(values));
    setDraft(null);
  }, "Event saved.");

  const rows = list.data ?? [];
  const days = [...new Set(rows.map((r) => r.day))];
  const set = (patch: Partial<Draft>) => setDraft((d) => (d ? { ...d, ...patch } : d));

  return (
    <div>
      <PageTitle
        title="Events"
        action={
          <Button onClick={() => setDraft(BLANK)}>
            <Plus aria-hidden />
            Add event
          </Button>
        }
      />
      {!list.data ? (
        <SkeletonCards />
      ) : rows.length === 0 ? (
        <EmptyState icon={CalendarX} text="No events yet. Add the first one." />
      ) : (
        <div className="space-y-6">
          {days.map((day) => (
            <section key={day}>
              <h2 className="mb-3 text-2xl font-semibold">{dayLongLabel(day)}</h2>
              <ul className="grid gap-3 lg:grid-cols-2">
                {rows
                  .filter((r) => r.day === day)
                  .map((r) => (
                    <li key={r.id} className="panel grid min-w-0 grid-cols-[minmax(0,1fr)_auto] gap-3 p-4">
                      <div className="min-w-0">
                        <p className="flex flex-wrap items-center gap-2 font-semibold text-primary">
                          {timeRange(r.start_time, r.end_time)}
                          {r.is_sample ? <SampleTag /> : null}
                        </p>
                        <h3 className="text-lg font-semibold">{r.title}</h3>
                        <p className="text-muted-foreground">{[r.place, r.notes].filter(Boolean).join(" · ")}</p>
                                        {r.map_place_id ? <p className="text-sm text-muted-foreground">On the resort map: {mapPlaces.data?.find((m) => m.id === r.map_place_id)?.label ?? "a place"}</p> : null}
                        {r.map_url ? <p className="truncate text-sm text-muted-foreground">{r.map_url}</p> : null}
                      </div>
                      <div className="flex flex-col">
                        <Button variant="ghost" size="icon" aria-label={`Edit ${r.title}`} onClick={() => setDraft({ id: r.id, day: r.day, start_time: r.start_time, end_time: r.end_time, title: r.title, place: r.place, notes: r.notes, map_url: r.map_url, map_place_id: r.map_place_id ?? "" })}>
                          <Pencil aria-hidden />
                        </Button>
                        <Button variant="ghost" size="icon" aria-label={`Delete ${r.title}`} className="text-destructive" onClick={() => setDeleting({ id: r.id, title: r.title })}>
                          <Trash2 aria-hidden />
                        </Button>
                      </div>
                    </li>
                  ))}
              </ul>
            </section>
          ))}
        </div>
      )}

      {deleting ? <DeleteEventDialog event={deleting} onClose={() => setDeleting(null)} /> : null}
      {draft ? (
        <FormDialog
          open
          onOpenChange={(open) => !open && setDraft(null)}
          title={draft.id ? "Edit event" : "Add event"}
          saving={save.isPending}
          onSubmit={() => draft.title.trim() && draft.day && save.mutate(draft)}
        >
          <Field label="Title">
            <Input value={draft.title} onChange={(e) => set({ title: e.target.value })} required maxLength={120} />
          </Field>
          <Field label="Day">
            <Input type="date" value={draft.day} onChange={(e) => set({ day: e.target.value })} required />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Start time">
              <Input type="time" value={draft.start_time} onChange={(e) => set({ start_time: e.target.value })} />
            </Field>
            <Field label="End time (optional)">
              <Input type="time" value={draft.end_time} onChange={(e) => set({ end_time: e.target.value })} />
            </Field>
          </div>
          <Field label="Place">
            <Input value={draft.place} onChange={(e) => set({ place: e.target.value })} maxLength={120} />
          </Field>
          <Field label="Spot at Nihari (optional)" hint="Pick a place you added on the resort map in Settings. Guests get a Show on resort map button. For an event elsewhere, use the map link below instead.">
            <select className={selectClass} value={draft.map_place_id} onChange={(e) => set({ map_place_id: e.target.value })}>
              <option value="">Not at a pinned place</option>
              {(mapPlaces.data ?? []).map((m) => (
                <option key={m.id} value={m.id}>
                  {m.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Notes" hint="For example the dress code.">
            <Textarea value={draft.notes} onChange={(e) => set({ notes: e.target.value })} rows={3} maxLength={600} />
          </Field>
          <Field label="Map link (optional)">
            <Input type="url" value={draft.map_url} onChange={(e) => set({ map_url: e.target.value })} placeholder="https://maps.app.goo.gl/..." />
          </Field>
        </FormDialog>
      ) : null}
    </div>
  );
}
