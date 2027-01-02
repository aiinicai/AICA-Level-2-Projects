import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { SafeAreaTopScrim } from "#runtime/client";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { actionFields } from "#runtime/fields";
import type { Actions } from "../../server/src/actions";
import { api, type ApiResponse } from "./api";

const FIELDS = actionFields<typeof Actions>();
import { exportExcel } from "./excel";
import { openReport } from "./report";
import { DotsTab } from "./DotsTab";
import { DataTab } from "./DataTab";
import { aiPrompt } from "./ai";

type State = ApiResponse<typeof api, "getState">;
type Exception = State["exceptions"][number];
type Txn = State["transactions"][number];
type Tab = "dashboard" | "exceptions" | "dots" | "ledger" | "data" | "method";

const TYPE_SHORT: Record<string, string> = {
  bank_change: "Bank changed",
  sod_conflict: "SoD conflict",
  self_approval: "Maker = checker",
  gstin_mismatch: "GSTIN/PAN",
  dormant_vendor: "Dormant vendor",
  vendor_created_same_day: "Created = paid",
  bank_match: "Bank match",
  duplicate: "Duplicate",
  split: "Split",
  unusual: "Unusual",
  round: "Round amt",
  weekend: "Weekend",
};

const TYPE_COLORS: Record<string, string> = {
  bank_change: "#7a0c02",
  sod_conflict: "#a31607",
  self_approval: "#b02a0e",
  gstin_mismatch: "#c2410c",
  dormant_vendor: "#b45309",
  vendor_created_same_day: "#d97706",
  bank_match: "#8f1309",
  duplicate: "#d92d20",
  split: "#e86a17",
  unusual: "#e8930c",
  round: "#7a8ca3",
  weekend: "#4a6b8a",
};

function inr(n: number): string {
  return `₹${Math.round(n).toLocaleString("en-IN")}`;
}

function inrShort(n: number): string {
  if (n >= 10000000) return `₹${(n / 10000000).toFixed(2)} Cr`;
  if (n >= 100000) return `₹${(n / 100000).toFixed(1)} L`;
  if (n >= 1000) return `₹${(n / 1000).toFixed(0)}k`;
  return inr(n);
}

function fmtDate(iso: string): string {
  if (!iso) return "—";
  const d = new Date(`${iso}T00:00:00`);
  return d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}

function monthLabel(ym: string): string {
  const d = new Date(`${ym}-01T00:00:00`);
  return d.toLocaleDateString("en-IN", { month: "short", year: "2-digit" });
}

function severityStyle(severity: string): { bg: string; fg: string } {
  if (severity === "Critical") return { bg: "var(--red-bg)", fg: "var(--accent)" };
  if (severity === "High") return { bg: "var(--amber-bg)", fg: "var(--amber)" };
  return { bg: "var(--surface-2)", fg: "var(--dim)" };
}

/* ------------------------------------------------------------------- dial */

function RiskDial({ score }: { score: number }) {
  const radius = 62;
  const circumference = Math.PI * radius;
  const filled = (score / 100) * circumference;
  const color = score >= 75 ? "#ff5a4d" : score >= 45 ? "#f2a93b" : score >= 20 ? "#e8d44d" : "#3ec9a7";
  return (
    <div className="relative h-[92px] w-[152px] shrink-0" aria-label={`Risk score ${score} out of 100`}>
      <svg viewBox="0 0 152 92" className="h-full w-full">
        <path d="M 14 84 A 62 62 0 0 1 138 84" fill="none" stroke="#26394d" strokeWidth="13" strokeLinecap="round" />
        <path
          d="M 14 84 A 62 62 0 0 1 138 84"
          fill="none"
          stroke={color}
          strokeWidth="13"
          strokeLinecap="round"
          strokeDasharray={`${filled} ${circumference}`}
        />
      </svg>
      <div className="absolute inset-x-0 bottom-0 text-center">
        <span className="font-mono text-4xl font-semibold text-white">{score}</span>
        <span className="text-sm text-slate-400">/100</span>
      </div>
    </div>
  );
}

/* -------------------------------------------------------------- exception */

