import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { FormDialog } from "@/components/organiser/kit";
import { supabase } from "@/integrations/supabase/client";
import { must, useSave } from "@/lib/organiser";

const BUCKET = "wedding-files";

/**
 * Deletes an event. Songbook items attached to it are listed so some or all can be deleted with it;
 * the ones left ticked off move to General.
 */
export function DeleteEventDialog({
  event,
  onClose,
}: {
  event: { id: string; title: string };
  onClose: () => void;
}) {
  const attached = useQuery({
    queryKey: ["org", "event-items", event.id],
    queryFn: async () =>
      must(await supabase.from("resources").select("id, title, file_path").eq("event_id", event.id).order("title")) ?? [],
  });
  const [picked, setPicked] = useState<string[]>([]);
  const items = attached.data ?? [];

  const remove = useSave(async () => {
    const doomed = items.filter((i) => picked.includes(i.id));
    if (doomed.length > 0) {
      must(await supabase.from("resources").delete().in("id", doomed.map((i) => i.id)));
      const files = doomed.flatMap((i) => (i.file_path ? [i.file_path] : []));
      if (files.length > 0) await supabase.storage.from(BUCKET).remove(files);
    }
    must(await supabase.from("events").delete().eq("id", event.id));
    onClose();
  }, "Event deleted.");

  const toggle = (id: string) => setPicked((all) => (all.includes(id) ? all.filter((x) => x !== id) : [...all, id]));

  return (
    <FormDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title="Delete this event?"
      description={event.title}
      saving={remove.isPending}
      submitLabel="Delete event"
      onSubmit={() => remove.mutate(undefined)}
    >
      {attached.isPending ? (
        <p className="text-muted-foreground">Checking the songbook.</p>
      ) : items.length === 0 ? (
        <p>No songbook items are attached to this event.</p>
      ) : (
        <fieldset className="space-y-2">
          <legend className="font-semibold">Songbook items on this event</legend>
          <p className="text-sm text-muted-foreground">
            Tick the ones to delete along with the event. The rest move to General in the songbook.
          </p>
          <label className="flex min-h-11 items-center gap-2 font-semibold">
            <input
              type="checkbox"
              className="h-5 w-5"
              checked={picked.length === items.length}
              onChange={(e) => setPicked(e.target.checked ? items.map((i) => i.id) : [])}
            />
            Select all
          </label>
          {items.map((i) => (
            <label key={i.id} className="flex min-h-11 items-center gap-2">
              <input type="checkbox" className="h-5 w-5" checked={picked.includes(i.id)} onChange={() => toggle(i.id)} />
              {i.title}
            </label>
          ))}
        </fieldset>
      )}
    </FormDialog>
  );
}