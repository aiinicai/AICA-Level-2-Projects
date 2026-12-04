import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { api } from "@/lib/api";
import { formatInr } from "@/lib/format";
import { uid } from "@/lib/utils";
import { openPdf } from "@/lib/pdf";
import { Button, toast } from "@/components/ui";
import { PageHead } from "@/components/PageHead";
import { PaymentDialog, type PaymentPayload } from "@/components/PaymentDialog";
import { PartyFields } from "@/components/PartyFields";
import { ensureGuest } from "@/lib/guests";
import { exportAdvanceExcel } from "@/lib/excelExports";

type Receipt = {
  "Receipt No": string;
  Date: string;
  "Guest Name": string;
  "Guest ID": string;
  "Table No"?: string;
  Type: string;
  Total: string;
  Unadjusted: string;
  Cash?: string;
  Bank?: string;
};
type Invoice = {
  "Invoice No": string;
  "Guest Name": string;
  "Guest ID": string;
  "Table No"?: string;
  Balance: string;
  "Grand Total": string;
  "Payment Status": string;
  Status: string;
};

type PartyPool = {
  key: string;
  guestId: string;
  guestName: string;
  tableNo: string;
  receipts: Receipt[];
  totalUnadj: number;
  cashTotal: number;
  bankTotal: number;
  lastDate: string;
};

