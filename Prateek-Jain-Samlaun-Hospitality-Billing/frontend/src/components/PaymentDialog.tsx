import { useEffect, useMemo, useRef, useState } from "react";
import { Button } from "./ui";
import { formatInr } from "@/lib/format";

export type PaymentPayload = {
  mode: "Cash" | "UPI" | "Card" | "Bank Transfer" | "Split";
  amount: number;
  cash: number;
  bank: number;
  bank_mode?: "UPI" | "Card" | "Bank Transfer";
  remarks: string;
  date: string; // DD-MM-YYYY
};

export type PriorReceipt = {
  "Receipt No": string;
  Date: string;
  Total: string;
  Cash?: string;
  Bank?: string;
  "Bank Mode"?: string;
  Type?: string;
};

type Installment = {
  id: string;
  dateIso: string;
  cash: string;
  bank: string;
  bankMode: "UPI" | "Card" | "Bank Transfer";
  remarks: string;
};

type Props = {
  open: boolean;
  title?: string;
  defaultAmount: number;
  onClose: () => void;
  /** One or more installment receipts to save */
  onConfirm: (payments: PaymentPayload[]) => void;
  priorReceipts?: PriorReceipt[];
  busy?: boolean;
  allowPartial?: boolean;
};

function todayDmy() {
  const d = new Date();
  return `${String(d.getDate()).padStart(2, "0")}-${String(d.getMonth() + 1).padStart(2, "0")}-${d.getFullYear()}`;
}

function dmyToIso(dmy: string) {
  const m = /^(\d{2})-(\d{2})-(\d{4})$/.exec(dmy.trim());
  if (!m) return "";
  return `${m[3]}-${m[2]}-${m[1]}`;
}

function isoToDmy(iso: string) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso.trim());
  if (!m) return todayDmy();
  return `${m[3]}-${m[2]}-${m[1]}`;
}

function modeLabel(r: PriorReceipt) {
  const cash = Number(r.Cash || 0);
  const bank = Number(r.Bank || 0);
  if (cash > 0 && bank > 0) return `Cash+${r["Bank Mode"] || "Bank"}`;
  if (cash > 0) return "Cash";
  return r["Bank Mode"] || "Bank";
}

function newRow(seedCash = ""): Installment {
  return {
    id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
    dateIso: dmyToIso(todayDmy()),
    cash: seedCash,
    bank: "",
    bankMode: "UPI",
    remarks: "",
  };
}

function rowMode(r: Installment): PaymentPayload["mode"] {
  const cashN = Number(r.cash) || 0;
  const bankN = Number(r.bank) || 0;
  if (cashN > 0 && bankN > 0) return "Split";
  if (cashN > 0) return "Cash";
  if (r.bankMode === "Card") return "Card";
  if (r.bankMode === "Bank Transfer") return "Bank Transfer";
  return "UPI";
}

