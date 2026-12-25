import { useQuery } from "@tanstack/react-query";
import { supabase } from "@/integrations/supabase/client";

export const TASK_TYPES = [
  { key: "gst_return", label: "GST returns" }, { key: "gst_annual", label: "GST annual" }, { key: "tds", label: "TDS" },
  { key: "advance_tax", label: "Advance tax" }, { key: "itr", label: "ITR" }, { key: "audit", label: "Audit" }, { key: "roc", label: "ROC" },
] as const;
export const CONSTITUTIONS = ["Individual", "Proprietorship", "Partnership", "LLP", "Private Limited", "Public Limited", "HUF", "Trust"];
export const LEVELS = ["Partner", "Manager", "Senior", "Executive", "Article"];

export function useProfiles() {
  return useQuery({
    queryKey: ["profiles"],
    queryFn: async () => {
      const { data, error } = await supabase.from("profiles").select("*").order("full_name");
      if (error) throw error;
      return data ?? [];
    },
  });
}
export function useComplianceItems() {
  return useQuery({
    queryKey: ["compliance-items"],
    queryFn: async () => (await supabase.from("compliance_items").select("id, code, name, frequency, team_id, task_type").order("name")).data ?? [],
    staleTime: 10 * 60_000,
  });
}
export function usePnl(month: string | null) {
  return useQuery({
    queryKey: ["pnl", month],
    queryFn: async () => {
      const { data, error } = await supabase.rpc("assignment_pnl", { _month: month as string });
      if (error) throw error;
      return data ?? [];
    },
  });
}
export const monthStart = (iso: string) => iso.slice(0, 7) + "-01";
export function monthOptions(today: string, back = 6, fwd = 2) {
  const [y, m] = today.split("-").map(Number) as [number, number];
  const out: { value: string; label: string }[] = [];
  for (let i = fwd; i >= -back; i--) {
    const d = new Date(Date.UTC(y, m - 1 + i, 1));
    out.push({ value: d.toISOString().slice(0, 10), label: d.toLocaleString("en-IN", { month: "short", year: "numeric", timeZone: "UTC" }) });
  }
  return out;
}
