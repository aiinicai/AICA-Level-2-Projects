import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { useServerFn } from "@tanstack/react-start";
import { Copy, FileUp, KeyRound, Pencil, PlusCircle, Smartphone, UsersRound } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { EmptyState, PageTitle, SkeletonCards } from "@/components/app/ui";
import { FamilyEditor, type FamilyRow, type InvoiceRow } from "@/components/organiser/FamilyEditor";
import { ConfirmButton } from "@/components/organiser/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { supabase } from "@/integrations/supabase/client";
import {
  INVOICE_KINDS,
  MAX_HEAD_DEVICES,
  STATUS_DOT,
  STATUS_LABELS,
  formatRupees,
  generateFamilyCode,
  effectiveDue,
  invoiceStatus,
  type InvoiceKind,
} from "@/lib/family";
import { familyFilePath, familyFileProblem, matchFamilyFile } from "@/lib/family-files";
import { listPickedActivity, resetFamilyDevices } from "@/lib/family.functions";
import { must, useSave } from "@/lib/organiser";

export const Route = createFileRoute("/_authenticated/organiser/families")({
  component: FamiliesAdmin,
});

const SHORT: Record<InvoiceKind, string> = { hotel: "Hotel", food: "Food", tshirt: "T-shirts" };
const BUCKET = "family-files";

