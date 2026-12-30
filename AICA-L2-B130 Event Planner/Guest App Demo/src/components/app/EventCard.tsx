import { Link } from "@tanstack/react-router";
import { Clock, MapPin } from "lucide-react";

import { Button } from "@/components/ui/button";
import { dayLongLabel, timeRange, type WeddingEvent } from "@/lib/wedding";

/** `showDay` adds the date, for lists that mix days or show an event that is not today. */
export function EventCard({ event, showDay = false }: { event: WeddingEvent; showDay?: boolean }) {
  return (
    <article className="panel flex gap-4 p-5">
      <div className="w-1.5 shrink-0 rounded-full bg-gold" aria-hidden />
      <div className="min-w-0 flex-1 space-y-1.5">
        <p className="flex items-center gap-2 font-semibold text-primary">
          <Clock className="h-5 w-5 shrink-0" aria-hidden />
          {showDay ? `${dayLongLabel(event.day)} · ` : ""}
          {timeRange(event.start_time, event.end_time)}
        </p>
        <h3 className="text-xl font-semibold">{event.title}</h3>
        {event.place ? (
          <p className="flex items-start gap-2 text-foreground">
            <MapPin className="mt-0.5 h-5 w-5 shrink-0 text-muted-foreground" aria-hidden />
            {event.place}
          </p>
        ) : null}
        {event.notes ? <p className="text-muted-foreground">{event.notes}</p> : null}
        {event.map_place_id ? (
          <Button asChild variant="outline" size="sm" className="mr-2 mt-2">
            <Link to="/map" search={{ place: event.map_place_id }}>
              <MapPin aria-hidden />
              Show on resort map
            </Link>
          </Button>
        ) : null}
        {event.map_url ? (
          <Button asChild variant="outline" size="sm" className="mt-2">
            <a href={event.map_url} target="_blank" rel="noreferrer">
              <MapPin aria-hidden />
              Open map
            </a>
          </Button>
        ) : null}
      </div>
    </article>
  );
}