function ExceptionCard({
  exception,
  txns,
  expanded,
  onToggle,
}: {
  exception: Exception;
  txns: Txn[];
  expanded: boolean;
  onToggle: () => void;
}) {
  const queryClient = useQueryClient();
  const [note, setNote] = useState(exception.note);
  const sev = severityStyle(exception.severity);
  const review = useMutation({
    mutationFn: (status: "open" | "reviewed" | "false_positive") =>
      api.setReview({ key: exception.key, status, note }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["state"] }),
  });

  return (
    <article className="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--surface)]">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={expanded}
        aria-label={`${exception.title}. ${expanded ? "Collapse" : "Expand"} details`}
        className="block w-full px-4 py-3 text-left"
      >
        <div className="flex items-start justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className="rounded px-2 py-0.5 text-xs font-semibold tracking-wide uppercase"
              style={{ background: sev.bg, color: sev.fg }}
            >
              {exception.severity} · {exception.score}
            </span>
            <span className="text-xs font-medium text-[var(--dim)]">{exception.typeLabel}</span>
            {exception.status !== "open" && (
              <span
                className="rounded px-2 py-0.5 text-xs font-medium"
                style={{ background: "var(--teal-bg)", color: "var(--teal)" }}
              >
                {exception.status === "reviewed" ? "Reviewed" : "False positive"}
              </span>
            )}
          </div>
          <span className="font-mono text-base font-semibold whitespace-nowrap text-[var(--text)]">
            {inr(exception.amount)}
          </span>
        </div>
        <h3 className="mt-2 text-base leading-snug font-semibold text-[var(--text)]">
          {exception.title}
        </h3>
        <p className="mt-1 text-sm text-[var(--dim)]">
          {exception.vendor} · {fmtDate(exception.date)} · {exception.txnIds.length} payment
          {exception.txnIds.length > 1 ? "s" : ""} linked
        </p>
        <p className="mt-2 text-sm leading-relaxed text-[var(--text)]">{exception.reason}</p>
        <span className="mt-2 inline-block text-sm font-medium text-[var(--accent)]">
          {expanded ? "Hide audit procedure ↑" : "Audit procedure & evidence ↓"}
        </span>
      </button>

      {expanded && (
        <div className="border-t border-[var(--border)] px-4 py-3">
          <p className="text-xs font-semibold tracking-wide text-[var(--dim)] uppercase">
            Suggested audit procedure
          </p>
          <p className="mt-1 text-sm leading-relaxed text-[var(--text)]">{exception.procedure}</p>

          <p className="mt-4 text-xs font-semibold tracking-wide text-[var(--dim)] uppercase">
            Linked payments
          </p>
          <ul className="mt-1 divide-y divide-[var(--border)]">
            {txns.map((t) => (
              <li key={t.id} className="flex items-baseline justify-between gap-3 py-2 text-sm">
                <span className="text-[var(--text)]">
                  {fmtDate(t.date)} · <span className="font-mono">{t.invoiceNo}</span>
                  <span className="block text-xs text-[var(--dim)]">
                    {t.narration} · entered by {t.enteredBy || "—"} · approved by {t.approvedBy || "—"} · acct {t.bankAccount}
                  </span>
                </span>
                <span className="font-mono font-medium whitespace-nowrap text-[var(--text)]">
                  {inr(t.amount)}
                </span>
              </li>
            ))}
          </ul>

          <label className="mt-3 block text-xs font-semibold tracking-wide text-[var(--dim)] uppercase" htmlFor={`note-${exception.key}`}>
            Auditor note
          </label>
          <textarea
            {...FIELDS.setReview.note}
            id={`note-${exception.key}`}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            rows={2}
            placeholder="Explanation received, evidence seen, conclusion…"
            className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm text-[var(--text)]"
          />
          <div className="mt-2 flex flex-wrap gap-2">
            <button
              type="button"
              disabled={review.isPending}
              onClick={() => review.mutate("reviewed")}
              className="rounded-lg px-3 py-2 text-sm font-semibold text-white disabled:opacity-50"
              style={{ background: "var(--teal)" }}
            >
              Mark reviewed
            </button>
            <button
              type="button"
              disabled={review.isPending}
              onClick={() => review.mutate("false_positive")}
              className="rounded-lg border border-[var(--border)] px-3 py-2 text-sm font-medium text-[var(--text)] disabled:opacity-50"
            >
              False positive
            </button>
            {exception.status !== "open" && (
              <button
                type="button"
                disabled={review.isPending}
                onClick={() => review.mutate("open")}
                className="rounded-lg border border-[var(--border)] px-3 py-2 text-sm font-medium text-[var(--dim)] disabled:opacity-50"
              >
                Reopen
              </button>
            )}
          </div>
          {review.isError && (
            <p role="alert" className="mt-2 text-sm text-[var(--accent)]">
              Couldn't save. Please try again.
            </p>
          )}
        </div>
      )}
    </article>
  );
}

/* -------------------------------------------------------------------- app */

