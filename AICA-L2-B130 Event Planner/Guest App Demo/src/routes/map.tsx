import { createFileRoute } from "@tanstack/react-router";
import { MapPinOff } from "lucide-react";

import { ResortMap, type OverviewPin } from "@/components/app/ResortMap";
import { PageTitle, SkeletonCards, selectClass } from "@/components/app/ui";
import { useGuest } from "@/lib/guest-store";
import { asText, pageHead } from "@/lib/route-utils";
import { roomsOf } from "@/lib/wedding";

type MapSearch = { room?: string; place?: string; all?: true };

/** A place named like a room ("101" or "Room 101") stands in for that room until the room has its own pin. */
const ROOM_LIKE = /^(room\s*)?\d+[a-z]?$/i;
const roomOfLabel = (label: string): string => label.trim().replace(/^room\s*/i, "").toLowerCase();

export const Route = createFileRoute("/map")({
  validateSearch: (s: Record<string, unknown>): MapSearch => {
    const place = asText(s["place"]);
    if (place) return { place };
    const room = asText(s["room"]);
    if (room) return { room };
    // The router parses "?all=true" back into the boolean true, which asText would drop, so accept both forms.
    const all = s["all"];
    return all === true || all === "true" || all === 1 || all === "1" ? { all: true } : {};
  },
  head: () => pageHead("Resort map", "Site map of Nihari Resort and Spa with your room and key places marked."),
  component: MapPage,
});

function MapPage() {
  const { data, me } = useGuest();
  const search = Route.useSearch();
  const navigate = Route.useNavigate();
  if (!data) return <SkeletonCards count={1} />;

  const rooms = [...new Set(data.guests.flatMap((g) => roomsOf(g)))].toSorted((a, b) =>
    a.localeCompare(b, undefined, { numeric: true }),
  );
  const place = search.place ? (data.mapPlaces.find((p) => p.id === search.place) ?? null) : null;
  const room = search.place || search.all ? "" : (search.room ?? me?.room ?? "");
  const stand = room ? data.mapPlaces.find((p) => ROOM_LIKE.test(p.label.trim()) && roomOfLabel(p.label) === room.trim().toLowerCase()) : undefined;
  const roomPin = data.positions.find((p) => p.room === room) ?? (stand ? { room, x: stand.x, y: stand.y, rotation: stand.rotation } : null);
  const shownPlaces = data.mapPlaces.filter((p) => !(ROOM_LIKE.test(p.label.trim()) && rooms.some((r) => r.toLowerCase() === roomOfLabel(p.label))));
  const pin = place
    ? { label: place.label, x: place.x, y: place.y, rotation: place.rotation }
    : roomPin
      ? { label: `Room ${roomPin.room}`, x: roomPin.x, y: roomPin.y, rotation: roomPin.rotation }
      : null;
  const everything: OverviewPin[] = [
    ...data.positions.map((p) => ({ label: p.room, x: p.x, y: p.y, value: `room:${p.room}` })),
    ...shownPlaces.map((p) => ({ label: p.label, x: p.x, y: p.y, value: `place:${p.id}` })),
  ];
  const value = place ? `place:${place.id}` : room ? `room:${room}` : "";

  const choose = (next: string) => {
    const [kind, ...rest] = next.split(":");
    const id = rest.join(":");
    const to: MapSearch = !id ? { all: true } : kind === "place" ? { place: id } : { room: id };
    void navigate({ to: ".", search: to, replace: true });
  };

  return (
    <div>
      <PageTitle title="Resort map" lead="Pinch or scroll to zoom, drag to move around." />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <label className="flex items-center gap-3">
          <span className="font-semibold">Show</span>
          <select className={`${selectClass} w-56`} value={value} onChange={(e) => choose(e.target.value)}>
            <option value="">Everything</option>
            {shownPlaces.length > 0 ? (
              <optgroup label="Places">
                {shownPlaces.map((p) => (
                  <option key={p.id} value={`place:${p.id}`}>
                    {p.label}
                  </option>
                ))}
              </optgroup>
            ) : null}
            <optgroup label="Rooms">
              {rooms.map((r) => (
                <option key={r} value={`room:${r}`}>
                  Room {r}
                </option>
              ))}
            </optgroup>
          </select>
        </label>
        {room && !roomPin ? (
          <p className="flex items-center gap-2 text-muted-foreground">
            <MapPinOff className="h-5 w-5 shrink-0" aria-hidden />
            Room {room} is not marked on the map yet.
          </p>
        ) : null}
      </div>
      {place?.note ? <p className="mb-3 text-lg">{place.note}</p> : null}
      <ResortMap pin={pin} pins={everything} onPick={choose} />
      {!pin ? <p className="mt-3 text-muted-foreground">Tap any marker to zoom to it.</p> : null}
    </div>
  );
}