import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Minus, Plus, Trash2, Search } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "@/lib/api";
import { formatInr } from "@/lib/format";
import { uid } from "@/lib/utils";
import { openPdf, downloadPdf } from "@/lib/pdf";
import { shareInvoiceWhatsApp } from "@/lib/whatsapp";
import { Badge, Button, Input, Label, Panel, Select, toast } from "@/components/ui";
import { PaymentDialog, type PaymentPayload } from "@/components/PaymentDialog";
import { PageTitle, StepLabel, Tip } from "@/components/Guide";

type MenuItem = {
  "Item Code": string;
  Category: string;
  "Item Name": string;
  Rate: string;
  "Tax Type": string;
};

type Guest = {
  "Guest ID": string;
  "Guest Name": string;
  "Room No": string;
  Mobile?: string;
  Status: string;
  due: string;
  advance: string;
};

type Ref = { "Reference Name": string; "Commission %": string };

type CartLine = {
  key: string;
  item_code: string;
  item_name: string;
  category: string;
  qty: number;
  rate: number;
  tax_type: "GST" | "MRP";
};

type Totals = {
  food_sub: string;
  mrp_sub: string;
  discount_pct: string;
  discount_amt: string;
  taxable: string;
  cgst: string;
  sgst: string;
  round_off: string;
  grand_total: string;
  commission_amt: string;
  total_qty: string;
};

const OFFLINE_KEY = "samlaun_offline_bills";