async function copyCode(family: FamilyRow): Promise<void> {
  const text = `Your family code for the Sean & Karen wedding app is ${family.access_code}. Open wedding.elimullil.com, go to More, then My family, and type this code. Please keep it private.`;
  try {
    await navigator.clipboard.writeText(text);
    toast.success("Message copied. Paste it into WhatsApp.");
  } catch {
    toast.error(`Could not copy. The code is ${family.access_code}.`);
  }
}
function FamiliesAdmin() {
  const families = useQuery({
    queryKey: ["org", "families"],
    queryFn: async () => must(await supabase.from("families").select("*").order("name")),
  });
  const invoices = useQuery({
    queryKey: ["org", "family-invoices"],
    queryFn: async () => must(await supabase.from("family_invoices").select("*")),
  });
  const adjustments = useQuery({
    queryKey: ["org", "family-adjustments-all"],
    queryFn: async () => must(await supabase.from("family_adjustments").select("family_id, kind, amount, note")),
  });
  const guests = useQuery({
    queryKey: ["org", "family-guests"],
    queryFn: async () => must(await supabase.from("guests").select("known_name, family").order("known_name")),
  });
  const fetchActivity = useServerFn(listPickedActivity);
  const activity = useQuery({
    queryKey: ["org", "family-activity"],
    queryFn: () => fetchActivity(),
    refetchInterval: 60_000,
  });
  const reset = useServerFn(resetFamilyDevices);

  const [editing, setEditing] = useState<FamilyRow | null>(null);
  const [report, setReport] = useState<{ done: number; problems: string[] } | null>(null);

  const familyRows = families.data ?? [];
  const invoiceRows: InvoiceRow[] = invoices.data ?? [];
  const guestRows = guests.data ?? [];
  const seen = activity.data ?? [];

  const missing = Array.from(new Set(guestRows.map((g) => g.family.trim()).filter(Boolean))).filter(
    (name) => !familyRows.some((f) => f.name === name),
  );

  const create = useSave(async () => {
    must(
      await supabase
        .from("families")
        .insert(missing.map((name) => ({ name, access_code: generateFamilyCode() }))),
    );
  }, "Family accounts created.");

  const newCode = useSave(async (family: FamilyRow) => {
    must(
      await supabase
        .from("families")
        .update({ access_code: generateFamilyCode(), updated_at: new Date().toISOString() })
        .eq("id", family.id),
    );
  }, "New family code made.");

  const resetPhones = useSave(async (family: FamilyRow) => {
    await reset({ data: { familyId: family.id } });
  }, "That family's phones were signed out.");

  /** Removes families with their invoices and adjustments. Invoice files are deleted too. */
  const removeFamilies = useSave(async (list: FamilyRow[]) => {
    const ids = list.map((f) => f.id);
    const files = invoiceRows.filter((i) => ids.includes(i.family_id) && i.file_path).flatMap((i) => (i.file_path ? [i.file_path] : []));
    if (files.length > 0) await supabase.storage.from(BUCKET).remove(files);
    must(await supabase.from("families").delete().in("id", ids));
  }, "Deleted.");

  const bulk = useSave(async (files: File[]) => {
    const names = familyRows.map((f) => f.name);
    const problems: string[] = [];
    let done = 0;
    for (const file of files) {
      const problem = familyFileProblem(file);
      if (problem) {
        problems.push(problem);
        continue;
      }
      const family = familyRows.find((f) => f.name === matchFamilyFile(file.name, names));
      if (!family) {
        problems.push(`${file.name}: no family matches this file name.`);
        continue;
      }
      const old = invoiceRows.find((i) => i.family_id === family.id && i.kind === "hotel");
      const path = familyFilePath(family.id, "hotel", file.name);
      const up = await supabase.storage.from(BUCKET).upload(path, file, { contentType: file.type });
      if (up.error) {
        problems.push(`${file.name}: ${up.error.message}`);
        continue;
      }
      const now = new Date().toISOString();
      if (old) {
        must(await supabase.from("family_invoices").update({ file_path: path, file_name: file.name, updated_at: now }).eq("id", old.id));
        if (old.file_path) await supabase.storage.from(BUCKET).remove([old.file_path]);
      } else {
        must(await supabase.from("family_invoices").insert({ family_id: family.id, kind: "hotel", file_path: path, file_name: file.name }));
      }
      done += 1;
    }
    setReport({ done, problems });
  }, "Upload finished.");

  const loading = !families.data || !invoices.data || !guests.data || !adjustments.data;
  const adjustmentRows = adjustments.data ?? [];
  const dueFor = (familyId: string, kind: string, base: number) =>
    effectiveDue(base, adjustmentRows.filter((a) => a.family_id === familyId && a.kind === kind));
  const totals = invoiceRows.reduce(
    (a, i) => ({ due: a.due + dueFor(i.family_id, i.kind, i.amount_due), received: a.received + i.amount_received }),
    { due: 0, received: 0 },
  );

  return (
    <div className="space-y-6">
      <PageTitle title="Families" lead="Family codes, invoices and who has opened the app." />
      {loading ? (
        <SkeletonCards />
      ) : (
        <>
          <section className="panel grid gap-4 p-5 sm:grid-cols-4">
            <Stat label="Families" value={String(familyRows.length)} />
            <Stat label="Total due" value={formatRupees(totals.due)} />
            <Stat label="Received" value={formatRupees(totals.received)} />
            <Stat label="Outstanding" value={formatRupees(Math.max(totals.due - totals.received, 0))} />
          </section>

          <section className="panel space-y-3 p-5">
            <h2 className="text-xl font-semibold">Set up</h2>
            <div className="flex flex-wrap items-center gap-3">
              {familyRows.length > 0 ? (
                <ConfirmButton
                  label="Delete all family accounts"
                  title={`Delete all ${familyRows.length} family accounts?`}
                  description="This removes every family code with all invoices, payments, adjustments and invoice files. Heads will no longer be able to open their invoices. Guests on the Guests page are not touched. This cannot be undone."
                  confirmLabel="Delete all"
                  onConfirm={() => removeFamilies.mutate(familyRows)}
                  trigger={
                    <Button variant="outline" className="text-destructive">
                      Delete all families
                    </Button>
                  }
                />
              ) : null}
              <Button onClick={() => create.mutate(undefined)} disabled={missing.length === 0 || create.isPending}>
                <PlusCircle aria-hidden />
                {guestRows.length === 0 ? "Upload the room file on the Guests page first" : missing.length === 0 ? "All families have an account" : `Create accounts for ${missing.length} new ${missing.length === 1 ? "family" : "families"}`}
              </Button>
              <label className="inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-xl border border-border px-4 font-semibold hover:bg-accent">
                <FileUp className="h-5 w-5" aria-hidden />
                Add hotel PDFs for many families
                <Input
                  type="file"
                  multiple
                  accept="application/pdf,image/png,image/jpeg"
                  className="sr-only"
                  disabled={familyRows.length === 0 || bulk.isPending}
                  onChange={(e) => {
                    const files = Array.from(e.target.files ?? []);
                    e.target.value = "";
                    if (files.length > 0) bulk.mutate(files);
                  }}
                />
              </label>
            </div>
            <p className="text-sm text-muted-foreground">
              Accounts follow the family names in the guest list. For the bulk upload, unzip the planner's voucher ZIP and pick the PDFs; each file is matched to a family by the name at the start of the file name.
            </p>
            {report ? (
              <div className="rounded-xl bg-soft p-3 text-sm">
                <p className="font-semibold">{report.done} file{report.done === 1 ? "" : "s"} uploaded.</p>
                {report.problems.length > 0 ? (
                  <ul className="mt-1 list-disc pl-5">
                    {report.problems.map((p) => (
                      <li key={p}>{p}</li>
                    ))}
                  </ul>
                ) : null}
              </div>
            ) : null}
          </section>

          {familyRows.length === 0 ? (
            <EmptyState icon={UsersRound} text="No family accounts yet. Upload the room file on the Guests page first, then create the accounts here." />
          ) : (
            <ul className="grid gap-3 lg:grid-cols-2">
              {familyRows.map((family) => {
                const members = guestRows.filter((g) => g.family.trim() === family.name);
                const opened = members.filter((m) => seen.some((s) => s.name === m.known_name && s.family === family.name));
                const notOpened = members.filter((m) => !opened.includes(m));
                const phones = seen.filter((s) => s.family === family.name && s.unlocked).length;
                const rows = invoiceRows.filter((i) => i.family_id === family.id);
                const due = rows.reduce((a, i) => a + dueFor(family.id, i.kind, i.amount_due), 0);
                const received = rows.reduce((a, i) => a + i.amount_received, 0);
                return (
                  <li key={family.id} className="panel space-y-3 p-5">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <h2 className="text-xl font-semibold">{family.name}</h2>
                        <p className="text-sm text-muted-foreground">
                          {opened.length} of {members.length} have opened the app
                        </p>
                      </div>
                      <p className="rounded-xl bg-soft px-3 py-1.5 font-mono text-lg font-bold tracking-widest" aria-label="Family code">
                        {family.access_code}
                      </p>
                    </div>
                    <ul className="flex flex-wrap gap-2">
                      {INVOICE_KINDS.map((kind) => {
                        const row = rows.find((i) => i.kind === kind);
                        const status = invoiceStatus(
                          dueFor(family.id, kind, row?.amount_due ?? 0),
                          row?.amount_received ?? 0,
                          Boolean(row?.file_path),
                          adjustmentRows.some((a) => a.family_id === family.id && a.kind === kind),
                        );
                        return (
                          <li key={kind} className="inline-flex items-center gap-2 rounded-full bg-soft px-3 py-1 text-sm font-semibold ring-1 ring-border">
                            <span className={`h-2.5 w-2.5 rounded-full ${STATUS_DOT[status]}`} aria-hidden />
                            {SHORT[kind]}: {STATUS_LABELS[status]}
                          </li>
                        );
                      })}
                    </ul>
                    <p className="text-sm">
                      Due {formatRupees(due)} · Received {formatRupees(received)} ·{" "}
                      <strong>Outstanding {formatRupees(Math.max(due - received, 0))}</strong>
                    </p>
                    <p className="flex items-center gap-2 text-sm text-muted-foreground">
                      <Smartphone className="h-4 w-4" aria-hidden />
                      Head's phones open: {phones} of {MAX_HEAD_DEVICES}
                    </p>
                    {notOpened.length > 0 ? (
                      <details className="text-sm">
                        <summary className="min-h-8 cursor-pointer font-semibold">Not opened yet ({notOpened.length})</summary>
                        <p className="mt-1 text-muted-foreground">{notOpened.map((m) => m.known_name).join(", ")}</p>
                      </details>
                    ) : null}
                    <div className="flex flex-wrap gap-2">
                      <Button size="sm" onClick={() => setEditing(family)}>
                        <Pencil aria-hidden /> Invoices
                      </Button>
                      <Button size="sm" variant="outline" onClick={() => void copyCode(family)}>
                        <Copy aria-hidden /> Copy code message
                      </Button>
                      <ConfirmButton
                        label={`New code for ${family.name}`}
                        title="Make a new family code?"
                        description="The old code stops working. Phones that are already open stay open; use Sign out phones to close them. You will need to send the new code to the head."
                        confirmLabel="Make a new code"
                        onConfirm={() => newCode.mutate(family)}
                        trigger={
                          <Button size="sm" variant="outline">
                            <KeyRound aria-hidden /> New code
                          </Button>
                        }
                      />
                      <ConfirmButton
                        label={`Delete ${family.name} family account`}
                        title={`Delete the ${family.name} account?`}
                        description="This removes the family code, its invoices, payments and adjustments, and any invoice file. The family head will no longer be able to open it. This cannot be undone."
                        confirmLabel="Delete account"
                        onConfirm={() => removeFamilies.mutate([family])}
                        trigger={
                          <Button size="sm" variant="ghost" className="text-destructive">
                            Delete
                          </Button>
                        }
                      />
                      <ConfirmButton
                        label={`Sign out phones for ${family.name}`}
                        title="Sign out this family's phones?"
                        description="Every phone that has opened this family's invoices will ask for the code again. Use this when the head changes phone."
                        confirmLabel="Sign out phones"
                        onConfirm={() => resetPhones.mutate(family)}
                        trigger={
                          <Button size="sm" variant="ghost">
                            Sign out phones
                          </Button>
                        }
                      />
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </>
      )}
      {editing ? (
        <FamilyEditor
          family={familyRows.find((f) => f.id === editing.id) ?? editing}
          invoices={invoiceRows.filter((i) => i.family_id === editing.id)}
          onClose={() => setEditing(null)}
        />
      ) : null}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-sm text-muted-foreground">{label}</p>
      <p className="text-2xl font-semibold">{value}</p>
    </div>
  );
}