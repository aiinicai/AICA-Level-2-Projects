import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { useServerFn } from "@tanstack/react-start";
import { Smartphone, UserCheck } from "lucide-react";
import { useState } from "react";

import { Chip, ChipRow, EmptyState, PageTitle, SkeletonCards } from "@/components/app/ui";
import { Input } from "@/components/ui/input";
import { supabase } from "@/integrations/supabase/client";
import { listPickedActivity } from "@/lib/family.functions";
import { must } from "@/lib/organiser";
import { buildOpened, type OpenedRow } from "@/lib/opened";

export const Route = createFileRoute("/_authenticated/organiser/opened")({
  component: OpenedAdmin,
});

type Filter = "all" | "opened" | "not";

const when = (iso: string | null): string =>
  iso
    ? new Date(iso).toLocaleString("en-GB", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit", hour12: true })
    : "";

function Person({ row }: { row: OpenedRow }) {
  const opened = row.devices > 0;
  return (
    <li className="panel grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 p-4">
      <div className="min-w-0">
        <p className="truncate text-lg font-semibold">{row.name}</p>
        <p className="truncate text-muted-foreground">{row.family || "No family"}</p>
      </div>
      {opened ? (
        <div className="text-right">
          <p className="flex items-center justify-end gap-2 font-semibold text-primary">
            <Smartphone className="h-4 w-4" aria-hidden />
            {row.devices} {row.devices === 1 ? "phone" : "phones"}
          </p>
          <p className="text-sm text-muted-foreground">{when(row.lastAt)}</p>
        </div>
      ) : (
        <p className="rounded-full bg-soft px-3 py-1 text-sm font-semibold text-muted-foreground">Not opened</p>
      )}
    </li>
  );
}

function OpenedAdmin() {
  const guests = useQuery({
    queryKey: ["org", "opened-guests"],
    queryFn: async () => must(await supabase.from("guests").select("id, known_name, family").order("known_name")) ?? [],
  });
  const fetchActivity = useServerFn(listPickedActivity);
  const activity = useQuery({
    queryKey: ["org", "family-activity"],
    queryFn: () => fetchActivity(),
    refetchInterval: 60_000,
  });
  const [filter, setFilter] = useState<Filter>("all");
  const [search, setSearch] = useState("");

  if (!guests.data || !activity.data) return <SkeletonCards />;
  const { rows, unknown } = buildOpened(guests.data, activity.data);
  const openedCount = rows.filter((r) => r.devices > 0).length;
  const needle = search.trim().toLowerCase();
  const shown = rows
    .filter((r) => (filter === "opened" ? r.devices > 0 : filter === "not" ? r.devices === 0 : true))
    .filter((r) => !needle || `${r.name} ${r.family}`.toLowerCase().includes(needle))
    .toSorted((a, b) => (a.lastAt && b.lastAt ? b.lastAt.localeCompare(a.lastAt) : a.lastAt ? -1 : b.lastAt ? 1 : a.name.localeCompare(b.name)));

  return (
    <div>
      <PageTitle title="Who has opened the app" lead={`${openedCount} of ${rows.length} guests have picked their name. Times are India time.`} />
      <div className="mb-4 space-y-3">
        <ChipRow>
          <Chip active={filter === "all"} onClick={() => setFilter("all")}>
            Everyone ({rows.length})
          </Chip>
          <Chip active={filter === "opened"} onClick={() => setFilter("opened")}>
            Opened ({openedCount})
          </Chip>
          <Chip active={filter === "not"} onClick={() => setFilter("not")}>
            Not opened ({rows.length - openedCount})
          </Chip>
        </ChipRow>
        <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search a name or family" aria-label="Search a name or family" className="max-w-md" />
      </div>
      {shown.length === 0 ? (
        <EmptyState icon={UserCheck} text="Nobody matches this view." />
      ) : (
        <ul className="grid gap-3 lg:grid-cols-2">
          {shown.map((r) => (
            <Person key={r.id} row={r} />
          ))}
        </ul>
      )}
      {unknown.length > 0 ? (
        <section className="mt-8 space-y-3">
          <h2 className="text-xl font-semibold">Names that are not on the guest list</h2>
          <p className="text-muted-foreground">These phones picked a name that no longer matches a guest, for example after a name was edited or deleted.</p>
          <ul className="grid gap-3 lg:grid-cols-2">
            {unknown.map((r) => (
              <Person key={r.id} row={r} />
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}