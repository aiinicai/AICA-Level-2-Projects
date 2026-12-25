import { useQuery } from "@tanstack/react-query";
import { supabase } from "@/integrations/supabase/client";

export type Slabs = { small_below: number; big_above: number };
export const DEFAULT_SLABS: Slabs = { small_below: 50_000_000, big_above: 150_000_000 };
export const SIZE_LABEL = { small: "Small", medium: "Medium", large: "Big" } as const;
export type Size = keyof typeof SIZE_LABEL;

/** Mirrors SQL client_size(): blank = small, below ₹5 Cr small, above ₹15 Cr big. */
export function clientSize(turnover: number | null | undefined, s: Slabs = DEFAULT_SLABS): Size {
  if (turnover == null) return "small";
  if (turnover < s.small_below) return "small";
  if (turnover > s.big_above) return "large";
  return "medium";
}

export function useSlabs() {
  return useQuery({
    queryKey: ["size-slabs"],
    queryFn: async () => ((await supabase.from("settings").select("value").eq("key", "size_slabs").maybeSingle()).data?.value as Slabs | undefined) ?? DEFAULT_SLABS,
  });
}
