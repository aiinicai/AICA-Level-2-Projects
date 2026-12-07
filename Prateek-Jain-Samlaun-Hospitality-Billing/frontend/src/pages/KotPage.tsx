import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { Navigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatInr } from "@/lib/format";
import { cn, uid } from "@/lib/utils";
import { Button, toast } from "@/components/ui";
import { PageHead } from "@/components/PageHead";
import { PartyFields } from "@/components/PartyFields";
import { MenuSuggest } from "@/components/MenuSuggest";
import { ensureGuest } from "@/lib/guests";

type MenuItem = { "Item Code": string; "Item Name": string; Rate: string; Category?: string };
type Line = { key: string; item_code: string; item_name: string; qty: string; rate: string };
type KotItem = {
  "Item Code"?: string;
  "Item Name": string;
  Qty: string;
  Rate: string;
  Amount?: string;
  Status?: string;
};
type Kot = {
  "KOT No": string;
  Date: string;
  Time?: string;
  "Guest Name": string;
  Mobile?: string;
  "Guest ID"?: string;
  "Room No"?: string;
  "Table No"?: string;
  "Group ID"?: string;
  Status: string;
  "Created By"?: string;
  amount?: string;
  item_count?: number;
  items?: KotItem[];
};

type TableGroup = {
  groupId: string;
  tableNo: string;
  takeaway: boolean;
  guestName: string;
  mobile: string;
  guestId: string;
  kots: Kot[];
  amount: number;
  ordered: number;
  kitchen: number;
  delivered: number;
};

type TableTile = {
  tableNo: string;
  group: TableGroup | null;
};

const TAKEAWAY = "TAKEAWAY";

function emptyLine(): Line {
  return { key: uid(), item_code: "", item_name: "", qty: "1", rate: "" };
}

function normStatus(s: string) {
  if (s === "Pending" || !s) return "Edit";
  if (s === "Ready to Invoice") return "Delivered";
  return s;
}

function statusHint(s: string) {
  const st = normStatus(s);
  if (st === "Edit") return "Can change order";
  if (st === "Preparing") return "Kitchen preparing — locked";
  if (st === "Delivered") return "Food delivered";
  return st;
}

function isTakeawayTable(tableNo: string) {
  const t = (tableNo || "").trim().toLowerCase().replace(/[-_]+/g, " ");
  return t === "takeaway" || t === "take away" || t === "ta";
}

function tableSortKey(a: string, b: string) {
  const na = Number(a);
  const nb = Number(b);
  if (Number.isFinite(na) && Number.isFinite(nb)) return na - nb;
  return a.localeCompare(b, undefined, { numeric: true });
}

function activeItems(items?: KotItem[]) {
  return (items || []).filter((it) => it.Status !== "Cancelled" && it.Status !== "Invoiced");
}

function groupTone(g: TableGroup | null) {
  if (!g) return "empty";
  if (g.kitchen > 0) return "kitchen";
  if (g.ordered > 0) return "ordered";
  return "ready";
}

