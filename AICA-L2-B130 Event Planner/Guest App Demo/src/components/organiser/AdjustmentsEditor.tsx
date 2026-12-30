import { useQuery } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import { useState } from "react";

import { Field } from "@/components/app/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { supabase } from "@/integrations/supabase/client";
import { formatRupees, INVOICE_LABELS, type InvoiceKind } from "@/lib/family";
import { must, useSave } from "@/lib/organiser";

/** Lists the adjustments on one invoice and lets an organiser add or remove them. Each change saves at once. */
export function AdjustmentsEditor({ familyId, kind }: { familyId: string; kind: InvoiceKind }) {
  const list = useQuery({
    queryKey: ["org", "family-adjustments", familyId],
    queryFn: async () =>
      must(
        await supabase
          .from("family_adjustments")
          .select("*")
          .eq("family_id", familyId)
          .order("created_at"),
      ),
  });
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");

  const add = useSave(async () => {
    const n = Number(amount.replace(/[,\s]/g, ""));
    if (!Number.isFinite(n) || n === 0) throw new Error("Type an amount such as 5000 or -2000.");
    if (!note.trim()) throw new Error("Add a short note so the family knows what it is for.");
    must(
      await supabase
        .from("family_adjustments")
        .insert({ family_id: familyId, kind, amount: n, note: note.trim() }),
    );
    setAmount("");
    setNote("");
  }, "Adjustment added.");

  const remove = useSave(async (id: string) => {
    must(await supabase.from("family_adjustments").delete().eq("id", id));
  }, "Adjustment removed.");

  const rows = (list.data ?? []).filter((a) => a.kind === kind);

  return (
    <div className="space-y-2">
      <p className="font-semibold">Adjustments</p>
      {rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">None. The family and host see these with their notes.</p>
      ) : (
        <ul className="divide-y divide-border rounded-lg border border-border">
          {rows.map((a) => (
            <li key={a.id} className="flex items-center justify-between gap-2 px-3 py-2 text-sm">
              <span className="min-w-0">
                <strong>{a.amount > 0 ? "+" : "−"}{formatRupees(Math.abs(a.amount))}</strong>{" "}
                <span className="text-muted-foreground">{a.note}</span>
              </span>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                aria-label={`Remove adjustment for ${INVOICE_LABELS[kind]}`}
                disabled={remove.isPending}
                onClick={() => remove.mutate(a.id)}
              >
                <Trash2 aria-hidden />
              </Button>
            </li>
          ))}
        </ul>
      )}
      <div className="grid grid-cols-[7rem_1fr] gap-2">
        <Field label="Amount (+/−)">
          <Input inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="-2000" />
        </Field>
        <Field label="Note">
          <Input value={note} onChange={(e) => setNote(e.target.value)} maxLength={200} placeholder="Late checkout" />
        </Field>
      </div>
      <Button type="button" size="sm" variant="outline" disabled={add.isPending} onClick={() => add.mutate(undefined)}>
        Add adjustment
      </Button>
    </div>
  );
}