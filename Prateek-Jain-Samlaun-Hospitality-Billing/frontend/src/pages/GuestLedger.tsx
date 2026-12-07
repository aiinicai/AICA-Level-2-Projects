import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { api } from "@/lib/api";
import { formatInr } from "@/lib/format";
import { Button, Panel } from "@/components/ui";

export function GuestLedgerPage() {
  const { id } = useParams();
  const q = useQuery({
    queryKey: ["ledger", id],
    queryFn: () => api<any>(`/guests/${id}/ledger`),
    enabled: !!id,
  });
  const data = q.data;

  return (
    <div className="space-y-4">
      <div className="flex justify-between items-start gap-3">
        <div>
          <h1 className="font-display text-2xl text-brand-900">
            {data?.guest?.["Guest Name"] || "Guest"}
          </h1>
          <p className="text-sm text-muted">
            {data?.guest?.["Guest ID"]} · Room {data?.guest?.["Room No"] || "—"} · {data?.guest?.Status}
          </p>
        </div>
        <Button
          variant="secondary"
          onClick={() => {
            // statement via invoices PDF pattern — open print of ledger summary
            window.print();
          }}
        >
          Print statement
        </Button>
      </div>
      <div className="grid sm:grid-cols-2 gap-3">
        <Panel>
          <div className="text-xs text-muted">Closing due</div>
          <div className="text-xl font-semibold">{formatInr(data?.closing_due)}</div>
        </Panel>
        <Panel>
          <div className="text-xs text-muted">Unadjusted advance</div>
          <div className="text-xl font-semibold">{formatInr(data?.closing_advance)}</div>
        </Panel>
      </div>
      <Panel>
        <h2 className="font-medium mb-2">Invoices</h2>
        {(data?.invoices || []).map((inv: any) => (
          <div key={inv["Invoice No"]} className="flex justify-between text-sm border-b border-stone-100 py-2">
            <span>{inv["Invoice No"]} · {inv.Date}</span>
            <span>{formatInr(inv["Grand Total"])} · {inv["Payment Status"]}</span>
          </div>
        ))}
      </Panel>
      <Panel>
        <h2 className="font-medium mb-2">Receipts</h2>
        {(data?.receipts || []).map((r: any) => (
          <div key={r["Receipt No"]} className="flex justify-between text-sm border-b border-stone-100 py-2">
            <span>{r["Receipt No"]} · {r.Type}</span>
            <span>{formatInr(r.Total)}</span>
          </div>
        ))}
      </Panel>
    </div>
  );
}
