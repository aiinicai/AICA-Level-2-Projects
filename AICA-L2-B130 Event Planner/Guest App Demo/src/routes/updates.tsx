import { createFileRoute } from "@tanstack/react-router";
import { BellOff } from "lucide-react";

import { RichText } from "@/components/app/RichText";
import { EmptyState, PageTitle, SkeletonCards } from "@/components/app/ui";
import { useGuest } from "@/lib/guest-store";
import { pageHead } from "@/lib/route-utils";
import { formatWhen } from "@/lib/wedding";

export const Route = createFileRoute("/updates")({
  head: () => pageHead("Updates", "Announcements from the organisers, newest first."),
  component: Updates,
});

function Updates() {
  const { data } = useGuest();
  if (!data) return <SkeletonCards />;
  return (
    <div>
      <PageTitle title="Updates" lead="Announcements from the organisers, newest first." />
      {data.announcements.length === 0 ? (
        <EmptyState icon={BellOff} text="No updates yet. New announcements will show here." />
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {data.announcements.map((a) => (
            <article key={a.id} className="panel p-5">
              <p className="text-sm text-muted-foreground">{formatWhen(a.created_at)}</p>
              {a.title ? <h2 className="mt-1 text-xl font-semibold">{a.title}</h2> : null}
              {a.image_url ? (
                <a href={a.image_url} target="_blank" rel="noreferrer" className="mt-3 block">
                  <img src={a.image_url} alt="" loading="lazy" className="max-h-96 w-full rounded-xl object-cover" />
                </a>
              ) : null}
              <RichText text={a.body} className="mt-2" />
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
