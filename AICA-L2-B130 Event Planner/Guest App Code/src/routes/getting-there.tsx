import { createFileRoute } from "@tanstack/react-router";
import { Car, Copy, MapPin, Navigation } from "lucide-react";
import { toast } from "sonner";

import { PageTitle, SkeletonCards } from "@/components/app/ui";
import { Button } from "@/components/ui/button";
import { useGuest } from "@/lib/guest-store";
import { pageHead } from "@/lib/route-utils";
import { mapsLink, type Place } from "@/lib/wedding";

export const Route = createFileRoute("/getting-there")({
  head: () => pageHead("Getting there", "Map links and addresses for where you are staying and for the wedding venue."),
  component: GettingThere,
});

function PlaceCard({ place, label, fallbackName }: { place: Place | undefined; label: string; fallbackName: string }) {
  const link = place ? mapsLink(place) : "";
  const copy = () => {
    if (!place?.address) return;
    navigator.clipboard.writeText(place.address).then(
      () => toast.success("Address copied"),
      () => toast.error("Could not copy. Press and hold the address to copy it."),
    );
  };
  return (
    <section className="panel flex flex-col gap-4 p-5">
      <div className="flex items-start gap-3">
        <span className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-soft text-primary">
          <MapPin className="h-6 w-6" aria-hidden />
        </span>
        <div className="min-w-0">
          <p className="text-sm font-semibold uppercase tracking-wider text-gold-ink">{label}</p>
          <h2 className="text-2xl font-semibold">{place?.name || fallbackName}</h2>
        </div>
      </div>
      <p className="whitespace-pre-line text-lg">{place?.address || "The address will be added soon."}</p>
      <div className="mt-auto flex flex-wrap gap-2">
        {link ? (
          <Button asChild>
            <a href={link} target="_blank" rel="noreferrer">
              <Navigation aria-hidden />
              Open in Google Maps
            </a>
          </Button>
        ) : null}
        {place?.address ? (
          <Button variant="outline" onClick={copy}>
            <Copy aria-hidden />
            Copy address
          </Button>
        ) : null}
      </div>
    </section>
  );
}

function GettingThere() {
  const { data } = useGuest();
  if (!data) return <SkeletonCards count={2} />;
  const find = (key: string) => data.places.find((p) => p.key === key);
  return (
    <div>
      <PageTitle title="Getting there" />
      <div className="grid gap-4 lg:grid-cols-2">
        <PlaceCard place={find("resort")} label="Where you are staying" fallbackName="Nihara Resort and Spa" />
        <PlaceCard place={find("venue")} label="Wedding venue" fallbackName="To be announced" />
      </div>
      <section className="panel mt-4 p-5">
        <h2 className="mb-2 flex items-center gap-2 text-xl font-semibold">
          <Car className="h-5 w-5 text-primary" aria-hidden />
          Own vehicle? Parking notes
        </h2>
        <p className="whitespace-pre-line">
          {data.settings.parking_notes || "Parking notes will be added soon."}
        </p>
      </section>
    </div>
  );
}
