import { useQuery } from "@tanstack/react-query";
import { supabase } from "@/integrations/supabase/client";
import { freeTone } from "@/lib/plan";
import { num } from "@/lib/format";
import { cn } from "@/lib/utils";

export function useFreeThisWeek(team: string | null | undefined) {
  return useQuery({
    queryKey: ["free-week", team], enabled: !!team,
    queryFn: async () => { const { data, error } = await supabase.rpc("team_free_this_week", { _team: team! }); if (error) throw error; return data ?? []; },
  });
}

export function FreeChips({ team }: { team: string | null | undefined }) {
  const { data = [] } = useFreeThisWeek(team);
  if (!data.length) return null;
  return (
    <div className="mb-4">
      <p className="mb-1.5 text-xs font-bold uppercase tracking-wide text-slate-ink">Free this week</p>
      <div className="flex flex-wrap gap-1.5">
        {data.map((d) => (
          <span key={d.staff_id} className={cn("rounded-full px-2.5 py-1 text-xs font-semibold", freeTone(Number(d.free_hours)))}>
            {d.full_name.replace(/^CA\s+/, "").split(" ")[0]} · {num(Number(d.free_hours), 1)}h
          </span>
        ))}
      </div>
    </div>
  );
}
