import { useQuery, useQueryClient } from "@tanstack/react-query";
import { MapPinPlus, Pencil, RotateCcw, RotateCw, Save, Trash2, Undo2 } from "lucide-react";
import { useEffect, useRef, useState, type PointerEvent } from "react";

import { MAP_URL } from "@/components/app/ResortMap";
import { Field, selectClass } from "@/components/app/ui";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { supabase } from "@/integrations/supabase/client";
import { clampAngle, emptyPlan, planSave, toPercent, type EditPlace, type Pct, type RoomPin, type SavedPlace } from "@/lib/map-edit";
import { must, useSave } from "@/lib/organiser";
import { cn } from "@/lib/utils";
import { roomsOf } from "@/lib/wedding";

type PinHandlers = {
  onPointerDown: (e: PointerEvent<HTMLElement>) => void;
  onPointerMove: (e: PointerEvent<HTMLElement>) => void;
  onPointerUp: () => void;
};

function Pin({ label, at, rotation, place, selected, edit, handlers }: { label: string; at: Pct; rotation: number; place: boolean; selected: boolean; edit: boolean; handlers: PinHandlers }) {
  return (
    <span
      {...(edit ? handlers : {})}
      role={edit ? "button" : undefined}
      aria-label={edit ? `Move ${label}` : undefined}
      className={cn(
        "absolute -translate-x-1/2 -translate-y-1/2 select-none whitespace-nowrap rounded-full border-2 px-2 text-xs font-bold shadow",
        place ? "bg-gold text-navy" : "bg-primary text-primary-foreground",
        selected ? "z-20 border-foreground ring-2 ring-gold" : "z-10 border-primary-foreground",
        edit ? "cursor-grab touch-none active:cursor-grabbing" : "pointer-events-none",
      )}
      style={{ left: `${at.x}%`, top: `${at.y}%`, transform: `translate(-50%, -50%) rotate(${rotation}deg)` }}
    >
      {label}
    </span>
  );
}

