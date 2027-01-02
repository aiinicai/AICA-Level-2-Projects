/* Prepares a prompt with codes instead of names, and turns the codes back into names on this computer. */
export function aiPrompt(data: any) {
  const P = new Map<string, string>(), V = new Map<string, string>();
  const who = (n: string) => (P.has(n) ? P : P.set(n, `Person ${P.size + 1}`)).get(n)!, ven = (n: string) => (V.has(n) ? V : V.set(n, `Vendor ${V.size + 1}`)).get(n)!;
  const r = (n: number) => `₹${Math.round(n).toLocaleString("en-IN")}`, d = data.dots, s = data.summary, open = data.exceptions.filter((e: any) => e.status !== "false_positive");
  const text = ["You are helping a Chartered Accountant in India interpret the results of a payment review. Names are replaced with codes. Use only the facts below. Do not invent facts and do not accuse anyone of fraud.", "", `Payments tested: ${s.totalTxns}, ${r(s.totalValue)}. Red flags: ${s.exceptionCount} on ${s.flaggedTxns} payments. Risk score: ${s.riskScore} out of 100.`, "", "Main red flags:",
    ...open.slice(0, 15).map((e: any) => `- ${e.severity}: ${e.typeLabel}. ${ven(e.vendor)}, ${e.txnIds.length} payment(s), ${r(e.amount)}`), "", "People who hold several steps for one vendor:", ...(d.chains.length ? d.chains.slice(0, 8).map((c: any) => `- ${who(c.person)}, ${ven(c.vendor)}: ${c.links.join(", ")} (${r(c.amount)})`) : ["- None"]),
    "", "Pairs who approve each other's entries:", ...(d.pairs.length ? d.pairs.slice(0, 5).map((p: any) => `- ${who(p.a)} and ${who(p.b)}: ${p.aEntered} one way, ${p.bEntered} the other`) : ["- None"]),
    "", "Write: (1) a two-line overall view, (2) up to five patterns that connect the flags, (3) innocent explanations the auditor should rule out, (4) the next five audit steps in order of priority. Keep the codes exactly as given. Use plain language, under 350 words."].join("\n");
  const back = new Map([...P, ...V].map(([n, c]) => [c, n]));
  return { text, decode: (t: string) => t.replace(/\b(Person|Vendor) \d+\b/g, (m) => back.get(m) ?? m) };
}
