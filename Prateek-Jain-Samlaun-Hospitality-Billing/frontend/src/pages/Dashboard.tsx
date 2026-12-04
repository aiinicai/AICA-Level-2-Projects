import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import {
  UtensilsCrossed,
  CreditCard,
  Wallet,
  Users,
  FileText,
  ChevronRight,
} from "lucide-react";
import { api } from "@/lib/api";
import { formatInr, isoToDisplay, todayIso } from "@/lib/format";
import { Button, Input, Label, Panel } from "@/components/ui";
import { PageTitle, Tip } from "@/components/Guide";

type Dash = {
  from: string;
  to: string;
  bills_count: number;
  sales: string;
  discount: string;
  taxable: string;
  cgst: string;
  sgst: string;
  cash_collected: string;
  bank_collected: string;
  total_pending: string;
  total_unadjusted: string;
  top_items: { name: string; qty: string; amount: string }[];
};

const ACTIONS = [
  {
    to: "/pos",
    title: "Make a New Bill",
    desc: "Guest ordered food? Create the bill here.",
    icon: UtensilsCrossed,
    tone: "bg-accent text-white",
  },
  {
    to: "/collect",
    title: "Take Payment",
    desc: "Guest wants to pay an unpaid bill.",
    icon: CreditCard,
    tone: "bg-brand-900 text-white",
  },
  {
    to: "/advance",
    title: "Take Advance Money",
    desc: "Guest gives money before ordering.",
    icon: Wallet,
    tone: "bg-brand-800 text-white",
  },
  {
    to: "/guests",
    title: "Guests & Checkout",
    desc: "Check-in, see dues, settle room.",
    icon: Users,
    tone: "bg-stone-800 text-white",
  },
  {
    to: "/invoices",
    title: "Find Old Bills",
    desc: "Search, reprint or cancel a bill.",
    icon: FileText,
    tone: "bg-stone-700 text-white",
  },
];

export function DashboardPage() {
  const [from, setFrom] = useState(todayIso());
  const [to, setTo] = useState(todayIso());
  const [showDetails, setShowDetails] = useState(false);
  const q = useQuery({
    queryKey: ["dashboard", from, to],
    queryFn: () =>
      api<Dash>(`/dashboard?from=${isoToDisplay(from)}&to=${isoToDisplay(to)}`),
  });
  const d = q.data;

  return (
    <div className="space-y-4">
      <PageTitle
        title="What do you want to do?"
        help="Tap one big button below. You do not need to know computer terms."
      />

      <Tip>
        Most common work: <b>Make a New Bill</b> → then either take money now, or keep the bill unpaid till checkout.
      </Tip>

      <div className="grid gap-3 sm:grid-cols-2">
        {ACTIONS.map((a) => (
          <Link
            key={a.to}
            to={a.to}
            className={`rounded-2xl p-4 shadow-sm active:scale-[0.99] transition ${a.tone}`}
          >
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-3">
                <div className="rounded-xl bg-white/15 p-2.5">
                  <a.icon size={26} />
                </div>
                <div>
                  <div className="font-semibold text-lg leading-tight">{a.title}</div>
                  <div className="text-sm opacity-90 mt-1">{a.desc}</div>
                </div>
              </div>
              <ChevronRight className="opacity-70 shrink-0 mt-1" />
            </div>
          </Link>
        ))}
      </div>

      <Panel className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-semibold text-brand-900">Today at a glance</h2>
          <Button size="sm" variant="ghost" onClick={() => setShowDetails((v) => !v)}>
            {showDetails ? "Hide details" : "Show more numbers"}
          </Button>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <Stat label="Bills made" value={String(d?.bills_count ?? "—")} />
          <Stat label="Total sales" value={formatInr(d?.sales)} />
          <Stat label="Still unpaid" value={formatInr(d?.total_pending)} warn />
          <Stat label="Advance left" value={formatInr(d?.total_unadjusted)} />
        </div>
        {showDetails && (
          <>
            <div className="flex flex-wrap gap-3 items-end border-t border-stone-100 pt-3">
              <div>
                <Label>From date</Label>
                <Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
              </div>
              <div>
                <Label>To date</Label>
                <Input type="date" value={to} onChange={(e) => setTo(e.target.value)} />
              </div>
              <Button variant="secondary" onClick={() => { setFrom(todayIso()); setTo(todayIso()); }}>
                Back to today
              </Button>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-sm">
              <Stat label="Cash collected" value={formatInr(d?.cash_collected)} small />
              <Stat label="UPI / Card / Bank" value={formatInr(d?.bank_collected)} small />
              <Stat label="Discount given" value={formatInr(d?.discount)} small />
              <Stat label="Tax (CGST)" value={formatInr(d?.cgst)} small />
              <Stat label="Tax (SGST)" value={formatInr(d?.sgst)} small />
            </div>
            <div>
              <h3 className="font-medium mb-2 text-sm">Most ordered items</h3>
              {(d?.top_items || []).length === 0 ? (
                <p className="text-sm text-muted">No sales yet for this date.</p>
              ) : (
                (d?.top_items || []).map((it) => (
                  <div key={it.name} className="flex justify-between text-sm border-b border-stone-100 py-2">
                    <span>{it.name} × {Number(it.qty)}</span>
                    <span className="tabular-nums font-medium">{formatInr(it.amount)}</span>
                  </div>
                ))
              )}
            </div>
          </>
        )}
      </Panel>
    </div>
  );
}

function Stat({
  label,
  value,
  warn,
  small,
}: {
  label: string;
  value: string;
  warn?: boolean;
  small?: boolean;
}) {
  return (
    <div className={`rounded-xl border border-stone-200/80 bg-white/80 p-3 ${warn ? "border-amber-300 bg-amber-50/60" : ""}`}>
      <div className="text-[11px] text-muted">{label}</div>
      <div className={`mt-0.5 font-semibold tabular-nums ${small ? "text-base" : "text-lg"}`}>{value}</div>
    </div>
  );
}
