import { createFileRoute } from "@tanstack/react-router";
import { useServerFn } from "@tanstack/react-start";
import { useMutation } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import ReactMarkdown from "react-markdown";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Plus, Sparkles, Trash2, RotateCcw } from "lucide-react";
import { computeRatios, emptyFinancials, ratioStatus, sampleYears, type Financials, type Ratios, type YearData } from "../lib/ratios";
import { generateHealthSummary } from "../lib/analysis.functions";

export const Route = createFileRoute("/")({
  head: () => ({
    meta: [
      { title: "LedgerLens — AI Financial Statement Analyser" },
      { name: "description", content: "Enter a balance sheet and P&L to get key ratios, trend charts and an AI-written financial health report." },
      { property: "og:title", content: "LedgerLens — AI Financial Statement Analyser" },
      { property: "og:description", content: "Key ratios, trend charts and an AI financial health report from your statements." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: Index,
});

const fields: { key: keyof Financials; label: string; group: "P&L" | "Balance Sheet" }[] = [
  { key: "revenue", label: "Revenue from operations", group: "P&L" },
  { key: "costOfGoodsSold", label: "Cost of goods sold", group: "P&L" },
  { key: "operatingExpenses", label: "Operating expenses", group: "P&L" },
  { key: "interestExpense", label: "Finance costs (interest)", group: "P&L" },
  { key: "taxExpense", label: "Tax expense", group: "P&L" },
  { key: "currentAssets", label: "Current assets", group: "Balance Sheet" },
  { key: "inventory", label: "Inventory", group: "Balance Sheet" },
  { key: "totalAssets", label: "Total assets", group: "Balance Sheet" },
  { key: "currentLiabilities", label: "Current liabilities", group: "Balance Sheet" },
  { key: "totalLiabilities", label: "Total liabilities", group: "Balance Sheet" },
  { key: "equity", label: "Shareholders' equity", group: "Balance Sheet" },
];

const ratioDefs: { key: keyof Ratios; label: string; unit: "%" | "x"; hint: string }[] = [
  { key: "grossMargin", label: "Gross margin", unit: "%", hint: "Gross profit ÷ revenue" },
  { key: "netMargin", label: "Net margin", unit: "%", hint: "Net profit ÷ revenue" },
  { key: "returnOnEquity", label: "Return on equity", unit: "%", hint: "Net profit ÷ equity" },
  { key: "returnOnAssets", label: "Return on assets", unit: "%", hint: "Net profit ÷ total assets" },
  { key: "currentRatio", label: "Current ratio", unit: "x", hint: "Current assets ÷ current liabilities" },
  { key: "quickRatio", label: "Quick ratio", unit: "x", hint: "(CA − inventory) ÷ CL" },
  { key: "debtToEquity", label: "Debt to equity", unit: "x", hint: "Total liabilities ÷ equity" },
  { key: "interestCoverage", label: "Interest coverage", unit: "x", hint: "EBIT ÷ finance costs" },
  { key: "assetTurnover", label: "Asset turnover", unit: "x", hint: "Revenue ÷ total assets" },
];

const statusStyle = {
  good: "bg-success/15 text-success",
  watch: "bg-warning/20 text-warning-foreground",
  weak: "bg-destructive/15 text-destructive",
  na: "bg-muted text-muted-foreground",
} as const;
const statusLabel = { good: "Healthy", watch: "Watch", weak: "Weak", na: "—" } as const;

const fmt = (v: number | null, unit: "%" | "x") => (v === null ? "n/a" : unit === "%" ? `${v.toFixed(1)}%` : `${v.toFixed(2)}x`);

function Index() {
  const [company, setCompany] = useState("Sample Industries Ltd");
  const [years, setYears] = useState<YearData[]>(sampleYears);
  const [active, setActive] = useState(sampleYears.length - 1);
  const summarize = useServerFn(generateHealthSummary);
  const mutation = useMutation({ mutationFn: summarize });

  const computed = useMemo(() => years.map((y) => ({ year: y.year, data: y.data, ratios: computeRatios(y.data) })), [years]);
  const current = computed[active] ?? computed[computed.length - 1];

  const update = (key: keyof Financials, value: string) => {
    const n = Number(value);
    setYears((ys) => ys.map((y, i) => (i === active ? { ...y, data: { ...y.data, [key]: Number.isFinite(n) ? n : 0 } } : y)));
  };
  const addYear = () => {
    if (years.length >= 5) return;
    setYears((ys) => [...ys, { year: `Year ${ys.length + 1}`, data: { ...emptyFinancials } }]);
    setActive(years.length);
  };
  const removeYear = () => {
    if (years.length <= 1) return;
    setYears((ys) => ys.filter((_, i) => i !== active));
    setActive(0);
  };

  const runAI = () => mutation.mutate({ data: { company, years: computed.map((c) => ({ year: c.year, data: c.data, ratios: c.ratios })) } });

  const trend = computed.map((c) => ({
    year: c.year,
    Revenue: c.data.revenue,
    "Net profit": c.ratios.netProfit,
    "Net margin %": Number((c.ratios.netMargin ?? 0).toFixed(1)),
    "ROE %": Number((c.ratios.returnOnEquity ?? 0).toFixed(1)),
  }));

  return (
    <div className="min-h-screen bg-background">
      <header className="border-b border-border bg-primary text-primary-foreground">
        <div className="mx-auto max-w-6xl px-6 py-10">
          <p className="text-xs uppercase tracking-[0.3em] text-gold">AI-assisted financial analysis</p>
          <h1 className="mt-3 font-display text-4xl md:text-5xl">LedgerLens</h1>
          <p className="mt-3 max-w-2xl text-primary-foreground/75">
            Enter a company's P&amp;L and balance sheet figures. Get key ratios instantly, see trends across years, and let AI write a financial health report like a Chartered Accountant would.
          </p>
        </div>
      </header>

      <main className="mx-auto grid max-w-6xl gap-8 px-6 py-10 lg:grid-cols-[380px_minmax(0,1fr)]">
        <section className="space-y-5">
          <div className="rounded-lg border border-border bg-card p-5">
            <label htmlFor="company" className="text-sm font-medium">Company name</label>
            <input id="company" value={company} onChange={(e) => setCompany(e.target.value)}
              className="mt-2 w-full rounded-md border border-input bg-background px-3 py-2 text-sm" />
            <div className="mt-5 flex flex-wrap items-center gap-2">
              {years.map((y, i) => (
                <button key={i} onClick={() => setActive(i)}
                  className={`rounded-md px-3 py-1.5 text-xs font-medium ${i === active ? "bg-primary text-primary-foreground" : "bg-secondary text-secondary-foreground"}`}>
                  {y.year}
                </button>
              ))}
              <button onClick={addYear} disabled={years.length >= 5} aria-label="Add year" className="rounded-md border border-dashed border-border p-1.5 disabled:opacity-40"><Plus className="h-4 w-4" /></button>
            </div>
          </div>

          <div className="rounded-lg border border-border bg-card p-5">
            <div className="flex items-center justify-between gap-2">
              <input aria-label="Year label" value={years[active]?.year ?? ""}
                onChange={(e) => setYears((ys) => ys.map((y, i) => (i === active ? { ...y, year: e.target.value } : y)))}
                className="min-w-0 flex-1 rounded-md border border-input bg-background px-2 py-1 font-display text-lg" />
              <button onClick={removeYear} disabled={years.length <= 1} aria-label="Remove year" className="shrink-0 p-1.5 text-muted-foreground hover:text-destructive disabled:opacity-30"><Trash2 className="h-4 w-4" /></button>
            </div>
            <p className="mt-1 text-xs text-muted-foreground">All amounts in ₹ lakhs</p>
            {(["P&L", "Balance Sheet"] as const).map((g) => (
              <div key={g} className="mt-5">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-gold-deep">{g === "P&L" ? "Profit & Loss" : "Balance Sheet"}</h3>
                <div className="mt-2 space-y-2">
                  {fields.filter((f) => f.group === g).map((f) => (
                    <div key={f.key} className="grid grid-cols-[minmax(0,1fr)_120px] items-center gap-3">
                      <label htmlFor={f.key} className="min-w-0 text-sm">{f.label}</label>
                      <input id={f.key} type="number" value={years[active]?.data[f.key] ?? 0} onChange={(e) => update(f.key, e.target.value)}
                        className="w-full rounded-md border border-input bg-background px-2 py-1.5 text-right text-sm tabular-nums" />
                    </div>
                  ))}
                </div>
              </div>
            ))}
            <button onClick={() => { setYears(sampleYears); setActive(sampleYears.length - 1); }} className="mt-5 inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground">
              <RotateCcw className="h-3 w-3" /> Load sample data
            </button>
          </div>
        </section>

        <section className="min-w-0 space-y-8">
          {current && (
            <div>
              <h2 className="font-display text-2xl">Key ratios · {current.year}</h2>
              <div className="mt-2 grid grid-cols-3 gap-3 text-sm">
                {[["Gross profit", current.ratios.grossProfit], ["EBIT", current.ratios.ebit], ["Net profit", current.ratios.netProfit]].map(([l, v]) => (
                  <div key={l as string} className="rounded-md bg-secondary px-3 py-2">
                    <div className="text-xs text-muted-foreground">{l}</div>
                    <div className="font-semibold tabular-nums">₹{(v as number).toLocaleString("en-IN")} L</div>
                  </div>
                ))}
              </div>
              <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
                {ratioDefs.map((r) => {
                  const v = current.ratios[r.key];
                  const s = ratioStatus(r.key, v);
                  return (
                    <div key={r.key} className="rounded-lg border border-border bg-card p-4">
                      <div className="flex items-start justify-between gap-2">
                        <span className="text-sm text-muted-foreground">{r.label}</span>
                        <span className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${statusStyle[s]}`}>{statusLabel[s]}</span>
                      </div>
                      <div className="mt-2 font-display text-3xl tabular-nums">{fmt(v, r.unit)}</div>
                      <div className="mt-1 text-xs text-muted-foreground">{r.hint}</div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          <div className="grid gap-6 xl:grid-cols-2">
            <div className="rounded-lg border border-border bg-card p-4">
              <h3 className="mb-3 text-sm font-semibold">Revenue vs net profit (₹ L)</h3>
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={trend}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis dataKey="year" fontSize={11} /><YAxis fontSize={11} /><Tooltip /><Legend />
                    <Bar dataKey="Revenue" fill="var(--chart-1)" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="Net profit" fill="var(--chart-2)" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
            <div className="rounded-lg border border-border bg-card p-4">
              <h3 className="mb-3 text-sm font-semibold">Profitability trend (%)</h3>
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={trend}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis dataKey="year" fontSize={11} /><YAxis fontSize={11} /><Tooltip /><Legend />
                    <Line type="monotone" dataKey="Net margin %" stroke="var(--chart-1)" strokeWidth={2} />
                    <Line type="monotone" dataKey="ROE %" stroke="var(--chart-2)" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="rounded-lg border border-gold/40 bg-card p-6">
            <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-4">
              <div className="min-w-0">
                <h2 className="font-display text-2xl">AI health report</h2>
                <p className="text-sm text-muted-foreground">A CA-style review of profitability, liquidity, solvency and red flags.</p>
              </div>
              <button onClick={runAI} disabled={mutation.isPending}
                className="inline-flex shrink-0 items-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-60">
                <Sparkles className="h-4 w-4 text-gold" /> {mutation.isPending ? "Analysing…" : "Generate report"}
              </button>
            </div>
            {mutation.isPending && <p className="mt-6 animate-pulse text-sm text-muted-foreground">Reviewing the statements — this can take up to a minute…</p>}
            {mutation.data?.error && <p className="mt-6 text-sm text-destructive">{mutation.data.error}</p>}
            {mutation.isError && <p className="mt-6 text-sm text-destructive">Something went wrong. Please try again.</p>}
            {mutation.data?.summary && (
              <article className="report mt-6 text-sm leading-relaxed"><ReactMarkdown>{mutation.data.summary}</ReactMarkdown></article>
            )}
          </div>
        </section>
      </main>
      <footer className="border-t border-border py-6 text-center text-xs text-muted-foreground">LedgerLens · Capstone project, ICAI AI Level 2</footer>
    </div>
  );
}
