import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { Inbox, Mail, MailOpen } from "lucide-react";

import { EmptyState, PageTitle, SkeletonCards } from "@/components/app/ui";
import { ConfirmButton } from "@/components/organiser/kit";
import { Button } from "@/components/ui/button";
import { supabase } from "@/integrations/supabase/client";
import { must, useSave } from "@/lib/organiser";
import { formatWhen } from "@/lib/wedding";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/_authenticated/organiser/feedback")({
  component: FeedbackInbox,
});

function FeedbackInbox() {
  const list = useQuery({
    queryKey: ["org", "feedback"],
    queryFn: async () => must(await supabase.from("feedback").select("*").order("created_at", { ascending: false })),
  });
  const mark = useSave(
    async (input: { id: string; read: boolean }) =>
      must(await supabase.from("feedback").update({ is_read: input.read }).eq("id", input.id)),
    "Updated.",
  );
  const remove = useSave(async (id: string) => must(await supabase.from("feedback").delete().eq("id", id)), "Note deleted.");

  return (
    <div>
      <PageTitle title="Feedback inbox" lead="Notes guests sent from the app." />
      {!list.data ? (
        <SkeletonCards />
      ) : list.data.length === 0 ? (
        <EmptyState icon={Inbox} text="No feedback yet." />
      ) : (
        <div className="grid gap-3 lg:grid-cols-2">
          {list.data.map((f) => (
            <article key={f.id} className={cn("panel p-5", !f.is_read && "border-primary/60")}>
              <p className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
                {!f.is_read ? <span className="rounded-full bg-primary px-2 py-0.5 text-xs font-bold text-primary-foreground">new</span> : null}
                <span className="font-semibold text-foreground">{f.name || "No name given"}</span>
                <span>{formatWhen(f.created_at)}</span>
              </p>
              <p className="mt-2 whitespace-pre-line">{f.message}</p>
              <div className="mt-3 flex gap-1">
                <Button variant="ghost" size="sm" onClick={() => mark.mutate({ id: f.id, read: !f.is_read })}>
                  {f.is_read ? <Mail aria-hidden /> : <MailOpen aria-hidden />}
                  {f.is_read ? "Mark as unread" : "Mark as read"}
                </Button>
                <ConfirmButton label="Delete this note" title="Delete this note?" description="This cannot be undone." confirmLabel="Delete" onConfirm={() => remove.mutate(f.id)} />
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
