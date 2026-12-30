import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";

import { Field, PageTitle, SkeletonCards } from "@/components/app/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { supabase } from "@/integrations/supabase/client";
import { must, useSave } from "@/lib/organiser";

export const Route = createFileRoute("/_authenticated/organiser/getting-there")({
  component: GettingThereAdmin,
});

type PlaceValues = { key: string; name: string; address: string; maps_url: string };

function PlaceForm({ heading, initial }: { heading: string; initial: PlaceValues }) {
  const [values, setValues] = useState(initial);
  const save = useSave(
    async (v: PlaceValues) =>
      must(
        await supabase
          .from("getting_there")
          .upsert({ ...v, name: v.name.trim(), address: v.address.trim(), maps_url: v.maps_url.trim(), is_sample: false }, { onConflict: "key" }),
      ),
    `${heading} saved.`,
  );
  return (
    <form
      className="panel space-y-4 p-5"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate(values);
      }}
    >
      <h2 className="text-2xl font-semibold">{heading}</h2>
      <Field label="Name">
        <Input value={values.name} onChange={(e) => setValues({ ...values, name: e.target.value })} maxLength={120} />
      </Field>
      <Field label="Address">
        <Textarea value={values.address} onChange={(e) => setValues({ ...values, address: e.target.value })} rows={3} maxLength={400} />
      </Field>
      <Field label="Google Maps link (optional)" hint="Leave empty to search Google Maps for the address instead.">
        <Input type="url" value={values.maps_url} onChange={(e) => setValues({ ...values, maps_url: e.target.value })} placeholder="https://maps.app.goo.gl/..." />
      </Field>
      <Button type="submit" disabled={save.isPending}>
        {save.isPending ? "Saving" : "Save"}
      </Button>
    </form>
  );
}

function ParkingForm({ initial }: { initial: string }) {
  const [notes, setNotes] = useState(initial);
  const save = useSave(
    async (value: string) => must(await supabase.from("settings").update({ parking_notes: value.trim() }).eq("id", true)),
    "Parking notes saved.",
  );
  return (
    <form
      className="panel space-y-4 p-5 lg:col-span-2"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate(notes);
      }}
    >
      <h2 className="text-2xl font-semibold">Own vehicle? Parking notes</h2>
      <Field label="Parking notes">
        <Textarea value={notes} onChange={(e) => setNotes(e.target.value)} rows={4} maxLength={1000} />
      </Field>
      <Button type="submit" disabled={save.isPending}>
        {save.isPending ? "Saving" : "Save"}
      </Button>
    </form>
  );
}

function GettingThereAdmin() {
  const data = useQuery({
    queryKey: ["org", "getting-there"],
    queryFn: async () => {
      const [places, settings] = await Promise.all([
        supabase.from("getting_there").select("*"),
        supabase.from("settings").select("parking_notes").maybeSingle(),
      ]);
      return { places: must(places) ?? [], parking: must(settings)?.parking_notes ?? "" };
    },
  });
  if (!data.data) return <SkeletonCards />;
  const place = (key: string): PlaceValues => {
    const row = data.data.places.find((p) => p.key === key);
    return { key, name: row?.name ?? "", address: row?.address ?? "", maps_url: row?.maps_url ?? "" };
  };
  return (
    <div>
      <PageTitle title="Getting there" lead="Guests see these two cards with map buttons." />
      <div className="grid gap-4 lg:grid-cols-2">
        <PlaceForm heading="Where guests stay (Nihara Resort and Spa)" initial={place("resort")} />
        <PlaceForm heading="Wedding venue" initial={place("venue")} />
        <ParkingForm initial={data.data.parking} />
      </div>
    </div>
  );
}
