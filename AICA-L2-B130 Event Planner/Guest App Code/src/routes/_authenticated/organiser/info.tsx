import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { Info, Pencil, Plus } from "lucide-react";
import { useState } from "react";

import { EmptyState, Field, PageTitle, SkeletonCards, selectClass } from "@/components/app/ui";
import { ConfirmButton, FormDialog, ItemsEditor, SampleTag } from "@/components/organiser/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { supabase } from "@/integrations/supabase/client";
import { must, useSave } from "@/lib/organiser";
import { infoItemsSchema, type InfoItem } from "@/lib/wedding";

export const Route = createFileRoute("/_authenticated/organiser/info")({
  component: InfoAdmin,
});

type Draft = { id: string | null; title: string; kind: string; body: string; items: InfoItem[]; sort: number };

const KINDS = [
  { value: "contacts", label: "Phone numbers (tap to call)", a: "Name", b: "Phone number" },
  { value: "list", label: "List of details", a: "Label", b: "Detail" },
  { value: "faq", label: "Questions and answers", a: "Question", b: "Answer" },
  { value: "text", label: "Plain text", a: "", b: "" },
];

function InfoAdmin() {
  const list = useQuery({
    queryKey: ["org", "info"],
    queryFn: async () => must(await supabase.from("info_sections").select("*").order("sort")),
  });
  const [draft, setDraft] = useState<Draft | null>(null);

  const save = useSave(async (d: Draft) => {
    const values = {
      title: d.title.trim(),
      kind: d.kind,
      body: d.body.trim(),
      items: d.kind === "text" ? [] : d.items.filter((i) => i.label.trim() || i.value.trim()),
      sort: d.sort,
    };
    if (d.id) must(await supabase.from("info_sections").update(values).eq("id", d.id));
    else must(await supabase.from("info_sections").insert(values));
    setDraft(null);
  }, "Info section saved.");
  const remove = useSave(async (id: string) => must(await supabase.from("info_sections").delete().eq("id", id)), "Info section deleted.");

  const rows = list.data ?? [];
  const kind = KINDS.find((k) => k.value === draft?.kind);
  const set = (patch: Partial<Draft>) => setDraft((d) => (d ? { ...d, ...patch } : d));

  return (
    <div>
      <PageTitle
        title="Info pages"
        lead="Help desk numbers, check-in times, dress code, Wi-Fi, facilities and FAQs."
        action={
          <Button onClick={() => setDraft({ id: null, title: "", kind: "list", body: "", items: [{ label: "", value: "" }], sort: rows.length })}>
            <Plus aria-hidden />
            Add section
          </Button>
        }
      />
      {!list.data ? (
        <SkeletonCards />
      ) : rows.length === 0 ? (
        <EmptyState icon={Info} text="No info sections yet. Add the help desk numbers first." />
      ) : (
        <ul className="grid gap-3 lg:grid-cols-2">
          {rows.map((r) => {
            const items = infoItemsSchema.safeParse(r.items).data ?? [];
            return (
              <li key={r.id} className="panel grid min-w-0 grid-cols-[minmax(0,1fr)_auto] gap-3 p-4">
                <div className="min-w-0">
                  <h2 className="flex flex-wrap items-center gap-2 text-lg font-semibold">
                    {r.title}
                    {r.is_sample ? <SampleTag /> : null}
                  </h2>
                  <p className="text-sm text-muted-foreground">{KINDS.find((k) => k.value === r.kind)?.label ?? r.kind}</p>
                  <p className="line-clamp-2 text-muted-foreground">
                    {r.body || items.map((i) => `${i.label}: ${i.value}`).join(" · ")}
                  </p>
                </div>
                <div className="flex flex-col">
                  <Button variant="ghost" size="icon" aria-label={`Edit ${r.title}`} onClick={() => setDraft({ id: r.id, title: r.title, kind: r.kind, body: r.body, items, sort: r.sort })}>
                    <Pencil aria-hidden />
                  </Button>
                  <ConfirmButton label={`Delete ${r.title}`} title="Delete this section?" description={r.title} confirmLabel="Delete" onConfirm={() => remove.mutate(r.id)} />
                </div>
              </li>
            );
          })}
        </ul>
      )}

      {draft ? (
        <FormDialog
          open
          onOpenChange={(open) => !open && setDraft(null)}
          title={draft.id ? "Edit section" : "Add section"}
          saving={save.isPending}
          onSubmit={() => draft.title.trim() && save.mutate(draft)}
        >
          <Field label="Title">
            <Input value={draft.title} onChange={(e) => set({ title: e.target.value })} required maxLength={80} />
          </Field>
          <Field label="Type">
            <select className={selectClass} value={draft.kind} onChange={(e) => set({ kind: e.target.value })}>
              {KINDS.map((k) => (
                <option key={k.value} value={k.value}>
                  {k.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label={draft.kind === "text" ? "Text" : "Intro text (optional)"}>
            <Textarea value={draft.body} onChange={(e) => set({ body: e.target.value })} rows={draft.kind === "text" ? 6 : 2} maxLength={2000} />
          </Field>
          {kind && draft.kind !== "text" ? (
            <ItemsEditor items={draft.items} onChange={(items) => set({ items })} labelName={kind.a} valueName={kind.b} />
          ) : null}
          <Field label="Position" hint="Lower numbers show first.">
            <Input type="number" value={draft.sort} onChange={(e) => set({ sort: Number(e.target.value) || 0 })} />
          </Field>
        </FormDialog>
      ) : null}
    </div>
  );
}
