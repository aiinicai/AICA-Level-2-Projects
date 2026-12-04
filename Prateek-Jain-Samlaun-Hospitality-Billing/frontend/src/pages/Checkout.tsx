import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams, useNavigate } from "react-router-dom";
import { useState } from "react";
import { api } from "@/lib/api";
import { formatInr } from "@/lib/format";
import { Button, Panel, toast } from "@/components/ui";
import { PaymentDialog, type PaymentPayload } from "@/components/PaymentDialog";
import { PageTitle, Tip } from "@/components/Guide";

export function CheckoutPage() {
  const { id } = useParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const ledgerQ = useQuery({
    queryKey: ["ledger", id],
    queryFn: () => api<any>(`/guests/${id}/ledger`),
    enabled: !!id,
  });
  const [payOpen, setPayOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const due = Number(ledgerQ.data?.closing_due || 0);
  const adv = Number(ledgerQ.data?.closing_advance || 0);

  async function runCheckout(opts: {
    payment?: PaymentPayload;
    refund?: boolean;
    allow_pending?: boolean;
  }) {
    setBusy(true);
    try {
      // auto-adjust first via checkout endpoint
      const body: any = { allow_pending: !!opts.allow_pending };
      if (opts.payment) {
        body.collect_payment = {
          mode: opts.payment.mode,
          amount: opts.payment.amount,
          cash: opts.payment.cash,
          bank: opts.payment.bank,
          bank_mode: opts.payment.bank_mode,
          remarks: opts.payment.remarks,
        };
      }
      if (opts.refund && adv > 0) {
        body.refund = {
          guest_id: id,
          amount: adv,
          mode: "Cash",
          remarks: "Checkout refund",
        };
      }
      const res = await api<any>(`/guests/${id}/checkout`, { body });
      if (res.warning) toast(res.warning, "err");
      else toast("Checked out");
      qc.invalidateQueries({ queryKey: ["guests"] });
      nav("/guests");
    } catch (e) {
      toast(e instanceof Error ? e.message : "Failed", "err");
    } finally {
      setBusy(false);
      setPayOpen(false);
    }
  }

  const g = ledgerQ.data?.guest;

  return (
    <div className="space-y-4">
      <PageTitle
        title="Checkout / Settle"
        help="Use when the guest is leaving. We settle bills and advance money automatically."
      />
      <Panel>
        <div className="font-semibold text-lg">{g?.["Guest Name"] || "Guest"}</div>
        <div className="text-sm text-muted">
          {g?.["Room No"] ? `Room ${g["Room No"]}` : "No room"} · {g?.["Guest ID"]}
        </div>
        <div className="grid grid-cols-2 gap-3 mt-3">
          <div className="rounded-xl bg-amber-50 border border-amber-200 p-3">
            <div className="text-xs text-muted">Guest still owes</div>
            <div className="text-xl font-semibold tabular-nums">{formatInr(due)}</div>
          </div>
          <div className="rounded-xl bg-brand-50 border border-brand-100 p-3">
            <div className="text-xs text-muted">Extra money with us</div>
            <div className="text-xl font-semibold tabular-nums">{formatInr(adv)}</div>
          </div>
        </div>
      </Panel>
      <Tip>
        We first apply any advance to unpaid bills. Then you collect remaining money, or refund leftover advance.
      </Tip>
      <Panel className="space-y-2">
        {due > 0 && (
          <Button className="w-full" size="lg" onClick={() => setPayOpen(true)} disabled={busy}>
            Take remaining {formatInr(due)} & checkout
          </Button>
        )}
        {adv > 0 && due <= 0 && (
          <Button className="w-full" size="lg" onClick={() => runCheckout({ refund: true })} disabled={busy}>
            Return extra {formatInr(adv)} & checkout
          </Button>
        )}
        {due <= 0 && adv <= 0 && (
          <Button className="w-full" size="lg" onClick={() => runCheckout({})} disabled={busy}>
            All clear — mark checked out
          </Button>
        )}
        {due > 0 && (
          <Button
            variant="secondary"
            className="w-full"
            disabled={busy}
            onClick={() => {
              if (confirm("Guest still owes money. Checkout anyway?")) {
                runCheckout({ allow_pending: true });
              }
            }}
          >
            Checkout anyway (balance still unpaid)
          </Button>
        )}
      </Panel>
      <PaymentDialog
        open={payOpen}
        title="Take remaining amount"
        defaultAmount={due}
        busy={busy}
        onClose={() => setPayOpen(false)}
        onConfirm={(payments) => {
          const p = payments[0];
          if (p) runCheckout({ payment: p });
        }}
      />
    </div>
  );
}