export function PaymentDialog({
  open,
  title = "Add Receipt",
  defaultAmount,
  onClose,
  onConfirm,
  priorReceipts,
  busy,
  allowPartial = true,
}: Props) {
  const [rows, setRows] = useState<Installment[]>([newRow()]);
  const cashRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (open) {
      setRows([newRow(defaultAmount > 0 ? String(defaultAmount) : "")]);
      // Focus cash so advance / receipt amount can be typed immediately
      setTimeout(() => cashRef.current?.focus(), 50);
    }
  }, [open, defaultAmount]);

  const totals = useMemo(() => {
    return rows.map((r) => (Number(r.cash) || 0) + (Number(r.bank) || 0));
  }, [rows]);

  const grand = useMemo(() => totals.reduce((s, t) => s + t, 0), [totals]);

  if (!open) return null;

  const overpay = defaultAmount > 0 && grand > defaultAmount + 0.001;
  const anyPositive = grand > 0;

  function updateRow(id: string, patch: Partial<Installment>) {
    setRows((prev) => prev.map((r) => (r.id === id ? { ...r, ...patch } : r)));
  }

  function addInstallment() {
    const remaining =
      defaultAmount > 0 ? Math.max(0, Number((defaultAmount - grand).toFixed(2))) : 0;
    setRows((prev) => [...prev, newRow(remaining > 0 ? String(remaining) : "")]);
  }

  function removeRow(id: string) {
    setRows((prev) => (prev.length <= 1 ? prev : prev.filter((r) => r.id !== id)));
  }

  function fillFull(to: "cash" | "bank") {
    const due = defaultAmount > 0 ? defaultAmount : 0;
    setRows([
      {
        ...newRow(),
        cash: to === "cash" ? String(due) : "",
        bank: to === "bank" ? String(due) : "",
      },
    ]);
  }

  function save() {
    const payments: PaymentPayload[] = [];
    for (const r of rows) {
      const cashN = Number(r.cash) || 0;
      const bankN = Number(r.bank) || 0;
      const amount = cashN + bankN;
      if (amount <= 0) continue;
      payments.push({
        mode: rowMode(r),
        amount,
        cash: cashN,
        bank: bankN,
        bank_mode: bankN > 0 ? r.bankMode : undefined,
        remarks: r.remarks,
        date: isoToDmy(r.dateIso),
      });
    }
    if (!payments.length) return;
    onConfirm(payments);
  }

  return (
    <div className="busy-modal">
      <div className="busy-win" style={{ maxWidth: 640 }}>
        <div className="busy-win-title">
          <span>{title}</span>
          <button type="button" className="text-white text-xs" onClick={onClose}>
            ✕
          </button>
        </div>
        <div className="busy-win-body space-y-2">
          {priorReceipts && priorReceipts.length > 0 && (
            <div>
              <div className="busy-section-label">Earlier receipts</div>
              <div className="sheet-wrap">
                <table className="sheet">
                  <thead>
                    <tr>
                      <th>Date</th>
                      <th>Receipt</th>
                      <th>Mode</th>
                      <th>Amount</th>
                    </tr>
                  </thead>
                  <tbody>
                    {priorReceipts.map((r) => (
                      <tr key={r["Receipt No"]}>
                        <td>
                          <div className="cell">{r.Date}</div>
                        </td>
                        <td>
                          <div className="cell">{r["Receipt No"]}</div>
                        </td>
                        <td>
                          <div className="cell">{modeLabel(r)}</div>
                        </td>
                        <td>
                          <div className="cell num">{formatInr(r.Total)}</div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          <div className="flex items-center justify-between">
            <div className="busy-section-label !mb-0">
              {defaultAmount > 0
                ? `Receipt${rows.length > 1 ? "s" : ""} (installments)`
                : "Enter advance amount (Cash / Bank)"}
            </div>
            {defaultAmount > 0 && (
              <span className="text-[11px] text-[#444]">
                Balance {formatInr(defaultAmount)}
                {allowPartial ? " · partial OK" : ""}
              </span>
            )}
          </div>

          <div className="sheet-wrap">
            <table className="sheet">
              <thead>
                <tr>
                  <th style={{ width: 28 }}>#</th>
                  <th style={{ width: 118 }}>Date</th>
                  <th>Cash</th>
                  <th>Bank</th>
                  <th style={{ width: 110 }}>Bank Mode</th>
                  <th>Narration</th>
                  <th style={{ width: 28 }}></th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => {
                  const bankN = Number(r.bank) || 0;
                  return (
                    <tr key={r.id}>
                      <td className="sn">{i + 1}</td>
                      <td>
                        <input
                          className="fld"
                          type="date"
                          value={r.dateIso}
                          onChange={(e) => updateRow(r.id, { dateIso: e.target.value })}
                        />
                      </td>
                      <td>
                        <input
                          ref={i === 0 ? cashRef : undefined}
                          className="fld num"
                          type="number"
                          min={0}
                          value={r.cash}
                          onChange={(e) => updateRow(r.id, { cash: e.target.value })}
                          placeholder="0"
                        />
                      </td>
                      <td>
                        <input
                          className="fld num"
                          type="number"
                          min={0}
                          value={r.bank}
                          onChange={(e) => updateRow(r.id, { bank: e.target.value })}
                          placeholder="0"
                        />
                      </td>
                      <td>
                        <select
                          className="fld"
                          value={r.bankMode}
                          disabled={bankN <= 0}
                          onChange={(e) =>
                            updateRow(r.id, {
                              bankMode: e.target.value as Installment["bankMode"],
                            })
                          }
                        >
                          <option value="UPI">UPI</option>
                          <option value="Card">Card</option>
                          <option value="Bank Transfer">Bank Transfer</option>
                        </select>
                      </td>
                      <td>
                        <input
                          className="fld"
                          value={r.remarks}
                          onChange={(e) => updateRow(r.id, { remarks: e.target.value })}
                        />
                      </td>
                      <td className="text-center">
                        {rows.length > 1 && (
                          <button
                            type="button"
                            className="text-[#9b2c2c] text-xs"
                            title="Remove"
                            onClick={() => removeRow(r.id)}
                          >
                            ✕
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
                <tr className="total-row">
                  <td colSpan={2}>
                    <div className="cell num">Total</div>
                  </td>
                  <td colSpan={3}>
                    <div className="cell num">
                      <b>{formatInr(grand)}</b>
                      {overpay && (
                        <span className="ml-2 text-[#9b2c2c] text-[11px]">Above balance</span>
                      )}
                      {!anyPositive && (
                        <span className="ml-2 text-[11px] text-[#666]">type amount in Cash or Bank</span>
                      )}
                    </div>
                  </td>
                  <td colSpan={2} />
                </tr>
              </tbody>
            </table>
          </div>

          <div className="flex flex-wrap items-center gap-3 text-[11px]">
            <button type="button" className="text-[#143d32] underline" onClick={addInstallment}>
              + Add installment
            </button>
            {defaultAmount > 0 && (
              <>
                <button type="button" className="text-[#143d32] underline" onClick={() => fillFull("cash")}>
                  Full in Cash
                </button>
                <button type="button" className="text-[#143d32] underline" onClick={() => fillFull("bank")}>
                  Full in Bank
                </button>
              </>
            )}
          </div>
        </div>
        <div className="busy-win-footer">
          <Button variant="secondary" onClick={onClose}>
            Quit
          </Button>
          <Button disabled={busy || !anyPositive || overpay} onClick={save}>
            {busy
              ? "Saving…"
              : rows.filter((r) => (Number(r.cash) || 0) + (Number(r.bank) || 0) > 0).length > 1
                ? "Save Receipts"
                : "Save Receipt"}
          </Button>
        </div>
      </div>
    </div>
  );
}
