import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, getToken } from "@/lib/api";
import { formatInr, isoToDisplay, todayIso } from "@/lib/format";
import { Button, Input, Panel, Select } from "@/components/ui";

const REPORTS = [
  { id: "pending-invoices", label: "Pending Invoices" },
  { id: "final-invoices", label: "Final Invoices" },
  { id: "unadjusted-receipts", label: "Unadjusted Receipts" },
  { id: "payments-register", label: "Payments Register" },
  { id: "cash-bank", label: "Cash & Bank Book" },
  { id: "sales", label: "Sales / GST Summary" },
  { id: "commission", label: "Commission Report" },
  { id: "item-sales", label: "Item-wise Sales" },
  { id: "guest-ledger", label: "Guest Ledger" },
];

export function ReportsPage() {
  const [name, setName] = useState("pending-invoices");
  const [from, setFrom] = useState(todayIso());
  const [to, setTo] = useState(todayIso());
  const q = useQuery({
    queryKey: ["report", name, from, to],
    queryFn: () =>
      api<any>(`/reports/${name}?from=${isoToDisplay(from)}&to=${isoToDisplay(to)}&format=json`),
  });

  function download(fmt: "xlsx" | "pdf") {
    const url = `/api/reports/${name}?from=${isoToDisplay(from)}&to=${isoToDisplay(to)}&format=${fmt}`;
    fetch(url, { headers: { Authorization: `Bearer ${getToken()}` } })
      .then((r) => r.blob())
      .then((blob) => {
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `${name}.${fmt}`;
        a.click();
      });
  }

  const rows: Record<string, unknown>[] = q.data?.rows || [];
  const headers = rows[0] ? Object.keys(rows[0]) : [];

  return (
    <div className="space-y-4">
      <h1 className="font-display text-2xl text-brand-900">Reports</h1>
      <Panel className="grid sm:grid-cols-4 gap-2">
        <Select value={name} onChange={(e) => setName(e.target.value)}>
          {REPORTS.map((r) => (
            <option key={r.id} value={r.id}>{r.label}</option>
          ))}
        </Select>
        <Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
        <Input type="date" value={to} onChange={(e) => setTo(e.target.value)} />
        <div className="flex gap-2">
          <Button variant="secondary" className="flex-1" onClick={() => download("xlsx")}>Excel</Button>
          <Button variant="secondary" className="flex-1" onClick={() => download("pdf")}>PDF</Button>
        </div>
      </Panel>
      <Panel className="overflow-x-auto">
        <h2 className="font-medium mb-3">{q.data?.name || REPORTS.find((r) => r.id === name)?.label}</h2>
        {rows.length === 0 ? (
          <p className="text-sm text-muted">No rows</p>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-muted border-b">
                {headers.map((h) => (
                  <th key={h} className="py-2 pr-3 font-medium">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={i} className="border-b border-stone-100">
                  {headers.map((h) => {
                    const v = r[h];
                    const looksMoney = /amount|total|cash|bank|taxable|cgst|sgst|balance|due|paid|commission|unadjusted/i.test(h);
                    return (
                      <td key={h} className="py-2 pr-3 tabular-nums">
                        {looksMoney && (typeof v === "string" || typeof v === "number")
                          ? formatInr(v as string)
                          : String(v ?? "")}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Panel>
    </div>
  );
}
