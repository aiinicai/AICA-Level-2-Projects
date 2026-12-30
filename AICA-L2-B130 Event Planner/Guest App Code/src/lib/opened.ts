/** One phone that picked a name, as the server reports it. */
export type Seen = { name: string; family: string; at: string | null };
export type GuestLite = { id: string; known_name: string; family: string };

export type OpenedRow = {
  id: string;
  name: string;
  family: string;
  /** How many phones picked this name. */
  devices: number;
  /** The most recent time any phone picked this name, or null when nobody has. */
  lastAt: string | null;
};

const keyOf = (name: string, family: string): string => `${name.trim().toLowerCase()}|${family.trim().toLowerCase()}`;

/** Joins the guest list with the phones that picked a name. Phones whose name is not on the list come back as `unknown`. */
export function buildOpened(guests: ReadonlyArray<GuestLite>, seen: ReadonlyArray<Seen>): { rows: OpenedRow[]; unknown: OpenedRow[] } {
  const byKey = new Map<string, { devices: number; lastAt: string }>();
  for (const s of seen) {
    const key = keyOf(s.name, s.family);
    const old = byKey.get(key);
    const at = s.at ?? "";
    byKey.set(key, { devices: (old?.devices ?? 0) + 1, lastAt: old && old.lastAt > at ? old.lastAt : at });
  }
  const known = new Set<string>();
  const rows = guests.map((g) => {
    const key = keyOf(g.known_name, g.family);
    known.add(key);
    const hit = byKey.get(key);
    return { id: g.id, name: g.known_name, family: g.family.trim(), devices: hit?.devices ?? 0, lastAt: hit?.lastAt || null };
  });
  const unknown = seen.flatMap((s) => (known.has(keyOf(s.name, s.family)) ? [] : [s])).reduce<OpenedRow[]>((list, s) => {
    const key = keyOf(s.name, s.family);
    const at = list.findIndex((r) => keyOf(r.name, r.family) === key);
    const found = list[at];
    if (!found) return [...list, { id: `unknown-${key}`, name: s.name, family: s.family.trim(), devices: 1, lastAt: s.at || null }];
    return list.map((r, i) => (i === at ? { ...r, devices: r.devices + 1, lastAt: found.lastAt && found.lastAt > (s.at ?? "") ? found.lastAt : s.at || found.lastAt } : r));
  }, []);
  return { rows, unknown };
}