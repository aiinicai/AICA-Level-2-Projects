/* Connect the Dots: looks across the separate flags for the same people.
   Four links move money out through a vendor: create the vendor, enter the payment,
   approve it, and receive it. One person should never hold most of them. */
import { vendorKey } from "./reader";
type T = { id: number; vendor: string; amount: number; enteredBy: string; approvedBy: string; bankAccount: string };
type V = { name: string; createdBy: string };
type E = { name: string; bankAccount: string };
type F = { type: string; severity: string; vendor: string; txnIds: number[] };
export const LINKS = ["created", "entered", "approved", "received"] as const;

export function connect(txns: T[], vendors: V[], employees: E[], flags: F[]) {
  const creator = new Map(vendors.filter((v) => v.createdBy).map((v) => [vendorKey(v.name), v.createdBy]));
  const owner = new Map(employees.map((e) => [e.bankAccount, e.name]));
  const serious = flags.filter((f) => f.severity !== "Medium"), seriousIds = new Set(serious.flatMap((f) => f.txnIds));
  const value = (l: T[]) => l.reduce((a, t) => a + t.amount, 0);

  /* 1. chains: one person, one vendor, which links */
  const ch = new Map<string, { person: string; vendor: string; links: Set<string>; ids: Set<number> }>();
  const link = (person: string, t: T, l: string) => { if (!person) return; const k = `${person}|${t.vendor}`, c = ch.get(k) ?? { person, vendor: t.vendor, links: new Set(), ids: new Set() }; c.links.add(l); if (l !== "created") c.ids.add(t.id); ch.set(k, c); };
  for (const t of txns) { link(creator.get(vendorKey(t.vendor)) ?? "", t, "created"); link(t.enteredBy, t, "entered"); link(t.approvedBy, t, "approved"); link(owner.get(t.bankAccount) ?? "", t, "received"); }
  const byId = new Map(txns.map((t) => [t.id, t]));
  const chains = [...ch.values()].filter((c) => c.links.size >= 3 || (c.links.has("received") && c.links.size >= 2))
    .map((c) => ({ person: c.person, vendor: c.vendor, links: LINKS.filter((l) => c.links.has(l)) as string[], payments: c.ids.size, amount: value([...c.ids].map((i) => byId.get(i)!)) }))
    .sort((a, b) => b.links.length - a.links.length || b.amount - a.amount);

  /* 2. hands: how many different people stood behind each payment */
  const hands = [1, 2, 3].map((n) => ({ people: n, payments: 0, amount: 0 })); let handsKnown = 0;
  for (const t of txns) { if (!t.enteredBy || !t.approvedBy) continue; handsKnown++; const n = new Set([t.enteredBy, t.approvedBy, creator.get(vendorKey(t.vendor))].filter(Boolean)).size; const h = hands[n - 1]!; h.payments++; h.amount += t.amount; }

  /* 3. pairs who approve each other's entries (at least twice each way) */
  const dir = new Map<string, T[]>();
  for (const t of txns) if (t.enteredBy && t.approvedBy && t.enteredBy !== t.approvedBy) { const k = `${t.enteredBy}|${t.approvedBy}`; (dir.get(k) ?? dir.set(k, []).get(k)!).push(t); }
  const pairs = [...dir.entries()].flatMap(([k, ab]) => { const [a, b] = k.split("|") as [string, string], ba = dir.get(`${b}|${a}`) ?? []; if (a > b || ab.length < 2 || ba.length < 2) return [];
    const vb = new Set(ba.map((t) => t.vendor)); return [{ a, b, aEntered: ab.length, bEntered: ba.length, amount: value(ab) + value(ba), sharedVendors: [...new Set(ab.map((t) => t.vendor))].filter((v) => vb.has(v)) }]; }).sort((x, y) => y.amount - x.amount);

  /* 4. people: share of serious red flags against share of normal work */
  const names = new Set<string>(); txns.forEach((t) => { if (t.enteredBy) names.add(t.enteredBy); if (t.approvedBy) names.add(t.approvedBy); }); creator.forEach((c) => names.add(c)); chains.forEach((c) => names.add(c.person));
  const people = [...names].map((name) => {
    const mine = txns.filter((t) => t.enteredBy === name || t.approvedBy === name), ids = new Set(mine.map((t) => t.id));
    const fl = serious.filter((f) => f.txnIds.some((i) => ids.has(i)) || creator.get(vendorKey(f.vendor)) === name || f.txnIds.some((i) => owner.get(byId.get(i)?.bankAccount ?? "") === name));
    const hit = mine.filter((t) => seriousIds.has(t.id));
    return { name, flags: fl.length, checks: [...new Set(fl.map((f) => f.type))], vendors: [...new Set(fl.map((f) => f.vendor))], payments: mine.length, flaggedPayments: hit.length, flaggedValue: value(hit),
      workShare: txns.length ? mine.length / txns.length : 0, flagShare: seriousIds.size ? hit.length / seriousIds.size : 0, chains: chains.filter((c) => c.person === name).length };
  }).filter((p) => p.flags > 0).sort((a, b) => b.chains - a.chains || b.flags - a.flags || b.flaggedValue - a.flaggedValue);

  /* 5. lines for the map: people to flagged vendors */
  const edges = [...ch.values()].filter((c) => serious.some((f) => f.vendor === c.vendor)).map((c) => ({ person: c.person, vendor: c.vendor, links: LINKS.filter((l) => c.links.has(l)) as string[] }));
  return { chains, hands, handsKnown, pairs, people, edges };
}
export type Dots = ReturnType<typeof connect>;
