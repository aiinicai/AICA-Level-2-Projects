import { useQuery } from "@tanstack/react-query";
import { createFileRoute, Link, type LinkProps } from "@tanstack/react-router";
import { Bus, CalendarDays, FileUp, Megaphone, MessageSquareHeart, Users, type LucideIcon } from "lucide-react";

import { PageTitle, SkeletonCards } from "@/components/app/ui";
import { ClearSampleButton } from "@/components/organiser/kit";
import { supabase } from "@/integrations/supabase/client";
import { must } from "@/lib/organiser";

export const Route = createFileRoute("/_authenticated/organiser/")({
  component: Dashboard,
});

async function loadStats() {
  const [guests, transport, feedback, events, meals, news, info] = await Promise.all([
    supabase.from("guests").select("is_sample"),
    supabase.from("transport_signups").select("party_size"),
    supabase.from("feedback").select("id").eq("is_read", false),
    supabase.from("events").select("id").eq("is_sample", true),
    supabase.from("meals").select("id").eq("is_sample", true),
    supabase.from("announcements").select("id").eq("is_sample", true),
    supabase.from("info_sections").select("id").eq("is_sample", true),
  ]);
  const guestRows = must(guests) ?? [];
  const signups = must(transport) ?? [];
  const sampleRows =
    guestRows.filter((g) => g.is_sample).length +
    (must(events) ?? []).length +
    (must(meals) ?? []).length +
    (must(news) ?? []).length +
    (must(info) ?? []).length;
  return {
    guests: guestRows.length,
    signups: signups.length,
    seats: signups.reduce((sum, s) => sum + s.party_size, 0),
    newFeedback: (must(feedback) ?? []).length,
    sampleRows,
  };
}

const ACTIONS: { to: NonNullable<LinkProps["to"]>; label: string; icon: LucideIcon }[] = [
  { to: "/organiser/announcements", label: "Post an announcement", icon: Megaphone },
  { to: "/organiser/transport", label: "Message transport guests", icon: Bus },
  { to: "/organiser/guests", label: "Upload room file", icon: FileUp },
  { to: "/organiser/events", label: "Edit events", icon: CalendarDays },
];

function Stat({ to, icon: Icon, value, label }: { to: NonNullable<LinkProps["to"]>; icon: LucideIcon; value: string; label: string }) {
  return (
    <Link to={to} className="press panel flex items-center gap-4 p-5 hover:border-primary/50">
      <span className="grid h-14 w-14 shrink-0 place-items-center rounded-2xl bg-soft text-primary">
        <Icon className="h-7 w-7" aria-hidden />
      </span>
      <span>
        <span className="block font-display text-4xl font-semibold tabular-nums">{value}</span>
        <span className="block text-muted-foreground">{label}</span>
      </span>
    </Link>
  );
}

function Dashboard() {
  const stats = useQuery({ queryKey: ["org", "stats"], queryFn: loadStats });
  return (
    <div className="space-y-6">
      <PageTitle title="Dashboard" lead="Sean & Karen, 19 to 22 December 2026" />
      {!stats.data ? (
        <SkeletonCards />
      ) : (
        <>
          <div className="grid gap-4 md:grid-cols-3">
            <Stat to="/organiser/guests" icon={Users} value={String(stats.data.guests)} label="guests on the list" />
            <Stat
              to="/organiser/transport"
              icon={Bus}
              value={String(stats.data.seats)}
              label={`people want transport (${stats.data.signups} sign-ups)`}
            />
            <Stat to="/organiser/feedback" icon={MessageSquareHeart} value={String(stats.data.newFeedback)} label="new feedback notes" />
          </div>
          {stats.data.sampleRows > 0 ? (
            <section className="panel flex flex-wrap items-center justify-between gap-4 border-gold/60 p-5">
              <div className="min-w-0">
                <h2 className="text-xl font-semibold">Sample data is loaded</h2>
                <p className="text-muted-foreground">
                  {stats.data.sampleRows} sample rows are here for testing. Clear them before guests arrive.
                </p>
              </div>
              <ClearSampleButton />
            </section>
          ) : null}
        </>
      )}
      <section>
        <h2 className="mb-3 text-2xl font-semibold">Quick actions</h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {ACTIONS.map((a) => (
            <Link key={a.label} to={a.to} className="press panel flex min-h-16 items-center gap-3 p-4 font-semibold hover:border-primary/50">
              <a.icon className="h-6 w-6 shrink-0 text-primary" aria-hidden />
              {a.label}
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}
