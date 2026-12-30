import { FileUp, TriangleAlert } from "lucide-react";
import { useState } from "react";

import { ConfirmButton } from "@/components/organiser/kit";
import { Button } from "@/components/ui/button";
import { supabase } from "@/integrations/supabase/client";
import { applyFamilyAmounts } from "@/lib/family-import";
import { formatRupees } from "@/lib/family";
import { must, useSave } from "@/lib/organiser";
import { parseRoomFile, summariseRoomFile, type ExistingGuest, type RoomFile, type RoomFileSummary } from "@/lib/room-file";

function ChangeList({ title, items }: { title: string; items: string[] }) {
  if (items.length === 0) return null;
  return (
    <details className="rounded-xl border border-border p-3">
      <summary className="min-h-11 cursor-pointer font-semibold">
        {title} ({items.length})
      </summary>
      <ul className="mt-2 max-h-56 space-y-1 overflow-y-auto text-muted-foreground">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </details>
  );
}

function Count({ value, label }: { value: string; label: string }) {
  return (
    <div className="rounded-xl bg-soft p-3 text-center">
      <div className="font-display text-3xl font-semibold tabular-nums">{value}</div>
      <div className="text-sm text-muted-foreground">{label}</div>
    </div>
  );
}

/** Upload the planner's JSON, review the counts and changes, then replace the guest list. */
export function RoomFileUpload({ existing }: { existing: ExistingGuest[] }) {
  const [fileName, setFileName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<{ file: RoomFile; summary: RoomFileSummary } | null>(null);

  const apply = useSave(async (file: RoomFile) => {
    const args = file.positions
      ? { _guests: file.guests, _positions: file.positions }
      : { _guests: file.guests };
    must(await supabase.rpc("replace_guests", args));
    await applyFamilyAmounts(file.families);
    setPreview(null);
    setFileName("");
  }, "Guest list replaced.");

  const read = async (file: File | undefined) => {
    if (!file) return;
    setFileName(file.name);
    setPreview(null);
    const text = await file.text();
    if (!text.trim()) {
      setError("This file is empty. Export it again from the planner.");
      return;
    }
    const result = parseRoomFile(text);
    if (!result.ok) {
      setError(result.error);
      return;
    }
    setError(null);
    setPreview({ file: result.file, summary: summariseRoomFile(result.file, existing) });
  };

  return (
    <section className="panel space-y-4 p-5">
      <div>
        <h2 className="text-2xl font-semibold">Upload room file</h2>
        <p className="text-muted-foreground">
          The JSON file exported from the planner. It replaces the whole guest list after you check the preview.
        </p>
      </div>
      <label className="press flex min-h-14 cursor-pointer items-center justify-center gap-2 rounded-xl border border-dashed border-input bg-card px-4 font-semibold">
        <FileUp className="h-5 w-5" aria-hidden />
        {fileName ? `Chosen: ${fileName}` : "Choose the room file"}
        <input
          type="file"
          accept="application/json,.json"
          className="sr-only"
          aria-label="Room file"
          onChange={(e) => {
            void read(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
      </label>

      {error ? (
        <p role="alert" className="flex items-start gap-2 rounded-xl border border-destructive p-3 font-semibold text-destructive">
          <TriangleAlert className="mt-0.5 h-5 w-5 shrink-0" aria-hidden />
          {error}
        </p>
      ) : null}

      {preview ? (
        <div className="space-y-4" data-testid="room-file-preview">
          <h3 className="text-xl font-semibold">Preview</h3>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Count value={String(preview.summary.guests)} label="guests" />
            <Count value={String(preview.summary.families)} label="families" />
            <Count value={String(preview.summary.rooms)} label="rooms" />
            <Count value={preview.summary.positions === null ? "kept" : String(preview.summary.positions)} label="map pins" />
          </div>
          <p className="text-muted-foreground">
            {preview.summary.added.length} added, {preview.summary.changed.length} changed, {preview.summary.removed.length} removed, {preview.summary.unchanged} unchanged.{" "}
            {preview.summary.positions === null
              ? "The file has no room positions, so the saved map pins stay as they are."
              : `The ${preview.summary.positions} room positions in the file replace all saved map pins.`}
          </p>
          {preview.file.families.length > 0 ? (
            <p className="rounded-xl border border-border p-3 text-muted-foreground">
              <span className="font-semibold text-foreground">Family invoices:</span> {preview.file.families.length} families, {formatRupees(preview.file.families.reduce((a, f) => a + f.due, 0))} due,{" "}
              {formatRupees(preview.file.families.reduce((a, f) => a + f.received, 0))} received. Their hotel invoice amounts are set from this file, and families without an account get one with a new code.
            </p>
          ) : null}
          <ChangeList title="Added" items={preview.summary.added} />
          <ChangeList title="Changed" items={preview.summary.changed} />
          <ChangeList title="Removed" items={preview.summary.removed} />
          <div className="flex flex-wrap gap-2">
            <ConfirmButton
              label="Replace guest list"
              title="Replace the guest list?"
              description={`The ${existing.length} guests saved now will be replaced by the ${preview.summary.guests} guests in this file.`}
              confirmLabel="Replace guest list"
              onConfirm={() => apply.mutate(preview.file)}
              trigger={<Button disabled={apply.isPending}>{apply.isPending ? "Replacing" : "Replace guest list"}</Button>}
            />
            <Button variant="ghost" onClick={() => setPreview(null)}>
              Cancel
            </Button>
          </div>
        </div>
      ) : null}
    </section>
  );
}