export function POSPage() {
  const qc = useQueryClient();
  const menuQ = useQuery({
    queryKey: ["menu"],
    queryFn: () => api<MenuItem[]>("/menu"),
    staleTime: 30_000,
  });
  const guestsQ = useQuery({
    queryKey: ["guests", "In-House"],
    queryFn: () => api<Guest[]>("/guests?status=In-House"),
  });
  const walkinsQ = useQuery({
    queryKey: ["guests", "Walk-in"],
    queryFn: () => api<Guest[]>("/guests?status=Walk-in"),
  });
  const refsQ = useQuery({
    queryKey: ["references"],
    queryFn: () => api<Ref[]>("/references"),
  });
  const settingsQ = useQuery({
    queryKey: ["settings"],
    queryFn: () => api<Record<string, string>>("/settings"),
  });

  const [guestId, setGuestId] = useState("");
  const [walkinName, setWalkinName] = useState("");
  const [showCheckin, setShowCheckin] = useState(false);
  const [checkin, setCheckin] = useState({ name: "", room: "", mobile: "" });
  const [category, setCategory] = useState("All");
  const [search, setSearch] = useState("");
  const [quick, setQuick] = useState("");
  const [cart, setCart] = useState<CartLine[]>([]);
  const [discMode, setDiscMode] = useState<"none" | "pct" | "flat">("none");
  const [discPct, setDiscPct] = useState(0);
  const [discFlat, setDiscFlat] = useState("");
  const [reference, setReference] = useState("");
  const [commPct, setCommPct] = useState(0);
  const [totals, setTotals] = useState<Totals | null>(null);
  const [payOpen, setPayOpen] = useState(false);
  const [saved, setSaved] = useState<{ invoice_no: string; pdf_link?: string; grand: string } | null>(null);
  const searchRef = useRef<HTMLInputElement>(null);

  const menu = menuQ.data || [];
  const categories = useMemo(
    () => ["All", ...Array.from(new Set(menu.map((m) => m.Category)))],
    [menu]
  );
  const quickDiscounts = (settingsQ.data?.["Quick Discount %"] || "5,10,15,20")
    .split(",")
    .map((x) => Number(x.trim()))
    .filter(Boolean);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return menu.filter((m) => {
      if (category !== "All" && m.Category !== category) return false;
      if (!q) return true;
      return (
        m["Item Name"].toLowerCase().includes(q) ||
        m["Item Code"].toLowerCase().includes(q)
      );
    });
  }, [menu, category, search]);

  const guests = [...(guestsQ.data || []), ...(walkinsQ.data || [])].filter(
    (g) => (g["Guest Name"] || "").trim() && (g.Mobile || "").trim()
  );
  const selectedGuest = guests.find((g) => g["Guest ID"] === guestId);

  function addItem(m: MenuItem, qty = 1, rateOverride?: number) {
    const tax = (m["Tax Type"] || "GST").toUpperCase() === "MRP" ? "MRP" : "GST";
    const rate =
      rateOverride ??
      (m.Rate ? Number(m.Rate) : tax === "MRP" ? Number(prompt(`Rate for ${m["Item Name"]} (MRP)`) || 0) : 0);
    if (!rate && tax === "MRP") {
      toast("Enter MRP rate", "err");
      return;
    }
    setCart((prev) => {
      const existing = prev.find((l) => l.item_code === m["Item Code"] && l.rate === rate);
      if (existing) {
        return prev.map((l) =>
          l.key === existing.key ? { ...l, qty: l.qty + qty } : l
        );
      }
      return [
        ...prev,
        {
          key: uid(),
          item_code: m["Item Code"],
          item_name: m["Item Name"],
          category: m.Category,
          qty,
          rate,
          tax_type: tax,
        },
      ];
    });
  }

  function parseQuick(raw: string) {
    // BF01*2 or BF01 x2
    const m = raw.trim().match(/^([A-Za-z]+\d+)\s*[x*]\s*(\d+(?:\.\d+)?)$/i)
      || raw.trim().match(/^([A-Za-z]+\d+)$/i);
    if (!m) {
      toast("Try BF01*2", "err");
      return;
    }
    const code = m[1].toUpperCase();
    const qty = Number(m[2] || 1);
    const item = menu.find((x) => x["Item Code"].toUpperCase() === code);
    if (!item) {
      toast(`Unknown code ${code}`, "err");
      return;
    }
    addItem(item, qty);
    setQuick("");
  }

  const previewBody = useMemo(() => {
    if (!cart.length) return null;
    return {
      lines: cart.map((l) => ({
        item_code: l.item_code,
        item_name: l.item_name,
        category: l.category,
        qty: l.qty,
        rate: l.rate,
        tax_type: l.tax_type,
      })),
      discount_pct: discMode === "pct" ? discPct : undefined,
      discount_flat: discMode === "flat" ? Number(discFlat || 0) : undefined,
      commission_pct: commPct,
    };
  }, [cart, discMode, discPct, discFlat, commPct]);

  useEffect(() => {
    if (!previewBody) {
      setTotals(null);
      return;
    }
    const t = setTimeout(() => {
      api<Totals>("/invoices/preview", { body: previewBody })
        .then(setTotals)
        .catch(() => {});
    }, 120);
    return () => clearTimeout(t);
  }, [previewBody]);

  const createGuest = useMutation({
    mutationFn: () =>
      api<Guest>("/guests", {
        body: {
          guest_name: checkin.name,
          room_no: checkin.room,
          mobile: checkin.mobile,
          status: "In-House",
        },
      }),
    onSuccess: (g) => {
      qc.invalidateQueries({ queryKey: ["guests"] });
      setGuestId(g["Guest ID"]);
      setShowCheckin(false);
      toast("Guest checked in");
    },
    onError: (e: Error) => toast(e.message, "err"),
  });

  async function saveBill(settle: "pay_now" | "adjust_advance" | "pending", payment?: PaymentPayload) {
    if (!cart.length) {
      toast("Cart is empty", "err");
      return;
    }
    const body = {
      guest_id: guestId || "",
      guest_name: selectedGuest?.["Guest Name"] || walkinName || "Walk-in",
      room_no: selectedGuest?.["Room No"] || "",
      lines: previewBody!.lines,
      discount_pct: previewBody!.discount_pct,
      discount_flat: previewBody!.discount_flat,
      reference,
      commission_pct: commPct,
      settle,
      payment: payment
        ? {
            mode: payment.mode,
            amount: payment.amount,
            cash: payment.cash,
            bank: payment.bank,
            bank_mode: payment.bank_mode,
            remarks: payment.remarks,
          }
        : undefined,
      bill_type: selectedGuest?.["Room No"] ? "Room Service" : "Dine-in",
    };

    const key = uid();
    try {
      const res = await api<{
        invoice_no: string;
        pdf_link?: string;
        totals: Totals;
      }>("/invoices", { body, idempotencyKey: key });
      setSaved({
        invoice_no: res.invoice_no,
        pdf_link: res.pdf_link,
        grand: res.totals?.grand_total || totals?.grand_total || "0",
      });
      setCart([]);
      setPayOpen(false);
      toast(`Bill saved: ${res.invoice_no}`);
      qc.invalidateQueries({ queryKey: ["invoices"] });
      qc.invalidateQueries({ queryKey: ["guests"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    } catch (e) {
      // Offline queue
      const queue = JSON.parse(localStorage.getItem(OFFLINE_KEY) || "[]");
      queue.push({ key, body, at: Date.now() });
      localStorage.setItem(OFFLINE_KEY, JSON.stringify(queue));
      toast("No internet — bill saved on phone, will upload later", "err");
      setCart([]);
      setPayOpen(false);
    }
  }

  useEffect(() => {
    async function sync() {
      if (!navigator.onLine) return;
      const queue = JSON.parse(localStorage.getItem(OFFLINE_KEY) || "[]") as {
        key: string;
        body: unknown;
      }[];
      if (!queue.length) return;
      const remaining = [];
      for (const item of queue) {
        try {
          await api("/invoices", { body: item.body, idempotencyKey: item.key });
        } catch {
          remaining.push(item);
        }
      }
      localStorage.setItem(OFFLINE_KEY, JSON.stringify(remaining));
      if (queue.length !== remaining.length) toast("Offline bills synced");
    }
    window.addEventListener("online", sync);
    sync();
    return () => window.removeEventListener("online", sync);
  }, []);

  const guestReady = !!(guestId || walkinName.trim() || showCheckin);
  const hasItems = cart.length > 0;

  return (
    <div className="space-y-3">
      <PageTitle
        title="Make a New Bill"
        help="Follow steps 1 → 2 → 3. Tap food items to add them. Then choose how to finish."
        action={!navigator.onLine ? <Badge tone="warn">No internet</Badge> : undefined}
      />
      <Tip>
        <b>Step 1</b> choose guest &nbsp;·&nbsp; <b>Step 2</b> tap food items &nbsp;·&nbsp; <b>Step 3</b> save the bill
      </Tip>

      <Panel className="space-y-3">
        <StepLabel n={1} title="Who is this bill for?" done={!!(guestId || walkinName)} />
        <div className="grid sm:grid-cols-3 gap-2">
          <button
            type="button"
            onClick={() => { setShowCheckin(false); }}
            className={`rounded-xl border px-3 py-3 text-left text-sm ${guestId ? "border-brand-800 bg-brand-50" : "border-stone-200"}`}
          >
            <div className="font-semibold">Hotel guest (room)</div>
            <div className="text-xs text-muted mt-0.5">Already staying here</div>
          </button>
          <button
            type="button"
            onClick={() => {
              setGuestId("");
              setShowCheckin(false);
              setWalkinName(walkinName || "Walk-in");
            }}
            className={`rounded-xl border px-3 py-3 text-left text-sm ${!guestId && walkinName ? "border-brand-800 bg-brand-50" : "border-stone-200"}`}
          >
            <div className="font-semibold">Restaurant / Walk-in</div>
            <div className="text-xs text-muted mt-0.5">No room number</div>
          </button>
          <button
            type="button"
            onClick={() => setShowCheckin(true)}
            className={`rounded-xl border px-3 py-3 text-left text-sm ${showCheckin ? "border-brand-800 bg-brand-50" : "border-stone-200"}`}
          >
            <div className="font-semibold">New room check-in</div>
            <div className="text-xs text-muted mt-0.5">Add guest first</div>
          </button>
        </div>

        {!showCheckin && (
          <div className="space-y-2">
            <Label>Select guest name / room</Label>
            <Select
              className="w-full text-base"
              value={guestId}
              onChange={(e) => {
                setGuestId(e.target.value);
                setWalkinName("");
              }}
            >
              <option value="">— Tap to choose guest —</option>
              {guests.map((g) => (
                <option key={g["Guest ID"]} value={g["Guest ID"]}>
                  {g["Guest Name"]}
                  {g["Room No"] ? ` · Room ${g["Room No"]}` : ""}
                  {Number(g.due) > 0 ? ` · unpaid ${formatInr(g.due)}` : ""}
                  {Number(g.advance) > 0 ? ` · advance ${formatInr(g.advance)}` : ""}
                </option>
              ))}
            </Select>
            {!guestId && (
              <>
                <Label>Or type walk-in name (optional)</Label>
                <Input
                  placeholder="Guest name"
                  value={walkinName}
                  onChange={(e) => setWalkinName(e.target.value)}
                />
              </>
            )}
          </div>
        )}

        {showCheckin && (
          <div className="grid sm:grid-cols-3 gap-2 border-t border-stone-100 pt-3">
            <div>
              <Label>Guest full name *</Label>
              <Input value={checkin.name} onChange={(e) => setCheckin({ ...checkin, name: e.target.value })} />
            </div>
            <div>
              <Label>Room number</Label>
              <Input value={checkin.room} onChange={(e) => setCheckin({ ...checkin, room: e.target.value })} />
            </div>
            <div>
              <Label>Mobile</Label>
              <Input value={checkin.mobile} onChange={(e) => setCheckin({ ...checkin, mobile: e.target.value })} />
            </div>
            <Button onClick={() => createGuest.mutate()} disabled={!checkin.name || createGuest.isPending}>
              Save guest & continue
            </Button>
          </div>
        )}
      </Panel>

      <div className="grid lg:grid-cols-[1.4fr_1fr] gap-3">
        <Panel className="space-y-3">
          <StepLabel n={2} title="Add food items (tap to add)" done={hasItems} />
          <div className="relative">
            <Search className="absolute left-3 top-3.5 text-muted" size={18} />
            <Input
              ref={searchRef}
              className="pl-10 h-12 text-base"
              placeholder="Search food name… e.g. Tea, Butter Chicken"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <details className="text-xs text-muted">
            <summary className="cursor-pointer">Advanced: quick code (optional)</summary>
            <Input
              className="mt-2"
              placeholder="Example: BF01*2 then Enter"
              value={quick}
              onChange={(e) => setQuick(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") parseQuick(quick);
              }}
            />
          </details>
          <div className="flex gap-1.5 overflow-x-auto pb-1">
            {categories.map((c) => (
              <button
                key={c}
                type="button"
                onClick={() => setCategory(c)}
                className={`shrink-0 rounded-full px-3.5 py-2 text-xs font-medium border ${
                  category === c ? "bg-brand-900 text-white border-brand-900" : "bg-white border-stone-200"
                }`}
              >
                {c === "All" ? "All items" : c}
              </button>
            ))}
          </div>
          {menuQ.isLoading && <p className="text-sm text-muted">Loading menu…</p>}
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 max-h-[52vh] overflow-y-auto">
            {filtered.map((m) => (
              <button
                key={m["Item Code"]}
                type="button"
                onClick={() => addItem(m)}
                className="text-left rounded-xl border border-stone-200 bg-white p-3.5 hover:border-brand-700 hover:bg-brand-50 active:scale-[0.98] transition min-h-[4.5rem]"
              >
                <div className="text-sm font-semibold leading-snug">{m["Item Name"]}</div>
                <div className="text-sm mt-1.5 tabular-nums font-medium text-brand-900">
                  {m["Tax Type"] === "MRP" ? "Ask rate (MRP)" : formatInr(m.Rate)}
                </div>
              </button>
            ))}
          </div>
        </Panel>

        <Panel className="space-y-3">
          <StepLabel n={3} title="Check bill & finish" done={hasItems && !!totals} />
          <h3 className="font-medium text-sm text-muted">Items on this bill</h3>
          {cart.length === 0 && (
            <p className="text-sm text-muted rounded-xl bg-stone-50 p-3">
              No items yet. Tap food on the left to add.
            </p>
          )}
          <div className="space-y-2 max-h-[28vh] overflow-y-auto">
            {cart.map((l) => (
              <div key={l.key} className="flex items-center gap-2 border-b border-stone-100 pb-2">
                <div className="flex-1 min-w-0">
                  <div className="text-sm font-medium truncate">{l.item_name}</div>
                  <div className="text-xs text-muted flex items-center gap-2 mt-0.5">
                    {l.tax_type === "MRP" ? (
                      <>
                        <span>Type price ₹</span>
                        <Input
                          className="h-8 w-20"
                          type="number"
                          value={l.rate}
                          onChange={(e) =>
                            setCart((prev) =>
                              prev.map((x) =>
                                x.key === l.key ? { ...x, rate: Number(e.target.value) || 0 } : x
                              )
                            )
                          }
                        />
                      </>
                    ) : (
                      <span>{formatInr(l.rate)} each</span>
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-1">
                  <Button size="sm" variant="secondary" aria-label="Less" onClick={() => setCart((p) => p.map((x) => x.key === l.key ? { ...x, qty: Math.max(0.5, x.qty - 1) } : x))}>
                    <Minus size={14} />
                  </Button>
                  <span className="w-8 text-center text-sm font-semibold tabular-nums">{l.qty}</span>
                  <Button size="sm" variant="secondary" aria-label="More" onClick={() => setCart((p) => p.map((x) => x.key === l.key ? { ...x, qty: x.qty + 1 } : x))}>
                    <Plus size={14} />
                  </Button>
                  <Button size="sm" variant="ghost" aria-label="Remove" onClick={() => setCart((p) => p.filter((x) => x.key !== l.key))}>
                    <Trash2 size={14} />
                  </Button>
                </div>
              </div>
            ))}
          </div>

          <div>
            <Label>Any discount?</Label>
            <div className="flex flex-wrap gap-1.5 mb-2">
              <Button size="sm" variant={discMode === "none" ? "primary" : "secondary"} onClick={() => { setDiscMode("none"); setDiscPct(0); }}>
                No discount
              </Button>
              {quickDiscounts.map((p) => (
                <Button
                  key={p}
                  size="sm"
                  variant={discMode === "pct" && discPct === p ? "primary" : "secondary"}
                  onClick={() => { setDiscMode("pct"); setDiscPct(p); }}
                >
                  {p}% off
                </Button>
              ))}
              <Button size="sm" variant={discMode === "flat" ? "primary" : "secondary"} onClick={() => setDiscMode("flat")}>
                Fixed ₹ off
              </Button>
            </div>
            {discMode === "pct" && discPct > 0 && !quickDiscounts.includes(discPct) && (
              <Input type="number" value={discPct} onChange={(e) => setDiscPct(Number(e.target.value) || 0)} />
            )}
            {discMode === "flat" && (
              <Input type="number" value={discFlat} onChange={(e) => setDiscFlat(e.target.value)} placeholder="How many rupees off?" />
            )}
          </div>

          <details className="text-sm">
            <summary className="cursor-pointer text-muted">Agent / reference (optional)</summary>
            <div className="flex gap-2 mt-2">
              <Select
                value={reference}
                onChange={(e) => {
                  const name = e.target.value;
                  setReference(name);
                  const r = (refsQ.data || []).find((x) => x["Reference Name"] === name);
                  setCommPct(r ? Number(r["Commission %"] || 0) : 0);
                }}
              >
                <option value="">No agent</option>
                {(refsQ.data || []).map((r) => (
                  <option key={r["Reference Name"]} value={r["Reference Name"]}>
                    {r["Reference Name"]} ({r["Commission %"]}%)
                  </option>
                ))}
              </Select>
              <Button
                variant="secondary"
                type="button"
                onClick={async () => {
                  const name = prompt("Agent / reference name");
                  if (!name) return;
                  const pct = prompt("Commission %", "10") || "0";
                  await api("/references", { body: { name, commission_pct: Number(pct) } });
                  qc.invalidateQueries({ queryKey: ["references"] });
                  setReference(name);
                  setCommPct(Number(pct));
                }}
              >
                Add
              </Button>
            </div>
          </details>

          {totals && (
            <div className="rounded-xl bg-brand-50 p-3 text-sm space-y-1 tabular-nums">
              <Row k="Food total" v={totals.food_sub} />
              {Number(totals.mrp_sub) > 0 && <Row k="Bottles / MRP" v={totals.mrp_sub} />}
              {Number(totals.discount_amt) > 0 && <Row k="Discount" v={totals.discount_amt} />}
              <Row k="Tax (CGST + SGST)" v={String(Number(totals.cgst) + Number(totals.sgst))} />
              {Math.abs(Number(totals.round_off || 0)) > 0.0001 && (
                <Row k="Round Off" v={totals.round_off} />
              )}
              <div className="flex justify-between font-bold text-lg pt-2 border-t border-brand-100 text-brand-900">
                <span>Guest must pay</span>
                <span>{formatInr(totals.grand_total)}</span>
              </div>
            </div>
          )}

          <div className="grid gap-2 pt-1">
            <p className="text-xs text-muted">How do you want to finish this bill?</p>
            <Button
              variant="accent"
              size="lg"
              disabled={!hasItems}
              onClick={() => setPayOpen(true)}
            >
              Take money now
            </Button>
            <Button
              size="lg"
              disabled={!hasItems || !guestId || Number(selectedGuest?.advance || 0) <= 0}
              onClick={() => saveBill("adjust_advance")}
            >
              Use advance already paid
              {selectedGuest && Number(selectedGuest.advance) > 0
                ? ` (${formatInr(selectedGuest.advance)} available)`
                : ""}
            </Button>
            <Button variant="secondary" size="lg" disabled={!hasItems} onClick={() => saveBill("pending")}>
              Keep unpaid (pay later / checkout)
            </Button>
            {!guestReady && hasItems && (
              <p className="text-xs text-amber-800 bg-amber-50 rounded-lg px-2 py-1.5">
                Tip: choose a guest above, or type a walk-in name, before saving.
              </p>
            )}
          </div>
        </Panel>
      </div>

      <PaymentDialog
        open={payOpen}
        title="Take money for this bill"
        defaultAmount={Number(totals?.grand_total || 0)}
        onClose={() => setPayOpen(false)}
        onConfirm={(payments) => {
          const p = payments[0];
          if (p) saveBill("pay_now", p);
        }}
      />

      {saved && (
        <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/40 p-3">
          <Panel className="w-full max-w-md !p-5 space-y-3">
            <h2 className="font-display text-xl text-brand-900">Bill saved successfully</h2>
            <p className="text-sm">
              Bill no. <b>{saved.invoice_no}</b>
              <br />
              Amount <b>{formatInr(saved.grand)}</b>
            </p>
            <Tip>You can print, download, or send on WhatsApp. Then tap Done.</Tip>
            <div className="grid grid-cols-2 gap-2">
              <Button
                variant="secondary"
                onClick={() =>
                  openPdf(`/invoices/${encodeURIComponent(saved.invoice_no)}/pdf?thermal=true`).catch((e) =>
                    toast(e.message, "err")
                  )
                }
              >
                Print small (kitchen)
              </Button>
              <Button
                variant="secondary"
                onClick={() =>
                  openPdf(`/invoices/${encodeURIComponent(saved.invoice_no)}/pdf`).catch((e) =>
                    toast(e.message, "err")
                  )
                }
              >
                Print A4
              </Button>
              <Button
                variant="secondary"
                onClick={() =>
                  downloadPdf(
                    `/invoices/${encodeURIComponent(saved.invoice_no)}/pdf`,
                    `${saved.invoice_no.replace(/\//g, "-")}.pdf`
                  ).catch((e) => toast(e.message, "err"))
                }
              >
                Download PDF
              </Button>
              <Button
                onClick={() =>
                  shareInvoiceWhatsApp(saved.invoice_no).catch((e) =>
                    toast(e instanceof Error ? e.message : "WhatsApp failed", "err")
                  )
                }
              >
                Send WhatsApp
              </Button>
            </div>
            <Button className="w-full" size="lg" onClick={() => setSaved(null)}>
              Done — next bill
            </Button>
          </Panel>
        </div>
      )}
    </div>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex justify-between">
      <span className="text-muted">{k}</span>
      <span>{formatInr(v)}</span>
    </div>
  );
}
