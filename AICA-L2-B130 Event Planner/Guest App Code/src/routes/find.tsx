import { createFileRoute, Link } from "@tanstack/react-router";
import { ArrowLeft, BedDouble, ChevronRight, Map, Search, SearchX, Users } from "lucide-react";
import { useState } from "react";

import { EmptyState, PageTitle, SkeletonCards } from "@/components/app/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useGuest } from "@/lib/guest-store";
import { asText, pageHead } from "@/lib/route-utils";
import { NIGHTS, NOT_AT_RESORT, formatStays, notAtResort, roommates, searchGuests, type Guest } from "@/lib/wedding";

export const Route = createFileRoute("/find")({
  validateSearch: (s: Record<string, unknown>): { q?: string; guest?: string } => {
    const q = asText(s["q"]);
    const guest = asText(s["guest"]);
    return { ...(q ? { q } : {}), ...(guest ? { guest } : {}) };
  },
  head: () => pageHead("Find a guest", "Search the family by name to see their room and nights."),
  component: Find,
});

function GuestDetail({ guest, all, q }: { guest: Guest; all: Guest[]; q: string | undefined }) {
  const sharing = roommates(guest, all);
  const away = notAtResort(guest);
  return (
    <div className="space-y-5">
      <Button asChild variant="ghost" size="sm">
        <Link to="/find" search={q ? { q } : {}}>
          <ArrowLeft aria-hidden />
          Back to search
        </Link>
      </Button>
      <section className="panel space-y-4 p-5">
        <div>
          <h1 className="text-3xl font-semibold">{guest.known_name}</h1>
          <p className="text-muted-foreground">
            {[guest.official_name, guest.family ? `${guest.family} family` : ""].filter(Boolean).join(" · ")}
          </p>
        </div>
        {away ? (
          <p className="rounded-2xl bg-soft p-4 text-lg font-semibold">{NOT_AT_RESORT}</p>
        ) : (
        <div className="flex items-center gap-4 rounded-2xl bg-soft p-4">
          <BedDouble className="h-8 w-8 shrink-0 text-primary" aria-hidden />
          <div>
            <p className="font-display text-2xl font-semibold">Room {guest.room || "to be confirmed"}</p>
            <p className="text-foreground">{guest.room_type}</p>
            <p className="text-muted-foreground">Nights: {formatStays(guest.stays)}</p>
          </div>
        </div>
        )}
        {away ? null : (
        <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {NIGHTS.map((night, i) => {
            const room = guest.stays[i] ?? "";
            return (
              <div key={night} className="rounded-xl border border-border p-3 text-center">
                <dt className="text-sm text-muted-foreground">{night} Dec</dt>
                <dd className="font-semibold">{room ? `Room ${room}` : "Not staying"}</dd>
              </div>
            );
          })}
        </dl>
        )}
        {away ? null : (
        <Button asChild size="lg" className="w-full sm:w-auto">
          <Link to="/map" search={guest.room ? { room: guest.room } : {}}>
            <Map aria-hidden />
            Show on the map
          </Link>
        </Button>
        )}
      </section>

      {away ? null : (
      <section className="panel p-5">
        <h2 className="mb-3 flex items-center gap-2 text-xl font-semibold">
          <Users className="h-5 w-5 text-primary" aria-hidden />
          Also in this room
        </h2>
        {sharing.length === 0 ? (
          <p className="text-muted-foreground">No one else is listed in this room.</p>
        ) : (
          <ul className="divide-y divide-border">
            {sharing.map((g) => (
              <li key={g.id} className="min-w-0">
                <Link to="/find" search={{ ...(q ? { q } : {}), guest: g.id }} className="flex min-h-14 items-center justify-between gap-3 py-2">
                  <span>
                    <span className="block font-semibold">{g.known_name}</span>
                    <span className="block text-sm text-muted-foreground">Nights: {formatStays(g.stays)}</span>
                  </span>
                  <ChevronRight className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden />
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
      )}
    </div>
  );
}

function Find() {
  const { data } = useGuest();
  const search = Route.useSearch();
  const navigate = Route.useNavigate();
  const [text, setText] = useState(search.q ?? "");

  if (!data) return <SkeletonCards count={4} />;
  const picked = search.guest ? data.guests.find((g) => g.id === search.guest) : undefined;
  if (picked) return <GuestDetail guest={picked} all={data.guests} q={search.q} />;

  const results = searchGuests(data.guests, text);
  return (
    <div>
      <PageTitle title="Find a guest" lead="Search by the name you know them by, or their full name." />
      <div className="relative mb-5">
        <Search className="pointer-events-none absolute left-4 top-1/2 h-6 w-6 -translate-y-1/2 text-muted-foreground" aria-hidden />
        <Input
          type="search"
          value={text}
          onChange={(e) => {
            const value = e.target.value;
            setText(value);
            void navigate({ to: ".", search: value.trim() ? { q: value } : {}, replace: true });
          }}
          placeholder="Type a name"
          aria-label="Search guests by name"
          className="h-14 pl-13 text-lg"
        />
      </div>
      {results.length === 0 ? (
        <EmptyState icon={SearchX} text={`No guest matches "${text.trim()}". Try a shorter part of the name.`} />
      ) : (
        <>
          <p className="mb-3 text-muted-foreground">
            {results.length} {results.length === 1 ? "guest" : "guests"}
          </p>
          <ul className="grid gap-3 lg:grid-cols-2">
            {results.map((g) => (
              <li key={g.id} className="min-w-0">
                <Link
                  to="/find"
                  search={{ ...(text.trim() ? { q: text } : {}), guest: g.id }}
                  className="press panel flex min-h-20 items-center gap-4 p-4 hover:border-primary/50"
                >
                  <span className="grid h-14 w-14 shrink-0 place-items-center rounded-2xl bg-soft font-display text-lg font-semibold text-primary">
                    {notAtResort(g) ? "–" : g.room || "?"}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block text-lg font-semibold">{g.known_name}</span>
                    {g.official_name ? <span className="block text-sm text-muted-foreground">{g.official_name}</span> : null}
                    <span className="block text-muted-foreground">
                      {[g.family ? `${g.family} family` : "", g.room_type].filter(Boolean).join(" · ")}
                    </span>
                    <span className="block text-sm text-muted-foreground">
                      {notAtResort(g) ? NOT_AT_RESORT : `Nights: ${formatStays(g.stays)}`}
                    </span>
                  </span>
                  <ChevronRight className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden />
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
