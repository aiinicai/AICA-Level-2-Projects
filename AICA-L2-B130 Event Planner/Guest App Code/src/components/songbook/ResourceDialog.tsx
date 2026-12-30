import { useState } from "react";

import { RichTextField } from "@/components/app/RichTextField";
import { Chip, ChipRow, Field } from "@/components/app/ui";
import { FormDialog } from "@/components/organiser/kit";
import { Input } from "@/components/ui/input";
import { dayLongLabel } from "@/lib/wedding";
import {
  RESOURCE_BODY_MAX,
  RESOURCE_TITLE_MAX,
  SONG_SECTIONS,
  SONG_SECTION_LABELS,
  resourceFileProblem,
  resourceInputSchema,
  type EventRef,
  type Resource,
  type ResourceInput,
  type SongSection,
} from "@/lib/songbook";

export type ResourceSubmit = { input: ResourceInput; file: File | null; removeFile: boolean };

/** Add or edit one songbook item: a section, a title, typed text and an optional file. Used by every editor. */
export function ResourceDialog({
  item,
  events,
  saving,
  onSubmit,
  onClose,
}: {
  item: Resource | null;
  events: EventRef[];
  saving: boolean;
  onSubmit: (value: ResourceSubmit) => void;
  onClose: () => void;
}) {
  const [section, setSection] = useState<SongSection>(item?.section ?? "songs");
  const [eventId, setEventId] = useState(item?.event_id ?? "");
  const [title, setTitle] = useState(item?.title ?? "");
  const [body, setBody] = useState(item?.body ?? "");
  const [file, setFile] = useState<File | null>(null);
  const [removeFile, setRemoveFile] = useState(false);
  const [problem, setProblem] = useState("");

  const submit = () => {
    const parsed = resourceInputSchema.safeParse({ section, title, body, event_id: eventId || null });
    if (!parsed.success) return setProblem(parsed.error.issues[0]?.message ?? "Check the form.");
    if (!parsed.data.body.trim() && !file && (!item?.file_name || removeFile)) {
      return setProblem("Type some text or add a file.");
    }
    const fileProblem = file ? resourceFileProblem(file) : null;
    if (fileProblem) return setProblem(fileProblem);
    setProblem("");
    onSubmit({ input: parsed.data, file, removeFile });
  };

  return (
    <FormDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={item ? "Edit this item" : "Add an item"}
      description="Guests see it in the Programme & Songbook section."
      saving={saving}
      onSubmit={submit}
    >
      <div className="max-h-[62dvh] space-y-4 overflow-y-auto pr-1">
        <ChipRow>
          {SONG_SECTIONS.map((s) => (
            <Chip key={s} active={s === section} onClick={() => setSection(s)}>
              {SONG_SECTION_LABELS[s]}
            </Chip>
          ))}
        </ChipRow>
        <Field label="Event" hint="Pick the event this belongs to, or leave it as General.">
          <select
            value={eventId}
            onChange={(e) => setEventId(e.target.value)}
            className="h-11 w-full rounded-md border border-input bg-background px-3"
          >
            <option value="">General (no event)</option>
            {events.map((ev) => (
              <option key={ev.id} value={ev.id}>
                {ev.title} · {dayLongLabel(ev.day)}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Title">
          <Input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={RESOURCE_TITLE_MAX} placeholder="Entrance hymn" />
        </Field>
        <Field label="Text" hint={`Words of a song, a reading or the order of service. Line breaks are kept. ${body.length} of ${RESOURCE_BODY_MAX} letters.`}>
          <RichTextField value={body} onChange={setBody} rows={10} maxLength={RESOURCE_BODY_MAX} />
        </Field>
        <div className="space-y-2">
          <p className="font-semibold">PDF or picture (optional)</p>
          {item?.file_name && !removeFile ? (
            <p className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
              Saved: {item.file_name}
              <button type="button" className="min-h-9 font-semibold underline" onClick={() => setRemoveFile(true)}>
                Remove
              </button>
            </p>
          ) : null}
          <Input
            type="file"
            accept="application/pdf,image/png,image/jpeg"
            aria-label="Choose a PDF or picture"
            onChange={(e) => {
              setFile(e.target.files?.[0] ?? null);
              setRemoveFile(false);
            }}
          />
        </div>
        {problem ? (
          <p role="alert" className="font-semibold text-destructive">
            {problem}
          </p>
        ) : null}
      </div>
    </FormDialog>
  );
}