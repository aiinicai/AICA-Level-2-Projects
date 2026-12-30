import { useQuery } from "@tanstack/react-query";
import { createFileRoute, getRouteApi } from "@tanstack/react-router";
import { BookOpenText, Pencil, PlusCircle } from "lucide-react";
import { useState } from "react";

import { EmptyState, PageTitle, SkeletonCards } from "@/components/app/ui";
import { ContributorsCard } from "@/components/organiser/ContributorsCard";
import { ConfirmButton } from "@/components/organiser/kit";
import { ResourceDialog, type ResourceSubmit } from "@/components/songbook/ResourceDialog";
import { ResourceList } from "@/components/songbook/ResourceList";
import { Button } from "@/components/ui/button";
import { supabase } from "@/integrations/supabase/client";
import { must, useSave } from "@/lib/organiser";
import { SONG_SECTIONS, resourceFilePath, type Resource } from "@/lib/songbook";

export const Route = createFileRoute("/_authenticated/organiser/songbook")({
  component: SongbookAdmin,
});

const BUCKET = "wedding-files";
const organiserRoute = getRouteApi("/_authenticated/organiser");

/** Add, edit and delete songbook items. Organisers and the host can; only organisers manage helpers. */
function SongbookAdmin() {
  const { role, userEmail } = organiserRoute.useRouteContext();
  const [editing, setEditing] = useState<Resource | "new" | null>(null);

  const events = useQuery({
    queryKey: ["org", "events"],
    queryFn: async () =>
      must(await supabase.from("events").select("id, day, start_time, end_time, title").order("day").order("start_time")) ?? [],
  });
  const items = useQuery({
    queryKey: ["org", "resources"],
    queryFn: async (): Promise<Resource[]> => {
      const rows =
        must(await supabase.from("resources").select("*").order("sort").order("created_at")) ?? [];
      const paths = rows.flatMap((r) => (r.file_path ? [r.file_path] : []));
      const signed = (paths.length ? must(await supabase.storage.from(BUCKET).createSignedUrls(paths, 3600)) : null) ?? [];
      return rows.map((r) => ({
        id: r.id,
        section: SONG_SECTIONS.find((s) => s === r.section) ?? "other",
        title: r.title,
        body: r.body,
        event_id: r.event_id,
        file_name: r.file_name,
        file_url: signed.find((s) => s.path === r.file_path)?.signedUrl ?? null,
      }));
    },
  });

  const save = useSave(async (value: ResourceSubmit) => {
    const current = editing && editing !== "new" ? editing : null;
    const old = current
      ? must(await supabase.from("resources").select("file_path").eq("id", current.id).maybeSingle())
      : null;
    let filePath = old?.file_path ?? null;
    let fileName = current?.file_name ?? null;
    if (value.file) {
      const path = resourceFilePath(value.file.name);
      const up = await supabase.storage.from(BUCKET).upload(path, value.file, { contentType: value.file.type });
      if (up.error) throw new Error(up.error.message);
      filePath = path;
      fileName = value.file.name;
    } else if (value.removeFile) {
      filePath = null;
      fileName = null;
    }
    const row = { ...value.input, file_path: filePath, file_name: fileName, updated_by: userEmail, updated_at: new Date().toISOString() };
    if (current) must(await supabase.from("resources").update(row).eq("id", current.id));
    else must(await supabase.from("resources").insert(row));
    if (old?.file_path && old.file_path !== filePath) await supabase.storage.from(BUCKET).remove([old.file_path]);
    setEditing(null);
  }, "Saved.");

  const remove = useSave(async (item: Resource) => {
    const old = must(await supabase.from("resources").select("file_path").eq("id", item.id).maybeSingle());
    must(await supabase.from("resources").delete().eq("id", item.id));
    if (old?.file_path) await supabase.storage.from(BUCKET).remove([old.file_path]);
  }, "Deleted.");

  return (
    <div className="space-y-6">
      <PageTitle title="Programme & Songbook" />
      <Button onClick={() => setEditing("new")}>
        <PlusCircle aria-hidden /> Add an item
      </Button>
      {!items.data ? (
        <SkeletonCards />
      ) : items.data.length === 0 ? (
        <EmptyState icon={BookOpenText} text="Nothing here yet. Add the programme, songs and readings." />
      ) : (
        <ResourceList
          items={items.data}
          events={events.data ?? []}
          actions={(item) => (
            <>
              <Button size="sm" variant="outline" onClick={() => setEditing(item)}>
                <Pencil aria-hidden /> Edit
              </Button>
              <ConfirmButton
                label={`Delete ${item.title}`}
                title="Delete this item?"
                description="Guests will stop seeing it. This cannot be undone."
                confirmLabel="Delete"
                onConfirm={() => remove.mutate(item)}
              />
            </>
          )}
        />
      )}
      {role === "host" ? null : <ContributorsCard />}
      {editing ? (
        <ResourceDialog
          item={editing === "new" ? null : editing}
          events={events.data ?? []}
          saving={save.isPending}
          onSubmit={(v) => save.mutate(v)}
          onClose={() => setEditing(null)}
        />
      ) : null}
    </div>
  );
}