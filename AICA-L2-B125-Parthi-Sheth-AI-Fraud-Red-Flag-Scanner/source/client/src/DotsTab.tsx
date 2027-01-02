import { useState } from "react";

const LINKS: [string, string][] = [["created", "Created the vendor"], ["entered", "Entered payments"], ["approved", "Approved payments"], ["received", "Owns the account paid"]];
const COLORS: Record<string, string> = { created: "#b96a00", entered: "#7a8ca3", approved: "#2f6fb0", received: "#d92d20" };
const inr = (n: number) => `₹${Math.round(n).toLocaleString("en-IN")}`;
const pct = (x: number) => `${Math.round(x * 100)}%`;
const card = "rounded-[var(--radius)] border border-[var(--border)] bg-[var(--surface)] px-4 py-4 min-w-0";
const s = (n: number, w: string) => `${n} ${w}${n === 1 ? "" : "s"}`;

/* The map: people on the left, flagged vendors on the right, one line for each link held. */
function NetMap({ data, pick, setPick }: { data: any; pick: string; setPick: (p: string) => void }) {
  const d = data.dots, people = d.people.slice(0, 7).map((p: any) => p.name) as string[];
  const weight = (v: string) => Math.max(0, ...d.edges.filter((e: any) => e.vendor === v && people.includes(e.person)).map((e: any) => e.links.length + (e.links.includes("received") ? 2 : 0)));
  const vendors = ([...new Set(d.edges.filter((e: any) => people.includes(e.person)).map((e: any) => e.vendor))] as string[]).sort((a, b) => weight(b) - weight(a)).slice(0, 12);
  if (!people.length || !vendors.length) return null;
  const H = Math.max(people.length, vendors.length) * 34 + 10, y = (i: number, n: number) => (H / n) * (i + 0.5), cut = (t: string) => (t.length > 24 ? `${t.slice(0, 23)}…` : t);
  return (
    <svg viewBox={`0 0 760 ${H}`} className="mt-3 w-full" role="img" aria-label="Map of people and flagged vendors">
      {d.edges.filter((e: any) => people.includes(e.person) && vendors.includes(e.vendor)).flatMap((e: any) => e.links.map((l: string, k: number) => {
        const y1 = y(people.indexOf(e.person), people.length), y2 = y(vendors.indexOf(e.vendor), vendors.length), on = pick ? pick === e.person : e.links.length >= 3, o = (k - (e.links.length - 1) / 2) * 4;
        return <path key={`${e.person}${e.vendor}${l}`} d={`M190 ${y1 + o}C370 ${y1 + o} 390 ${y2 + o} 560 ${y2 + o}`} fill="none" stroke={COLORS[l]} strokeWidth={on ? 2.6 : 1} opacity={on ? 0.95 : 0.13} />;
      }))}
      {people.map((p, i) => (
        <g key={p} role="button" tabIndex={0} aria-pressed={pick === p} aria-label={`Show links of ${p}`} style={{ cursor: "pointer" }} onClick={() => setPick(pick === p ? "" : p)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setPick(pick === p ? "" : p); } }}>
          <rect x="2" y={y(i, people.length) - 14} width="186" height="28" rx="7" fill={pick === p ? "#0e1b2c" : "var(--surface-2)"} stroke={pick === p ? "#0e1b2c" : "var(--border)"} />
          <text x="14" y={y(i, people.length) + 5} fontSize="13.5" fontWeight="600" fill={pick === p ? "#fff" : "var(--text)"}>{cut(p)}</text>
        </g>
      ))}
      {vendors.map((v, i) => <text key={v} x="570" y={y(i, vendors.length) + 5} fontSize="13" fill="var(--text)">{cut(v)}</text>)}
    </svg>
  );
}

