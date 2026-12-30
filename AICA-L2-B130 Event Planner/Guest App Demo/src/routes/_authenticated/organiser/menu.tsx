import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { FileText, Pencil, Plus, UtensilsCrossed } from "lucide-react";
import { useState } from "react";

import { EmptyState, Field, PageTitle, SkeletonCards, VegMark } from "@/components/app/ui";
import { ConfirmButton, FormDialog, SampleTag } from "@/components/organiser/kit";
import { MENU_BUCKET, MealFields, type MealDraft } from "@/components/organiser/MealForm";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { supabase } from "@/integrations/supabase/client";
import { must, useSave } from "@/lib/organiser";
import { coursesSchema } from "@/lib/wedding";

export const Route = createFileRoute("/_authenticated/organiser/menu")({
  component: MenuAdmin,
});

function AllergyForm({ initial }: { initial: string }) {
  const [note, setNote] = useState(initial);
  const save = useSave(
    async (value: string) => must(await supabase.from("settings").update({ allergy_note: value.trim() }).eq("id", true)),
    "Allergy line saved.",
  );
  return (
    <form
      className="panel mb-6 grid gap-3 p-5 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-end"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate(note);
      }}
    >
      <Field label="Line shown under every menu">
        <Input value={note} onChange={(e) => setNote(e.target.value)} maxLength={200} />
      </Field>
      <Button type="submit" variant="outline" disabled={save.isPending}>
        Save line
      </Button>
    </form>
  );
}

function MenuAdmin() {
  const data = useQuery({
    queryKey: ["org", "meals"],
    queryFn: async () => {
      const [meals, settings] = await Promise.all([
        supabase.from("meals").select("*").order("sort").order("created_at"),
        supabase.from("settings").select("allergy_note").maybeSingle(),
      ]);
      return { meals: must(meals), allergy: must(settings)?.allergy_note ?? "" };
    },
  });
  const [draft, setDraft] = useState<MealDraft | null>(null);
  const rows = data.data?.meals ?? [];
  const tabs = [...new Set(rows.map((r) => r.tab))];

  const save = useSave(async (d: MealDraft) => {
    const before = rows.find((r) => r.id === d.id)?.file_path ?? null;
    const { id, ...fields } = d;
    const values = {
      ...fields,
      tab: d.tab.trim(),
      title: d.title.trim(),
      courses: d.courses
        .map((c) => ({ name: c.name.trim(), dishes: c.dishes.filter((x) => x.name.trim()) }))
        .filter((c) => c.name || c.dishes.length > 0),
    };
    if (id) must(await supabase.from("meals").update(values).eq("id", id));
    else must(await supabase.from("meals").insert(values));
    if (before && before !== d.file_path) await supabase.storage.from(MENU_BUCKET).remove([before]);
    setDraft(null);
  }, "Meal saved.");

  const remove = useSave(async (id: string) => {
    const path = rows.find((r) => r.id === id)?.file_path;
    must(await supabase.from("meals").delete().eq("id", id));
    if (path) await supabase.storage.from(MENU_BUCKET).remove([path]);
  }, "Meal deleted.");

  return (
    <div>
      <PageTitle
        title="Menu"
        action={
          <Button onClick={() => setDraft({ id: null, tab: tabs[0] ?? "Breakfast", title: "", time_text: "", place: "", note: "", courses: [{ name: "Starters", dishes: [{ name: "", veg: true }] }], file_path: null, file_name: null, sort: rows.length })}>
            <Plus aria-hidden />
            Add meal
          </Button>
        }
      />
      {!data.data ? (
        <SkeletonCards />
      ) : (
        <>
          <AllergyForm initial={data.data.allergy} />
          {rows.length === 0 ? (
            <EmptyState icon={UtensilsCrossed} text="No meals yet. Add breakfast first." />
          ) : (
            <ul className="grid gap-3 lg:grid-cols-2 lg:items-start">
              {rows.map((r) => {
                const courses = coursesSchema.safeParse(r.courses).data ?? [];
                return (
                  <li key={r.id} className="panel grid min-w-0 grid-cols-[minmax(0,1fr)_auto] gap-3 p-4">
                    <div className="min-w-0 space-y-1">
                      <p className="flex flex-wrap items-center gap-2 text-sm">
                        <span className="rounded-full bg-soft px-3 py-1 font-semibold">{r.tab}</span>
                        {r.is_sample ? <SampleTag /> : null}
                      </p>
                      <h2 className="text-lg font-semibold">{r.title}</h2>
                      <p className="text-muted-foreground">{[r.time_text, r.place, r.note].filter(Boolean).join(" · ")}</p>
                      {courses.map((c) => (
                        <div key={c.name}>
                          <p className="font-semibold text-primary">{c.name}</p>
                          <ul className="space-y-1">
                            {c.dishes.map((d) => (
                              <li key={d.name} className="flex items-center gap-2">
                                <VegMark veg={d.veg} />
                                {d.name}
                              </li>
                            ))}
                          </ul>
                        </div>
                      ))}
                      {r.file_name ? (
                        <p className="flex items-center gap-2 text-muted-foreground">
                          <FileText className="h-5 w-5 shrink-0" aria-hidden />
                          <span className="truncate">{r.file_name}</span>
                        </p>
                      ) : null}
                    </div>
                    <div className="flex flex-col">
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={`Edit ${r.title}`}
                        onClick={() => setDraft({ id: r.id, tab: r.tab, title: r.title, time_text: r.time_text, place: r.place, note: r.note, courses, file_path: r.file_path, file_name: r.file_name, sort: r.sort })}
                      >
                        <Pencil aria-hidden />
                      </Button>
                      <ConfirmButton label={`Delete ${r.title}`} title="Delete this meal?" description={r.title} confirmLabel="Delete" onConfirm={() => remove.mutate(r.id)} />
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </>
      )}

      {draft ? (
        <FormDialog
          open
          onOpenChange={(open) => !open && setDraft(null)}
          title={draft.id ? "Edit meal" : "Add meal"}
          saving={save.isPending}
          onSubmit={() => draft.title.trim() && draft.tab.trim() && save.mutate(draft)}
        >
          <MealFields draft={draft} tabs={tabs} onChange={(patch) => setDraft((d) => (d ? { ...d, ...patch } : d))} />
        </FormDialog>
      ) : null}
    </div>
  );
}