export function AdvancePage() {
  const qc = useQueryClient();
  const rcQ = useQuery({
    queryKey: ["receipts", "unadj"],
    queryFn: () => api<Receipt[]>("/receipts?unadjusted_only=true"),
  });
  const invQ = useQuery({ queryKey: ["invoices"], queryFn: () => api<Invoice[]>("/invoices") });

  const [guestName, setGuestName] = useState("");
  const [mobile, setMobile] = useState("");
  const [tableNo, setTableNo] = useState("");
  const [guestId, setGuestId] = useState("");
  const [addOpen, setAddOpen] = useState(false);
  const [payOpen, setPayOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [linkParty, setLinkParty] = useState<PartyPool | null>(null);
  const [tagInvoices, setTagInvoices] = useState<string[]>([]);

  const unadjusted = useMemo(
    () => (rcQ.data || []).filter((r) => Number(r.Unadjusted) > 0 && r.Type !== "Refund"),
    [rcQ.data]
  );

  /** Same party (all cash/bank advances) treated as one pool */
  const partyPools = useMemo(() => {
    const map = new Map<string, PartyPool>();
    for (const r of unadjusted) {
      const gid = (r["Guest ID"] || "").trim();
      const name = (r["Guest Name"] || "").trim();
      const table = (r["Table No"] || "").trim();
      const key = gid || name.toLowerCase() || r["Receipt No"];
      let pool = map.get(key);
      if (!pool) {
        pool = {
          key,
          guestId: gid,
          guestName: name || "—",
          tableNo: table,
          receipts: [],
          totalUnadj: 0,
          cashTotal: 0,
          bankTotal: 0,
          lastDate: r.Date || "",
        };
        map.set(key, pool);
      }
      pool.receipts.push(r);
      pool.totalUnadj += Number(r.Unadjusted) || 0;
      pool.cashTotal += Number(r.Cash) || 0;
      pool.bankTotal += Number(r.Bank) || 0;
      if ((r.Date || "") > pool.lastDate) {
        pool.lastDate = r.Date || "";
        if (table) pool.tableNo = table;
      }
      if (!pool.guestName && name) pool.guestName = name;
      if (!pool.guestId && gid) pool.guestId = gid;
      if (!pool.tableNo && table) pool.tableNo = table;
    }
    return [...map.values()].sort((a, b) => b.lastDate.localeCompare(a.lastDate));
  }, [unadjusted]);

  const pendingAll = useMemo(
    () =>
      (invQ.data || []).filter(
        (i) =>
          i.Status !== "Cancelled" &&
          i["Payment Status"] !== "Paid" &&
          Number(i.Balance || i["Grand Total"]) > 0
      ),
    [invQ.data]
  );

  function openAdd() {
    setGuestName("");
    setMobile("");
    setTableNo("");
    setGuestId("");
    setAddOpen(true);
  }

  async function continueToPay() {
    if (!mobile.trim() && !guestName.trim()) {
      toast("Enter phone or party name", "err");
      return;
    }
    setBusy(true);
    try {
      const g = await ensureGuest(guestName.trim(), mobile.trim());
      if (g) {
        setGuestId(g["Guest ID"]);
        setGuestName(g["Guest Name"] || guestName);
        if (g.Mobile) setMobile(g.Mobile);
      }
      qc.invalidateQueries({ queryKey: ["guests"] });
      setAddOpen(false);
      setPayOpen(true);
    } catch (e) {
      toast(e instanceof Error ? e.message : "Failed", "err");
    } finally {
      setBusy(false);
    }
  }

  async function saveAdvance(payments: PaymentPayload[]) {
    if (!guestName.trim() && !mobile.trim()) {
      toast("Enter party / phone", "err");
      return;
    }
    if (!payments.length) return;
    setBusy(true);
    try {
      let gid = guestId;
      const g = await ensureGuest(guestName.trim(), mobile.trim());
      if (g) {
        gid = g["Guest ID"];
        setGuestName(g["Guest Name"] || guestName);
      }
      let lastRc = "";
      for (const p of payments) {
        const res = await api<{ receipt_no: string }>("/receipts", {
          idempotencyKey: uid(),
          body: {
            guest_id: gid,
            guest_name: guestName.trim(),
            table_no: tableNo.trim(),
            type: "Advance",
            date: p.date,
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
        lastRc = res.receipt_no;
      }
      toast(
        payments.length > 1
          ? `${payments.length} advances saved · last ${lastRc}`
          : `Advance ${lastRc} saved`
      );
      setPayOpen(false);
      setGuestName("");
      setMobile("");
      setTableNo("");
      setGuestId("");
      qc.invalidateQueries({ queryKey: ["receipts"] });
      qc.invalidateQueries({ queryKey: ["guests"] });
      if (lastRc) openPdf(`/receipts/${encodeURIComponent(lastRc)}/pdf`).catch(() => {});
    } catch (e) {
      toast(e instanceof Error ? e.message : "Failed", "err");
    } finally {
      setBusy(false);
    }
  }

  function openLink(pool: PartyPool) {
    setLinkParty(pool);
    setTagInvoices([]);
  }

  async function tagAdvanceToInvoices() {
    if (!linkParty || !tagInvoices.length) return;
    setBusy(true);
    try {
      // Apply ALL unadjusted receipts of this party (cash + bank, multiple times)
      const invMap = new Map(
        pendingAll
          .filter((i) => tagInvoices.includes(i["Invoice No"]))
          .map((i) => [i["Invoice No"], Number(i.Balance || i["Grand Total"] || 0)])
      );
      const pairs: { receipt_no: string; invoice_no: string; amount: number }[] = [];
      for (const rc of linkParty.receipts) {
        let left = Number(rc.Unadjusted) || 0;
        if (left <= 0) continue;
        for (const invNo of tagInvoices) {
          if (left <= 0) break;
          const bal = invMap.get(invNo) || 0;
          if (bal <= 0) continue;
          const amt = Math.min(left, bal);
          if (amt > 0) {
            pairs.push({
              receipt_no: rc["Receipt No"],
              invoice_no: invNo,
              amount: Number(amt.toFixed(2)),
            });
            left -= amt;
            invMap.set(invNo, Number((bal - amt).toFixed(2)));
          }
        }
      }
      if (!pairs.length) {
        toast("Nothing to link", "err");
        return;
      }
      await api("/adjustments/manual", { body: { pairs, method: "Advance Adjusted" } });
      toast(`Linked ${pairs.length} · ${linkParty.guestName}`);
      setLinkParty(null);
      setTagInvoices([]);
      qc.invalidateQueries({ queryKey: ["receipts"] });
      qc.invalidateQueries({ queryKey: ["invoices"] });
      qc.invalidateQueries({ queryKey: ["guests"] });
    } catch (e) {
      toast(e instanceof Error ? e.message : "Failed", "err");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page-shell">
      <PageHead
        kicker="Payments"
        title="Advances"
        sub="Unadjusted deposits waiting to settle against a bill."
        actions={
          <>
            <Button
              size="sm"
              variant="secondary"
              onClick={() =>
                exportAdvanceExcel()
                  .then(() => toast("Excel downloaded"))
                  .catch((e) => toast(e instanceof Error ? e.message : "Export failed", "err"))
              }
            >
              Excel
            </Button>
            <Button variant="add" onClick={openAdd}>
              + Add advance
            </Button>
          </>
        }
      />
      <div className="busy-win page-panel">
        <div className="busy-win-body !p-1">
          <div className="sheet-wrap" style={{ border: 0 }}>
            <table className="sheet">
              <thead>
                <tr>
                  <th>S.N.</th>
                  <th>Party</th>
                  <th>Table</th>
                  <th>Receipts</th>
                  <th>Cash</th>
                  <th>Bank</th>
                  <th>Unadjusted</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {partyPools.length === 0 && (
                  <tr>
                    <td colSpan={8}>
                      <div className="page-empty">No advances — use + Add advance</div>
                    </td>
                  </tr>
                )}
                {partyPools.map((p, i) => (
                  <tr key={p.key} className="row-hover">
                    <td className="sn">{i + 1}</td>
                    <td>
                      <div className="cell">{p.guestName}</div>
                    </td>
                    <td>
                      <div className="cell">{p.tableNo || "—"}</div>
                    </td>
                    <td>
                      <div className="cell" title={p.receipts.map((r) => r["Receipt No"]).join(", ")}>
                        {p.receipts.length} · {p.receipts.map((r) => r["Receipt No"]).join(", ")}
                      </div>
                    </td>
                    <td>
                      <div className="cell num">{formatInr(p.cashTotal)}</div>
                    </td>
                    <td>
                      <div className="cell num">{formatInr(p.bankTotal)}</div>
                    </td>
                    <td>
                      <div className="cell num">{formatInr(p.totalUnadj)}</div>
                    </td>
                    <td>
                      <button
                        type="button"
                        className="text-[#143d32] underline bg-transparent border-0 p-0 cursor-pointer text-[11px] px-1"
                        onClick={() => openLink(p)}
                      >
                        Link to bills
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {addOpen && (
        <div className="busy-modal">
          <div className="busy-win" style={{ maxWidth: 420 }}>
            <div className="busy-win-title">
              <span>Add Advance</span>
              <button type="button" className="text-white text-xs" onClick={() => setAddOpen(false)}>
                ✕
              </button>
            </div>
            <div className="busy-win-body space-y-2">
              <PartyFields
                layout="stack"
                mobile={mobile}
                guestName={guestName}
                tableNo={tableNo}
                onMobile={setMobile}
                onGuestName={setGuestName}
                onGuestId={setGuestId}
                onTableNo={setTableNo}
                autoFocusPhone
              />
              <div className="text-[11px] text-[#444]">
                Enter phone first — known guests autofill. Same phone pools all advances.
              </div>
            </div>
            <div className="busy-win-footer">
              <Button variant="secondary" onClick={() => setAddOpen(false)}>
                Quit
              </Button>
              <Button disabled={busy} onClick={continueToPay}>
                Next — Cash / Bank
              </Button>
            </div>
          </div>
        </div>
      )}

      {linkParty && (
        <div className="busy-modal">
          <div className="busy-win" style={{ maxWidth: 560 }}>
            <div className="busy-win-title">
              <span>
                Link Advance — {linkParty.guestName} · {formatInr(linkParty.totalUnadj)} (
                {linkParty.receipts.length} receipt
                {linkParty.receipts.length === 1 ? "" : "s"})
              </span>
              <button type="button" className="text-white text-xs" onClick={() => setLinkParty(null)}>
                ✕
              </button>
            </div>
            <div className="busy-win-body space-y-2">
              <div className="text-[11px] text-[#444] px-1">
                Applying all advances for this party:{" "}
                {linkParty.receipts.map((r) => r["Receipt No"]).join(", ")}
              </div>
              <div className="sheet-wrap" style={{ border: 0 }}>
                <table className="sheet">
                  <thead>
                    <tr>
                      <th></th>
                      <th>Invoice No</th>
                      <th>Party</th>
                      <th>Table</th>
                      <th>Balance</th>
                    </tr>
                  </thead>
                  <tbody>
                    {pendingAll.length === 0 && (
                      <tr>
                        <td colSpan={5}>
                          <div className="cell text-center text-[#666]">No pending invoices</div>
                        </td>
                      </tr>
                    )}
                    {pendingAll.map((inv) => (
                      <tr key={inv["Invoice No"]}>
                        <td className="text-center">
                          <input
                            type="checkbox"
                            checked={tagInvoices.includes(inv["Invoice No"])}
                            onChange={(e) =>
                              setTagInvoices((prev) =>
                                e.target.checked
                                  ? [...prev, inv["Invoice No"]]
                                  : prev.filter((x) => x !== inv["Invoice No"])
                              )
                            }
                          />
                        </td>
                        <td>
                          <div className="cell">{inv["Invoice No"]}</div>
                        </td>
                        <td>
                          <div className="cell">{(inv["Guest Name"] || "").trim() || "—"}</div>
                        </td>
                        <td>
                          <div className="cell">{(inv["Table No"] || "").trim() || "—"}</div>
                        </td>
                        <td>
                          <div className="cell num">{formatInr(inv.Balance || inv["Grand Total"])}</div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
            <div className="busy-win-footer">
              <Button variant="secondary" onClick={() => setLinkParty(null)}>
                Quit
              </Button>
              <Button disabled={busy || !tagInvoices.length} onClick={tagAdvanceToInvoices}>
                Save
              </Button>
            </div>
          </div>
        </div>
      )}

      <PaymentDialog
        open={payOpen}
        title={`Add Advance — ${guestName || "Party"}`}
        defaultAmount={0}
        busy={busy}
        onClose={() => setPayOpen(false)}
        onConfirm={saveAdvance}
      />
    </div>
  );
}
