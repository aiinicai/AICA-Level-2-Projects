import { ArrowLeft, ChevronRight, Search } from "lucide-react";
import { useMemo, useState } from "react";

import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { searchGuests, type Guest } from "@/lib/wedding";

const NO_FAMILY = "Other guests";

type FamilyGroup = { name: string; guests: Guest[] };

function groupByFamily(guests: Guest[]): FamilyGroup[] {
  const map = new Map<string, Guest[]>();
  for (const g of guests) {
    const key = g.family.trim() || NO_FAMILY;
    map.set(key, [...(map.get(key) ?? []), g]);
  }
  return Array.from(map, ([name, list]) => ({ name, guests: list })).toSorted((a, b) =>
    a.name === NO_FAMILY ? 1 : b.name === NO_FAMILY ? -1 : a.name.localeCompare(b.name),
  );
}

const rowClass = "press flex min-h-14 w-full items-center justify-between gap-3 rounded-xl border border-border bg-card px-4 py-2 text-left hover:bg-accent";

export function GuestPicker({
  open,
  onOpenChange,
  guests,
  onPick,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  guests: Guest[];
  onPick: (guest: Guest) => void;
}) {
  const [text, setText] = useState("");
  const [family, setFamily] = useState<FamilyGroup | null>(null);
  const groups = useMemo(() => groupByFamily(guests), [guests]);
  const typing = text.trim().length > 0;
  const nameResults = typing ? searchGuests(guests, text) : (family?.guests ?? []);

  const pick = (g: Guest) => {
    onPick(g);
    onOpenChange(false);
    setText("");
    setFamily(null);
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        onOpenChange(next);
        if (!next) {
          setText("");
          setFamily(null);
        }
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle className="font-display text-2xl">
            {family && !typing ? family.name : "Who are you?"}
          </DialogTitle>
          <DialogDescription className="text-base">
            {family && !typing
              ? "Now pick your own name."
              : "Pick your family, then your name. Or type your name below. It is saved on this device."}
          </DialogDescription>
        </DialogHeader>
        <div className="relative">
          <Search className="pointer-events-none absolute left-4 top-1/2 h-5 w-5 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <Input
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Type your name"
            aria-label="Type your name"
            className="pl-12"
          />
        </div>
        {family && !typing ? (
          <button type="button" className="inline-flex min-h-11 items-center gap-2 font-semibold underline" onClick={() => setFamily(null)}>
            <ArrowLeft className="h-4 w-4" aria-hidden /> All families
          </button>
        ) : null}
        <ul className="max-h-[45dvh] space-y-2 overflow-y-auto">
          {!typing && !family
            ? groups.map((group) => (
                <li key={group.name}>
                  <button type="button" className={rowClass} onClick={() => setFamily(group)}>
                    <span>
                      <span className="block font-semibold">{group.name}</span>
                      <span className="block text-sm text-muted-foreground">
                        {group.guests.length} {group.guests.length === 1 ? "person" : "people"}
                      </span>
                    </span>
                    <ChevronRight className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden />
                  </button>
                </li>
              ))
            : nameResults.map((g) => (
                <li key={g.id}>
                  <button type="button" className={rowClass} onClick={() => pick(g)}>
                    <span>
                      <span className="block font-semibold">{g.known_name}</span>
                      <span className="block text-sm text-muted-foreground">
                        {[g.official_name, g.family].filter(Boolean).join(" · ")}
                      </span>
                    </span>
                  </button>
                </li>
              ))}
          {(typing || family) && nameResults.length === 0 ? (
            <li className="py-6 text-center text-muted-foreground">No name matches that.</li>
          ) : null}
          {!typing && !family && groups.length === 0 ? (
            <li className="py-6 text-center text-muted-foreground">The guest list is not loaded yet.</li>
          ) : null}
        </ul>
      </DialogContent>
    </Dialog>
  );
}