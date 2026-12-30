import { FileText, Plus, Trash2, Upload } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Field, VegMark } from "@/components/app/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { supabase } from "@/integrations/supabase/client";
import type { Course } from "@/lib/wedding";

export type MealDraft = {
  id: string | null;
  tab: string;
  title: string;
  time_text: string;
  place: string;
  note: string;
  courses: Course[];
  file_path: string | null;
  file_name: string | null;
  sort: number;
};

export const MENU_BUCKET = "wedding-files";

/** Title, time, place, courses with vegetarian markers, and an optional photo or PDF. */
export function MealFields({
  draft,
  tabs,
  onChange,
}: {
  draft: MealDraft;
  tabs: string[];
  onChange: (patch: Partial<MealDraft>) => void;
}) {
  const [uploading, setUploading] = useState(false);

  const setCourse = (index: number, course: Course) =>
    onChange({ courses: draft.courses.map((c, i) => (i === index ? course : c)) });

  const upload = async (file: File | undefined) => {
    if (!file) return;
    setUploading(true);
    const safe = file.name.replace(/[^a-zA-Z0-9._-]+/g, "-").slice(-80);
    const path = `menus/${Date.now()}-${safe}`;
    const { error } = await supabase.storage.from(MENU_BUCKET).upload(path, file, { contentType: file.type });
    setUploading(false);
    if (error) {
      toast.error(`The file did not upload. ${error.message}`);
      return;
    }
    onChange({ file_path: path, file_name: file.name });
    toast.success("File uploaded. Save the meal to keep it.");
  };

  return (
    <>
      <Field label="Tab" hint="For example Breakfast, 20 Dec or 21 Dec. A new name adds a new tab.">
        <Input value={draft.tab} onChange={(e) => onChange({ tab: e.target.value })} list="meal-tabs" required maxLength={30} />
      </Field>
      <datalist id="meal-tabs">
        {tabs.map((t) => (
          <option key={t} value={t} />
        ))}
      </datalist>
      <Field label="Title">
        <Input value={draft.title} onChange={(e) => onChange({ title: e.target.value })} required maxLength={120} />
      </Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Time">
          <Input value={draft.time_text} onChange={(e) => onChange({ time_text: e.target.value })} placeholder="12:30 pm" maxLength={80} />
        </Field>
        <Field label="Place">
          <Input value={draft.place} onChange={(e) => onChange({ place: e.target.value })} maxLength={120} />
        </Field>
      </div>
      <Field label="Badge (optional)" hint='For example "Included in your stay".'>
        <Input value={draft.note} onChange={(e) => onChange({ note: e.target.value })} maxLength={80} />
      </Field>

      <div className="space-y-3">
        <p className="font-semibold">Courses and dishes</p>
        {draft.courses.map((course, ci) => (
          <div key={ci} className="space-y-2 rounded-xl border border-border p-3">
            <div className="grid grid-cols-[minmax(0,1fr)_auto] gap-2">
              <Input aria-label={`Course ${ci + 1} name`} placeholder="Course, e.g. Starters" value={course.name} onChange={(e) => setCourse(ci, { ...course, name: e.target.value })} />
              <Button type="button" variant="ghost" size="icon" aria-label={`Remove course ${ci + 1}`} onClick={() => onChange({ courses: draft.courses.filter((_, i) => i !== ci) })}>
                <Trash2 aria-hidden />
              </Button>
            </div>
            {course.dishes.map((dish, di) => (
              <div key={di} className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-2">
                <button
                  type="button"
                  className="press grid h-11 w-11 place-items-center rounded-xl border border-border"
                  aria-label={`Dish ${di + 1} is ${dish.veg ? "vegetarian" : "non-vegetarian"}. Tap to change.`}
                  onClick={() => setCourse(ci, { ...course, dishes: course.dishes.map((d, i) => (i === di ? { ...d, veg: !d.veg } : d)) })}
                >
                  <VegMark veg={dish.veg} />
                </button>
                <Input
                  aria-label={`Course ${ci + 1} dish ${di + 1}`}
                  placeholder="Dish name"
                  value={dish.name}
                  onChange={(e) => setCourse(ci, { ...course, dishes: course.dishes.map((d, i) => (i === di ? { ...d, name: e.target.value } : d)) })}
                />
                <Button type="button" variant="ghost" size="icon" aria-label={`Remove dish ${di + 1}`} onClick={() => setCourse(ci, { ...course, dishes: course.dishes.filter((_, i) => i !== di) })}>
                  <Trash2 aria-hidden />
                </Button>
              </div>
            ))}
            <Button type="button" variant="outline" size="sm" onClick={() => setCourse(ci, { ...course, dishes: [...course.dishes, { name: "", veg: true }] })}>
              <Plus aria-hidden />
              Add dish
            </Button>
          </div>
        ))}
        <Button type="button" variant="outline" size="sm" onClick={() => onChange({ courses: [...draft.courses, { name: "", dishes: [{ name: "", veg: true }] }] })}>
          <Plus aria-hidden />
          Add course
        </Button>
      </div>

      <div className="space-y-2">
        <p className="font-semibold">Menu photo or PDF (optional)</p>
        {draft.file_name ? (
          <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-2 rounded-xl border border-border p-3">
            <span className="flex min-w-0 items-center gap-2">
              <FileText className="h-5 w-5 shrink-0 text-primary" aria-hidden />
              <span className="truncate">{draft.file_name}</span>
            </span>
            <Button type="button" variant="ghost" size="sm" onClick={() => onChange({ file_path: null, file_name: null })}>
              Remove file
            </Button>
          </div>
        ) : null}
        <label className="press flex min-h-12 cursor-pointer items-center justify-center gap-2 rounded-xl border border-dashed border-input bg-card px-4 font-semibold">
          <Upload className="h-5 w-5" aria-hidden />
          {uploading ? "Uploading" : draft.file_name ? "Replace file" : "Choose a photo or PDF"}
          <input
            type="file"
            accept="image/*,application/pdf"
            className="sr-only"
            disabled={uploading}
            onChange={(e) => {
              void upload(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
        </label>
      </div>
      <Field label="Position" hint="Lower numbers show first.">
        <Input type="number" value={draft.sort} onChange={(e) => onChange({ sort: Number(e.target.value) || 0 })} />
      </Field>
    </>
  );
}
