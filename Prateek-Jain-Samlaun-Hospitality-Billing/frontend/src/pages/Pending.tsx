import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { api } from "@/lib/api";
import { formatInr } from "@/lib/format";
import { openPdf } from "@/lib/pdf";
import { shareInvoiceWhatsApp } from "@/lib/whatsapp";
import { uid } from "@/lib/utils";
import { Button, toast } from "@/components/ui";
import { PageHead } from "@/components/PageHead";
import { type PaymentPayload } from "@/components/PaymentDialog";
import { exportPendingExcel } from "@/lib/excelExports";

type Invoice = {
  "Invoice No": string;
  Date: string;
  "Guest Name": string;
  "Guest ID": string;
  Mobile?: string;
  "Table No"?: string;
  "Grand Total": string;
  "Paid/Adjusted"?: string;
  Balance: string;
  "Payment Status": string;
  Status: string;
};

type Receipt = {
  "Receipt No": string;
  Date: string;
  Total: string;
  Unadjusted?: string;
  Cash: string;
  Bank: string;
  "Bank Mode": string;
  Type: string;
  "Guest Name": string;
  "Guest ID": string;
};

export function PendingPage() {
  const qc = useQueryClient();
  const invQ = useQuery({ queryKey: ["invoices"], queryFn: () => api<Invoice[]>("/invoices") });
  const rcQ = useQuery({
    queryKey: ["receipts"],
    queryFn: () => api<Receipt[]>("/receipts"),
  });

  const [selected, setSelected] = useState<string[]>([]);
  const [settleOpen, setSettleOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [nameEdit, setNameEdit] = useState<{ no: string; name: string; mobile: string } | null>(null);
  const [tagAdvances, setTagAdvances] = useState<string[]>([]);
  const [againPrompt, setAgainPrompt] = useState<{ nos: string[]; balance: number; lastRc: string } | null>(
    null
  );

  const pending = useMemo(
    () =>
      (invQ.data || []).filter(
        (i) =>
          i.Status !== "Cancelled" &&
          i["Payment Status"] !== "Paid" &&
          Number(i.Balance || i["Grand Total"]) > 0
      ),
    [invQ.data]
  );

  const unadjusted = useMemo(
    () => (rcQ.data || []).filter((r) => Number(r.Unadjusted || 0) > 0 && r.Type !== "Refund"),
    [rcQ.data]
  );

  const showGuestCol = pending.some((i) => (i["Guest Name"] || "").trim());
  const showPhoneCol = pending.some((i) => (i.Mobile || "").trim());
  const showTableCol = pending.some((i) => (i["Table No"] || "").trim());

  const selectedInvs = pending.filter((i) => selected.includes(i["Invoice No"]));
  const due = selectedInvs.reduce((s, i) => s + Number(i.Balance || i["Grand Total"] || 0), 0);
  const first = selectedInvs[0];

  /** All unadjusted advances — user picks any (multi) against any invoices */
  const advancesForSettle = unadjusted;

  const matchedAdvanceNos = useMemo(() => {
    if (!selectedInvs.length) return [] as string[];
    const gids = new Set(selectedInvs.map((i) => i["Guest ID"]).filter(Boolean));
    const names = new Set(selectedInvs.map((i) => (i["Guest Name"] || "").toLowerCase()).filter(Boolean));
    return unadjusted
      .filter(
        (r) =>
          (r["Guest ID"] && gids.has(r["Guest ID"])) ||
          (r["Guest Name"] && names.has(r["Guest Name"].toLowerCase()))
      )
      .map((r) => r["Receipt No"]);
  }, [unadjusted, selectedInvs]);

  const advTotal = advancesForSettle
    .filter((r) => tagAdvances.includes(r["Receipt No"]))
    .reduce((s, r) => s + Number(r.Unadjusted || 0), 0);

  const balanceAfterAdv = Math.max(0, Number((due - advTotal).toFixed(2)));

  function openSettle(nos?: string[]) {
    const pick = nos?.length ? nos : selected;
    if (pick.length) setSelected(pick);
    const invs = pending.filter((i) => (pick.length ? pick : selected).includes(i["Invoice No"]));
    const gids = new Set(invs.map((i) => i["Guest ID"]).filter(Boolean));
    const names = new Set(invs.map((i) => (i["Guest Name"] || "").toLowerCase()).filter(Boolean));
    const matched = unadjusted
      .filter(
        (r) =>
          (r["Guest ID"] && gids.has(r["Guest ID"])) ||
          (r["Guest Name"] && names.has(r["Guest Name"].toLowerCase()))
      )
      .map((r) => r["Receipt No"]);
    setTagAdvances(matched.length ? matched : []);
    setSettleOpen(true);
  }

  async function applyAdvancesToInvoices(receiptNos: string[], invoiceNos: string[]) {
    if (!receiptNos.length || !invoiceNos.length) return;
    const invMap = new Map(
      (invQ.data || [])
        .filter((i) => invoiceNos.includes(i["Invoice No"]))
        .map((i) => [i["Invoice No"], Number(i.Balance || i["Grand Total"] || 0)])
    );
    const rcMap = new Map(
      unadjusted.filter((r) => receiptNos.includes(r["Receipt No"])).map((r) => [r["Receipt No"], Number(r.Unadjusted || 0)])
    );
    const pairs: { receipt_no: string; invoice_no: string; amount: number }[] = [];
    for (const rcNo of receiptNos) {
      let left = rcMap.get(rcNo) || 0;
      if (left <= 0) continue;
      for (const invNo of invoiceNos) {
        if (left <= 0) break;
        const bal = invMap.get(invNo) || 0;
        if (bal <= 0) continue;
        const amt = Math.min(left, bal);
        if (amt > 0) {
          pairs.push({ receipt_no: rcNo, invoice_no: invNo, amount: Number(amt.toFixed(2)) });
          left -= amt;
          invMap.set(invNo, Number((bal - amt).toFixed(2)));
        }
      }
      rcMap.set(rcNo, left);
    }
    if (pairs.length) {
      await api("/adjustments/manual", { body: { pairs, method: "Advance Adjusted" } });
    }
    return [...invMap.entries()].reduce((s, [, b]) => s + Math.max(b, 0), 0);
  }

  async function settleAll(p: PaymentPayload | null) {
    if (!selected.length || !first) return;
    setBusy(true);
    try {
      // 1) Link selected advances to selected invoices
      if (tagAdvances.length) {
        await applyAdvancesToInvoices(tagAdvances, selected);
      }

      // 2) Balance receipt if cash/bank entered
      let lastRc = "";
      const payAmt = p ? p.amount : 0;
      if (payAmt > 0 && p) {
        let guestId = first["Guest ID"];
        let guestName = first["Guest Name"] || "Guest";
        if (!guestId) {
          const g = await api<{ "Guest ID": string }>("/guests", {
            body: { guest_name: guestName, status: "Walk-in" },
          });
          guestId = g["Guest ID"];
        }
        const res = await api<{ receipt_no: string }>("/receipts", {
          idempotencyKey: uid(),
          body: {
            guest_id: guestId,
            guest_name: guestName,
            type: "Bill Payment",
            invoice_nos: selected,
            adjust_advance_first: false,
            date: p.date,
            payment: {
              mode: p.mode,
              amount: p.amount,
              cash: p.cash,
              bank: p.bank,
              bank_mode: p.bank_mode,
              remarks: p.remarks || "Settle balance",
            },
          },
        });
        lastRc = res.receipt_no;
      }

      toast(lastRc ? `Settled · ${lastRc}` : "Advances linked");
      setSettleOpen(false);
      await refreshAfterPay(selected, lastRc || "ADV");
    } catch (e) {
      toast(e instanceof Error ? e.message : "Settle failed", "err");
    } finally {
      setBusy(false);
    }
  }

  async function refreshAfterPay(nos: string[], lastRc: string) {
    await qc.invalidateQueries({ queryKey: ["invoices"] });
    await qc.invalidateQueries({ queryKey: ["receipts"] });
    await qc.invalidateQueries({ queryKey: ["guests"] });
    const fresh = await api<Invoice[]>("/invoices");
    const stillDue = nos
      .map((no) => fresh.find((i) => i["Invoice No"] === no))
      .filter((i): i is Invoice => !!i && i.Status !== "Cancelled" && Number(i.Balance || 0) > 0);
    const rem = stillDue.reduce((s, i) => s + Number(i.Balance || 0), 0);
    if (stillDue.length && rem > 0) {
      setAgainPrompt({
        nos: stillDue.map((i) => i["Invoice No"]),
        balance: rem,
        lastRc,
      });
      setSelected(stillDue.map((i) => i["Invoice No"]));
    } else {
      setSelected([]);
      setAgainPrompt(null);
    }
  }

  async function attachNameToInvoice() {
    if (!nameEdit || !nameEdit.name.trim()) return;
    setBusy(true);
    try {
      await api(`/invoices/${encodeURIComponent(nameEdit.no)}/guest`, {
        method: "PATCH",
        body: { guest_name: nameEdit.name.trim(), mobile: nameEdit.mobile.trim() },
      });
      toast("Party saved");
      setNameEdit(null);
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
        kicker="Collections"
        title="Pending"
        sub="Open balances — collect, print, or WhatsApp the bill."
        actions={
          <Button
            size="sm"
            variant="secondary"
            onClick={() =>
              exportPendingExcel()
                .then(() => toast("Excel downloaded"))
                .catch((e) => toast(e instanceof Error ? e.message : "Export failed", "err"))
            }
          >
            Excel
          </Button>
        }
      />
      <div className="busy-win page-panel">
        <div className="busy-win-body !p-1">
          <div className="sheet-wrap" style={{ border: 0 }}>
            <table className="sheet">
              <thead>
                <tr>
                  <th>S.N.</th>
                  <th>Invoice No</th>
                  <th>Date</th>
                  {showGuestCol && <th>Party</th>}
                  {showPhoneCol && <th>Phone</th>}
                  <th>Table</th>
                  <th>Bill</th>
                  <th>Received</th>
                  <th>Balance</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {pending.length === 0 && (
                  <tr>
                    <td colSpan={10}>
                      <div className="page-empty">No pending balances</div>
                    </td>
                  </tr>
                )}
                {pending.map((inv, i) => {
                  const grand = Number(inv["Grand Total"] || 0);
                  const bal = Number(inv.Balance || grand);
                  const received = Number(inv["Paid/Adjusted"] || Math.max(grand - bal, 0));
                  return (
                    <tr key={inv["Invoice No"]} className="row-hover">
                      <td className="sn">{i + 1}</td>
                      <td>
                        <div className="cell">{inv["Invoice No"]}</div>
                      </td>
                      <td>
                        <div className="cell">{inv.Date}</div>
                      </td>
                      {showGuestCol && (
                        <td>
                          <div className="cell">{inv["Guest Name"] || ""}</div>
                        </td>
                      )}
                      {showPhoneCol && (
                        <td>
                          <div className="cell">{inv.Mobile || ""}</div>
                        </td>
                      )}
                      <td>
                        <div className="cell">{inv["Table No"] || (showTableCol ? "" : "—")}</div>
                      </td>
                      <td>
                        <div className="cell num">{formatInr(grand)}</div>
                      </td>
                      <td>
                        <div className="cell num">{formatInr(received)}</div>
                      </td>
                      <td>
                        <div className="cell num">{formatInr(bal)}</div>
                      </td>
                      <td>
                        <div className="flex flex-nowrap items-center gap-2 whitespace-nowrap px-1">
                          <button
                            type="button"
                            className="text-[#143d32] underline bg-transparent border-0 p-0 cursor-pointer text-[11px]"
                            onClick={() => openSettle([inv["Invoice No"]])}
                          >
                            Settle vs Advance
                          </button>
                          {!(inv["Guest Name"] || "").trim() && (
                            <button
                              type="button"
                              className="text-[#143d32] underline bg-transparent border-0 p-0 cursor-pointer text-[11px]"
                              onClick={() =>
                                setNameEdit({ no: inv["Invoice No"], name: "", mobile: inv.Mobile || "" })
                              }
                            >
                              Party
                            </button>
                          )}
                          <button
                            type="button"
                            className="text-[#143d32] underline bg-transparent border-0 p-0 cursor-pointer text-[11px]"
                            onClick={() =>
                              openPdf(`/invoices/${encodeURIComponent(inv["Invoice No"])}/pdf`).catch((e) =>
                                toast(e.message, "err")
                              )
                            }
                          >
                            Print
                          </button>
                          <button
                            type="button"
                            className="text-[#143d32] underline bg-transparent border-0 p-0 cursor-pointer text-[11px]"
                            onClick={() =>
                              shareInvoiceWhatsApp(inv["Invoice No"]).catch((e) =>
                                toast(e instanceof Error ? e.message : "WhatsApp failed", "err")
                              )
                            }
                          >
                            WhatsApp
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {settleOpen && (
        <div className="busy-modal">
          <div className="busy-win" style={{ maxWidth: 720, maxHeight: "94vh" }}>
            <div className="busy-win-title">
              <span>Settle against Advance</span>
              <button type="button" className="text-white text-xs" onClick={() => setSettleOpen(false)}>
                ✕
              </button>
            </div>
            <div className="busy-win-body space-y-2 overflow-y-auto">
              <div className="flex items-center justify-between gap-2">
                <div className="busy-section-label !mb-0">
                  Invoices ({selected.length}/{pending.length}) — select multiple
                </div>
                <div className="flex gap-2 text-[11px]">
                  <button
                    type="button"
                    className="text-[#143d32] underline"
                    onClick={() => setSelected(pending.map((i) => i["Invoice No"]))}
                  >
                    Select all
                  </button>
                  <button
                    type="button"
                    className="text-[#143d32] underline"
                    onClick={() => setSelected([])}
                  >
                    Clear
                  </button>
                </div>
              </div>
              <div className="sheet-wrap" style={{ maxHeight: 200, overflow: "auto" }}>
                <table className="sheet">
                  <thead>
                    <tr>
                      <th style={{ width: 28 }}></th>
                      <th>Invoice</th>
                      <th>Party</th>
                      <th>Balance</th>
                    </tr>
                  </thead>
                  <tbody>
                    {pending.length === 0 && (
                      <tr>
                        <td colSpan={4}>
                          <div className="cell text-center text-[#666]">No pending invoices</div>
                        </td>
                      </tr>
                    )}
                    {pending.map((inv) => (
                      <tr key={inv["Invoice No"]}>
                        <td className="text-center">
                          <input
                            type="checkbox"
                            checked={selected.includes(inv["Invoice No"])}
                            onChange={(e) =>
                              setSelected((prev) =>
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
                          <div className="cell">{inv["Guest Name"] || "—"}</div>
                        </td>
                        <td>
                          <div className="cell num">{formatInr(inv.Balance || inv["Grand Total"])}</div>
                        </td>
                      </tr>
                    ))}
                    <tr className="total-row">
                      <td colSpan={3}>
                        <div className="cell num">Total due (selected)</div>
                      </td>
                      <td>
                        <div className="cell num">{formatInr(due)}</div>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>

              <div className="flex items-center justify-between gap-2">
                <div className="busy-section-label !mb-0">
                  Advances ({tagAdvances.length}/{advancesForSettle.length}) — select multiple
                </div>
                <div className="flex gap-2 text-[11px]">
                  {matchedAdvanceNos.length > 0 && (
                    <button
                      type="button"
                      className="text-[#143d32] underline"
                      onClick={() => setTagAdvances(matchedAdvanceNos)}
                    >
                      Match party
                    </button>
                  )}
                  <button
                    type="button"
                    className="text-[#143d32] underline"
                    onClick={() => setTagAdvances(advancesForSettle.map((r) => r["Receipt No"]))}
                  >
                    Select all
                  </button>
                  <button
                    type="button"
                    className="text-[#143d32] underline"
                    onClick={() => setTagAdvances([])}
                  >
                    Clear
                  </button>
                </div>
              </div>
              <div className="sheet-wrap" style={{ maxHeight: 200, overflow: "auto" }}>
                <table className="sheet">
                  <thead>
                    <tr>
                      <th style={{ width: 28 }}></th>
                      <th>Receipt</th>
                      <th>Party</th>
                      <th>Unadjusted</th>
                    </tr>
                  </thead>
                  <tbody>
                    {advancesForSettle.length === 0 && (
                      <tr>
                        <td colSpan={4}>
                          <div className="cell text-center text-[#666]">No unadjusted advances</div>
                        </td>
                      </tr>
                    )}
                    {advancesForSettle.map((r) => (
                      <tr key={r["Receipt No"]}>
                        <td className="text-center">
                          <input
                            type="checkbox"
                            checked={tagAdvances.includes(r["Receipt No"])}
                            onChange={(e) =>
                              setTagAdvances((prev) =>
                                e.target.checked
                                  ? [...prev, r["Receipt No"]]
                                  : prev.filter((x) => x !== r["Receipt No"])
                              )
                            }
                          />
                        </td>
                        <td>
                          <div className="cell">{r["Receipt No"]}</div>
                        </td>
                        <td>
                          <div className="cell">{r["Guest Name"] || "—"}</div>
                        </td>
                        <td>
                          <div className="cell num">{formatInr(r.Unadjusted)}</div>
                        </td>
                      </tr>
                    ))}
                    <tr className="total-row">
                      <td colSpan={3}>
                        <div className="cell num">Advance selected</div>
                      </td>
                      <td>
                        <div className="cell num">{formatInr(advTotal)}</div>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>

              <div className="text-sm">
                Balance after advances: <b>{formatInr(balanceAfterAdv)}</b>
                {!selected.length
                  ? " — select at least one invoice"
                  : !tagAdvances.length && balanceAfterAdv > 0
                    ? " — select advances and/or enter cash/bank below"
                    : balanceAfterAdv > 0
                      ? " — enter cash / bank below for remaining"
                      : " — advances cover full amount"}
              </div>

              {selected.length > 0 && balanceAfterAdv > 0 ? (
                <SettlePayForm
                  defaultAmount={balanceAfterAdv}
                  busy={busy}
                  onCancel={() => setSettleOpen(false)}
                  onSave={(p) => settleAll(p)}
                  canSaveAdvancesOnly={tagAdvances.length > 0}
                  onAdvancesOnly={() => settleAll(null)}
                />
              ) : (
                <div className="busy-win-footer !border-0 !px-0">
                  <Button variant="secondary" onClick={() => setSettleOpen(false)}>
                    Quit
                  </Button>
                  <Button
                    disabled={busy || !selected.length || !tagAdvances.length}
                    onClick={() => settleAll(null)}
                  >
                    {busy ? "Saving…" : "Apply advances"}
                  </Button>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {againPrompt && (
        <div className="busy-modal">
          <div className="busy-win" style={{ maxWidth: 400 }}>
            <div className="busy-win-title">
              <span>Saved</span>
            </div>
            <div className="busy-win-body text-sm space-y-1">
              <div>
                <b>{againPrompt.lastRc}</b>
              </div>
              <div>
                Still due: <b>{formatInr(againPrompt.balance)}</b>
              </div>
            </div>
            <div className="busy-win-footer">
              <Button
                variant="secondary"
                onClick={() => {
                  setAgainPrompt(null);
                  setSelected([]);
                }}
              >
                Done
              </Button>
              <Button
                onClick={() => {
                  const nos = againPrompt.nos;
                  setAgainPrompt(null);
                  openSettle(nos);
                }}
              >
                Settle again
              </Button>
            </div>
          </div>
        </div>
      )}

      {nameEdit && (
        <div className="busy-modal">
          <div className="busy-win" style={{ maxWidth: 400 }}>
            <div className="busy-win-title">
              <span>Party — {nameEdit.no}</span>
            </div>
            <div className="busy-win-body">
              <table className="busy-hdr">
                <tbody>
                  <tr>
                    <th>Phone</th>
                    <td>
                      <input
                        className="fld"
                        autoFocus
                        placeholder="Phone first — name autofills if known"
                        value={nameEdit.mobile}
                        onChange={async (e) => {
                          const mobile = e.target.value;
                          setNameEdit({ ...nameEdit, mobile });
                          const digits = mobile.replace(/\D/g, "");
                          if (digits.length < 8) return;
                          try {
                            const g = await api<{ "Guest Name"?: string } | null>(
                              `/guests/lookup?mobile=${encodeURIComponent(digits)}`
                            );
                            if (g?.["Guest Name"]) {
                              setNameEdit((prev) =>
                                prev ? { ...prev, mobile, name: g["Guest Name"] || prev.name } : prev
                              );
                            }
                          } catch {
                            /* ignore */
                          }
                        }}
                      />
                    </td>
                  </tr>
                  <tr>
                    <th>Party</th>
                    <td>
                      <input
                        className="fld"
                        value={nameEdit.name}
                        onChange={(e) => setNameEdit({ ...nameEdit, name: e.target.value })}
                      />
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div className="busy-win-footer">
              <Button variant="secondary" onClick={() => setNameEdit(null)}>
                Quit
              </Button>
              <Button disabled={!nameEdit.name.trim() || busy} onClick={attachNameToInvoice}>
                Save
              </Button>
            </div>
          </div>
        </div>
      )}

    </div>
  );
}

function SettlePayForm({
  defaultAmount,
  busy,
  onCancel,
  onSave,
  canSaveAdvancesOnly,
  onAdvancesOnly,
}: {
  defaultAmount: number;
  busy: boolean;
  onCancel: () => void;
  onSave: (p: PaymentPayload) => void;
  canSaveAdvancesOnly: boolean;
  onAdvancesOnly: () => void;
}) {
  const [cash, setCash] = useState(String(defaultAmount));
  const [bank, setBank] = useState("");
  const [bankMode, setBankMode] = useState<"UPI" | "Card" | "Bank Transfer">("UPI");
  const [remarks, setRemarks] = useState("");
  const [dateIso, setDateIso] = useState(() => {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  });

  const cashN = Number(cash) || 0;
  const bankN = Number(bank) || 0;
  const total = cashN + bankN;
  const overpay = total > defaultAmount + 0.001;
  const mode: PaymentPayload["mode"] =
    cashN > 0 && bankN > 0 ? "Split" : cashN > 0 ? "Cash" : bankMode === "Card" ? "Card" : bankMode === "Bank Transfer" ? "Bank Transfer" : "UPI";

  function isoToDmy(iso: string) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso.trim());
    if (!m) {
      const d = new Date();
      return `${String(d.getDate()).padStart(2, "0")}-${String(d.getMonth() + 1).padStart(2, "0")}-${d.getFullYear()}`;
    }
    return `${m[3]}-${m[2]}-${m[1]}`;
  }

  return (
    <div className="space-y-2">
      <div className="busy-section-label">Balance receipt (Cash + Bank)</div>
      <table className="busy-hdr">
        <tbody>
          <tr>
            <th>Date</th>
            <td>
              <input className="fld" type="date" value={dateIso} onChange={(e) => setDateIso(e.target.value)} />
            </td>
          </tr>
          <tr>
            <th>Cash</th>
            <td>
              <input className="fld num" type="number" value={cash} onChange={(e) => setCash(e.target.value)} />
            </td>
          </tr>
          <tr>
            <th>Bank</th>
            <td>
              <input className="fld num" type="number" value={bank} onChange={(e) => setBank(e.target.value)} />
            </td>
          </tr>
          <tr>
            <th>Bank Mode</th>
            <td>
              <select
                className="fld"
                value={bankMode}
                disabled={bankN <= 0}
                onChange={(e) => setBankMode(e.target.value as typeof bankMode)}
              >
                <option value="UPI">UPI</option>
                <option value="Card">Card</option>
                <option value="Bank Transfer">Bank Transfer</option>
              </select>
            </td>
          </tr>
          <tr>
            <th>Narration</th>
            <td>
              <input className="fld" value={remarks} onChange={(e) => setRemarks(e.target.value)} />
            </td>
          </tr>
          <tr>
            <th>Total</th>
            <td>
              <b>{formatInr(total)}</b>
              <span className="ml-2 text-[11px] text-[#444]">of {formatInr(defaultAmount)}</span>
              {overpay && <span className="ml-2 text-[#990000] text-[11px]">Above balance</span>}
            </td>
          </tr>
        </tbody>
      </table>
      <div className="busy-win-footer !border-0 !px-0">
        <Button variant="secondary" onClick={onCancel}>
          Quit
        </Button>
        {canSaveAdvancesOnly && (
          <Button variant="secondary" disabled={busy} onClick={onAdvancesOnly}>
            Advances only
          </Button>
        )}
        <Button
          disabled={busy || total <= 0 || overpay}
          onClick={() =>
            onSave({
              mode,
              amount: total,
              cash: cashN,
              bank: bankN,
              bank_mode: bankN > 0 ? bankMode : undefined,
              remarks,
              date: isoToDmy(dateIso),
            })
          }
        >
          {busy ? "Saving…" : "Settle"}
        </Button>
      </div>
    </div>
  );
}