/** Edit mode: drag room pins and places around the map, add places, then save everything at once. */
export function PinEditor() {
  const client = useQueryClient();
  const data = useQuery({
    queryKey: ["org", "pins"],
    queryFn: async () => {
      const [positions, places, guests] = await Promise.all([
        supabase.from("room_positions").select("room, x, y, rotation"),
        supabase.from("map_places").select("id, label, note, x, y, rotation").order("created_at"),
        supabase.from("guests").select("room, stays"),
      ]);
      return { positions: must(positions) ?? [], places: must(places) ?? [], guests: must(guests) ?? [] };
    },
  });
  const [edit, setEdit] = useState(false);
  const [rooms, setRooms] = useState<RoomPin[]>([]);
  const [places, setPlaces] = useState<EditPlace[]>([]);
  const [seen, setSeen] = useState<typeof data.data>(undefined);
  const [selected, setSelected] = useState("");
  const [zoom, setZoom] = useState(1);
  const [newName, setNewName] = useState("");
  const stage = useRef<HTMLDivElement>(null);
  const dragging = useRef("");
  const counter = useRef(0);

  // Take the saved pins whenever they load or change on the server.
  useEffect(() => {
    if (!data.data || data.data === seen) return;
    setSeen(data.data);
    setRooms(data.data.positions.map((p) => ({ room: p.room, x: p.x, y: p.y, rotation: p.rotation })));
    setPlaces(data.data.places.map((p) => ({ ...p, isNew: false })));
  }, [data.data, seen]);

  const savedRooms: RoomPin[] = data.data?.positions ?? [];
  const savedPlaces: SavedPlace[] = data.data?.places ?? [];
  const plan = planSave({ savedRooms, rooms, savedPlaces, places });
  const dirty = !emptyPlan(plan);

  const save = useSave(async () => {
    if (plan.roomUpserts.length) must(await supabase.from("room_positions").upsert(plan.roomUpserts.map((r) => ({ ...r, is_sample: false })), { onConflict: "room" }));
    if (plan.roomDeletes.length) must(await supabase.from("room_positions").delete().in("room", plan.roomDeletes));
    if (plan.placeInserts.length) must(await supabase.from("map_places").insert(plan.placeInserts));
    for (const p of plan.placeUpdates) must(await supabase.from("map_places").update({ label: p.label, note: p.note, x: p.x, y: p.y, rotation: p.rotation }).eq("id", p.id));
    if (plan.placeDeletes.length) must(await supabase.from("map_places").delete().in("id", plan.placeDeletes));
    await client.invalidateQueries({ queryKey: ["org", "pins"] });
    setSelected("");
  }, "Map saved.");

  const discard = () => {
    setRooms(savedRooms.map((r) => ({ room: r.room, x: r.x, y: r.y, rotation: r.rotation })));
    setPlaces(savedPlaces.map((p) => ({ ...p, isNew: false })));
    setSelected("");
  };

  const move = (key: string, at: Pct) => {
    if (key.startsWith("room:")) setRooms((list) => list.map((r) => (`room:${r.room}` === key ? { ...r, ...at } : r)));
    else setPlaces((list) => list.map((p) => (`place:${p.id}` === key ? { ...p, ...at } : p)));
  };
  const handlersFor = (key: string): PinHandlers => ({
    onPointerDown: (e) => {
      e.currentTarget.setPointerCapture(e.pointerId);
      dragging.current = key;
      setSelected(key);
    },
    onPointerMove: (e) => {
      if (dragging.current !== key || !stage.current) return;
      move(key, toPercent({ x: e.clientX, y: e.clientY }, stage.current.getBoundingClientRect()));
    },
    onPointerUp: () => {
      dragging.current = "";
    },
  });

  const allRooms = [...new Set(data.data?.guests.flatMap((g) => roomsOf(g)) ?? [])].toSorted((a, b) => a.localeCompare(b, undefined, { numeric: true }));
  const unpinned = allRooms.filter((r) => !rooms.some((p) => p.room === r));
  const addRoom = (room: string) => {
    if (!room) return;
    setRooms((list) => [...list, { room, x: 50, y: 50, rotation: 0 }]);
    setSelected(`room:${room}`);
  };
  const addPlace = () => {
    const label = newName.trim();
    if (!label) return;
    counter.current += 1;
    const id = `new-${counter.current}`;
    setPlaces((list) => [...list, { id, label, note: "", x: 50, y: 50, rotation: 0, isNew: true }]);
    setSelected(`place:${id}`);
    setNewName("");
  };
  const editPlace = (id: string, change: Partial<EditPlace>) => setPlaces((list) => list.map((p) => (p.id === id ? { ...p, ...change } : p)));
  const chosenRoom = selected.startsWith("room:") ? selected.slice(5) : "";
  const turn = (key: string, angle: number) => {
    const rotation = clampAngle(angle);
    if (key.startsWith("room:")) setRooms((list) => list.map((r) => (`room:${r.room}` === key ? { ...r, rotation } : r)));
    else setPlaces((list) => list.map((p) => (`place:${p.id}` === key ? { ...p, rotation } : p)));
  };
  const chosenAngle = selected.startsWith("room:") ? (rooms.find((r) => `room:${r.room}` === selected)?.rotation ?? 0) : (places.find((p) => `place:${p.id}` === selected)?.rotation ?? 0);
  const chosenName = selected.startsWith("room:") ? `Room ${chosenRoom}` : (places.find((p) => `place:${p.id}` === selected)?.label ?? "");

  return (
    <section className="panel space-y-4 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold">Resort map</h2>
          <p className="text-muted-foreground">
            {rooms.length} of {allRooms.length} rooms pinned, {places.length} {places.length === 1 ? "place" : "places"}.{" "}
            {edit ? "Drag any pin to move it, then press Save." : "Press Edit map to move pins or add places."}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {edit ? (
            <>
              <Button onClick={() => save.mutate(undefined)} disabled={!dirty || save.isPending}>
                <Save aria-hidden /> {save.isPending ? "Saving" : dirty ? "Save map" : "Saved"}
              </Button>
              <Button variant="outline" onClick={discard} disabled={!dirty}>
                <Undo2 aria-hidden /> Undo changes
              </Button>
              <Button variant="ghost" onClick={() => setEdit(false)} disabled={dirty}>
                Done
              </Button>
            </>
          ) : (
            <Button onClick={() => setEdit(true)}>
              <Pencil aria-hidden /> Edit map
            </Button>
          )}
        </div>
      </div>

      {edit ? (
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Pin a room">
            <select className={selectClass} value="" onChange={(e) => addRoom(e.target.value)}>
              <option value="">{unpinned.length ? "Choose a room without a pin" : "Every room has a pin"}</option>
              {unpinned.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Add a place (dinner venue, spa, welcome desk...)">
            <div className="flex gap-2">
              <Input value={newName} onChange={(e) => setNewName(e.target.value)} maxLength={60} placeholder="Name of the place" onKeyDown={(e) => e.key === "Enter" && addPlace()} />
              <Button onClick={addPlace} disabled={!newName.trim()}>
                <MapPinPlus aria-hidden /> Add
              </Button>
            </div>
          </Field>
        </div>
      ) : null}

      <div className="flex items-center gap-2">
        <span className="font-semibold">Zoom</span>
        {[1, 2, 3].map((z) => (
          <Button key={z} size="sm" variant={zoom === z ? "default" : "outline"} onClick={() => setZoom(z)}>
            {z}x
          </Button>
        ))}
      </div>
      <div className="max-h-[70dvh] overflow-auto rounded-xl border border-border">
        <div ref={stage} className="relative" style={{ width: `${zoom * 100}%` }}>
          <img src={MAP_URL} alt="Site map of the resort" width={1600} height={900} draggable={false} className="block h-auto w-full select-none" />
          {rooms.map((r) => (
            <Pin key={`room:${r.room}`} label={r.room} at={r} rotation={r.rotation} place={false} selected={selected === `room:${r.room}`} edit={edit} handlers={handlersFor(`room:${r.room}`)} />
          ))}
          {places.map((p) => (
            <Pin key={`place:${p.id}`} label={p.label} at={p} rotation={p.rotation} place selected={selected === `place:${p.id}`} edit={edit} handlers={handlersFor(`place:${p.id}`)} />
          ))}
        </div>
      </div>

      {edit && selected ? (
        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-border p-3">
          <p className="font-semibold">Turn {chosenName}</p>
          <Button variant="outline" size="icon" aria-label="Turn left 15 degrees" onClick={() => turn(selected, chosenAngle - 15)}>
            <RotateCcw aria-hidden />
          </Button>
          <input type="range" min={-180} max={180} step={1} value={chosenAngle} aria-label={`Angle of ${chosenName}`} className="w-48 accent-primary" onChange={(e) => turn(selected, Number(e.target.value))} />
          <Button variant="outline" size="icon" aria-label="Turn right 15 degrees" onClick={() => turn(selected, chosenAngle + 15)}>
            <RotateCw aria-hidden />
          </Button>
          <Input type="number" min={-180} max={180} step={1} inputMode="numeric" value={chosenAngle} aria-label={`Angle in degrees for ${chosenName}`} className="w-24" onChange={(e) => turn(selected, Number(e.target.value))} />
          <span aria-hidden>degrees</span>
          <Button variant="ghost" size="sm" onClick={() => turn(selected, 0)} disabled={chosenAngle === 0}>
            Straight
          </Button>
        </div>
      ) : null}

      {edit && chosenRoom ? (
        <div className="flex flex-wrap items-center gap-3">
          <p className="font-semibold">Room {chosenRoom} selected</p>
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              setRooms((list) => list.filter((r) => r.room !== chosenRoom));
              setSelected("");
            }}
          >
            <Trash2 aria-hidden /> Remove this pin
          </Button>
        </div>
      ) : null}

      {edit && rooms.length > 0 ? (
        <div className="space-y-2">
          <h3 className="text-xl font-semibold">Pinned rooms</h3>
          <ul className="flex flex-wrap gap-2">
            {rooms.map((r) => (
              <li key={r.room} className="flex items-center gap-1 rounded-full border border-border py-1 pl-3 pr-1">
                <span className="font-semibold">{r.room}</span>
                <Button variant="ghost" size="icon" className="h-8 w-8" aria-label={`Remove the pin for room ${r.room}`} onClick={() => setRooms((list) => list.filter((x) => x.room !== r.room))}>
                  <Trash2 aria-hidden />
                </Button>
              </li>
            ))}
          </ul>
          <p className="text-sm text-muted-foreground">Removing a pin only takes it off the map. The room itself stays. Press Save map to keep the change.</p>
        </div>
      ) : null}

      {places.length > 0 ? (
        <div className="space-y-2">
          <h3 className="text-xl font-semibold">Places</h3>
          <ul className="space-y-2">
            {places.map((p) => (
              <li key={p.id} className={cn("grid gap-2 rounded-xl border p-3 sm:grid-cols-[1fr_1fr_auto]", selected === `place:${p.id}` ? "border-gold" : "border-border")}>
                <Input value={p.label} disabled={!edit} maxLength={60} aria-label="Place name" onChange={(e) => editPlace(p.id, { label: e.target.value })} onFocus={() => setSelected(`place:${p.id}`)} />
                <Input value={p.note} disabled={!edit} maxLength={200} aria-label={`Note for ${p.label}`} placeholder="Short note guests see (optional)" onChange={(e) => editPlace(p.id, { note: e.target.value })} />
                {edit ? (
                  <Button variant="ghost" size="icon" className="text-destructive" aria-label={`Remove ${p.label}`} onClick={() => setPlaces((list) => list.filter((x) => x.id !== p.id))}>
                    <Trash2 aria-hidden />
                  </Button>
                ) : null}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}