export function KotPage() {
  const { canKot } = useAuth();
  const qc = useQueryClient();
  const menuQ = useQuery({ queryKey: ["menu"], queryFn: () => api<MenuItem[]>("/menu"), staleTime: 30_000 });
  const kotQ = useQuery({ queryKey: ["kots"], queryFn: () => api<Kot[]>("/kots?active_only=true") });
  const settingsQ = useQuery({
    queryKey: ["settings"],
    queryFn: () => api<Record<string, string>>("/settings"),
    staleTime: 60_000,
  });

  const [selectedGroupId, setSelectedGroupId] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [editNo, setEditNo] = useState<string | null>(null);
  const [guestName, setGuestName] = useState("");
  const [mobile, setMobile] = useState("");
  const [tableNo, setTableNo] = useState("");
  const [guestId, setGuestId] = useState("");
  const [attachGroupId, setAttachGroupId] = useState("");
  const [partyLocked, setPartyLocked] = useState(false);
  const [takeawayMode, setTakeawayMode] = useState(false);
  const [kotStatus, setKotStatus] = useState("Edit");
  const [lines, setLines] = useState<Line[]>(Array.from({ length: 8 }, emptyLine));
  const [suggestFor, setSuggestFor] = useState<string | null>(null);
  const [suggestIdx, setSuggestIdx] = useState(0);
  const [busy, setBusy] = useState(false);
  const [expandedKots, setExpandedKots] = useState<Record<string, boolean>>({});
  const qtyRefs = useRef<Record<string, HTMLInputElement | null>>({});
  const itemRefs = useRef<Record<string, HTMLInputElement | null>>({});

  const menu = menuQ.data || [];
  const kots = useMemo(
    () => (kotQ.data || []).map((k) => ({ ...k, Status: normStatus(k.Status) })),
    [kotQ.data]
  );

  const groups = useMemo<TableGroup[]>(() => {
    const map = new Map<string, TableGroup>();
    for (const k of kots) {
      const gid = (k["Group ID"] || k["KOT No"] || "").trim() || k["KOT No"];
      const st = normStatus(k.Status);
      const amt = Number(k.amount || 0);
      const table = (k["Table No"] || "").trim() || "—";
      const cur = map.get(gid);
      if (!cur) {
        map.set(gid, {
          groupId: gid,
          tableNo: table,
          takeaway: isTakeawayTable(table),
          guestName: k["Guest Name"] || "",
          mobile: k.Mobile || "",
          guestId: k["Guest ID"] || "",
          kots: [k],
          amount: amt,
          ordered: st === "Edit" ? 1 : 0,
          kitchen: st === "Preparing" ? 1 : 0,
          delivered: st === "Delivered" ? 1 : 0,
        });
      } else {
        cur.kots.push(k);
        cur.amount += amt;
        if (st === "Edit") cur.ordered += 1;
        if (st === "Preparing") cur.kitchen += 1;
        if (st === "Delivered") cur.delivered += 1;
        if (!cur.guestName && k["Guest Name"]) cur.guestName = k["Guest Name"];
        if (!cur.mobile && k.Mobile) cur.mobile = k.Mobile;
        if (!cur.guestId && k["Guest ID"]) cur.guestId = k["Guest ID"];
        if ((cur.tableNo === "—" || !cur.tableNo) && k["Table No"]) {
          cur.tableNo = k["Table No"].trim();
          cur.takeaway = isTakeawayTable(cur.tableNo);
        }
      }
    }
    return Array.from(map.values()).sort((a, b) => {
      if (a.takeaway !== b.takeaway) return a.takeaway ? 1 : -1;
      return tableSortKey(a.tableNo, b.tableNo);
    });
  }, [kots]);

  const dineGroups = useMemo(() => groups.filter((g) => !g.takeaway), [groups]);
  const takeawayGroups = useMemo(() => groups.filter((g) => g.takeaway), [groups]);

  const tableCount = Math.max(1, Math.min(60, Number(settingsQ.data?.["Dining Tables"]) || 12));

  const tiles = useMemo<TableTile[]>(() => {
    const byTable = new Map<string, TableGroup>();
    for (const g of dineGroups) {
      if (!byTable.has(g.tableNo)) byTable.set(g.tableNo, g);
    }
    const out: TableTile[] = [];
    const used = new Set<string>();
    for (let i = 1; i <= tableCount; i++) {
      const t = String(i);
      out.push({ tableNo: t, group: byTable.get(t) || null });
      used.add(t);
    }
    for (const g of dineGroups) {
      if (!used.has(g.tableNo)) {
        out.push({ tableNo: g.tableNo, group: g });
        used.add(g.tableNo);
      }
    }
    return out;
  }, [dineGroups, tableCount]);

  const selectedGroup = useMemo(
    () => groups.find((g) => g.groupId === selectedGroupId) || null,
    [groups, selectedGroupId]
  );

  const filledLines = useMemo(
    () => lines.filter((l) => l.item_name.trim() && Number(l.qty) > 0 && l.item_code),
    [lines]
  );
  const bodyAmt = filledLines.reduce((s, l) => s + (Number(l.qty) || 0) * (Number(l.rate) || 0), 0);
  const canEditForm = !editNo || kotStatus === "Edit";

  useEffect(() => {
    const last = lines[lines.length - 1];
    if (!last?.item_code) return;
    setLines((prev) => {
      const tip = prev[prev.length - 1];
      return tip?.item_code ? [...prev, emptyLine()] : prev;
    });
  }, [lines]);

  useEffect(() => {
    if (!open && !selectedGroupId) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      if (open) {
        setOpen(false);
        resetForm();
      } else {
        setSelectedGroupId(null);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, selectedGroupId]);

  useEffect(() => {
    if (selectedGroupId && !groups.some((g) => g.groupId === selectedGroupId)) {
      setSelectedGroupId(null);
    }
  }, [groups, selectedGroupId]);

  function resetForm() {
    setEditNo(null);
    setGuestName("");
    setMobile("");
    setTableNo("");
    setGuestId("");
    setAttachGroupId("");
    setPartyLocked(false);
    setTakeawayMode(false);
    setKotStatus("Edit");
    setLines(Array.from({ length: 8 }, emptyLine));
    setSuggestFor(null);
    setSuggestIdx(0);
  }

  function startCreateForTable(table: string, group?: TableGroup | null) {
    resetForm();
    setTakeawayMode(false);
    setTableNo(table === "—" ? "" : table);
    if (group) {
      setAttachGroupId(group.groupId);
      if (group.mobile || group.guestName) {
        setGuestName(group.guestName);
        setMobile(group.mobile);
        setGuestId(group.guestId);
        setPartyLocked(true);
      }
    }
    setOpen(true);
  }

  function startCreateTakeaway(group?: TableGroup | null) {
    resetForm();
    setTakeawayMode(true);
    setTableNo(TAKEAWAY);
    if (group) {
      setAttachGroupId(group.groupId);
      if (group.mobile || group.guestName) {
        setGuestName(group.guestName);
        setMobile(group.mobile);
        setGuestId(group.guestId);
        setPartyLocked(true);
      }
    }
    setOpen(true);
  }

  function onTableClick(tile: TableTile) {
    if (tile.group) {
      openGroupPopup(tile.group.groupId);
      return;
    }
    setSelectedGroupId(null);
    startCreateForTable(tile.tableNo, null);
  }

  function toggleKotItems(kotNo: string) {
    setExpandedKots((prev) => ({ ...prev, [kotNo]: !prev[kotNo] }));
  }

  function openGroupPopup(groupId: string) {
    setExpandedKots({});
    setSelectedGroupId(groupId);
  }

  async function startEdit(kotNo: string) {
    setBusy(true);
    try {
      const detail = await api<Kot & { items?: KotItem[] }>(`/kots/${encodeURIComponent(kotNo)}`);
      const st = normStatus(detail.Status || "Edit");
      if (st === "Invoiced") {
        toast("Invoiced KOT cannot be edited", "err");
        return;
      }
      if (st !== "Edit") {
        toast("Food is preparing/delivered — changes locked. Add a new KOT for more items.", "err");
        return;
      }
      const table = detail["Table No"] || "";
      const ta = isTakeawayTable(table);
      setEditNo(kotNo);
      setGuestName(detail["Guest Name"] || "");
      setMobile(detail.Mobile || "");
      setTableNo(ta ? TAKEAWAY : table);
      setGuestId(detail["Guest ID"] || "");
      setAttachGroupId(detail["Group ID"] || "");
      setTakeawayMode(ta);
      setPartyLocked(!!(detail.Mobile || "").trim() || ta);
      setKotStatus(st);
      const rows = activeItems(detail.items).map((it) => ({
        key: uid(),
        item_code: String(it["Item Code"] || ""),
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

  function suggestions(q: string) {
    const s = q.trim().toLowerCase();
    if (!s) return menu.slice(0, 8);
    return menu
      .filter((m) => m["Item Name"].toLowerCase().includes(s) || m["Item Code"].toLowerCase().includes(s))
      .slice(0, 8);
  }

  function pickItem(rowKey: string, m: MenuItem) {
    setLines((prev) =>
      prev.map((l) =>
        l.key === rowKey
          ? {
              ...l,
              item_code: m["Item Code"],
              item_name: m["Item Name"],
              rate: m.Rate || l.rate || "0",
              qty: l.qty || "1",
            }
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

  function onItemKeyDown(e: React.KeyboardEvent<HTMLInputElement>, rowKey: string, opts: MenuItem[]) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setSuggestIdx((i) => Math.min(i + 1, Math.max(opts.length - 1, 0)));
      setSuggestFor(rowKey);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setSuggestIdx((i) => Math.max(i - 1, 0));
      setSuggestFor(rowKey);
    } else if (e.key === "Enter") {
      e.preventDefault();
      const pick = opts[suggestIdx] || opts[0];
      if (pick) pickItem(rowKey, pick);
    } else if (e.key === "Escape") {
      setSuggestFor(null);
    }
  }

  async function saveKot() {
    if (!canKot) {
      toast("No KOT permission", "err");
      return;
    }
    if (!filledLines.length) {
      toast("Add items", "err");
      return;
    }
    const effectiveTable = takeawayMode ? TAKEAWAY : tableNo.trim();
    if (!effectiveTable) {
      toast(takeawayMode ? "Take Away order missing table tag" : "Enter table number", "err");
      return;
    }
    setBusy(true);
    try {
      const g = partyLocked ? null : await ensureGuest(guestName.trim(), mobile.trim());
      const body = {
        guest_id: g?.["Guest ID"] || guestId || "",
        guest_name: g?.["Guest Name"] || guestName.trim(),
        mobile: g?.Mobile || mobile.trim(),
        table_no: effectiveTable,
        group_id: attachGroupId || "",
        lines: filledLines.map((l) => ({
          item_code: l.item_code,
          item_name: l.item_name,
          category: "",
          qty: Number(l.qty),
          rate: Number(l.rate),
          tax_type: "GST",
        })),
      };
      if (editNo) {
        await api(`/kots/${encodeURIComponent(editNo)}`, { method: "PUT", body });
        toast(`KOT ${editNo} updated`);
        setSelectedGroupId(attachGroupId || selectedGroupId);
      } else {
        const saved = await api<Kot>("/kots", { method: "POST", body });
        toast(
          takeawayMode
            ? partyLocked
              ? "Items added to takeaway"
              : "Take Away KOT sent"
            : partyLocked
              ? "Order added to this table"
              : "KOT sent — same table stays in one bill"
        );
        setSelectedGroupId(saved["Group ID"] || saved["KOT No"] || null);
      }
      setOpen(false);
      resetForm();
      qc.invalidateQueries({ queryKey: ["kots"] });
    } catch (e) {
      toast(e instanceof Error ? e.message : "Failed", "err");
    } finally {
      setBusy(false);
    }
  }

  function patchKotStatusLocal(no: string, status: string) {
    qc.setQueryData<Kot[]>(["kots"], (prev) =>
      (prev || []).map((k) => (k["KOT No"] === no ? { ...k, Status: status } : k))
    );
  }

  async function setStatus(no: string, status: string) {
    const prev = qc.getQueryData<Kot[]>(["kots"]);
    patchKotStatusLocal(no, status);
    try {
      await api(`/kots/${encodeURIComponent(no)}/status`, {
        method: "POST",
        body: { status },
      });
      toast(`Food status → ${status}`);
      // Soft refresh — don't block UI
      void qc.invalidateQueries({ queryKey: ["kots"] });
    } catch (e) {
      if (prev) qc.setQueryData(["kots"], prev);
      toast(e instanceof Error ? e.message : "Failed", "err");
    }
  }

  async function cancelKot(no: string) {
    if (!window.confirm(`Cancel KOT ${no}? This cannot be undone.`)) return;
    const prev = qc.getQueryData<Kot[]>(["kots"]);
    const row = (prev || []).find((k) => k["KOT No"] === no);
    const gid = (row?.["Group ID"] || row?.["KOT No"] || selectedGroupId || "").trim();
    qc.setQueryData<Kot[]>(["kots"], (cur) => (cur || []).filter((k) => k["KOT No"] !== no));
    try {
      await api(`/kots/${encodeURIComponent(no)}/cancel`, { method: "POST", body: {} });
      toast(`KOT ${no} cancelled`);
      const remaining = (qc.getQueryData<Kot[]>(["kots"]) || []).filter(
        (k) => (k["Group ID"] || k["KOT No"] || "").trim() === gid
      );
      if (remaining.length === 0) setSelectedGroupId(null);
      void qc.invalidateQueries({ queryKey: ["kots"] });
    } catch (e) {
      if (prev) qc.setQueryData(["kots"], prev);
      toast(e instanceof Error ? e.message : "Cancel failed", "err");
    }
  }

  async function closeGroup(group: TableGroup) {
    const label = group.takeaway
      ? `Take Away (${group.guestName || group.mobile || group.groupId})`
      : `Table ${group.tableNo}`;
    if (!window.confirm(`Close ${label} and create one invoice for all KOTs?`)) {
      return;
    }
    setBusy(true);
    try {
      const res = await api<{ invoice_no: string }>("/kots/close-group", {
        method: "POST",
        body: { group_id: group.groupId, settle: "pending" },
      });
      toast(`Invoice ${res.invoice_no} created`);
      setSelectedGroupId(null);
      qc.invalidateQueries({ queryKey: ["kots"] });
      qc.invalidateQueries({ queryKey: ["invoices"] });
      qc.invalidateQueries({ queryKey: ["pending"] });
    } catch (e) {
      toast(e instanceof Error ? e.message : "Invoice failed", "err");
    } finally {
      setBusy(false);
    }
  }

  async function moveGroup(group: TableGroup) {
    const next = window.prompt(
      group.takeaway
        ? "Move this Take Away order to which table? (or type TAKEAWAY to keep)"
        : `Move Table ${group.tableNo} to which table? (TAKEAWAY for takeaway)`,
      group.takeaway ? "" : ""
    );
    if (next === null) return;
    const table = next.trim();
    if (!table) {
      toast("Enter a table number", "err");
      return;
    }
    setBusy(true);
    try {
      await api("/kots/move-table", {
        method: "POST",
        body: { group_id: group.groupId, table_no: table },
      });
      toast(isTakeawayTable(table) ? "Moved to Take Away" : `Moved to Table ${table}`);
      qc.invalidateQueries({ queryKey: ["kots"] });
    } catch (e) {
      toast(e instanceof Error ? e.message : "Move failed", "err");
    } finally {
      setBusy(false);
    }
  }

  if (!canKot) return <Navigate to="/invoice" replace />;

  const kitchenBusy = groups.reduce((s, g) => s + g.kitchen, 0);

  function renderGroupPopup(group: TableGroup) {
    return (
      <div className="busy-modal" onClick={() => setSelectedGroupId(null)}>
        <div
          className="busy-win"
          style={{ maxWidth: 920 }}
          onClick={(e) => e.stopPropagation()}
        >
          <div className="busy-win-title">
            <span>{group.takeaway ? "Take Away" : `Table ${group.tableNo}`}</span>
            <button
              type="button"
              className="text-white text-xs px-1"
              onClick={() => setSelectedGroupId(null)}
            >
              ✕
            </button>
          </div>
          <div className="busy-win-body space-y-2">
            <p className="text-[12px] text-[var(--ink-soft)] m-0">
              {group.guestName || "Guest"}
              {group.mobile ? ` · ${group.mobile}` : ""}
              {` · ${group.kots.length} KOT(s) · ${formatInr(String(group.amount))}`}
            </p>
            <div className="flex flex-wrap gap-2">
              <Button
                size="sm"
                variant="secondary"
                disabled={busy}
                onClick={() =>
                  group.takeaway ? startCreateTakeaway(group) : startCreateForTable(group.tableNo, group)
                }
              >
                + Order more
              </Button>
              <Button size="sm" variant="secondary" disabled={busy} onClick={() => moveGroup(group)}>
                {group.takeaway ? "Move to table" : "Change table"}
              </Button>
              <Button size="sm" variant="primary" disabled={busy} onClick={() => closeGroup(group)}>
                Close &amp; invoice
              </Button>
            </div>

            <div className="sheet-wrap">
              <table className="sheet">
                <thead>
                  <tr>
                    <th>KOT No</th>
                    <th>Time</th>
                    <th>Amount</th>
                    <th>Food status</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {group.kots.map((k) => {
                    const st = normStatus(k.Status);
                    const items = activeItems(k.items);
                    const expanded = !!expandedKots[k["KOT No"]];
                    return (
                      <Fragment key={k["KOT No"]}>
                        <tr className="row-hover">
                          <td>
                            <button
                              type="button"
                              className="cell text-left underline text-[#143d32]"
                              onClick={() => toggleKotItems(k["KOT No"])}
                              title={expanded ? "Hide items" : "Show items"}
                            >
                              {expanded ? "▾ " : "▸ "}
                              {k["KOT No"]}
                              <span className="text-[10px] text-[#666] ml-1">
                                ({items.length} items — click to {expanded ? "hide" : "view"})
                              </span>
                            </button>
                          </td>
                          <td>
                            <div className="cell">
                              {k.Date}
                              {k.Time ? ` ${k.Time}` : ""}
                            </div>
                          </td>
                          <td>
                            <div className="cell num">{formatInr(k.amount || "0")}</div>
                          </td>
                          <td>
                            <div className="cell" title={statusHint(st)}>
                              <b>{st}</b>
                              <span className="text-[10px] text-[#666] block">{statusHint(st)}</span>
                            </div>
                          </td>
                          <td>
                            <div className="flex flex-wrap">
                              {st === "Edit" && (
                                <>
                                  <button
                                    type="button"
                                    className="cell text-[#143d32] underline"
                                    onClick={() => startEdit(k["KOT No"])}
                                  >
                                    Edit
                                  </button>
                                  <button
                                    type="button"
                                    className="cell text-[#143d32] underline"
                                    onClick={() => setStatus(k["KOT No"], "Preparing")}
                                  >
                                    Preparing
                                  </button>
                                  <button
                                    type="button"
                                    className="cell text-[#9b2c2c] underline"
                                    onClick={() => cancelKot(k["KOT No"])}
                                  >
                                    Cancel
                                  </button>
                                </>
                              )}
                              {st === "Preparing" && (
                                <button
                                  type="button"
                                  className="cell text-[#143d32] underline"
                                  onClick={() => setStatus(k["KOT No"], "Delivered")}
                                >
                                  Delivered
                                </button>
                              )}
                              {st === "Delivered" && (
                                <span className="cell text-[#666] text-[11px]">
                                  {group.takeaway ? "Ready" : "Served"}
                                </span>
                              )}
                            </div>
                          </td>
                        </tr>
                        {expanded && (
                          <tr className="kot-items-row">
                            <td colSpan={5}>
                              {items.length === 0 ? (
                                <div className="kot-item-list empty">No items</div>
                              ) : (
                                <ul className="kot-item-list">
                                  {items.map((it, idx) => (
                                    <li key={`${k["KOT No"]}-${idx}-${it["Item Name"]}`}>
                                      <span className="qty">{it.Qty}×</span>
                                      <span className="name">{it["Item Name"]}</span>
                                      <span className="amt">{formatInr(it.Amount || "0")}</span>
                                    </li>
                                  ))}
                                </ul>
                              )}
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
          <div className="busy-win-footer">
            <span className="footer-hint text-[11px] text-[#333]">
              Click a KOT to view items · Esc / ✕ to close
            </span>
            <Button variant="secondary" onClick={() => setSelectedGroupId(null)}>
              Close
            </Button>
          </div>
        </div>
      </div>
    );
  }

  function renderOrderCard(
    key: string,
    title: string,
    g: TableGroup,
    selected: boolean,
    onClick: () => void,
    extraClass?: string
  ) {
    return (
      <button
        key={key}
        type="button"
        className={cn("kot-table-card", groupTone(g), selected && "selected", extraClass)}
        onClick={onClick}
      >
        <div className="kot-table-no">{title}</div>
        <div className="kot-table-guest">{g.guestName || (g.mobile ? g.mobile : "Guest")}</div>
        <div className="kot-table-stats">
          <span className="kot-stat">{g.ordered} ordered</span>
          <span className="kot-stat kitchen">{g.kitchen} kitchen</span>
          <span className="kot-stat delivered">{g.delivered} delivered</span>
        </div>
        <div className="kot-table-amt">{formatInr(String(g.amount))}</div>
      </button>
    );
  }

  return (
    <div className="page-shell page-shell-wide">
      <PageHead
        kicker="Kitchen floor"
        title="KOT"
        sub={`${dineGroups.length} tables open · ${takeawayGroups.length} takeaway · ${kitchenBusy} in kitchen`}
        actions={
          <>
            <Button variant="secondary" onClick={() => startCreateTakeaway(null)}>
              + Take away
            </Button>
            <Button
              variant="add"
              onClick={() => {
                setSelectedGroupId(null);
                startCreateForTable("", null);
              }}
            >
              + Table order
            </Button>
          </>
        }
      />

      <div className="busy-win page-panel">
        <div className="busy-win-body space-y-4">
          <p className="kot-board-hint m-0">
            Tap a table for its orders · Click a KOT number to see items · Esc closes
          </p>

          <section className="kot-lane">
            <div className="kot-section-label">Dining tables</div>
            <div className="kot-board">
              {tiles.map((tile) => {
                const g = tile.group;
                const selected = !!(g && selectedGroupId === g.groupId);
                if (g) {
                  return renderOrderCard(
                    `t-${tile.tableNo}`,
                    `Table ${tile.tableNo}`,
                    g,
                    selected,
                    () => onTableClick(tile)
                  );
                }
                return (
                  <button
                    key={`t-${tile.tableNo}`}
                    type="button"
                    className={cn("kot-table-card", "empty")}
                    onClick={() => onTableClick(tile)}
                  >
                    <div className="kot-table-no">Table {tile.tableNo}</div>
                    <div className="kot-table-guest muted">Empty</div>
                    <div className="kot-table-tap">Tap to seat</div>
                  </button>
                );
              })}
            </div>
          </section>

          <section className="kot-lane">
            <div className="kot-section-head">
              <div className="kot-section-label m-0">Take away</div>
              <Button size="sm" variant="secondary" onClick={() => startCreateTakeaway(null)}>
                + New takeaway
              </Button>
            </div>
            {takeawayGroups.length === 0 ? (
              <div className="kot-empty-lane">No takeaway orders open</div>
            ) : (
              <div className="kot-board">
                {takeawayGroups.map((g) =>
                  renderOrderCard(
                    `ta-${g.groupId}`,
                    "Take Away",
                    g,
                    selectedGroupId === g.groupId,
                    () => openGroupPopup(g.groupId),
                    "takeaway"
                  )
                )}
              </div>
            )}
          </section>
        </div>
      </div>

      {selectedGroup && !open && renderGroupPopup(selectedGroup)}

      {open && (
        <div className="busy-modal">
          <div className="busy-win" style={{ maxWidth: 960 }}>
            <div className="busy-win-title">
              <span>
                {editNo
                  ? `Modify KOT — ${editNo}`
                  : takeawayMode
                    ? partyLocked
                      ? "Order more — Take Away"
                      : "New Take Away"
                    : partyLocked
                      ? `Order more — Table ${tableNo}`
                      : tableNo
                        ? `New order — Table ${tableNo}`
                        : "New table order"}
              </span>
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
              {partyLocked && (
                <p className="text-[12px] text-[var(--ink-soft)] m-0 mb-2">
                  Guest phone already saved for this{" "}
                  {takeawayMode ? "takeaway" : "table"} — not asked again until Close &amp; invoice.
                </p>
              )}
              {!canEditForm && (
                <p className="text-[12px] text-[#9b2c2c] m-0 mb-2">
                  This KOT is {kotStatus} — items are locked. Use + Order more for new items.
                </p>
              )}
              <table className="busy-hdr">
                <tbody>
                  <tr>
                    <th>Vch No.</th>
                    <td style={{ width: "22%" }}>
                      <input className="fld" readOnly value={editNo || "(Auto)"} />
                    </td>
                    <th>Type</th>
                    <td style={{ width: "22%" }}>
                      <input className="fld" readOnly value={takeawayMode ? "Take Away" : "Dine-in"} />
                    </td>
                  </tr>
                  <PartyFields
                    layout="hdr"
                    mobile={mobile}
                    guestName={guestName}
                    tableNo={takeawayMode ? "TAKEAWAY" : tableNo}
                    onMobile={setMobile}
                    onGuestName={setGuestName}
                    onGuestId={setGuestId}
                    onTableNo={setTableNo}
                    autoFocusPhone={!editNo && !partyLocked}
                    lockParty={partyLocked}
                    showTable={!takeawayMode}
                  />
                  {takeawayMode && (
                    <tr>
                      <th>Channel</th>
                      <td colSpan={3}>
                        <input className="fld" readOnly value="Take Away — pickup counter" />
                      </td>
                    </tr>
                  )}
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
                              disabled={!canEditForm}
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
                            {showSug && opts.length > 0 && canEditForm && (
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
                              disabled={!canEditForm}
                              onChange={(e) => updateLine(l.key, { qty: e.target.value })}
                            />
                          </td>
                          <td>
                            <input
                              className="cell num"
                              type="number"
                              value={l.rate}
                              disabled={!canEditForm}
                              onChange={(e) => updateLine(l.key, { rate: e.target.value })}
                            />
                          </td>
                          <td>
                            <div className="cell num">{l.item_code ? amt.toFixed(2) : ""}</div>
                          </td>
                          <td>
                            {canDelete && canEditForm ? (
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
            </div>
            <div className="busy-win-footer">
              <span className="footer-hint text-[11px] text-[#333]">
                {takeawayMode
                  ? "Take Away · Esc⇒Quit"
                  : partyLocked
                    ? "Guest locked to this table · Esc⇒Quit"
                    : "Phone once per seating · Esc⇒Quit"}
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
              {editNo && canEditForm && (
                <Button
                  variant="secondary"
                  disabled={busy}
                  onClick={async () => {
                    const no = editNo;
                    setOpen(false);
                    resetForm();
                    await cancelKot(no);
                  }}
                >
                  Cancel order
                </Button>
              )}
              <Button variant="add" disabled={busy || !canEditForm} onClick={saveKot}>
                {busy ? "Saving…" : editNo ? "Save KOT" : "Send KOT"}
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