export function App() {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<Tab>("dashboard");
  const [expandedKey, setExpandedKey] = useState<string | null>(null);
  const [typeFilter, setTypeFilter] = useState<string>("all");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [search, setSearch] = useState("");
  const [ledgerSearch, setLedgerSearch] = useState("");
  const [onlyFlagged, setOnlyFlagged] = useState(false);
  const [notice, setNotice] = useState("");

  const state = useQuery({ queryKey: ["state"], queryFn: () => api.getState({}) });
  const data = state.data;

  const aiMutation = useMutation({
    mutationFn: () => api.brief({}),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["state"] }),
  });
  const own = data && !data.isDemo;
  useEffect(() => {
    if (!own) return;
    const ask = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", ask);
    return () => window.removeEventListener("beforeunload", ask);
  }, [own]);

  const txnById = useMemo(
    () => new Map((data?.transactions ?? []).map((t) => [t.id, t])),
    [data],
  );

  const filteredExceptions = useMemo(() => {
    if (!data) return [];
    const q = search.trim().toLowerCase();
    return data.exceptions.filter((e) => {
      if (typeFilter !== "all" && e.type !== typeFilter) return false;
      if (statusFilter !== "all" && e.status !== statusFilter) return false;
      if (q && !`${e.title} ${e.vendor} ${e.reason}`.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [data, typeFilter, statusFilter, search]);

  const filteredTxns = useMemo(() => {
    if (!data) return [];
    const q = ledgerSearch.trim().toLowerCase();
    return data.transactions.filter((t) => {
      if (onlyFlagged && t.risk === 0) return false;
      if (q && !`${t.vendor} ${t.invoiceNo} ${t.narration} ${t.enteredBy}`.toLowerCase().includes(q))
        return false;
      return true;
    });
  }, [data, ledgerSearch, onlyFlagged]);

  if (state.isPending) {
    return (
      <div className="min-h-screen bg-[var(--bg)] px-4 py-16 text-center">
        <SafeAreaTopScrim backgroundColor="var(--bg)" />
        <p className="font-mono text-sm tracking-widest text-[var(--dim)] uppercase">Scanning ledger…</p>
      </div>
    );
  }

  if (state.isError || !data) {
    return (
      <div className="min-h-screen bg-[var(--bg)] px-4 py-16 text-center">
        <SafeAreaTopScrim backgroundColor="var(--bg)" />
        <p className="text-base text-[var(--text)]">The scanner couldn't load.</p>
        <button
          type="button"
          onClick={() => state.refetch()}
          className="mt-4 rounded-lg bg-[var(--ink)] px-4 py-2 font-semibold text-[var(--bg)]"
        >
          Try again
        </button>
      </div>
    );
  }

  const s = data.summary;
  const openException = (key: string) => {
    setTypeFilter("all");
    setStatusFilter("all");
    setSearch("");
    setExpandedKey(key);
    setTab("exceptions");
  };

  const tabs: Array<{ id: Tab; label: string }> = [
    { id: "dashboard", label: "Dashboard" },
    { id: "exceptions", label: `Exceptions (${data.exceptions.length})` },
    { id: "dots", label: "Connect the Dots" },
    { id: "ledger", label: "Ledger" },
    { id: "data", label: "Your Data" },
    { id: "method", label: "Method" },
  ];

  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <SafeAreaTopScrim backgroundColor="var(--bg)" />
      <main className="mx-auto max-w-5xl px-4 pt-4 pb-28">
        <h1 className="mb-3 text-xl font-bold text-[var(--text)]">AI Fraud Red-Flag Scanner</h1>
        {/* Dataset strip + export */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="flex flex-wrap items-center gap-2 text-sm font-semibold text-[var(--text)]">
              {data.title}
              {data.isDemo && (
                <span className="rounded bg-[var(--amber-bg)] px-2 py-0.5 text-xs font-semibold text-[var(--amber)]">DUMMY DATA</span>
              )}
            </p>
            <p className="mt-0.5 text-sm text-[var(--dim)]">
              {fmtDate(s.periodFrom)} – {fmtDate(s.periodTo)} · {data.company && !data.isDemo ? `${data.datasetName} · ` : ""}{s.totalTxns} payment{s.totalTxns === 1 ? "" : "s"} · {s.vendorCount} vendor{s.vendorCount === 1 ? "" : "s"} · {s.rulesRun} of {s.ruleCount} checks run
            </p>
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => openReport(data)}
              className="rounded-lg bg-[#0e1b2c] px-4 py-2 text-sm font-semibold text-white dark:bg-[#e8eff6] dark:text-[#0e1b2c]"
            >
              ↓ PDF report
            </button>
            <button
              type="button"
              onClick={() => void exportExcel(data)}
              className="rounded-lg border border-[var(--border)] bg-[var(--surface)] px-4 py-2 text-sm font-semibold text-[var(--text)]"
            >
              ↓ Excel
            </button>
          </div>
        </div>

        {notice && (
          <p role="status" className="mt-3 rounded-lg bg-[var(--amber-bg)] px-3 py-2 text-sm text-[var(--amber)]">
            {notice}
          </p>
        )}

        {/* Tabs */}
        <nav aria-label="Scanner sections" className="mt-4 grid grid-cols-2 gap-1 overflow-x-auto rounded-xl border border-[var(--border)] bg-[var(--surface)] p-1 sm:flex">
          {tabs.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => { setTab(t.id); setNotice(""); }}
              aria-pressed={tab === t.id}
              className={`flex-1 rounded-lg px-3 py-2 text-sm font-semibold whitespace-nowrap ${
                tab === t.id ? "bg-[#0e1b2c] text-white dark:bg-[#e8eff6] dark:text-[#0e1b2c]" : "text-[var(--dim)]"
              }`}
            >
              {t.label}
            </button>
          ))}
        </nav>

        {tab === "dashboard" && (
          <Dashboard
            data={data}
            onOpenException={openException}
            onGenerateAi={() => aiMutation.mutate()}
            aiPending={aiMutation.isPending}
            onShowExceptions={() => setTab("exceptions")}
            onShowDots={() => setTab("dots")}
          />
        )}

        {tab === "dots" && <DotsTab data={data} />}
        {tab === "data" && <DataTab data={data} onDone={(msg, go) => { setNotice(msg); if (go) setTab("dashboard"); window.scrollTo(0, 0); }} />}

        {tab === "exceptions" && (
          <section className="mt-4">
            <div className="flex flex-wrap gap-2" role="group" aria-label="Filter by flag type">
              <FilterChip label={`All (${data.exceptions.length})`} active={typeFilter === "all"} onClick={() => setTypeFilter("all")} />
              {data.byType.map((b) => (
                <FilterChip
                  key={b.type}
                  label={`${b.priority ? "★ " : ""}${TYPE_SHORT[b.type] ?? b.label} (${data.exceptions.filter((e) => e.type === b.type).length})`}
                  active={typeFilter === b.type}
                  onClick={() => setTypeFilter(b.type)}
                />
              ))}
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <input
                aria-label="Search exceptions"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search vendor, invoice, keyword…"
                className="min-w-[200px] flex-1 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-sm text-[var(--text)]"
              />
              <select
                aria-label="Filter by review status"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-sm text-[var(--text)]"
              >
                <option value="all">All statuses</option>
                <option value="open">Open</option>
                <option value="reviewed">Reviewed</option>
                <option value="false_positive">False positive</option>
              </select>
            </div>
            <p className="mt-3 text-sm text-[var(--dim)]">
              Showing {Math.min(200, filteredExceptions.length)} of {data.exceptions.length} exceptions, highest risk first.{filteredExceptions.length > 200 ? " Filter to see others, or use the Excel report." : ""}
            </p>
            <div className="mt-3 grid gap-3">
              {filteredExceptions.slice(0, 200).map((e) => (
                <ExceptionCard
                  key={e.key}
                  exception={e}
                  txns={e.txnIds.map((id) => txnById.get(id)).filter((t): t is Txn => Boolean(t))}
                  expanded={expandedKey === e.key}
                  onToggle={() => setExpandedKey(expandedKey === e.key ? null : e.key)}
                />
              ))}
              {filteredExceptions.length === 0 && (
                <p className="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--surface)] px-4 py-8 text-center text-sm text-[var(--dim)]">
                  No exceptions match this filter.
                </p>
              )}
            </div>
          </section>
        )}

        {tab === "ledger" && (
          <section className="mt-4">
            <div className="flex flex-wrap items-center gap-2">
              <input
                aria-label="Search ledger"
                value={ledgerSearch}
                onChange={(e) => setLedgerSearch(e.target.value)}
                placeholder="Search vendor, invoice, person…"
                className="min-w-[200px] flex-1 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-sm text-[var(--text)]"
              />
              <button
                type="button"
                aria-pressed={onlyFlagged}
                onClick={() => setOnlyFlagged(!onlyFlagged)}
                className={`rounded-lg px-3 py-2 text-sm font-semibold ${
                  onlyFlagged ? "bg-[var(--accent)] text-white" : "border border-[var(--border)] bg-[var(--surface)] text-[var(--text)]"
                }`}
              >
                Flagged only ({s.flaggedTxns})
              </button>
            </div>
            <p className="mt-3 text-sm text-[var(--dim)]">
              {filteredTxns.length} payments{filteredTxns.length > 300 ? " (first 300 shown)" : ""} · total {inr(filteredTxns.reduce((sum, t) => sum + t.amount, 0))}
            </p>
            <div className="mt-3 overflow-hidden rounded-[var(--radius)] border border-[var(--border)] bg-[var(--surface)]">
              <ul className="divide-y divide-[var(--border)]">
                {filteredTxns.slice(0, 300).map((t) => (
                  <li key={t.id} className="px-4 py-3">
                    <div className="flex items-baseline justify-between gap-3">
                      <p className="font-semibold text-[var(--text)]">{t.vendor}</p>
                      <p className="font-mono font-semibold whitespace-nowrap text-[var(--text)]">{inr(t.amount)}</p>
                    </div>
                    <p className="mt-0.5 text-sm text-[var(--dim)]">
                      {fmtDate(t.date)} · <span className="font-mono">{t.invoiceNo}</span> · {t.paymentMode} · acct{" "}
                      <span className="font-mono">{t.bankAccount}</span> · entered {t.enteredBy || "—"} · approved {t.approvedBy || "—"}
                    </p>
                    <p className="text-sm text-[var(--dim)]">{t.narration}</p>
                    {t.risk > 0 && (
                      <p className="mt-1.5 flex flex-wrap items-center gap-1.5">
                        <span className="rounded bg-[var(--red-bg)] px-2 py-0.5 text-xs font-bold text-[var(--accent)]">
                          ⚑ Risk {t.risk}
                        </span>
                        {t.flagTypes.map((f) => (
                          <span key={f} className="rounded bg-[var(--surface-2)] px-2 py-0.5 text-xs text-[var(--dim)]">
                            {f}
                          </span>
                        ))}
                      </p>
                    )}
                  </li>
                ))}
              </ul>
              {filteredTxns.length === 0 && (
                <p className="px-4 py-8 text-center text-sm text-[var(--dim)]">No payments match.</p>
              )}
            </div>
          </section>
        )}

        {tab === "method" && <Method data={data} onNotice={setNotice} />}
      </main>
    </div>
  );
}

