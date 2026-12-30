import { useState } from "react";

import { Field } from "@/components/app/ui";
import { AdjustmentsEditor } from "@/components/organiser/AdjustmentsEditor";
import { FormDialog } from "@/components/organiser/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { supabase } from "@/integrations/supabase/client";
import type { Tables } from "@/integrations/supabase/types";
import { INVOICE_KINDS, INVOICE_LABELS, type InvoiceKind } from "@/lib/family";
import { familyFilePath, familyFileProblem } from "@/lib/family-files";
import { must, useSave } from "@/lib/organiser";

export type FamilyRow = Tables<"families">;
export type InvoiceRow = Tables<"family_invoices">;

const BUCKET = "family-files";

type Block = { due: string; received: string; note: string; file: File | null; removeFile: boolean };

function startBlock(row: InvoiceRow | undefined): Block {
  return {
    due: row && row.amount_due > 0 ? String(row.amount_due) : "",
    received: row && row.amount_received > 0 ? String(row.amount_received) : "",
    note: row?.note ?? "",
    file: null,
    removeFile: false,
  };
}

function amount(text: string, label: string): number {
  const cleaned = text.replace(/[,\s]/g, "");
  if (!cleaned) return 0;
  const n = Number(cleaned);
  if (!Number.isFinite(n) || n < 0) throw new Error(`${label}: type a number such as 125000.`);
  return n;
}

/** Saves one family: its payment note and the three invoices (amounts, note, file). */
export function FamilyEditor({
  family,
  invoices,
  onClose,
}: {
  family: FamilyRow;
  invoices: InvoiceRow[];
  onClose: () => void;
}) {
  const [payNote, setPayNote] = useState(family.payment_note);
  const [blocks, setBlocks] = useState<Record<InvoiceKind, Block>>({
    hotel: startBlock(invoices.find((i) => i.kind === "hotel")),
    food: startBlock(invoices.find((i) => i.kind === "food")),
    tshirt: startBlock(invoices.find((i) => i.kind === "tshirt")),
  });
  const setBlock = (kind: InvoiceKind, patch: Partial<Block>) =>
    setBlocks((all) => ({ ...all, [kind]: { ...all[kind], ...patch } }));

  const save = useSave(async () => {
    // Check everything first so nothing is half saved.
    const parsed = INVOICE_KINDS.map((kind) => {
      const b = blocks[kind];
      const label = INVOICE_LABELS[kind];
      if (b.file) {
        const problem = familyFileProblem(b.file);
        if (problem) throw new Error(problem);
      }
      return { kind, b, due: amount(b.due, `${label} amount due`), received: amount(b.received, `${label} received`) };
    });

    must(
      await supabase
        .from("families")
        .update({ payment_note: payNote.trim(), updated_at: new Date().toISOString() })
        .eq("id", family.id),
    );

    for (const { kind, b, due, received } of parsed) {
      const old = invoices.find((i) => i.kind === kind);
      let filePath = old?.file_path ?? null;
      let fileName = old?.file_name ?? null;
      const oldPath = filePath;
      if (b.file) {
        const path = familyFilePath(family.id, kind, b.file.name);
        const up = await supabase.storage.from(BUCKET).upload(path, b.file, { contentType: b.file.type });
        if (up.error) throw new Error(`${INVOICE_LABELS[kind]}: ${up.error.message}`);
        filePath = path;
        fileName = b.file.name;
      } else if (b.removeFile) {
        filePath = null;
        fileName = null;
      }
      const empty = !old && due === 0 && received === 0 && !b.note.trim() && !filePath;
      if (empty) continue;
      must(
        await supabase.from("family_invoices").upsert(
          {
            family_id: family.id,
            kind,
            amount_due: due,
            amount_received: received,
            note: b.note.trim(),
            file_path: filePath,
            file_name: fileName,
            updated_at: new Date().toISOString(),
          },
          { onConflict: "family_id,kind" },
        ),
      );
      if (oldPath && oldPath !== filePath) await supabase.storage.from(BUCKET).remove([oldPath]);
    }
    onClose();
  }, "Family saved.");

  return (
    <FormDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={`${family.name} family`}
      description="Amounts are in rupees. Adjustments save straight away. The family's head sees these after entering the family code."
      saving={save.isPending}
      onSubmit={() => save.mutate(undefined)}
    >
      <div className="max-h-[60dvh] space-y-5 overflow-y-auto pr-1">
        <Field label="How to pay" hint="Shown to the head of the family, for example the bank account or UPI details.">
          <Textarea value={payNote} onChange={(e) => setPayNote(e.target.value)} rows={3} maxLength={1000} />
        </Field>
        {INVOICE_KINDS.map((kind) => {
          const b = blocks[kind];
          const existing = invoices.find((i) => i.kind === kind);
          const hasFile = Boolean(existing?.file_name) && !b.removeFile;
          return (
            <fieldset key={kind} className="space-y-3 rounded-xl border border-border p-4">
              <legend className="px-1 font-semibold">{INVOICE_LABELS[kind]}</legend>
              <div className="grid grid-cols-2 gap-3">
                <Field label="Amount due">
                  <Input inputMode="decimal" value={b.due} onChange={(e) => setBlock(kind, { due: e.target.value })} placeholder="0" />
                </Field>
                <Field label="Received so far">
                  <Input inputMode="decimal" value={b.received} onChange={(e) => setBlock(kind, { received: e.target.value })} placeholder="0" />
                </Field>
              </div>
              <Field label="Note for the family" hint="Optional, for example a due date.">
                <Input value={b.note} onChange={(e) => setBlock(kind, { note: e.target.value })} maxLength={300} />
              </Field>
              <div className="space-y-2">
                <p className="font-semibold">Invoice file</p>
                {hasFile ? (
                  <p className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
                    Saved: {existing?.file_name}
                    <Button type="button" variant="ghost" size="sm" onClick={() => setBlock(kind, { removeFile: true, file: null })}>
                      Remove
                    </Button>
                  </p>
                ) : (
                  <p className="text-sm text-muted-foreground">No file yet.</p>
                )}
                <Input
                  type="file"
                  accept="application/pdf,image/png,image/jpeg"
                  aria-label={`Choose a file for ${INVOICE_LABELS[kind]}`}
                  onChange={(e) => setBlock(kind, { file: e.target.files?.[0] ?? null, removeFile: false })}
                />
              </div>
              <AdjustmentsEditor familyId={family.id} kind={kind} />
            </fieldset>
          );
        })}
      </div>
    </FormDialog>
  );
}