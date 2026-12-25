import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import type { Tables } from "@/integrations/supabase/types";
import { CONSTITUTIONS } from "@/lib/masters";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

type C = Tables<"clients">;
const EMPTY = { name: "", constitution: "Proprietorship", pan: "", gstin: "", tan: "", cin: "", contact_person: "", phone: "", email: "", city: "Surat", industry: "" };

export function ClientDialog({ open, onOpenChange, client }: { open: boolean; onOpenChange: (o: boolean) => void; client?: C }) {
  const qc = useQueryClient();
  const [f, setF] = useState(EMPTY);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (open) setF(client ? {
      name: client.name, constitution: client.constitution, pan: client.pan ?? "", gstin: client.gstin ?? "", tan: client.tan ?? "",
      cin: client.cin ?? "", contact_person: client.contact_person ?? "", phone: client.phone ?? "", email: client.email ?? "",
      city: client.city ?? "", industry: client.industry ?? "",
    } : EMPTY);
  }, [open, client]);
  const set = (k: keyof typeof EMPTY) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value });
  async function save() {
    if (f.name.trim().length < 2) { toast.error("Enter the client name"); return; }
    setBusy(true);
    const row = Object.fromEntries(Object.entries(f).map(([k, v]) => [k, k === "name" || k === "constitution" ? v.trim() : v.trim() || null])) as typeof EMPTY;
    const { error } = client ? await supabase.from("clients").update(row).eq("id", client.id) : await supabase.from("clients").insert(row);
    setBusy(false);
    if (error) { toast.error(error.message); return; }
    toast.success(client ? "Client updated" : "Client added");
    qc.invalidateQueries({ queryKey: ["clients"] }); qc.invalidateQueries({ queryKey: ["clients-lite"] }); qc.invalidateQueries({ queryKey: ["client"] });
    onOpenChange(false);
  }
  const field = (k: keyof typeof EMPTY, label: string, upper = false) => (
    <div className="space-y-1.5"><Label>{label}</Label><Input value={f[k]} onChange={(e) => setF({ ...f, [k]: upper ? e.target.value.toUpperCase() : e.target.value })} /></div>
  );
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] max-w-2xl overflow-y-auto">
        <DialogHeader><DialogTitle className="text-brand">{client ? "Edit client" : "Add client"}</DialogTitle></DialogHeader>
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="space-y-1.5 sm:col-span-2"><Label>Name</Label><Input value={f.name} onChange={set("name")} /></div>
          <div className="space-y-1.5"><Label>Constitution</Label>
            <Select value={f.constitution} onValueChange={(v) => setF({ ...f, constitution: v })}>
              <SelectTrigger><SelectValue /></SelectTrigger>
              <SelectContent>{CONSTITUTIONS.map((c) => <SelectItem key={c} value={c}>{c}</SelectItem>)}</SelectContent>
            </Select>
          </div>
          {field("industry", "Industry")}
          {field("pan", "PAN", true)}{field("gstin", "GSTIN", true)}{field("tan", "TAN", true)}{field("cin", "CIN", true)}
          {field("contact_person", "Contact person")}{field("phone", "Phone")}{field("email", "Email")}{field("city", "City")}
        </div>
        <DialogFooter><Button onClick={save} disabled={busy}>Save</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
