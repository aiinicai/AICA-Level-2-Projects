import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { api } from "@/lib/api";
import { formatInr } from "@/lib/format";
import { Button, toast } from "@/components/ui";
import { PageHead } from "@/components/PageHead";
import { exportMenuExcel } from "@/lib/excelExports";

type MenuItem = {
  "Item Code": string;
  "Item Name": string;
  Rate: string;
  Active: string;
};

type FormState = { item_code: string; item_name: string; rate: string };
const emptyForm: FormState = { item_code: "", item_name: "", rate: "" };

export function MenuPage() {
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [form, setForm] = useState<FormState>(emptyForm);
  const [editing, setEditing] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);

  const menuQ = useQuery({
    queryKey: ["menu", "all"],
    queryFn: () => api<MenuItem[]>("/menu?active_only=false"),
  });

  const save = useMutation({
    mutationFn: async () => {
      const body = {
        item_code: form.item_code.trim() || `I${Date.now().toString().slice(-6)}`,
        category: "",
        item_name: form.item_name.trim(),
        rate: form.rate,
        tax_type: "GST" as const,
        active: "Yes",
      };
      if (!body.item_name) throw new Error("Item name required");
      if (editing) {
        return api(`/menu/${encodeURIComponent(editing)}`, {
          method: "PATCH",
          body: { category: "", item_name: body.item_name, rate: body.rate, tax_type: "GST", active: "Yes" },
        });
      }
      return api("/menu", { body });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["menu"] });
      setForm(emptyForm);
      setEditing(null);
      setShowForm(false);
      toast(editing ? "Updated" : "Added");
    },
    onError: (e: Error) => toast(e.message, "err"),
  });

  const remove = useMutation({
    mutationFn: (code: string) => api(`/menu/${encodeURIComponent(code)}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["menu"] });
      toast("Removed");
    },
    onError: (e: Error) => toast(e.message, "err"),
  });

  const rows = useMemo(() => {
    const s = q.trim().toLowerCase();
    return (menuQ.data || []).filter((m) => {
      const active = (m.Active || "Yes").toLowerCase();
      if (active === "no" || active === "n" || active === "false") return false;
      if (!s) return true;
      return m["Item Name"].toLowerCase().includes(s) || m["Item Code"].toLowerCase().includes(s);
    });
  }, [menuQ.data, q]);

  function startEdit(m: MenuItem) {
    setEditing(m["Item Code"]);
    setForm({ item_code: m["Item Code"], item_name: m["Item Name"], rate: m.Rate || "" });
    setShowForm(true);
  }

  return (
    <div className="page-shell">
      <PageHead
        kicker="Kitchen"
        title="Food menu"
        sub="Rates used on KOT and invoices. Search or add items."
        actions={
          <>
            <Button
              size="sm"
              variant="secondary"
              onClick={() =>
                exportMenuExcel()
                  .then(() => toast("Excel downloaded"))
                  .catch((e) => toast(e instanceof Error ? e.message : "Export failed", "err"))
              }
            >
              Excel
            </Button>
            <Button
              variant="add"
              onClick={() => {
                setEditing(null);
                setForm(emptyForm);
                setShowForm(true);
              }}
            >
              + Add item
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
                    placeholder="Name or code…"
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
                  <th style={{ width: 36 }}>S.N.</th>
                  <th>Item Name</th>
                  <th style={{ width: 100 }}>Rate (Rs.)</th>
                  <th style={{ width: 120 }}></th>
                </tr>
              </thead>
              <tbody>
                {rows.length === 0 && (
                  <tr>
                    <td colSpan={4}>
                      <div className="page-empty">No menu items yet</div>
                    </td>
                  </tr>
                )}
                {rows.map((m, i) => (
                  <tr key={m["Item Code"]} className="row-hover">
                    <td className="sn">{i + 1}</td>
                    <td>
                      <div className="cell">{m["Item Name"]}</div>
                    </td>
                    <td>
                      <div className="cell num">{formatInr(m.Rate)}</div>
                    </td>
                    <td>
                      <div className="flex">
                        <button type="button" className="cell text-[#143d32] underline" onClick={() => startEdit(m)}>
                          Modify
                        </button>
                        <button
                          type="button"
                          className="cell text-[#990000] underline"
                          onClick={() => {
                            if (confirm(`Remove ${m["Item Name"]}?`)) remove.mutate(m["Item Code"]);
                          }}
                        >
                          Delete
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

      {showForm && (
        <div className="busy-modal">
          <div className="busy-win" style={{ maxWidth: 420 }}>
            <div className="busy-win-title">
              <span>{editing ? "Modify Item" : "Add Item"}</span>
            </div>
            <div className="busy-win-body">
              <table className="busy-hdr">
                <tbody>
                  <tr>
                    <th>Item Name</th>
                    <td>
                      <input
                        className="fld"
                        autoFocus
                        value={form.item_name}
                        onChange={(e) => setForm({ ...form, item_name: e.target.value })}
                      />
                    </td>
                  </tr>
                  <tr>
                    <th>Rate</th>
                    <td>
                      <input
                        className="fld"
                        type="number"
                        value={form.rate}
                        onChange={(e) => setForm({ ...form, rate: e.target.value })}
                      />
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div className="busy-win-footer">
              <Button
                variant="secondary"
                onClick={() => {
                  setShowForm(false);
                  setEditing(null);
                }}
              >
                Quit
              </Button>
              <Button disabled={save.isPending} onClick={() => save.mutate()}>
                Save
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
