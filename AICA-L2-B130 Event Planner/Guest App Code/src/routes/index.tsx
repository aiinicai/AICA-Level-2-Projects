import { createFileRoute, Link, type LinkProps } from "@tanstack/react-router";
import { Bus, CalendarDays, CalendarX, ChevronRight, Compass, Map, Megaphone, UserRound, type LucideIcon } from "lucide-react";
import { useState } from "react";

import { useNowMs } from "@/components/app/Countdown";
import { EventCard } from "@/components/app/EventCard";
import { GuestPicker } from "@/components/app/GuestPicker";
import { InstallGuide } from "@/components/app/InstallGuide";
import { PushOptIn } from "@/components/app/PushOptIn";
import { HomeHero } from "@/components/app/HomeHero";
import { EmptyState, SkeletonCards } from "@/components/app/ui";
import { Button } from "@/components/ui/button";
import { useGuest } from "@/lib/guest-store";
import { pageHead } from "@/lib/route-utils";
import { allEventsOver, nextEvent } from "@/lib/next-event";
import { NOT_AT_RESORT, dayLongLabel, indiaDate, notAtResort, roomLine, roommates } from "@/lib/wedding";

// The home route ships no og:image, so serve-time hosting can inject the project's social preview.
export const Route = createFileRoute("/")({
  head: () =>
    pageHead("Home", "Your room, today's events and everything for Sean and Karen's wedding."),
  component: Index,
});

const TILES: { to: NonNullable<LinkProps["to"]>; label: string; hint: string; icon: LucideIcon }[] = [
  { to: "/events", label: "Events", hint: "What is on, day by day", icon: CalendarDays },
  { to: "/transport", label: "Transport", hint: "Wedding morning, 21 Dec", icon: Bus },
  { to: "/getting-there", label: "Getting there", hint: "Addresses and parking", icon: Compass },
  { to: "/map", label: "Resort map", hint: "Find your room", icon: Map },
];

function RoomCard() {
  const { data, me, setMe } = useGuest();
  const [picking, setPicking] = useState(false);
  const guests = data?.guests ?? [];
  const sharing = me ? roommates(me, guests) : [];
  return (
    <section className="panel p-5">
      {me ? (
        <div className="space-y-3">
          <p className="text-muted-foreground">Welcome, {me.known_name}</p>
          {notAtResort(me) ? (
            <h2 className="text-2xl font-semibold">{NOT_AT_RESORT}</h2>
          ) : (
            <>
              <h2 className="text-2xl font-semibold">Your room: {roomLine(me)}</h2>
              <p className="text-foreground">
                {sharing.length > 0
                  ? `Sharing with ${sharing.map((g) => g.known_name).join(", ")}`
                  : "No one else is listed in your room."}
              </p>
            </>
          )}
          <div className="flex flex-wrap gap-2 pt-1">
            {notAtResort(me) ? null : (
              <Button asChild>
                <Link to="/map" search={{ room: me.room }}>
                  <Map aria-hidden />
                  Show on the map
                </Link>
              </Button>
            )}
            <Button variant="outline" onClick={() => setPicking(true)}>
              Not you? Change
            </Button>
          </div>
        </div>
      ) : (
        <div className="flex flex-col items-start gap-3">
          <span className="grid h-12 w-12 place-items-center rounded-full bg-soft text-primary">
            <UserRound className="h-6 w-6" aria-hidden />
          </span>
          <h2 className="text-2xl font-semibold">Who are you?</h2>
          <p className="text-muted-foreground">Pick your name to see your room and who shares it.</p>
          <Button onClick={() => setPicking(true)} disabled={guests.length === 0}>
            Choose my name
          </Button>
        </div>
      )}
      <GuestPicker open={picking} onOpenChange={setPicking} guests={guests} onPick={setMe} />
      {me ? (
        <button type="button" className="mt-3 min-h-11 text-sm text-muted-foreground underline" onClick={() => setMe(null)}>
          Forget my name on this device
        </button>
      ) : null}
    </section>
  );
}

function Index() {
  const { data } = useGuest();
  const now = useNowMs(60_000);
  const today = now === null ? null : indiaDate(now);
  const latest = data?.announcements[0];
  const todays = data && today ? data.events.filter((e) => e.day === today) : [];
  const upcoming = data && today ? nextEvent(data.events, today) : null;
  const over = data && today ? allEventsOver(data.events, today) : false;

  return (
    <div className="space-y-6">
      <HomeHero />

      <InstallGuide compact />
      <PushOptIn compact />

      {latest ? (
        <Link
          to="/updates"
          className="press panel flex items-center gap-4 border-gold/60 p-4"
          aria-label={`Latest update: ${latest.title || latest.body}`}
        >
          <span className="grid h-12 w-12 shrink-0 place-items-center rounded-full bg-gold text-gold-foreground">
            <Megaphone className="h-6 w-6" aria-hidden />
          </span>
          <span className="min-w-0 flex-1">
            {latest.title ? <span className="block font-semibold">{latest.title}</span> : null}
            <span className="line-clamp-2 block text-foreground">{latest.body}</span>
          </span>
          <ChevronRight className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden />
        </Link>
      ) : null}

      {!data ? (
        <SkeletonCards count={2} />
      ) : (
        <div className="grid gap-6 lg:grid-cols-2 lg:items-start">
          <RoomCard />
          <section className="space-y-3">
            <div className="flex items-center justify-between gap-3">
              <h2 className="text-2xl font-semibold">
                Today{today ? `, ${dayLongLabel(today)}` : ""}
              </h2>
              <Button asChild variant="ghost" size="sm">
                <Link to="/events">All events</Link>
              </Button>
            </div>
            {todays.length > 0 ? (
              todays.map((e) => <EventCard key={e.id} event={e} />)
            ) : upcoming ? (
              <>
                <p className="text-muted-foreground">Nothing today. Coming up next:</p>
                <EventCard event={upcoming} showDay />
              </>
            ) : (
              <EmptyState
                icon={CalendarX}
                text={over ? "All the events are over. Thank you for celebrating with us." : "The events will appear here soon."}
              />
            )}
          </section>
        </div>
      )}

      <nav aria-label="Shortcuts" className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {TILES.map((tile) => (
          <Link key={tile.label} to={tile.to} className="press panel flex min-h-36 flex-col justify-between gap-4 p-4 hover:border-primary/50">
            <span className="grid h-12 w-12 place-items-center rounded-2xl bg-soft text-primary">
              <tile.icon className="h-6 w-6" aria-hidden />
            </span>
            <span>
              <span className="block font-display text-lg font-semibold">{tile.label}</span>
              <span className="block text-sm text-muted-foreground">{tile.hint}</span>
            </span>
          </Link>
        ))}
      </nav>
    </div>
  );
}
