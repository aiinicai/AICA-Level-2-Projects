import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { Navigate } from "react-router-dom";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatInr } from "@/lib/format";
import { openPdf } from "@/lib/pdf";
import { shareInvoiceWhatsApp } from "@/lib/whatsapp";
import { cn, uid } from "@/lib/utils";
import { Button, toast } from "@/components/ui";
import { PageHead } from "@/components/PageHead";
import { PartyFields } from "@/components/PartyFields";
import { MenuSuggest } from "@/components/MenuSuggest";
import { ensureGuest } from "@/lib/guests";
import { exportSalesExcel } from "@/lib/excelExports";

type MenuItem = { "Item Code": string; "Item Name": string; Rate: string };
type Line = { key: string; item_code: string; item_name: string; qty: string; rate: string };
type Totals = {
  food_sub: string;
  discount_amt: string;
  round_off?: string;
  taxable: string;
  cgst: string;
  sgst: string;
  grand_total: string;
};
type Invoice = {
  "Invoice No": string;
  Date: string;
  "Guest Name": string;
  Mobile?: string;
  "Table No"?: string;
  "Grand Total": string;
  Balance: string;
  "Payment Status": string;
  Status: string;
  "Guest ID"?: string;
  "Discount %"?: string;
};
function emptyLine(): Line {
  return { key: uid(), item_code: "", item_name: "", qty: "1", rate: "" };
}

function todayIso() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function dmyToIso(dmy: string) {
  const m = /^(\d{2})-(\d{2})-(\d{4})$/.exec((dmy || "").trim());
  if (!m) return "";
  return `${m[3]}-${m[2]}-${m[1]}`;
}

function isoToDmy(iso: string) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec((iso || "").trim());
  if (!m) {
    const t = todayIso();
    return `${t.slice(8, 10)}-${t.slice(5, 7)}-${t.slice(0, 4)}`;
  }
  return `${m[3]}-${m[2]}-${m[1]}`;
}

