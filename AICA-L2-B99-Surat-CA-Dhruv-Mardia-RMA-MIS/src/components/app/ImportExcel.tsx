import { useState } from "react";
import { Upload } from "lucide-react";
import { toast } from "sonner";
import type { PlanRow } from "@/lib/excel-import";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const TONE = { new: "bg-emerald-50 text-emerald-700", update: "bg-amber-50 text-amber-700", error: "bg-red-50 text-red-700" };

export function ImportExcel<T>({ title, parse, save }: { title: string; parse: (buf: ArrayBuffer) => PlanRow<T>[]; save: (rows: T[]) => Promise<string | null> }) {
  const [plan, setPlan] = useState<PlanRow<T>[] | null>(null);
  const [busy, setBusy] = useState(false);
  async function pick(e: React.ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0]; e.target.value = "";
    if (!f) return;
    try { setPlan(parse(await f.arrayBuffer())); } catch (err) { toast.error(err instanceof Error ? err.message : "Could not read file"); }
  }
  const ok = (plan ?? []).filter((p) => p.kind !== "error" && p.data !== undefined);
  async function go() {
    setBusy(true);
    const err = await save(ok.map((p) => p.data as T));
    setBusy(false);
    if (err) toast.error(err); else { toast.success(`Imported ${ok.length} rows`); setPlan(null); }
  }
  const count = (k: string) => (plan ?? []).filter((p) => p.kind === k).length;
  return (
    <>
      <Button variant="outline" asChild><label className="cursor-pointer"><Upload className="mr-1 size-4" /> Import Excel<input type="file" accept=".xlsx,.xls" className="hidden" onChange={pick} aria-label="Excel file" /></label></Button>
      <Dialog open={!!plan} onOpenChange={(o) => !o && setPlan(null)}>
        <DialogContent className="max-h-[90vh] max-w-2xl overflow-y-auto">
          <DialogHeader><DialogTitle className="text-brand">{title}</DialogTitle></DialogHeader>
          <p className="text-sm">{count("new")} new · {count("update")} updated · {count("error")} errors</p>
          <table className="w-full text-sm"><tbody className="divide-y">
            {plan?.map((p, i) => <tr key={i}><td className="py-1.5"><span className={cn("rounded-full px-2 py-0.5 text-[11px] font-semibold", TONE[p.kind])}>{p.kind}</span></td><td className="py-1.5 font-medium">{p.label}</td><td className="py-1.5 text-muted-foreground">{p.note}</td></tr>)}
          </tbody></table>
          <DialogFooter><Button onClick={go} disabled={busy || ok.length === 0}>Save {ok.length} rows</Button></DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