function FilterChip({ label, active, onClick }: { label: string; active: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={`rounded-full px-3 py-1.5 text-sm font-medium ${
        active
          ? "bg-[#0e1b2c] text-white dark:bg-[#e8eff6] dark:text-[#0e1b2c]"
          : "border border-[var(--border)] bg-[var(--surface)] text-[var(--text)]"
      }`}
    >
      {label}
    </button>
  );
}

/* -------------------------------------------------------------- dashboard */

function Dashboard({
  data,
  onOpenException,
  onGenerateAi,
  aiPending,
  onShowExceptions,
  onShowDots,
}: {
  data: State;
  onOpenException: (key: string) => void;
  onGenerateAi: () => void;
  aiPending: boolean;
  onShowExceptions: () => void;
  onShowDots: () => void;
}) {
  const queryClient = useQueryClient();
  const ai = useMemo(() => aiPrompt(data), [data]);
  const [copied, setCopied] = useState(false), [reply, setReply] = useState(""), [aiOpen, setAiOpen] = useState(false);
  const top = data.dots.chains[0];
  const s = data.summary;
  const typeChart = [...data.byType]
    .sort((a, b) => b.count - a.count || b.score - a.score)
    .map((b) => ({
      name: `${b.priority ? "★ " : ""}${TYPE_SHORT[b.type] ?? b.label}`,
      count: b.count,
      fill: TYPE_COLORS[b.type] ?? "#5a6b7c",
    }));
  const monthChart = data.byMonth.map((m) => ({
    name: monthLabel(m.month),
    clean: Math.round(m.total - m.flagged),
    flagged: Math.round(m.flagged),
  }));
  const topVendors = data.vendors.filter((v) => v.flags > 0).slice(0, 6);

  return (
    <div className="mt-4 grid gap-4">
      {/* Hero verdict */}
      <section className="rounded-2xl bg-[#0e1b2c] px-5 py-5 text-white">
        <div className="flex flex-wrap items-center gap-5">
          <RiskDial score={s.riskScore} />
          <div className="min-w-[220px] flex-1">
            <p className="text-xs font-semibold tracking-[0.18em] text-slate-400 uppercase">
              Overall fraud-risk score
            </p>
            <p className="mt-1 text-2xl font-bold">
              {s.riskBand}
              <span className="ml-3 inline-block -rotate-3 rounded border-2 border-[#ff5a4d] px-2 py-0.5 align-middle text-xs font-bold tracking-widest text-[#ff5a4d] uppercase">
                {s.criticalCount} critical
              </span>
            </p>
            <p className="mt-2 text-sm leading-relaxed text-slate-300">
              {s.exceptionCount} red flags on {s.flaggedTxns} of {s.totalTxns} payments, from {s.rulesRun} checks. Flagged value{" "}
              <span className="font-mono font-semibold text-white">{inr(s.flaggedValue)}</span> of {inr(s.totalValue)} (
              {s.totalValue ? Math.round((s.flaggedValue / s.totalValue) * 100) : 0}%).{s.clearedCount ? ` ${s.clearedCount} marked false positive and left out.` : ""}
            </p>
            <button
              type="button"
              onClick={onShowExceptions}
              className="mt-3 rounded-lg bg-[#d92d20] px-4 py-2 text-sm font-semibold text-white"
            >
              Review {s.exceptionCount} exceptions →
            </button>
          </div>
        </div>
      </section>

      {/* KPI strip */}
      <section className="grid grid-cols-2 gap-3 lg:grid-cols-4" aria-label="Scan summary">
        <Kpi label="Payments scanned" value={String(s.totalTxns)} sub={inrShort(s.totalValue)} />
        <Kpi label="Exceptions" value={String(s.exceptionCount)} sub={`${s.criticalCount} critical · ${s.highCount} high`} />
        <Kpi label="Flagged payments" value={String(s.flaggedTxns)} sub={inrShort(s.flaggedValue)} />
        <Kpi label="Vendors" value={String(s.vendorCount)} sub={`${data.vendors.filter((v) => v.flags > 0).length} with flags`} />
      </section>

      {top && (
        <button type="button" onClick={onShowDots} className="rounded-[var(--radius)] border border-[var(--accent)] bg-[var(--red-bg)] px-4 py-3 text-left text-sm leading-relaxed text-[var(--text)]">
          <b>Connect the Dots:</b> {top.person} holds {top.links.length === 4 ? "all 4" : `${top.links.length} of the 4`} steps that move money to {top.vendor}. <span className="font-semibold text-[var(--accent)]">See who links the flags →</span>
        </button>
      )}

      {/* Investigation brief */}
      <section className="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--surface)] px-4 py-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-bold text-[var(--text)]">Investigation brief</h2>
          <button
            type="button"
            onClick={onGenerateAi}
            disabled={aiPending}
            className="rounded-lg bg-[#0e1b2c] px-3 py-2 text-sm font-semibold text-white disabled:opacity-50 dark:bg-[#e8eff6] dark:text-[#0e1b2c]"
          >
            {aiPending ? "Writing…" : data.aiSummary ? "Write again" : "Write the brief"}
          </button>
        </div>
        {data.aiSummary ? (
          <div className="mt-2">
            <p className="text-sm leading-relaxed font-medium text-[var(--text)]">{data.aiSummary.headline}</p>
            <p className="mt-3 text-xs font-semibold tracking-wide text-[var(--dim)] uppercase">Key findings</p>
            <ul className="mt-1 list-disc space-y-1 pl-5 text-sm leading-relaxed text-[var(--text)]">
              {data.aiSummary.findings.map((f, i) => (
                <li key={i}>{f}</li>
              ))}
            </ul>
            <p className="mt-3 text-xs font-semibold tracking-wide text-[var(--dim)] uppercase">Next audit steps</p>
            <ol className="mt-1 list-decimal space-y-1 pl-5 text-sm leading-relaxed text-[var(--text)]">
              {data.aiSummary.nextSteps.map((step, i) => (
                <li key={i}>{step}</li>
              ))}
            </ol>
            <p className="mt-3 rounded-lg bg-[var(--amber-bg)] px-3 py-2 text-sm text-[var(--amber)]">
              {data.aiSummary.caution}
            </p>
            <p className="mt-2 text-xs text-[var(--dim)]">{data.aiSummary.source}</p>
          </div>
        ) : (
          <p className="mt-1 text-sm text-[var(--dim)]">
            One click turns the results into a short brief: key findings, people who link them, and the next audit
            steps. It is written by fixed rules and works offline.
          </p>
        )}
        <div className="mt-4 border-t border-[var(--border)] pt-3">
          <button type="button" aria-expanded={aiOpen} onClick={() => setAiOpen(!aiOpen)} className="text-sm font-semibold text-[var(--accent)]">✦ Get an AI second opinion {aiOpen ? "↑" : "↓"}</button>
          {data.aiText && !aiOpen && <p className="mt-2 text-sm leading-relaxed whitespace-pre-wrap text-[var(--text)]">{data.aiText}</p>}
          {aiOpen && (
            <div className="mt-2 grid gap-3">
              <p className="text-sm text-[var(--dim)]">1. Copy this prompt into the AI assistant you are allowed to use. People and vendors are replaced with codes, so no names leave this computer.</p>
              <textarea readOnly aria-label="Prompt for the AI assistant" value={ai.text} rows={7} className="w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] p-3 font-mono text-xs text-[var(--text)]" onFocus={(e) => e.target.select()} />
              <button type="button" onClick={async (e) => { const box = e.currentTarget.previousElementSibling as HTMLTextAreaElement; try { await navigator.clipboard.writeText(ai.text); } catch { box.select(); document.execCommand("copy"); } setCopied(true); }} className="justify-self-start rounded-lg border border-[var(--border)] px-3 py-2 text-sm font-semibold text-[var(--text)]">{copied ? "Copied" : "Copy the prompt"}</button>
              <p className="text-sm text-[var(--dim)]">2. Paste the reply here. The codes turn back into names on this computer. Check it against the results before you keep it.</p>
              <textarea aria-label="Reply from the AI assistant" value={reply || data.aiText} onChange={(e) => setReply(e.target.value)} rows={6} placeholder="Paste the AI's reply" className="w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] p-3 text-sm text-[var(--text)]" />
              <div className="flex gap-2">
                <button type="button" onClick={async () => { await api.saveAiText({ text: ai.decode(reply || data.aiText) }); setReply(""); setAiOpen(false); await queryClient.invalidateQueries({ queryKey: ["state"] }); }} className="rounded-lg bg-[#0e1b2c] px-3 py-2 text-sm font-semibold text-white dark:bg-[#e8eff6] dark:text-[#0e1b2c]">Keep in the report</button>
                {data.aiText && <button type="button" onClick={async () => { await api.saveAiText({ text: "" }); setReply(""); await queryClient.invalidateQueries({ queryKey: ["state"] }); }} className="rounded-lg border border-[var(--border)] px-3 py-2 text-sm font-semibold text-[var(--text)]">Remove</button>}
              </div>
            </div>
          )}
        </div>
      </section>

      {/* Charts */}
      <div className="grid gap-4 lg:grid-cols-2">
        <section className="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--surface)] px-4 py-4">
          <h2 className="text-base font-bold text-[var(--text)]">Red flags by type</h2>
          <p className="text-sm text-[var(--dim)]">
            {s.ruleCount} checks · ★ = priority vendor-master check
          </p>
          <div className="mt-2 h-[340px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={typeChart} layout="vertical" margin={{ top: 4, right: 16, bottom: 0, left: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: "var(--dim)" }} />
                <YAxis type="category" dataKey="name" width={132} tick={{ fontSize: 11, fill: "var(--dim)" }} />
                <Tooltip formatter={(value) => [`${value} exceptions`, "Count"]} />
                <Bar isAnimationActive={false} dataKey="count" radius={[0, 4, 4, 0]}>
                  {typeChart.map((entry) => (
                    <Cell key={entry.name} fill={entry.fill} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <ul className="mt-1 divide-y divide-[var(--border)]">
            {data.byType.map((b) => (
              <li key={b.type} className="flex items-baseline justify-between gap-3 py-1.5 text-sm">
                <span className="text-[var(--text)]">
                  <span className="mr-2 inline-block h-2.5 w-2.5 rounded-sm" style={{ background: TYPE_COLORS[b.type] }} />
                  {b.priority ? "★ " : ""}{b.label}
                  <span className="ml-2 font-mono text-xs text-[var(--dim)]">{b.notRun || `${b.score} pts`}</span>
                </span>
                <span className="font-mono whitespace-nowrap text-[var(--dim)]">
                  {b.notRun ? "Not run" : `${b.count} · ${inrShort(b.amount)}`}
                </span>
              </li>
            ))}
          </ul>
        </section>

        <section className="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--surface)] px-4 py-4">
          <h2 className="text-base font-bold text-[var(--text)]">Flagged value by month</h2>
          <p className="text-sm text-[var(--dim)]">Red = value of flagged payments, grey = clean</p>
          <div className="mt-2 h-[220px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={monthChart} margin={{ top: 8, right: 8, bottom: 0, left: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="name" tick={{ fontSize: 11, fill: "var(--dim)" }} />
                <YAxis tickFormatter={(v: number) => inrShort(v)} tick={{ fontSize: 11, fill: "var(--dim)" }} width={64} />
                <Tooltip formatter={(value, name) => [inr(Number(value)), name === "flagged" ? "Flagged" : "Clean"]} />
                <Bar isAnimationActive={false} dataKey="clean" stackId="v" fill="#b9c6d4" />
                <Bar isAnimationActive={false} dataKey="flagged" stackId="v" fill="#d92d20" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <h3 className="mt-2 text-sm font-bold text-[var(--text)]">Highest-risk vendors</h3>
          <ul className="mt-1 space-y-2">
            {topVendors.map((v) => (
              <li key={v.vendor}>
                <div className="flex items-baseline justify-between gap-3 text-sm">
                  <span className="font-medium text-[var(--text)]">{v.vendor}</span>
                  <span className="font-mono text-xs text-[var(--dim)]">
                    {v.flags} flag{v.flags === 1 ? "" : "s"} · max risk {v.maxScore} · {inrShort(v.total)}
                  </span>
                </div>
                <div className="mt-1 h-2 overflow-hidden rounded-full bg-[var(--surface-2)]">
                  <div
                    className="h-full rounded-full"
                    style={{
                      width: `${v.maxScore}%`,
                      background: v.maxScore >= 85 ? "#d92d20" : v.maxScore >= 60 ? "#e8930c" : "#7a8ca3",
                    }}
                  />
                </div>
              </li>
            ))}
          </ul>
        </section>
      </div>

      {/* Top exceptions */}
      <section>
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-bold text-[var(--text)]">Start here — top 5 exceptions</h2>
          <button type="button" onClick={onShowExceptions} className="text-sm font-semibold text-[var(--accent)]">
            See all →
          </button>
        </div>
        <div className="mt-3 grid gap-3">
          {data.exceptions.slice(0, 5).map((e) => {
            const sev = severityStyle(e.severity);
            return (
              <button
                key={e.key}
                type="button"
                onClick={() => onOpenException(e.key)}
                aria-label={`Open exception: ${e.title}`}
                className="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--surface)] px-4 py-3 text-left"
              >
                <div className="flex items-start justify-between gap-3">
                  <span className="rounded px-2 py-0.5 text-xs font-semibold tracking-wide uppercase" style={{ background: sev.bg, color: sev.fg }}>
                    {e.severity} · {e.score}
                  </span>
                  <span className="font-mono font-semibold text-[var(--text)]">{inr(e.amount)}</span>
                </div>
                <p className="mt-1.5 font-semibold text-[var(--text)]">{e.title}</p>
                <p className="text-sm text-[var(--dim)]">
                  {e.typeLabel} · {fmtDate(e.date)}
                </p>
              </button>
            );
          })}
        </div>
      </section>
    </div>
  );
}

function Kpi({ label, value, sub }: { label: string; value: string; sub: string }) {
  return (
    <div className="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--surface)] px-4 py-3">
      <p className="text-xs font-semibold tracking-wide text-[var(--dim)] uppercase">{label}</p>
      <p className="mt-1 font-mono text-2xl font-semibold text-[var(--text)]">{value}</p>
      <p className="text-sm text-[var(--dim)]">{sub}</p>
    </div>
  );
}

/* ----------------------------------------------------------------- method */

function Method({ data, onNotice }: { data: State; onNotice: (msg: string) => void }) {
  const queryClient = useQueryClient();
  const p = data.params;

  const [approvalLimit, setApprovalLimit] = useState(p.approvalLimit);
  const [duplicateWindowDays, setDuplicateWindowDays] = useState(p.duplicateWindowDays);
  const [roundMin, setRoundMin] = useState(p.roundMin);
  const [unusualMultiplier, setUnusualMultiplier] = useState(p.unusualMultiplier);
  const [splitWindowDays, setSplitWindowDays] = useState(p.splitWindowDays);
  const [weekend, setWeekend] = useState(p.weekend);

  const applyParams = useMutation({
    mutationFn: () =>
      api.updateParams({ approvalLimit, duplicateWindowDays, roundMin, unusualMultiplier, splitWindowDays, weekend }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["state"] });
      onNotice("Thresholds updated and ledger re-scanned. Check the Dashboard for the new score.");
    },
    onError: () => onNotice("Couldn't apply thresholds. Check the values and try again."),
  });

  const rules = [
    {
      name: "★ Bank account changed just before payment",
      score: 96,
      how: "Vendor-master bank account changed within 10 days before a payment to the new account (or the account paid into suddenly changes inside the ledger). The classic payment-diversion pattern.",
    },
    {
      name: "★ SoD conflict — creator approves payment",
      score: 94,
      how: "The user who created the vendor in the master also approved payments to it. Maker and checker are the same person, so no independent check existed.",
    },
    {
      name: "★ Same person entered and approved",
      score: 90,
      how: "The maker and checker recorded for a payment are the same person.",
    },
    {
      name: "★ GSTIN / PAN mismatch or inactive GSTIN",
      score: 92,
      how: "GSTIN is inactive/cancelled, malformed, or the PAN embedded in the GSTIN does not match the vendor-master PAN. Input tax credit on those invoices is at risk.",
    },
    {
      name: "★ Dormant vendor suddenly active",
      score: 90,
      how: "No transactions for over six months (last-active date in the master, or a six-month gap in the ledger), then significant payments resume.",
    },
    {
      name: "Vendor created and paid same day",
      score: 88,
      how: "First payment on the vendor-creation date itself — no time for KYC, GSTIN or bank verification before money went out.",
    },
    {
      name: "Vendor–employee bank match",
      score: 95,
      how: "Every vendor payment account is matched against the employee bank-account master. A match suggests a shell vendor or diverted payments.",
    },
    {
      name: "Duplicate payment",
      score: 85,
      how: `Same vendor + same amount within ${p.duplicateWindowDays} days. The same invoice paid again is reported whatever the gap, also when the amount differs by up to 5%. Spelling, spaces and leading zeros are ignored.`,
    },
    {
      name: "Split payments",
      score: 75,
      how: `Three or more payments to one vendor within ${p.splitWindowDays} days, each below the ${inr(p.approvalLimit)} approval limit, totalling above it.`,
    },
    {
      name: "Unusual amount",
      score: 65,
      how: `Payment at least ${p.unusualMultiplier}× the vendor's own median payment (minimum ₹25,000), so each vendor is judged against its own history.`,
    },
    {
      name: "Round amount",
      score: 40,
      how: `Exact multiples of ₹10,000 at or above ${inr(p.roundMin)}. Genuine invoices rarely land on round figures.`,
    },
    {
      name: "Weekend / holiday entry",
      score: 35,
      how: `Payments posted on ${p.weekend === "sun" ? "Sunday" : "Saturday, Sunday"} or a fixed national holiday. Festivals that change date each year are not included.`,
    },
  ];

  return (
    <div className="mt-4 grid gap-4">
      <section className="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--surface)] px-4 py-4">
        <h2 className="text-lg font-bold text-[var(--text)]">How the scanner works</h2>
        <p className="mt-1 text-sm leading-relaxed text-[var(--dim)]">
          Twelve fixed rules run on every payment, with no sampling. Each flag gives its reason and a suggested audit
          procedure. A check without the data it needs is shown as "Not run". Connect the Dots then looks across the flags
          for the same people. AI is optional and only helps with interpretation.
        </p>
        <p className="mt-2 text-sm leading-relaxed text-[var(--dim)]">
          The risk score has two parts: up to 60 for the variety of checks that failed (now {data.summary.variety}), and up to 40
          for the share of value under Critical or High flags (now {data.summary.spread}). A long ledger does not raise the score
          just because it is long. Any Critical flag keeps it at 25 or more. False positives are left out.
        </p>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          {rules.map((r) => (
            <div key={r.name} className="rounded-lg bg-[var(--bg)] px-3 py-3">
              <p className="flex items-baseline justify-between gap-2 font-semibold text-[var(--text)]">
                {r.name}
                <span className="font-mono text-sm text-[var(--accent)]">{r.score} pts</span>
              </p>
              <p className="mt-1 text-sm leading-relaxed text-[var(--dim)]">{r.how}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--surface)] px-4 py-4">
        <h2 className="text-lg font-bold text-[var(--text)]">Tune the thresholds & re-scan</h2>
        <p className="mt-1 text-sm text-[var(--dim)]">
          Try raising the approval limit to ₹1,00,000 — the split-payment flags change live.
        </p>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <NumberField label="Approval limit (₹)" value={approvalLimit} onChange={setApprovalLimit} field={FIELDS.updateParams.approvalLimit} />
          <NumberField label="Duplicate window (days)" value={duplicateWindowDays} onChange={setDuplicateWindowDays} field={FIELDS.updateParams.duplicateWindowDays} />
          <NumberField label="Round-amount minimum (₹)" value={roundMin} onChange={setRoundMin} field={FIELDS.updateParams.roundMin} />
          <NumberField label="Split window (days)" value={splitWindowDays} onChange={setSplitWindowDays} field={FIELDS.updateParams.splitWindowDays} />
          <label className="text-sm font-medium text-[var(--text)]">Weekly off<select value={weekend} onChange={(e) => setWeekend(e.target.value as typeof weekend)} className="mt-1 block w-full rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-sm"><option value="sat_sun">Saturday and Sunday</option><option value="sun">Sunday only</option></select></label>
          <NumberField label="Unusual multiplier (× median)" value={unusualMultiplier} onChange={setUnusualMultiplier} field={FIELDS.updateParams.unusualMultiplier} />
        </div>
        <button
          type="button"
          onClick={() => applyParams.mutate()}
          disabled={applyParams.isPending}
          className="mt-4 rounded-lg bg-[#d92d20] px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
        >
          {applyParams.isPending ? "Re-scanning…" : "Apply & re-scan ledger"}
        </button>
      </section>

      <section className="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--surface)] px-4 py-4">
        <h2 className="text-lg font-bold text-[var(--text)]">Limitations</h2>
        <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-[var(--dim)]">
          <li>Red flags are indicators, not proof of fraud. Advances are legitimately round; genuine supplies can be split across invoices.</li>
          <li>Rules only see what is in the ledger — cash payments, collusion with forged documents and off-book transactions stay invisible.</li>
          <li>Thresholds need tuning per client: approval limits, holiday calendars and vendor behaviour differ by business.</li>
          <li>Bank-match is only as complete as the employee bank master; a relative's account would not match.</li>
          <li>GSTIN status comes from your file. Check it on the GST portal before concluding.</li>
          <li>Connect the Dots depends on correct user IDs. Shared passwords hide the real person, and leave cover can make a normal case look unusual.</li>
          <li>Equal monthly payments such as rent can appear as possible duplicates. Mark them as false positives.</li>
          <li>Payments and credit notes are not matched with each other. Negative amounts are listed but not tested.</li>
        </ul>
      </section>
    </div>
  );
}

function NumberField({
  label,
  value,
  onChange,
  field,
}: {
  label: string;
  value: number;
  onChange: (v: number) => void;
  field: Record<string, string | number | boolean>;
}) {
  const id = `field-${label.replace(/[^a-z0-9]+/gi, "-").toLowerCase()}`;
  return (
    <div>
      <label htmlFor={id} className="text-sm font-medium text-[var(--text)]">
        {label}
      </label>
      <input
        {...field}
        id={id}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 font-mono text-sm text-[var(--text)]"
      />
    </div>
  );
}