export function NewInvoicePage() {
  const { canInvoice } = useAuth();
  const qc = useQueryClient();
  const menuQ = useQuery({ queryKey: ["menu"], queryFn: () => api<MenuItem[]>("/menu"), staleTime: 30_000 });
  const invQ = useQuery({ queryKey: ["invoices"], queryFn: () => api<Invoice[]>("/invoices") });
  const [open, setOpen] = useState(false);
  const [editNo, setEditNo] = useState<string | null>(null);
  const [guestName, setGuestName] = useState("");
  const [mobile, setMobile] = useState("");
  const [tableNo, setTableNo] = useState("");
  const [guestId, setGuestId] = useState("");
  const [invDateIso, setInvDateIso] = useState(todayIso());
  const [lines, setLines] = useState<Line[]>(Array.from({ length: 8 }, emptyLine));
  const [discPct, setDiscPct] = useState("");
  const [discFlat, setDiscFlat] = useState("");
  const [suggestFor, setSuggestFor] = useState<string | null>(null);
  const [suggestIdx, setSuggestIdx] = useState(0);
  const [totals, setTotals] = useState<Totals | null>(null);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState<{ no: string; grand: string } | null>(null);
  const qtyRefs = useRef<Record<string, HTMLInputElement | null>>({});
  const itemRefs = useRef<Record<string, HTMLInputElement | null>>({});

  const menu = menuQ.data || [];
  const filledLines = useMemo(
    () => lines.filter((l) => l.item_name.trim() && Number(l.qty) > 0 && l.item_code),
    [lines]
  );

  const previewBody = useMemo(() => {
    if (!filledLines.length) return null;
    return {
      lines: filledLines.map((l) => ({
        item_code: l.item_code,
        item_name: l.item_name,
        category: "",
        qty: Number(l.qty),
        rate: Number(l.rate),
        tax_type: "GST" as const,
      })),
      discount_pct: discPct ? Number(discPct) : undefined,
      discount_flat: discFlat ? Number(discFlat) : undefined,
    };
  }, [filledLines, discPct, discFlat]);

  useEffect(() => {
    if (!previewBody) {
      setTotals(null);
      return;
    }
    const t = window.setTimeout(() => {
      api<Totals>("/invoices/preview", { body: previewBody }).then(setTotals).catch(() => {});
    }, 80);
    return () => window.clearTimeout(t);
  }, [previewBody]);

  useEffect(() => {
    const last = lines[lines.length - 1];
    if (!last?.item_code) return;
    setLines((prev) => {
      const tip = prev[prev.length - 1];
      return tip?.item_code ? [...prev, emptyLine()] : prev;
    });
  }, [lines]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        resetForm();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  const recentInvoices = useMemo(
    () =>
      [...(invQ.data || [])]
        .filter((i) => i.Status !== "Cancelled")
        .reverse()
        .slice(0, 80),
    [invQ.data]
  );
  const showGuestCol = recentInvoices.some((i) => (i["Guest Name"] || "").trim());
  const showPhoneCol = recentInvoices.some((i) => (i.Mobile || "").trim());
  const showTableCol = recentInvoices.some((i) => (i["Table No"] || "").trim());

  /** Latest invoice date (ISO) — new vouchers cannot be earlier */
  const minInvoiceIso = useMemo(() => {
    let max = "";
    for (const inv of invQ.data || []) {
      if (inv.Status === "Cancelled") continue;
      const iso = dmyToIso(inv.Date || "");
      if (iso && iso > max) max = iso;
    }
    return max;
  }, [invQ.data]);

  function resetForm() {
    setEditNo(null);
    setGuestName("");
    setMobile("");
    setTableNo("");
    setGuestId("");
    const today = todayIso();
    setInvDateIso(minInvoiceIso && minInvoiceIso > today ? minInvoiceIso : today);
    setLines(Array.from({ length: 8 }, emptyLine));
    setDiscPct("");
    setDiscFlat("");
    setSuggestFor(null);
    setTotals(null);
  }

  function startCreate() {
    resetForm();
    const today = todayIso();
    setInvDateIso(minInvoiceIso && minInvoiceIso > today ? minInvoiceIso : today);
    setOpen(true);
  }

  async function startEdit(invNo: string) {
    setBusy(true);
    try {
      const detail = await api<{
        invoice: Invoice & Record<string, string>;
        items: { "Item Code": string; "Item Name": string; Qty: string; Rate: string; Status?: string }[];
      }>(`/invoices/${encodeURIComponent(invNo)}`);
      const inv = detail.invoice;
      if (inv["Payment Status"] === "Paid") {
        toast("Paid invoice cannot be edited", "err");
        return;
      }
      setEditNo(invNo);
      setGuestName(inv["Guest Name"] || "");
      setMobile(inv.Mobile || "");
      setTableNo(inv["Table No"] || "");
      setGuestId(inv["Guest ID"] || "");
      setInvDateIso(dmyToIso(inv.Date || "") || todayIso());
      setDiscPct(inv["Discount %"] && Number(inv["Discount %"]) ? String(inv["Discount %"]) : "");
      setDiscFlat("");
      const rows = (detail.items || [])
        .filter((it) => it.Status !== "Cancelled")
        .map((it) => ({
          key: uid(),
          item_code: it["Item Code"],
          item_name: it["Item Name"],
          qty: String(it.Qty || "1"),
          rate: String(it.Rate || "0"),
        }));
      while (rows.length < 8) rows.push(emptyLine());
      setLines(rows);
      setOpen(true);
    } catch (e) {
      toast(e instanceof Error ? e.message : "Load failed", "err");
    } finally {
      setBusy(false);
    }
  }

  function pickItem(rowKey: string, m: MenuItem) {
    setLines((prev) =>
      prev.map((l) =>
        l.key === rowKey
          ? { ...l, item_code: m["Item Code"], item_name: m["Item Name"], rate: m.Rate || l.rate || "0", qty: l.qty || "1" }
          : l
      )
    );
    setSuggestFor(null);
    setSuggestIdx(0);
    window.setTimeout(() => {
      const el = qtyRefs.current[rowKey];
      if (el) {
        el.focus();
        el.select();
      }
    }, 0);
  }

  function updateLine(key: string, patch: Partial<Line>) {
    setLines((prev) => prev.map((l) => (l.key === key ? { ...l, ...patch } : l)));
  }

  function deleteLine(key: string) {
    setSuggestFor(null);
    setLines((prev) => {
      const next = prev.filter((l) => l.key !== key);
      if (next.length === 0) return [emptyLine()];
      if (next.every((l) => l.item_code) || next[next.length - 1]?.item_code) {
        return [...next, emptyLine()];
      }
      return next;
    });
  }

  function suggestions(q: string) {
    const s = q.trim().toLowerCase();
    if (!s) return menu.slice(0, 12);
    return menu
      .filter((m) => m["Item Name"].toLowerCase().includes(s) || m["Item Code"].toLowerCase().includes(s))
      .slice(0, 12);
  }

  function onItemKeyDown(e: React.KeyboardEvent<HTMLInputElement>, rowKey: string, opts: MenuItem[]) {
    if (e.key === "Delete" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      deleteLine(rowKey);
      return;
    }
    if (!opts.length && e.key !== "Escape") return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setSuggestFor(rowKey);
      setSuggestIdx((i) => (i + 1) % Math.max(opts.length, 1));
      return;
    }
    if (e.key === "ArrowUp") {
      e.preventDefault();
      setSuggestFor(rowKey);
      setSuggestIdx((i) => (i - 1 + opts.length) % Math.max(opts.length, 1));
      return;
    }
    if (e.key === "Enter" || e.key === "Tab") {
      if (suggestFor === rowKey && opts.length) {
        e.preventDefault();
        const pick = opts[Math.min(suggestIdx, opts.length - 1)];
        if (pick) pickItem(rowKey, pick);
      }
      return;
    }
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      setSuggestFor(null);
      setSuggestIdx(0);
    }
  }

  async function saveInvoice() {
    if (!filledLines.length) {
      toast("Add at least one item", "err");
      return;
    }
    setBusy(true);
    try {
      let gid = guestId;
      if (guestName.trim() || mobile.trim()) {
        const g = await ensureGuest(guestName.trim(), mobile.trim());
        if (g) {
          gid = g["Guest ID"];
          setGuestId(gid);
          if (g["Guest Name"]) setGuestName(g["Guest Name"]);
          if (g.Mobile) setMobile(g.Mobile);
          qc.invalidateQueries({ queryKey: ["guests"] });
        }
      }
      if (!editNo && minInvoiceIso && invDateIso < minInvoiceIso) {
        toast(`Date cannot be before last invoice (${isoToDmy(minInvoiceIso)})`, "err");
        setBusy(false);
        return;
      }
      const body = {
        guest_id: gid || "",
        guest_name: guestName.trim(),
        mobile: mobile.trim(),
        room_no: "",
        table_no: tableNo.trim(),
        date: editNo ? "" : isoToDmy(invDateIso),
        lines: previewBody!.lines,
        discount_pct: discPct ? Number(discPct) : undefined,
        discount_flat: discFlat ? Number(discFlat) : undefined,
        settle: "pending" as const,
        bill_type: "Dine-in" as const,
      };
      let invNo: string;
      let grand: string;
      if (editNo) {
        const res = await api<{ invoice_no: string; totals: Totals }>(
          `/invoices/${encodeURIComponent(editNo)}`,
          { method: "PUT", body }
        );
        invNo = res.invoice_no;
        grand = res.totals?.grand_total || totals?.grand_total || "0";
        toast("Invoice updated");
      } else {
        const res = await api<{ invoice_no: string; totals: Totals }>("/invoices", {
          body,
          idempotencyKey: uid(),
        });
        invNo = res.invoice_no;
        grand = res.totals?.grand_total || totals?.grand_total || "0";
        toast("Invoice saved");
      }
      setSaved({ no: invNo, grand });
      setOpen(false);
      resetForm();
      qc.invalidateQueries({ queryKey: ["invoices"] });
      qc.invalidateQueries({ queryKey: ["guests"] });
    } catch (e) {
      toast(e instanceof Error ? e.message : "Save failed", "err");
    } finally {
      setBusy(false);
    }
  }

  const bodyAmt = filledLines.reduce((s, l) => s + (Number(l.qty) || 0) * (Number(l.rate) || 0), 0);
  const gstAmt = totals ? Number(totals.cgst || 0) + Number(totals.sgst || 0) : 0;
  const discAmt = Number(totals?.discount_amt || 0);

  if (!canInvoice) return <Navigate to="/kot" replace />; // KOT-only roles

  return (
    <div className="page-shell">
      <PageHead
        kicker="Billing"
        title="Sales invoices"
        sub="Create walk-in bills, reprint, or share on WhatsApp."
        actions={
          <>
            <Button
              size="sm"
              variant="secondary"
              onClick={() =>
                exportSalesExcel()
                  .then(() => toast("Excel downloaded"))
                  .catch((e) => toast(e instanceof Error ? e.message : "Export failed", "err"))
              }
            >
              Excel
            </Button>
            <Button variant="add" onClick={startCreate}>
              + New invoice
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
                  <th>Invoice No</th>
                  <th>Date</th>
                  {showGuestCol && <th>Party / Guest</th>}
                  {showPhoneCol && <th>Phone</th>}
                  <th>Table</th>
                  <th>Amount</th>
                  <th>Status</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {recentInvoices.length === 0 && (
                  <tr>
                    <td colSpan={9}>
                      <div className="page-empty">No invoices yet — start with + New invoice</div>
                    </td>
                  </tr>
                )}
                {recentInvoices.map((inv, idx) => (
                  <tr key={inv["Invoice No"]} className="row-hover">
                    <td className="sn">{idx + 1}</td>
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
                      <div className="cell num">{formatInr(inv["Grand Total"])}</div>
                    </td>
                    <td>
                      <div className="cell">
                        {inv["Payment Status"] === "Paid"
                          ? "Paid"
                          : inv["Payment Status"] === "Partly Paid"
                            ? "Partly Paid"
                            : "Pending"}
                      </div>
                    </td>
                    <td>
                      <div className="flex">
                        {inv["Payment Status"] !== "Paid" && (
                          <button type="button" className="cell text-[#143d32] underline" onClick={() => startEdit(inv["Invoice No"])}>
                            Edit
                          </button>
                        )}
                        <button
                          type="button"
                          className="cell text-[#143d32] underline"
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
                          className="cell text-[#143d32] underline"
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
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {open && (
        <div className="busy-modal">
          <div className="busy-win" style={{ maxWidth: 960 }}>
            <div className="busy-win-title">
              <span>{editNo ? `Modify Sales Invoice — ${editNo}` : "Add Sales Invoice"}</span>
              <button
                type="button"
                className="text-white text-xs px-1"
                onClick={() => {
                  setOpen(false);
                  resetForm();
                }}
              >
                ✕
              </button>
            </div>
            <div className="busy-win-body space-y-1">
              <table className="busy-hdr">
                <tbody>
                  <tr>
                    <th>Date</th>
                    <td style={{ width: "22%" }}>
                      <input
                        className="fld"
                        type="date"
                        value={invDateIso}
                        min={editNo ? undefined : minInvoiceIso || undefined}
                        max={todayIso()}
                        disabled={!!editNo}
                        onChange={(e) => setInvDateIso(e.target.value)}
                        title={
                          minInvoiceIso
                            ? `Cannot be before last invoice ${isoToDmy(minInvoiceIso)}`
                            : "Invoice date"
                        }
                      />
                    </td>
                    <th>Vch No.</th>
                    <td style={{ width: "22%" }}>
                      <input className="fld" readOnly value={editNo || "(Auto)"} />
                    </td>
                  </tr>
                  <PartyFields
                    layout="hdr"
                    mobile={mobile}
                    guestName={guestName}
                    tableNo={tableNo}
                    onMobile={setMobile}
                    onGuestName={setGuestName}
                    onGuestId={setGuestId}
                    onTableNo={setTableNo}
                    autoFocusPhone={!editNo}
                  />
                </tbody>
              </table>

              <div className="busy-section-label">Body</div>
              <div className={cn("sheet-wrap", suggestFor && "suggest-open")}>
                <table className="sheet">
                  <thead>
                    <tr>
                      <th style={{ width: 36 }}>S.N.</th>
                      <th>Item Name</th>
                      <th style={{ width: 70 }}>Qty</th>
                      <th style={{ width: 90 }}>Price (Rs.)</th>
                      <th style={{ width: 100 }}>Amount (Rs.)</th>
                      <th style={{ width: 44 }}>Del</th>
                    </tr>
                  </thead>
                  <tbody>
                    {lines.map((l, idx) => {
                      const amt = (Number(l.qty) || 0) * (Number(l.rate) || 0);
                      const showSug = suggestFor === l.key;
                      const opts = showSug ? suggestions(l.item_name) : [];
                      const canDelete = !!l.item_code || !!l.item_name.trim() || lines.length > 1;
                      return (
                        <tr key={l.key} data-line={l.key} className="row-hover">
                          <td className="sn">{idx + 1}</td>
                          <td className="relative">
                            <input
                              ref={(el) => {
                                itemRefs.current[l.key] = el;
                              }}
                              className="cell"
                              value={l.item_name}
                              placeholder=""
                              autoComplete="off"
                              onFocus={() => {
                                setSuggestFor(l.key);
                                setSuggestIdx(0);
                              }}
                              onChange={(e) => {
                                updateLine(l.key, { item_name: e.target.value, item_code: "" });
                                setSuggestFor(l.key);
                                setSuggestIdx(0);
                              }}
                              onKeyDown={(e) =>
                                onItemKeyDown(e, l.key, suggestions(e.currentTarget.value || l.item_name))
                              }
                              onBlur={() =>
                                window.setTimeout(() => setSuggestFor((k) => (k === l.key ? null : k)), 150)
                              }
                            />
                            {showSug && opts.length > 0 && (
                              <MenuSuggest
                                anchor={itemRefs.current[l.key]}
                                items={opts}
                                activeIndex={suggestIdx}
                                onHover={setSuggestIdx}
                                onPick={(m) => pickItem(l.key, m)}
                              />
                            )}
                          </td>
                          <td>
                            <input
                              ref={(el) => {
                                qtyRefs.current[l.key] = el;
                              }}
                              className="cell num"
                              type="number"
                              value={l.qty}
                              onChange={(e) => updateLine(l.key, { qty: e.target.value })}
                              onKeyDown={(e) => {
                                if (e.key === "Enter") {
                                  e.preventDefault();
                                  const rateInput = (e.target as HTMLElement)
                                    .closest("tr")
                                    ?.querySelector<HTMLInputElement>("td:nth-child(4) input");
                                  rateInput?.focus();
                                  rateInput?.select();
                                }
                              }}
                            />
                          </td>
                          <td>
                            <input
                              className="cell num"
                              type="number"
                              value={l.rate}
                              onChange={(e) => updateLine(l.key, { rate: e.target.value })}
                              onKeyDown={(e) => {
                                if (e.key === "Enter") {
                                  e.preventDefault();
                                  const next = lines[idx + 1];
                                  if (next) {
                                    const nextItem = document.querySelector<HTMLInputElement>(
                                      `tr[data-line="${next.key}"] td:nth-child(2) input`
                                    );
                                    nextItem?.focus();
                                  }
                                }
                              }}
                            />
                          </td>
                          <td>
                            <div className="cell num">{l.item_code ? amt.toFixed(2) : ""}</div>
                          </td>
                          <td>
                            {canDelete ? (
                              <button
                                type="button"
                                title="Delete line"
                                className="cell text-center text-[#9b2c2c] font-bold"
                                onClick={() => deleteLine(l.key)}
                              >
                                ×
                              </button>
                            ) : (
                              <div className="cell" />
                            )}
                          </td>
                        </tr>
                      );
                    })}
                    <tr className="total-row">
                      <td colSpan={4}>
                        <div className="cell num">Body Total</div>
                      </td>
                      <td>
                        <div className="cell num">{bodyAmt.toFixed(2)}</div>
                      </td>
                      <td>
                        <div className="cell" />
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>

              <div className="grid md:grid-cols-2 gap-2 mt-1">
                <div>
                  <div className="busy-section-label">GST Summary</div>
                  <div className="sheet-wrap">
                    <table className="sheet">
                      <thead>
                        <tr>
                          <th>Particular</th>
                          <th>Amount</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr>
                          <td>
                            <div className="cell">Sub Total</div>
                          </td>
                          <td>
                            <div className="cell num">{totals ? formatInr(totals.food_sub) : "0.00"}</div>
                          </td>
                        </tr>
                        <tr>
                          <td>
                            <div className="cell">Discount</div>
                          </td>
                          <td>
                            <div className="cell num">{formatInr(discAmt)}</div>
                          </td>
                        </tr>
                        <tr>
                          <td>
                            <div className="cell">Taxable Value</div>
                          </td>
                          <td>
                            <div className="cell num">{totals ? formatInr(totals.taxable) : "0.00"}</div>
                          </td>
                        </tr>
                        <tr>
                          <td>
                            <div className="cell">GST @ 5%</div>
                          </td>
                          <td>
                            <div className="cell num">{formatInr(gstAmt)}</div>
                          </td>
                        </tr>
                        <tr>
                          <td>
                            <div className="cell">Round Off</div>
                          </td>
                          <td>
                            <div className="cell num">
                              {totals ? formatInr(totals.round_off || "0") : "0.00"}
                            </div>
                          </td>
                        </tr>
                        <tr className="total-row">
                          <td>
                            <div className="cell">Grand Total</div>
                          </td>
                          <td>
                            <div className="cell num">{totals ? formatInr(totals.grand_total) : "0.00"}</div>
                          </td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                </div>

                <div>
                  <div className="busy-section-label">Bill Sundry</div>
                  <div className="sheet-wrap">
                    <table className="sheet">
                      <thead>
                        <tr>
                          <th>Bill Sundry</th>
                          <th style={{ width: 80 }}>% </th>
                          <th style={{ width: 100 }}>Amount</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr>
                          <td>
                            <div className="cell">Discount</div>
                          </td>
                          <td>
                            <input
                              className="cell num"
                              type="number"
                              min={0}
                              placeholder="%"
                              value={discPct}
                              onChange={(e) => {
                                setDiscPct(e.target.value);
                                if (e.target.value) setDiscFlat("");
                              }}
                            />
                          </td>
                          <td>
                            <input
                              className="cell num"
                              type="number"
                              min={0}
                              placeholder="₹"
                              value={
                                discPct
                                  ? totals
                                    ? String(Number(totals.discount_amt).toFixed(2))
                                    : ""
                                  : discFlat
                              }
                              readOnly={!!discPct}
                              onChange={(e) => {
                                setDiscFlat(e.target.value);
                                if (e.target.value) setDiscPct("");
                              }}
                            />
                          </td>
                        </tr>
                        <tr className="total-row">
                          <td colSpan={2}>
                            <div className="cell num">Discount Total</div>
                          </td>
                          <td>
                            <div className="cell num">{discAmt ? (-discAmt).toFixed(2) : "0.00"}</div>
                          </td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                  <div className="text-[10px] text-[#444] mt-0.5 px-0.5">
                    Enter either % or Amount — not both
                  </div>
                </div>
              </div>
            </div>
            <div className="busy-win-footer">
              <span className="footer-hint text-[11px] text-[#333]">
                ↑↓⇒Item &nbsp; Enter⇒Select &nbsp; Del/×⇒Remove line &nbsp; Esc⇒Quit
              </span>
              <Button
                variant="secondary"
                onClick={() => {
                  setOpen(false);
                  resetForm();
                }}
              >
                Quit
              </Button>
              <Button disabled={!filledLines.length || busy} onClick={saveInvoice}>
                {busy ? "Saving…" : "Save"}
              </Button>
            </div>
          </div>
        </div>
      )}

      {saved && (
        <div className="busy-modal">
          <div className="busy-win" style={{ maxWidth: 360 }}>
            <div className="busy-win-title">
              <span>Saved</span>
            </div>
            <div className="busy-win-body text-sm space-y-1">
              <div>
                <b>{saved.no}</b>
              </div>
              <div>{formatInr(saved.grand)}</div>
            </div>
            <div className="busy-win-footer">
              <Button
                variant="secondary"
                onClick={() =>
                  openPdf(`/invoices/${encodeURIComponent(saved.no)}/pdf`).catch((e) => toast(e.message, "err"))
                }
              >
                Print
              </Button>
              <Button
                variant="secondary"
                onClick={() =>
                  shareInvoiceWhatsApp(saved.no).catch((e) =>
                    toast(e instanceof Error ? e.message : "WhatsApp failed", "err")
                  )
                }
              >
                WhatsApp
              </Button>
              <Button onClick={() => setSaved(null)}>OK</Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
