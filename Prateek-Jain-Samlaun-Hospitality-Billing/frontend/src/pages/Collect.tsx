import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { api } from "@/lib/api";
import { formatInr } from "@/lib/format";
import { uid } from "@/lib/utils";
import { Button, Label, Panel, Select, toast } from "@/components/ui";
import { PaymentDialog, type PaymentPayload } from "@/components/PaymentDialog";
import { PageTitle, StepLabel, Tip } from "@/components/Guide";

type Guest = {
  "Guest ID": string;
  "Guest Name": string;
  "Room No": string;
  Mobile?: string;
  Status?: string;
  due: string;
  advance: string;
};
type Invoice = {
  "Invoice No": string;
  "Guest ID": string;
  "Guest Name": string;
  "Grand Total": string;
  Balance: string;
  "Payment Status": string;
  Status: string;
};

export function CollectPage() {
  const qc = useQueryClient();
  const guestsQ = useQuery({ queryKey: ["guests"], queryFn: () => api<Guest[]>("/guests") });
  const invQ = useQuery({ queryKey: ["invoices"], queryFn: () => api<Invoice[]>("/invoices") });
  const [guestId, setGuestId] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [adjustFirst, setAdjustFirst] = useState(true);
  const [payOpen, setPayOpen] = useState(false);
  const [busy, setBusy] = useState(false);

  const pending = useMemo(() => {
    return (invQ.data || []).filter(
      (i) =>
        i["Guest ID"] === guestId &&
        i.Status !== "Cancelled" &&
        i["Payment Status"] !== "Paid" &&
        Number(i.Balance || i["Grand Total"]) > 0
    );
  }, [invQ.data, guestId]);

  const due = pending
    .filter((i) => selected.includes(i["Invoice No"]))
    .reduce((s, i) => s + Number(i.Balance || i["Grand Total"] || 0), 0);

  const guest = (guestsQ.data || []).find((g) => g["Guest ID"] === guestId);

  async function confirm(payments: PaymentPayload[]) {
    if (!payments.length) return;
    setBusy(true);
    try {
      let useAdvance = adjustFirst;
      for (const p of payments) {
        await api("/receipts", {
          idempotencyKey: uid(),
          body: {
            guest_id: guestId,
            guest_name: guest?.["Guest Name"] || "",
            room_no: guest?.["Room No"] || "",
            type: "Bill Payment",
            invoice_nos: selected,
            adjust_advance_first: useAdvance,
            payment: {
              mode: p.mode,
              amount: p.amount,
              cash: p.cash,
              bank: p.bank,
              bank_mode: p.bank_mode,
              remarks: p.remarks,
            },
          },
        });
        useAdvance = false;
      }
      toast("Payment saved successfully");
      setPayOpen(false);
      setSelected([]);
      qc.invalidateQueries({ queryKey: ["invoices"] });
      qc.invalidateQueries({ queryKey: ["receipts"] });
      qc.invalidateQueries({ queryKey: ["guests"] });
    } catch (e) {
      toast(e instanceof Error ? e.message : "Failed", "err");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <PageTitle
        title="Take Payment"
        help="Use this when a guest wants to pay for unpaid food bills."
      />
      <Tip>
        Choose the guest → tick the bills → tap <b>Take money</b>. If they already paid advance, keep the box ticked.
      </Tip>

      <Panel className="space-y-2">
        <StepLabel n={1} title="Choose guest" done={!!guestId} />
        <Label>Guest name</Label>
        <Select value={guestId} onChange={(e) => { setGuestId(e.target.value); setSelected([]); }}>
          <option value="">— Tap to choose —</option>
          {(guestsQ.data || [])
            .filter(
              (g) =>
                (g["Guest Name"] || "").trim() &&
                (g.Mobile || "").trim() &&
                (Number(g.due) > 0 || g.Status !== "Checked-out")
            )
            .map((g) => (
              <option key={g["Guest ID"]} value={g["Guest ID"]}>
                {g["Guest Name"]}
                {g["Room No"] ? ` · Room ${g["Room No"]}` : ""}
                {Number(g.due) > 0 ? ` · unpaid ${formatInr(g.due)}` : ""}
              </option>
            ))}
        </Select>
      </Panel>

      {guestId && (
        <Panel className="space-y-2">
          <div className="flex justify-between items-center">
            <StepLabel n={2} title="Tick bills to pay" done={selected.length > 0} />
            <Button
              size="sm"
              variant="secondary"
              onClick={() => setSelected(pending.map((p) => p["Invoice No"]))}
            >
              Select all unpaid
            </Button>
          </div>
          {pending.length === 0 && (
            <p className="text-sm text-muted">This guest has no unpaid bills.</p>
          )}
          {pending.map((inv) => (
            <label key={inv["Invoice No"]} className="flex items-center gap-3 text-sm border-b border-stone-100 py-3">
              <input
                type="checkbox"
                className="h-5 w-5"
                checked={selected.includes(inv["Invoice No"])}
                onChange={(e) =>
                  setSelected((prev) =>
                    e.target.checked
                      ? [...prev, inv["Invoice No"]]
                      : prev.filter((x) => x !== inv["Invoice No"])
                  )
                }
              />
              <span className="flex-1">
                Bill {inv["Invoice No"]}
                <span className="block text-xs text-muted">{inv["Payment Status"]}</span>
              </span>
              <span className="tabular-nums font-semibold">{formatInr(inv.Balance || inv["Grand Total"])}</span>
            </label>
          ))}
          <label className="flex items-start gap-2 text-sm pt-2 rounded-xl bg-brand-50 p-3">
            <input
              type="checkbox"
              className="mt-1 h-4 w-4"
              checked={adjustFirst}
              onChange={(e) => setAdjustFirst(e.target.checked)}
            />
            <span>
              First use advance money already with us
              <span className="block text-xs text-muted">
                Available advance: {formatInr(guest?.advance)}
              </span>
            </span>
          </label>
          <StepLabel n={3} title="Take the money" />
          <Button className="w-full" size="lg" disabled={!selected.length} onClick={() => setPayOpen(true)}>
            Take money {due > 0 ? formatInr(due) : ""}
          </Button>
        </Panel>
      )}
      <PaymentDialog
        open={payOpen}
        title="Take money from guest"
        defaultAmount={due}
        busy={busy}
        onClose={() => setPayOpen(false)}
        onConfirm={confirm}
      />
    </div>
  );
}