export function DotsTab({ data }: { data: any }) {
  const d = data.dots, [pick, setPick] = useState("");
  const maxP = Math.max(1, ...d.hands.map((h: any) => h.payments)), one = d.hands[0];
  if (!d.handsKnown && !d.chains.length) return (
    <section className={`mt-4 ${card}`}><h2 className="text-lg font-bold text-[var(--text)]">Connect the Dots needs names</h2><p className="mt-1 text-sm text-[var(--dim)]">This ledger has no maker and checker names, so people cannot be compared across payments. Add "Entered by" and "Approved by" columns, and "Vendor created by" if you have it.</p></section>);
  return (
    <div className="mt-4 grid min-w-0 grid-cols-1 gap-4">
      <section className={card}>
        <h2 className="text-lg font-bold text-[var(--text)]">Who holds the whole chain?</h2>
        <p className="mt-1 max-w-3xl text-sm leading-relaxed text-[var(--dim)]">Money leaves through a vendor in four steps: someone creates the vendor, enters the payment, approves it, and receives it. Each step can pass its own check. The danger is one person holding most of them.</p>
        {d.chains.length ? (
          <div className="mt-3 overflow-x-auto"><table className="w-full text-sm">
            <thead><tr className="text-left text-xs text-[var(--dim)]"><th className="py-2 pr-3 font-semibold">Person and vendor</th>{LINKS.map(([k, l]) => <th key={k} className="px-2 py-2 text-center font-semibold">{l}</th>)}<th className="py-2 pl-3 text-right font-semibold">Payments</th></tr></thead>
            <tbody>{d.chains.slice(0, 15).map((c: any) => (
              <tr key={c.person + c.vendor} className="border-t border-[var(--border)]">
                <td className="py-2.5 pr-3 text-[var(--text)]"><b>{c.person}</b><br /><span className="text-[var(--dim)]">{c.vendor}</span></td>
                {LINKS.map(([k, l]) => <td key={k} className="px-2 text-center">{c.links.includes(k) ? <span aria-label={`Yes: ${l}`} className="inline-block h-5 w-5 rounded-full" style={{ background: COLORS[k] }} /> : <span aria-label="No" className="inline-block h-5 w-5 rounded-full border border-dashed" style={{ borderColor: "var(--dim)", opacity: 0.5 }} />}</td>)}
                <td className="py-2.5 pl-3 text-right font-mono whitespace-nowrap text-[var(--text)]">{inr(c.amount)}<br /><span className="text-xs text-[var(--dim)]">{s(c.payments, "payment")}</span></td>
              </tr>))}</tbody>
          </table>{d.chains.length > 15 && <p className="mt-2 text-sm text-[var(--dim)]">The 15 strongest of {d.chains.length}.</p>}</div>
        ) : <p className="mt-3 text-sm text-[var(--text)]">No person holds three or more steps for any vendor.</p>}
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        <section className={card}>
          <h2 className="text-base font-bold text-[var(--text)]">How many people stood behind each payment?</h2>
          <p className="mt-1 text-sm text-[var(--dim)]">Counts the different people among the vendor's creator, the maker and the checker.</p>
          {d.hands.map((h: any) => (
            <div key={h.people} className="mt-3"><div className="flex justify-between text-sm text-[var(--text)]"><span>{h.people === 1 ? "Only 1 person" : `${h.people} people`}</span><span className="font-mono text-[var(--dim)]">{h.payments} · {inr(h.amount)}</span></div>
              <div className="mt-1 h-2.5 rounded-full bg-[var(--surface-2)]"><div className="h-full rounded-full" style={{ width: `${h.payments ? Math.max(1.5, (h.payments / maxP) * 100) : 0}%`, background: h.people === 1 ? "#d92d20" : h.people === 2 ? "#e8930c" : "#0e7c66" }} /></div></div>))}
          {one.payments > 0 && <p className="mt-3 rounded-lg bg-[var(--red-bg)] px-3 py-2 text-sm text-[var(--accent)]">{s(one.payments, "payment")} worth {inr(one.amount)} needed no second person at all.</p>}
        </section>
        <section className={card}>
          <h2 className="text-base font-bold text-[var(--text)]">Do two people approve each other?</h2>
          <p className="mt-1 text-sm text-[var(--dim)]">Maker-checker looks fine on each payment, but the check weakens when the same two people swap roles.</p>
          {d.pairs.length ? <ul className="mt-2 divide-y divide-[var(--border)]">{d.pairs.slice(0, 6).map((p: any) => (
            <li key={p.a + p.b} className="py-2.5 text-sm text-[var(--text)]"><b>{p.a}</b> and <b>{p.b}</b><span className="block text-[var(--dim)]">{p.a} entered {p.aEntered} that {p.b} approved. {p.b} entered {p.bEntered} that {p.a} approved.{p.sharedVendors.length ? ` Both ways for ${p.sharedVendors.slice(0, 3).join(", ")}.` : ""}</span></li>))}</ul>
            : <p className="mt-3 text-sm text-[var(--text)]">No pair approved each other's entries twice or more each way.</p>}
        </section>
      </div>

      <section className={card}>
        <h2 className="text-base font-bold text-[var(--text)]">Who keeps appearing?</h2>
        <p className="mt-1 max-w-3xl text-sm text-[var(--dim)]">Someone who handles most payments will naturally appear in more flags. So compare the two percentages: a share of flags well above the share of work needs a closer look.</p>
        <div className="mt-2 overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-left text-xs text-[var(--dim)]"><th className="py-2 pr-3 font-semibold">Person</th><th className="px-2 text-right font-semibold">Share of all payments</th><th className="px-2 text-right font-semibold">Share of flagged payments</th><th className="px-2 text-right font-semibold">Critical and High flags</th><th className="pl-2 text-right font-semibold">Chains held</th></tr></thead>
          <tbody>{d.people.slice(0, 10).map((p: any) => { const hot = p.flagShare >= 0.05 && p.flagShare > p.workShare * 1.25; return (
            <tr key={p.name} className="border-t border-[var(--border)] text-[var(--text)]"><td className="py-2 pr-3 font-semibold">{p.name}</td><td className="px-2 text-right font-mono">{pct(p.workShare)}</td><td className="px-2 text-right font-mono" style={hot ? { color: "var(--accent)", fontWeight: 600 } : {}}>{pct(p.flagShare)}{hot ? " ▲" : ""}</td><td className="px-2 text-right font-mono">{p.flags}</td><td className="pl-2 text-right font-mono">{p.chains || "–"}</td></tr>); })}</tbody></table></div>
      </section>

      <section className={card}>
        <h2 className="text-base font-bold text-[var(--text)]">The map</h2>
        <p className="mt-1 text-sm text-[var(--dim)]">Bold lines show a person holding three or more steps for a vendor. Click a person to see only their links.</p>
        <NetMap data={data} pick={pick} setPick={setPick} />
        <div className="mt-2 flex flex-wrap gap-4 text-xs text-[var(--dim)]">{LINKS.map(([k, l]) => <span key={k}><span className="mr-1.5 inline-block h-1 w-5 align-middle" style={{ background: COLORS[k] }} />{l}</span>)}</div>
      </section>
      <p className="text-sm text-[var(--dim)]">These are patterns in the records, not findings against any person. Leave cover, small teams or wrong user IDs can explain them.</p>
    </div>
  );
}
