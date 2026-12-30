import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { BellOff, Pencil, Plus } from "lucide-react";
import { useState } from "react";

import { RichText } from "@/components/app/RichText";
import { RichTextField } from "@/components/app/RichTextField";
import { EmptyState, Field, PageTitle, SkeletonCards, selectClass } from "@/components/app/ui";
import { ConfirmButton, FormDialog, SampleTag } from "@/components/organiser/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { supabase } from "@/integrations/supabase/client";
import type { Tables } from "@/integrations/supabase/types";
import { resizeImage } from "@/lib/image-resize";
import { must, useSave } from "@/lib/organiser";
import { sendAnnouncementAlerts } from "@/lib/send-alerts";
import { formatWhen } from "@/lib/wedding";

export const Route = createFileRoute("/_authenticated/organiser/announcements")({
  component: Announcements,
});

type Row = Tables<"announcements">;
type Draft = {
  id: string | null;
  title: string;
  body: string;
  audience: string;
  notify: boolean;
  /** The picture already attached, if any. */
  imagePath: string | null;
  /** A new picture chosen on this phone. */
  newImage: File | null;
  removeImage: boolean;
};

const BLANK: Draft = { id: null, title: "", body: "", audience: "everyone", notify: true, imagePath: null, newImage: null, removeImage: false };

/** Uploads a shrunk copy of the picture and returns where it was stored. */
async function uploadPicture(file: File): Promise<string> {
  const { blob } = await resizeImage(file, 1600, 0.85);
  const path = `announcements/${crypto.randomUUID()}.jpg`;
  const sent = await supabase.storage.from("wedding-files").upload(path, blob, { contentType: "image/jpeg" });
  if (sent.error) throw new Error("The picture could not be uploaded. Check your signal and try again.");
  return path;
}

function Announcements() {
  const list = useQuery({
    queryKey: ["org", "announcements"],
    queryFn: async () =>
      must(await supabase.from("announcements").select("*").order("created_at", { ascending: false })),
  });
  const [draft, setDraft] = useState<Draft | null>(null);

  const save = useSave(async (d: Draft) => {
    const values = { title: d.title.trim(), body: d.body.trim(), audience: d.audience };
    const added = d.newImage ? await uploadPicture(d.newImage) : null;
    const image_path = added ?? (d.removeImage ? null : d.imagePath);
    if (d.id) {
      must(await supabase.from("announcements").update({ ...values, image_path, updated_at: new Date().toISOString() }).eq("id", d.id));
    } else {
      must(await supabase.from("announcements").insert({ ...values, image_path }));
      if (d.notify) await sendAnnouncementAlerts(values);
    }
    if (d.imagePath && d.imagePath !== image_path) await supabase.storage.from("wedding-files").remove([d.imagePath]);
    setDraft(null);
  }, "Announcement saved.");
  const remove = useSave(
    async (row: Row) => {
      must(await supabase.from("announcements").delete().eq("id", row.id));
      if (row.image_path) await supabase.storage.from("wedding-files").remove([row.image_path]);
    },
    "Announcement deleted.",
  );

  const edit = (row: Row) => setDraft({ ...BLANK, id: row.id, title: row.title, body: row.body, audience: row.audience, notify: false, imagePath: row.image_path });

  return (
    <div>
      <PageTitle
        title="Announcements"
        lead="Everyone sees these on Home and Updates. Transport messages go only to transport guests."
        action={
          <Button onClick={() => setDraft(BLANK)}>
            <Plus aria-hidden />
            New announcement
          </Button>
        }
      />
      {!list.data ? (
        <SkeletonCards />
      ) : list.data.length === 0 ? (
        <EmptyState icon={BellOff} text="No announcements yet. Post the first one." />
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {list.data.map((row) => (
            <article key={row.id} className="panel p-5">
              <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
                <span className="rounded-full bg-soft px-3 py-1 font-semibold text-foreground">
                  {row.audience === "transport" ? "Transport guests only" : "Everyone"}
                </span>
                {row.is_sample ? <SampleTag /> : null}
                <span>{formatWhen(row.created_at)}</span>
              </div>
              {row.title ? <h2 className="mt-2 text-xl font-semibold">{row.title}</h2> : null}
              <RichText text={row.body} className="mt-2" />
              <div className="mt-3 flex gap-1">
                <Button variant="ghost" size="sm" onClick={() => edit(row)}>
                  <Pencil aria-hidden />
                  Edit
                </Button>
                <ConfirmButton
                  label={`Delete announcement ${row.title || row.body.slice(0, 30)}`}
                  title="Delete this announcement?"
                  description="Guests will stop seeing it straight away."
                  confirmLabel="Delete"
                  onConfirm={() => remove.mutate(row)}
                />
              </div>
            </article>
          ))}
        </div>
      )}

      {draft ? (
        <FormDialog
          open
          onOpenChange={(open) => !open && setDraft(null)}
          title={draft.id ? "Edit announcement" : "New announcement"}
          saving={save.isPending}
          submitLabel={draft.id ? "Save" : "Post"}
          onSubmit={() => draft.body.trim() && save.mutate(draft)}
        >
          <Field label="Audience">
            <select className={selectClass} value={draft.audience} onChange={(e) => setDraft({ ...draft, audience: e.target.value })}>
              <option value="everyone">Everyone</option>
              <option value="transport">Transport guests only</option>
            </select>
          </Field>
          <Field label="Title (optional)">
            <Input value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} maxLength={120} />
          </Field>
          <Field label="Message">
            <RichTextField value={draft.body} onChange={(body) => setDraft({ ...draft, body })} required rows={5} maxLength={2000} />
          </Field>
          <Field label="Picture (optional)" hint="One photo shown with the announcement. It is shrunk to load quickly.">
            <div className="space-y-2">
              <Input
                type="file"
                accept="image/*"
                onChange={(e) => setDraft({ ...draft, newImage: e.target.files?.[0] ?? null, removeImage: false })}
              />
              {draft.imagePath && !draft.newImage ? (
                <label className="flex min-h-11 cursor-pointer items-center gap-3">
                  <input
                    type="checkbox"
                    className="h-5 w-5 accent-primary"
                    checked={draft.removeImage}
                    onChange={(e) => setDraft({ ...draft, removeImage: e.target.checked })}
                  />
                  Remove the current picture
                </label>
              ) : null}
            </div>
          </Field>
          {draft.id ? null : (
            <label className="flex min-h-11 cursor-pointer items-start gap-3 text-lg">
              <input
                type="checkbox"
                className="mt-1.5 h-5 w-5 shrink-0 accent-primary"
                checked={draft.notify}
                onChange={(e) => setDraft({ ...draft, notify: e.target.checked })}
              />
              <span>
                Also send this as a phone alert
                <span className="block text-base text-muted-foreground">
                  Reaches guests who turned on alerts. Everyone can still read it in the app.
                </span>
              </span>
            </label>
          )}
        </FormDialog>
      ) : null}
    </div>
  );
}
