import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { formatInr } from "@/lib/format";
import { Badge, Button, Input, Label, Panel, Select, toast } from "@/components/ui";
import { PageTitle, Tip } from "@/components/Guide";

type Guest = {
  "Guest ID": string;
  "Guest Name": string;
  "Room No": string;
  Mobile: string;
  Status: string;
  due: string;
  advance: string;
};

export function GuestsPage() {
  const qc = useQueryClient();
  const [filter, setFilter] = useState("In-House");
  const [q, setQ] = useState("");
  const [form, setForm] = useState({ guest_name: "", room_no: "", mobile: "", status: "In-House" });
  const guestsQ = useQuery({
    queryKey: ["guests", filter],
    queryFn: () => api<Guest[]>(filter === "all" ? "/guests" : `/guests?status=${encodeURIComponent(filter)}`),
  });

  const create = useMutation({
    mutationFn: () => api("/guests", { body: form }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["guests"] });
      setForm({ guest_name: "", room_no: "", mobile: "", status: "In-House" });
      toast("Guest added");
    },
    onError: (e: Error) => toast(e.message, "err"),
  });

  const rows = useMemo(() => {
    let list = (guestsQ.data || []).filter(
      (g) => (g["Guest Name"] || "").trim() && (g.Mobile || "").trim()
    );
    if (filter === "dues") list = list.filter((g) => Number(g.due) > 0);
    if (filter === "advance") list = list.filter((g) => Number(g.advance) > 0);
    const s = q.trim().toLowerCase();
    if (s) {
      list = list.filter(
        (g) =>
          g["Guest Name"].toLowerCase().includes(s) ||
          g["Room No"].toLowerCase().includes(s) ||
          g["Guest ID"].toLowerCase().includes(s) ||
          (g.Mobile || "").includes(s)
      );
    }
    return list;
  }, [guestsQ.data, filter, q]);

  return (
    <div className="space-y-4">
      <PageTitle
        title="Guests"
        help="Add room guests, see who owes money, and open checkout."
      />
      <Tip>
        <b>Checkout</b> settles all bills and advances for that guest. Use it when the guest is leaving.
      </Tip>
      <Panel className="grid sm:grid-cols-2 gap-2">
        <Input placeholder="Search name or room…" value={q} onChange={(e) => setQ(e.target.value)} />
        <Select value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="In-House">Staying in hotel</option>
          <option value="Walk-in">Restaurant walk-in</option>
          <option value="Checked-out">Already checked out</option>
          <option value="all">Everyone</option>
          <option value="dues">Only with unpaid bills</option>
          <option value="advance">Only with advance money</option>
        </Select>
      </Panel>

      <Panel className="space-y-2">
        <h2 className="font-medium">New guest check-in</h2>
        <div className="grid sm:grid-cols-4 gap-2">
          <div>
            <Label>Name</Label>
            <Input value={form.guest_name} onChange={(e) => setForm({ ...form, guest_name: e.target.value })} />
          </div>
          <div>
            <Label>Room</Label>
            <Input value={form.room_no} onChange={(e) => setForm({ ...form, room_no: e.target.value })} />
          </div>
          <div>
            <Label>Mobile</Label>
            <Input value={form.mobile} onChange={(e) => setForm({ ...form, mobile: e.target.value })} />
          </div>
          <div className="flex items-end">
            <Button className="w-full" disabled={!form.guest_name || create.isPending} onClick={() => create.mutate()}>
              Save
            </Button>
          </div>
        </div>
      </Panel>

      <div className="space-y-2">
        {rows.map((g) => (
          <Panel key={g["Guest ID"]} className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="font-medium">
                {g["Guest Name"]} <span className="text-muted text-sm">· {g["Guest ID"]}</span>
              </div>
              <div className="text-sm text-muted">
                Room {g["Room No"] || "—"} · {g.Mobile || "—"}
              </div>
              <div className="flex gap-2 mt-1">
                <Badge tone="brand">{g.Status}</Badge>
                <Badge tone={Number(g.due) > 0 ? "warn" : "ok"}>Due {formatInr(g.due)}</Badge>
                <Badge>Adv {formatInr(g.advance)}</Badge>
              </div>
            </div>
            <div className="flex gap-2">
              <Link to={`/guests/${g["Guest ID"]}`}>
                <Button size="sm" variant="secondary">View account</Button>
              </Link>
              <Link to={`/checkout/${g["Guest ID"]}`}>
                <Button size="sm">Checkout / Settle</Button>
              </Link>
            </div>
          </Panel>
        ))}
      </div>
    </div>
  );
}
