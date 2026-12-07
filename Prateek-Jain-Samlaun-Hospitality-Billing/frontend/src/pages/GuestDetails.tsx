import { useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { digitsOnly, ensureGuest, type GuestRow } from "@/lib/guests";
import { exportGuestsExcel } from "@/lib/excelExports";
import { Button, toast } from "@/components/ui";
import { PageHead } from "@/components/PageHead";

export function GuestDetailsPage() {
  const qc = useQueryClient();
  const guestsQ = useQuery({ queryKey: ["guests"], queryFn: () => api<GuestRow[]>("/guests") });
  const [q, setQ] = useState("");
  const [edit, setEdit] = useState<{ id: string; name: string; mobile: string } | null>(null);
  const [addOpen, setAddOpen] = useState(false);
  const [form, setForm] = useState({ name: "", mobile: "" });
  const [busy, setBusy] = useState(false);

  const rows = useMemo(() => {
    const list = [...(guestsQ.data || [])]
      .filter((g) => (g["Guest Name"] || "").trim() && (g.Mobile || "").trim())
      .sort((a, b) => (a["Guest Name"] || "").localeCompare(b["Guest Name"] || ""));
    const s = q.trim().toLowerCase();
    if (!s) return list;
    return list.filter(
      (g) =>
        (g["Guest Name"] || "").toLowerCase().includes(s) ||
        (g.Mobile || "").includes(s) ||
        (g["Guest ID"] || "").toLowerCase().includes(s)
    );
  }, [guestsQ.data, q]);

  async function saveNew() {
    if (!digitsOnly(form.mobile) && !form.name.trim()) {
      toast("Enter phone or name", "err");
      return;
    }
    setBusy(true);
    try {
      await ensureGuest(form.name, form.mobile);
      toast("Guest saved");
      setAddOpen(false);
      setForm({ name: "", mobile: "" });
      qc.invalidateQueries({ queryKey: ["guests"] });
    } catch (e) {
      toast(e instanceof Error ? e.message : "Failed", "err");
    } finally {
      setBusy(false);
    }
  }

  async function saveEdit() {
    if (!edit) return;
    setBusy(true);
    try {
      await api(`/guests/${encodeURIComponent(edit.id)}`, {
        method: "PATCH",
        body: { guest_name: edit.name.trim(), mobile: digitsOnly(edit.mobile), status: "Walk-in" },
      });
      toast("Updated");
      setEdit(null);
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
        kicker="Party book"
        title="Guests"
        sub="Phone-first guest list — reused on KOT and invoices."
        actions={
          <>
            <Button
              size="sm"
              variant="secondary"
              onClick={() =>
                exportGuestsExcel()
                  .then(() => toast("Excel downloaded"))
                  .catch((e) => toast(e instanceof Error ? e.message : "Export failed", "err"))
              }
            >
              Excel
            </Button>
            <Button variant="add" onClick={() => setAddOpen(true)}>
              + Add guest
            </Button>
          </>
        }
      />
      <div className="busy-win page-panel">
        <div className="busy-win-body space-y-2">
          <table className="busy-hdr">
            <tbody>
              <tr>
                <th>Search</th>
                <td>
                  <input
                    className="fld"
                    placeholder="Name or phone…"
                    value={q}
                    onChange={(e) => setQ(e.target.value)}
                  />
                </td>
              </tr>
            </tbody>
          </table>
          <div className="sheet-wrap">
            <table className="sheet">
              <thead>
                <tr>
                  <th>S.N.</th>
                  <th>Phone</th>
                  <th>Party Name</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {rows.length === 0 && (
                  <tr>
                    <td colSpan={4}>
                      <div className="page-empty">No guests yet — add a phone to start</div>
                    </td>
                  </tr>
                )}
                {rows.map((g, i) => (
                  <tr key={g["Guest ID"]} className="row-hover">
                    <td className="sn">{i + 1}</td>
                    <td>
                      <div className="cell">{g.Mobile || "—"}</div>
                    </td>
                    <td>
                      <div className="cell">{g["Guest Name"]}</div>
                    </td>
                    <td>
                      <button
                        type="button"
                        className="text-[#143d32] underline bg-transparent border-0 p-0 cursor-pointer text-[11px] px-1"
                        onClick={() =>
                          setEdit({
                            id: g["Guest ID"],
                            name: g["Guest Name"] || "",
                            mobile: g.Mobile || "",
                          })
                        }
                      >
                        Edit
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
          <div className="busy-win" style={{ maxWidth: 400 }}>
            <div className="busy-win-title">
              <span>Add Guest</span>
              <button type="button" className="text-white text-xs" onClick={() => setAddOpen(false)}>
                ✕
              </button>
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
                        placeholder="Phone first"
                        value={form.mobile}
                        onChange={(e) => setForm({ ...form, mobile: e.target.value })}
                      />
                    </td>
                  </tr>
                  <tr>
                    <th>Party</th>
                    <td>
                      <input
                        className="fld"
                        placeholder="Guest name"
                        value={form.name}
                        onChange={(e) => setForm({ ...form, name: e.target.value })}
                      />
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div className="busy-win-footer">
              <Button variant="secondary" onClick={() => setAddOpen(false)}>
                Quit
              </Button>
              <Button disabled={busy} onClick={saveNew}>
                Save
              </Button>
            </div>
          </div>
        </div>
      )}

      {edit && (
        <div className="busy-modal">
          <div className="busy-win" style={{ maxWidth: 400 }}>
            <div className="busy-win-title">
              <span>Edit — {edit.id}</span>
              <button type="button" className="text-white text-xs" onClick={() => setEdit(null)}>
                ✕
              </button>
            </div>
            <div className="busy-win-body">
              <table className="busy-hdr">
                <tbody>
                  <tr>
                    <th>Phone</th>
                    <td>
                      <input
                        className="fld"
                        value={edit.mobile}
                        onChange={(e) => setEdit({ ...edit, mobile: e.target.value })}
                      />
                    </td>
                  </tr>
                  <tr>
                    <th>Party</th>
                    <td>
                      <input
                        className="fld"
                        value={edit.name}
                        onChange={(e) => setEdit({ ...edit, name: e.target.value })}
                      />
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div className="busy-win-footer">
              <Button variant="secondary" onClick={() => setEdit(null)}>
                Quit
              </Button>
              <Button disabled={busy} onClick={saveEdit}>
                Save
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
