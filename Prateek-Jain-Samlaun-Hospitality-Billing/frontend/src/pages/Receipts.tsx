import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { api } from "@/lib/api";
import { formatInr, isoToDisplay, todayIso } from "@/lib/format";
import { openPdf } from "@/lib/pdf";
import { Badge, Button, Input, Panel, Select, toast } from "@/components/ui";

type Receipt = {
  "Receipt No": string;
  Date: string;
  "Guest Name": string;
  Type: string;
  Cash: string;
  Bank: string;
  Total: string;
  Unadjusted: string;
  "Bank Mode": string;
};

export function ReceiptsPage() {
  const qc = useQueryClient();
  const [from, setFrom] = useState(todayIso());
  const [to, setTo] = useState(todayIso());
  const [type, setType] = useState("");
  const [unadjOnly, setUnadjOnly] = useState(false);
  const [manual, setManual] = useState({ receipt_no: "", invoice_no: "", amount: "" });

  const q = useQuery({
    queryKey: ["receipts", from, to, type, unadjOnly],
    queryFn: () => {
      const p = new URLSearchParams();
      p.set("from", isoToDisplay(from));
      p.set("to", isoToDisplay(to));
      if (type) p.set("type", type);
      if (unadjOnly) p.set("unadjusted_only", "true");
      return api<Receipt[]>(`/receipts?${p}`);
    },
  });

  return (
    <div className="space-y-4">
      <h1 className="font-display text-2xl text-brand-900">Receipts</h1>
      <Panel className="grid sm:grid-cols-4 gap-2">
        <Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
        <Input type="date" value={to} onChange={(e) => setTo(e.target.value)} />
        <Select value={type} onChange={(e) => setType(e.target.value)}>
          <option value="">All types</option>
          <option>Advance</option>
          <option>Ad-hoc</option>
          <option>Bill Payment</option>
          <option>Checkout Payment</option>
          <option>Refund</option>
        </Select>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={unadjOnly} onChange={(e) => setUnadjOnly(e.target.checked)} />
          Unadjusted only
        </label>
      </Panel>

      <Panel className="space-y-2">
        <h2 className="font-medium">Manual adjust</h2>
        <div className="grid sm:grid-cols-4 gap-2">
          <Input placeholder="Receipt No" value={manual.receipt_no} onChange={(e) => setManual({ ...manual, receipt_no: e.target.value })} />
          <Input placeholder="Invoice No" value={manual.invoice_no} onChange={(e) => setManual({ ...manual, invoice_no: e.target.value })} />
          <Input placeholder="Amount" type="number" value={manual.amount} onChange={(e) => setManual({ ...manual, amount: e.target.value })} />
          <Button
            onClick={async () => {
              try {
                await api("/adjustments/manual", {
                  body: {
                    pairs: [{ receipt_no: manual.receipt_no, invoice_no: manual.invoice_no, amount: Number(manual.amount) }],
                    method: "Payment",
                  },
                });
                toast("Adjusted");
                qc.invalidateQueries({ queryKey: ["receipts"] });
                qc.invalidateQueries({ queryKey: ["invoices"] });
              } catch (e) {
                toast(e instanceof Error ? e.message : "Failed", "err");
              }
            }}
          >
            Adjust
          </Button>
        </div>
      </Panel>

      <div className="space-y-2">
        {(q.data || []).map((r) => (
          <Panel key={r["Receipt No"]} className="flex flex-wrap justify-between gap-3">
            <div>
              <div className="font-medium">{r["Receipt No"]}</div>
              <div className="text-sm text-muted">
                {r.Date} · {r["Guest Name"]} · {r.Type}
              </div>
              <div className="flex gap-2 mt-1 text-sm">
                <span>Cash {formatInr(r.Cash)}</span>
                <span>Bank {formatInr(r.Bank)}</span>
                {Number(r.Unadjusted) > 0 && <Badge tone="warn">Unadj {formatInr(r.Unadjusted)}</Badge>}
              </div>
            </div>
            <Button
              size="sm"
              variant="secondary"
              onClick={() =>
                openPdf(`/receipts/${encodeURIComponent(r["Receipt No"])}/pdf`).catch((e) =>
                  toast(e.message, "err")
                )
              }
            >
              Print
            </Button>
          </Panel>
        ))}
      </div>
    </div>
  );
}
