import { FileText } from "lucide-react";
import type { ReactNode } from "react";

import { RichText } from "@/components/app/RichText";
import { Button } from "@/components/ui/button";
import { groupByEvent, type EventRef, type Resource } from "@/lib/songbook";
import { dayLongLabel, timeRange } from "@/lib/wedding";

/**
 * The songbook, grouped by event and then by section. `actions` adds edit buttons for the people
 * who may change an item.
 */
export function ResourceList({
  items,
  events,
  actions,
}: {
  items: Resource[];
  events: EventRef[];
  actions?: ((item: Resource) => ReactNode) | undefined;
}) {
  const groups = groupByEvent(items, events);
  const showHeadings = groups.length > 1 || groups.some((g) => g.event);
  return (
    <div className="space-y-10">
      {groups.map((group) => (
        <section key={group.event?.id ?? "general"} className="space-y-5">
          {showHeadings ? (
            <header className="border-b border-border pb-2">
              <h2 className="text-2xl font-semibold">{group.event ? group.event.title : "General"}</h2>
              {group.event ? (
                <p className="text-muted-foreground">
                  {dayLongLabel(group.event.day)}
                  {group.event.start_time ? ` · ${timeRange(group.event.start_time, group.event.end_time)}` : ""}
                </p>
              ) : null}
            </header>
          ) : null}
          {group.sections.map((section) => (
            <div key={section.section} className="space-y-3">
              <h3 className="text-lg font-semibold text-primary">{section.label}</h3>
              <div className="grid gap-3 lg:grid-cols-2 lg:items-start">
                {section.items.map((item) => (
                  <article key={item.id} className="panel space-y-3 p-5">
                    <h4 className="text-xl font-semibold">{item.title}</h4>
                    {item.body.trim() ? <RichText text={item.body} className="text-lg leading-relaxed" /> : null}
                    {item.file_url ? (
                      <Button asChild variant="outline">
                        <a href={item.file_url} target="_blank" rel="noreferrer">
                          <FileText aria-hidden /> Open {item.file_name ?? "the file"}
                        </a>
                      </Button>
                    ) : null}
                    {actions ? <div className="flex flex-wrap gap-2 border-t border-border pt-3">{actions(item)}</div> : null}
                  </article>
                ))}
              </div>
            </div>
          ))}
        </section>
      ))}
    </div>
  );
}