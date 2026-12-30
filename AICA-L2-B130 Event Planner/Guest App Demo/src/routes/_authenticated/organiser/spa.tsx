import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { ArrowDown, ArrowUp, FileText, Plus, Trash2, Upload } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { RichTextField } from "@/components/app/RichTextField";
import { Field, PageTitle, SkeletonCards } from "@/components/app/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { supabase } from "@/integrations/supabase/client";
import { must, useSave } from "@/lib/organiser";
import { cleanFacilities, facilitiesSchema, moveItem, SPA_LIMITS, type Facility } from "@/lib/spa";

export const Route = createFileRoute("/_authenticated/organiser/spa")({
  component: SpaAdmin,
});

const BUCKET = "wedding-files";
const MAX_PDF_BYTES = 15 * 1024 * 1024;

type SpaValues = {
  intro: string;
  location: string;
  hours: string;
  contact_name: string;
  contact_phone: string;
  contact_whatsapp: string;
  facilities: Facility[];
  file_path: string;
  file_name: string;
};

const BLANK: SpaValues = {
  intro: "",
  location: "",
  hours: "",
  contact_name: "",
  contact_phone: "",
  contact_whatsapp: "",
  facilities: [],
  file_path: "",
  file_name: "",
};

function FacilityRow({
  facility,
  index,
  count,
  onChange,
  onMove,
  onRemove,
}: {
  facility: Facility;
  index: number;
  count: number;
  onChange: (next: Facility) => void;
  onMove: (step: -1 | 1) => void;
  onRemove: () => void;
}) {
  return (
    <div className="space-y-2 rounded-xl border border-border p-3">
      <div className="grid gap-2 sm:grid-cols-[minmax(0,1fr)_minmax(0,12rem)]">
        <Input
          aria-label={`Facility ${index + 1} name`}
          placeholder="Name, for example Aromatherapy massage"
          value={facility.name}
          maxLength={SPA_LIMITS.name}
          onChange={(e) => onChange({ ...facility, name: e.target.value })}
        />
        <Input
          aria-label={`Facility ${index + 1} price`}
          placeholder="Price, for example Rs 3,000"
          value={facility.price}
          maxLength={SPA_LIMITS.price}
          onChange={(e) => onChange({ ...facility, price: e.target.value })}
        />
      </div>
      <Textarea
        aria-label={`Facility ${index + 1} details`}
        placeholder="Short description, for example 60 minutes, by appointment"
        value={facility.details}
        rows={2}
        maxLength={SPA_LIMITS.details}
        onChange={(e) => onChange({ ...facility, details: e.target.value })}
      />
      <div className="flex gap-1">
        <Button type="button" variant="ghost" size="icon" aria-label={`Move facility ${index + 1} up`} disabled={index === 0} onClick={() => onMove(-1)}>
          <ArrowUp aria-hidden />
        </Button>
        <Button type="button" variant="ghost" size="icon" aria-label={`Move facility ${index + 1} down`} disabled={index === count - 1} onClick={() => onMove(1)}>
          <ArrowDown aria-hidden />
        </Button>
        <Button type="button" variant="ghost" size="icon" aria-label={`Remove facility ${index + 1}`} onClick={onRemove}>
          <Trash2 aria-hidden />
        </Button>
      </div>
    </div>
  );
}

