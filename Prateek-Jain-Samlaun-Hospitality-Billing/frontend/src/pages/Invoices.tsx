import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { api } from "@/lib/api";
import { formatInr, isoToDisplay, todayIso } from "@/lib/format";
import { useAuth } from "@/lib/auth";
import { openPdf } from "@/lib/pdf";
import { shareInvoiceWhatsApp } from "@/lib/whatsapp";
import { Badge, Button, Input, Panel, Select, toast } from "@/components/ui";

type Invoice = {
  "Invoice No": string;
  Date: string;
  "Guest Name": string;
  "Room No": string;
  "Table No"?: string;
  "Grand Total": string;
  Balance: string;
  "Payment Status": string;
  Status: string;
  Reference: string;
  "PDF Link": string;
};

export function InvoicesPage() {
  const { isAdmin } = useAuth();
  const qc = useQueryClient();
  const [from, setFrom] = useState(todayIso());
  const [to, setTo] = useState(todayIso());
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const invQ = useQuery({
    queryKey: ["invoices", from, to, status],
    queryFn: () => {
      const params = new URLSearchParams();
      params.set("from", isoToDisplay(from));
      params.set("to", isoToDisplay(to));
      if (status) params.set("status", status);
      return api<Invoice[]>(`/invoices?${params}`);
    },
  });

  const rows = useMemo(() => {
    const s = q.trim().toLowerCase();
    if (!s) return invQ.data || [];
    return (invQ.data || []).filter(
      (i) =>
        i["Invoice No"].toLowerCase().includes(s) ||
        i["Guest Name"].toLowerCase().includes(s) ||
        (i.Reference || "").toLowerCase().includes(s)
    );
  }, [invQ.data, q]);

  return (
    <div className="space-y-4">
      <h1 className="font-display text-2xl text-brand-900">Invoices</h1>
      <Panel className="grid sm:grid-cols-4 gap-2">
        <Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
        <Input type="date" value={to} onChange={(e) => setTo(e.target.value)} />
        <Select value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All statuses</option>
          <option value="Pending">Pending</option>
          <option value="Partly Paid">Partly Paid</option>
          <option value="Paid">Paid</option>
          <option value="Cancelled">Cancelled</option>
        </Select>
        <Input placeholder="Search" value={q} onChange={(e) => setQ(e.target.value)} />
      </Panel>
      <div className="space-y-2">
        {rows.map((inv) => (
          <Panel key={inv["Invoice No"]} className="flex flex-wrap justify-between gap-3">
            <div>
              <div className="font-medium">{inv["Invoice No"]}</div>
              <div className="text-sm text-muted">
                {inv.Date} · {inv["Guest Name"]}
                {inv["Table No"] ? ` · Table ${inv["Table No"]}` : inv["Room No"] ? ` · Rm ${inv["Room No"]}` : ""}
              </div>
              <div className="flex gap-2 mt-1">
                <Badge tone={inv["Payment Status"] === "Paid" ? "ok" : inv.Status === "Cancelled" ? "danger" : "warn"}>
                  {inv["Payment Status"] || inv.Status}
                </Badge>
                <span className="text-sm tabular-nums">{formatInr(inv["Grand Total"])}</span>
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button
                size="sm"
                variant="secondary"
                onClick={() =>
                  openPdf(`/invoices/${encodeURIComponent(inv["Invoice No"])}/pdf`).catch((e) =>
                    toast(e.message, "err")
                  )
                }
              >
                Print
              </Button>
              <Button
                size="sm"
                variant="secondary"
                onClick={() =>
                  shareInvoiceWhatsApp(inv["Invoice No"]).catch((e) =>
                    toast(e instanceof Error ? e.message : "WhatsApp failed", "err")
                  )
                }
              >
                WhatsApp
              </Button>
              {isAdmin && inv.Status !== "Cancelled" && (
                <Button
                  size="sm"
                  variant="danger"
                  onClick={async () => {
                    const reason = prompt("Cancel reason (required)");
                    if (!reason || reason.length < 3) return;
                    try {
                      await api(`/invoices/${encodeURIComponent(inv["Invoice No"])}/cancel`, {
                        body: { reason },
                      });
                      toast("Cancelled");
                      qc.invalidateQueries({ queryKey: ["invoices"] });
                    } catch (e) {
                      toast(e instanceof Error ? e.message : "Failed", "err");
                    }
                  }}
                >
                  Cancel
                </Button>
              )}
            </div>
          </Panel>
        ))}
      </div>
    </div>
  );
}
