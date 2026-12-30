import { createFileRoute } from "@tanstack/react-router";
import { CalendarPlus, CalendarX } from "lucide-react";
import { toast } from "sonner";

import { useNowMs } from "@/components/app/Countdown";
import { EventCard } from "@/components/app/EventCard";
import { Chip, ChipRow, EmptyState, PageTitle, SkeletonCards } from "@/components/app/ui";
import { Button } from "@/components/ui/button";
import { buildIcs, downloadText } from "@/lib/calendar";
import { useGuest } from "@/lib/guest-store";
import { asText, pageHead } from "@/lib/route-utils";
import { DAYS, dayLabel, dayLongLabel, indiaDate } from "@/lib/wedding";

export const Route = createFileRoute("/events")({
  validateSearch: (s: Record<string, unknown>): { day?: string } => {
    const day = asText(s["day"]);
    return day ? { day } : {};
  },
  head: () => pageHead("Events", "Day by day plan for 19 to 22 December, with times and places."),
  component: Events,
});

function Events() {
  const { data } = useGuest();
  const search = Route.useSearch();
  const navigate = Route.useNavigate();
  const now = useNowMs(60_000);

  if (!data) return <SkeletonCards count={4} />;
  const days = [...new Set([...DAYS, ...data.events.map((e) => e.day)])].toSorted();
  const today = now === null ? null : indiaDate(now);
  const day =
    search.day && days.includes(search.day)
      ? search.day
      : today && days.includes(today)
        ? today
        : (days[0] ?? "");
  const events = data.events.filter((e) => e.day === day);

  const addAll = () => {
    downloadText(buildIcs(data.events, new Date()), "sean-karen-wedding.ics", "text/calendar;charset=utf-8");
    toast.success("Calendar file downloaded. Open it to add the events.");
  };

  return (
    <div>
      <PageTitle
        title="Events"
        lead="All times are India time."
        action={
          <Button variant="outline" onClick={addAll} disabled={data.events.length === 0}>
            <CalendarPlus aria-hidden />
            Add all to my calendar
          </Button>
        }
      />
      <ChipRow>
        {days.map((d) => (
          <Chip key={d} active={d === day} onClick={() => void navigate({ to: ".", search: { day: d }, replace: true })}>
            {dayLabel(d)}
          </Chip>
        ))}
      </ChipRow>
      <h2 className="mb-3 text-2xl font-semibold">{dayLongLabel(day)}</h2>
      {events.length === 0 ? (
        <EmptyState icon={CalendarX} text="Nothing is planned for this day yet." />
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {events.map((e) => (
            <EventCard key={e.id} event={e} />
          ))}
        </div>
      )}
    </div>
  );
}