function SpaForm({ initial }: { initial: SpaValues }) {
  const queryClient = useQueryClient();
  const [values, setValues] = useState(initial);
  const [savedPath, setSavedPath] = useState(initial.file_path);
  const [uploading, setUploading] = useState(false);
  const set = (patch: Partial<SpaValues>) => setValues((v) => ({ ...v, ...patch }));

  const save = useSave(async (v: SpaValues) => {
    must(
      await supabase
        .from("spa")
        .update({
          intro: v.intro.trim(),
          location: v.location.trim(),
          hours: v.hours.trim(),
          contact_name: v.contact_name.trim(),
          contact_phone: v.contact_phone.trim(),
          contact_whatsapp: v.contact_whatsapp.trim(),
          facilities: cleanFacilities(v.facilities),
          file_path: v.file_path,
          file_name: v.file_name,
          updated_at: new Date().toISOString(),
        })
        .eq("id", true),
    );
    // The old PDF is only deleted after the new details are safely saved.
    if (savedPath && savedPath !== v.file_path) await supabase.storage.from(BUCKET).remove([savedPath]);
    setSavedPath(v.file_path);
    set({ facilities: cleanFacilities(v.facilities) });
    await queryClient.invalidateQueries({ queryKey: ["org", "spa"] });
  }, "Spa details saved. Guests see them the next time they open the app.");

  const upload = async (file: File | undefined) => {
    if (!file) return;
    if (file.type !== "application/pdf") {
      toast.error("Please choose a PDF file.");
      return;
    }
    if (file.size > MAX_PDF_BYTES) {
      toast.error("That PDF is over 15 MB. Please choose a smaller one.");
      return;
    }
    setUploading(true);
    const safe = file.name.replace(/[^a-zA-Z0-9._-]+/g, "-").slice(-80);
    const path = `spa/${Date.now()}-${safe}`;
    const { error } = await supabase.storage.from(BUCKET).upload(path, file, { contentType: "application/pdf" });
    setUploading(false);
    if (error) {
      toast.error(`The PDF did not upload. ${error.message}`);
      return;
    }
    // A file uploaded but not saved yet would be orphaned if replaced again, so remove it now.
    if (values.file_path && values.file_path !== savedPath) await supabase.storage.from(BUCKET).remove([values.file_path]);
    set({ file_path: path, file_name: file.name });
    toast.success("PDF uploaded. Press Save to keep it.");
  };

  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate(values);
      }}
    >
      <section className="panel space-y-4 p-5">
        <h2 className="text-2xl font-semibold">About the spa</h2>
        <Field label="Introduction" hint="A few lines guests see first.">
          <RichTextField value={values.intro} onChange={(intro) => set({ intro })} rows={4} maxLength={600} />
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Opening hours">
            <RichTextField value={values.hours} onChange={(hours) => set({ hours })} rows={3} maxLength={300} placeholder="Daily 9 am to 8 pm. Book ahead." />
          </Field>
          <Field label="Where to find it">
            <RichTextField value={values.location} onChange={(location) => set({ location })} rows={3} maxLength={200} placeholder="Behind the pool, ground floor" />
          </Field>
        </div>
      </section>

      <section className="panel space-y-4 p-5">
        <h2 className="text-2xl font-semibold">Who to contact</h2>
        <Field label="Name or role">
          <Input value={values.contact_name} onChange={(e) => set({ contact_name: e.target.value })} maxLength={80} placeholder="Spa reception" />
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Phone" hint="Guests get a Call button.">
            <Input type="tel" value={values.contact_phone} onChange={(e) => set({ contact_phone: e.target.value })} maxLength={40} placeholder="+91 ..." />
          </Field>
          <Field label="WhatsApp (optional)" hint="Include the country code, for example +91.">
            <Input type="tel" value={values.contact_whatsapp} onChange={(e) => set({ contact_whatsapp: e.target.value })} maxLength={40} placeholder="+91 ..." />
          </Field>
        </div>
      </section>

      <section className="panel space-y-3 p-5">
        <h2 className="text-2xl font-semibold">Treatments and facilities</h2>
        {values.facilities.length === 0 ? <p className="text-muted-foreground">None added yet.</p> : null}
        {values.facilities.map((f, i) => (
          <FacilityRow
            key={i}
            facility={f}
            index={i}
            count={values.facilities.length}
            onChange={(next) => set({ facilities: values.facilities.map((x, j) => (j === i ? next : x)) })}
            onMove={(step) => set({ facilities: moveItem(values.facilities, i, step) })}
            onRemove={() => set({ facilities: values.facilities.filter((_, j) => j !== i) })}
          />
        ))}
        <Button
          type="button"
          variant="outline"
          disabled={values.facilities.length >= SPA_LIMITS.facilities}
          onClick={() => set({ facilities: [...values.facilities, { name: "", details: "", price: "" }] })}
        >
          <Plus aria-hidden /> Add a treatment or facility
        </Button>
      </section>

      <section className="panel space-y-3 p-5">
        <h2 className="text-2xl font-semibold">Price list or brochure (PDF)</h2>
        {values.file_path ? (
          <p className="flex flex-wrap items-center gap-2">
            <FileText className="h-5 w-5 text-primary" aria-hidden />
            <span className="font-semibold">{values.file_name || "Spa PDF"}</span>
            <Button type="button" size="sm" variant="ghost" onClick={() => set({ file_path: "", file_name: "" })}>
              <Trash2 aria-hidden /> Remove
            </Button>
          </p>
        ) : (
          <p className="text-muted-foreground">No PDF attached.</p>
        )}
        <label className="inline-flex">
          <span className="sr-only">Choose a PDF</span>
          <Input type="file" accept="application/pdf" disabled={uploading} onChange={(e) => void upload(e.target.files?.[0])} />
        </label>
        <p className="text-sm text-muted-foreground">
          <Upload className="mr-1 inline h-4 w-4" aria-hidden />
          PDF only, up to 15 MB. Press Save below to publish it.
        </p>
      </section>

      <Button type="submit" size="lg" disabled={save.isPending || uploading}>
        {save.isPending ? "Saving" : "Save spa details"}
      </Button>
    </form>
  );
}

function SpaAdmin() {
  const data = useQuery({
    queryKey: ["org", "spa"],
    queryFn: async (): Promise<SpaValues> => {
      const row = must(await supabase.from("spa").select("*").eq("id", true).maybeSingle());
      if (!row) return BLANK;
      return {
        intro: row.intro,
        location: row.location,
        hours: row.hours,
        contact_name: row.contact_name,
        contact_phone: row.contact_phone,
        contact_whatsapp: row.contact_whatsapp,
        facilities: facilitiesSchema.safeParse(row.facilities).data ?? [],
        file_path: row.file_path,
        file_name: row.file_name,
      };
    },
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });
  return (
    <div>
      <PageTitle title="Spa" lead="Guests see this on a Spa page under More. Fill in what you have and leave the rest empty." />
      {data.data ? <SpaForm initial={data.data} /> : data.isError ? <p className="text-destructive">Could not load the spa details. Refresh the page.</p> : <SkeletonCards />}
    </div>
  );
}
