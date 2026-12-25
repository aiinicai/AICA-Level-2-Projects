import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "./auth";

export function useDirectory() {
  return useQuery({
    queryKey: ["directory"],
    queryFn: async () => {
      const { data, error } = await supabase.rpc("staff_directory");
      if (error) throw error;
      return data ?? [];
    },
    staleTime: 5 * 60_000,
  });
}
export function useNameOf() {
  const { data } = useDirectory();
  const map = new Map((data ?? []).map((d) => [d.id, d.full_name]));
  return (id: string | null | undefined) => (id ? map.get(id) ?? "—" : "Unassigned");
}
export function useTeams() {
  return useQuery({
    queryKey: ["teams"],
    queryFn: async () => (await supabase.from("teams").select("*").order("name")).data ?? [],
    staleTime: 10 * 60_000,
  });
}
export function useClients() {
  return useQuery({
    queryKey: ["clients-lite"],
    queryFn: async () => (await supabase.from("clients").select("id, name, constitution, industry").order("name")).data ?? [],
    staleTime: 5 * 60_000,
  });
}

export const TASK_SELECT = "*, clients(name)";
export type TaskRow = Awaited<ReturnType<typeof fetchTasks>>[number];
async function fetchTasks() {
  const { data, error } = await supabase.from("tasks").select(TASK_SELECT).order("internal_deadline", { ascending: true, nullsFirst: false }).limit(2000);
  if (error) throw error;
  return data ?? [];
}
export function useTasks() {
  return useQuery({ queryKey: ["tasks"], queryFn: fetchTasks });
}

export function useTimer() {
  const { session } = useAuth();
  const uid = session?.user.id;
  return useQuery({
    queryKey: ["timer", uid],
    enabled: !!uid,
    queryFn: async () => {
      const sel = "id, task_id, started_at, ended_at, is_paused, tasks(title, clients(name))";
      const { data: running } = await supabase.from("time_entries").select(sel).eq("staff_id", uid!).is("ended_at", null).maybeSingle();
      if (running) return { state: "running" as const, entry: running };
      const { data: paused } = await supabase.from("time_entries").select(sel).eq("staff_id", uid!).eq("is_paused", true).order("ended_at", { ascending: false }).limit(1).maybeSingle();
      if (paused) return { state: "paused" as const, entry: paused };
      return { state: "idle" as const, entry: null };
    },
  });
}

export function useTimerActions() {
  const qc = useQueryClient();
  const { session } = useAuth();
  const uid = session?.user.id;
  const done = () => {
    qc.invalidateQueries({ queryKey: ["timer"] });
    qc.invalidateQueries({ queryKey: ["entries"] });
    qc.invalidateQueries({ queryKey: ["tasks"] });
  };
  const fail = (e: Error) => toast.error(e.message);
  const stopRunning = async (pause: boolean) => {
    const { error } = await supabase.from("time_entries").update({ ended_at: new Date().toISOString(), is_paused: pause })
      .eq("staff_id", uid!).is("ended_at", null);
    if (error) throw error;
  };
  const clearPaused = async () => {
    await supabase.from("time_entries").update({ is_paused: false }).eq("staff_id", uid!).eq("is_paused", true);
  };
  const start = useMutation({
    mutationFn: async (taskId: string) => {
      await stopRunning(false);
      await clearPaused();
      const { error } = await supabase.from("time_entries").insert({ task_id: taskId, staff_id: uid! });
      if (error) throw error;
      // Starting work moves an allocated / rework task into progress
      await supabase.from("tasks").update({ status: "in_progress" }).eq("id", taskId).in("status", ["allocated", "rework"]);
    },
    onSuccess: () => { toast.success("Timer started"); done(); },
    onError: fail,
  });
  const stop = useMutation({
    mutationFn: async () => { await stopRunning(false); await clearPaused(); },
    onSuccess: () => { toast.success("Time saved to your timesheet"); done(); },
    onError: fail,
  });
  const pause = useMutation({ mutationFn: () => stopRunning(true), onSuccess: done, onError: fail });
  return { start, stop, pause };
}
