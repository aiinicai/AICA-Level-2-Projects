import { createFileRoute } from "@tanstack/react-router";
import { Info, Phone } from "lucide-react";

import { EmptyState, PageTitle, SkeletonCards } from "@/components/app/ui";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import { useGuest } from "@/lib/guest-store";
import { pageHead } from "@/lib/route-utils";
import type { InfoSection } from "@/lib/wedding";

export const Route = createFileRoute("/info")({
  head: () => pageHead("Info", "Help desk numbers, check-in times, dress code, Wi-Fi, facilities and FAQs."),
  component: InfoPage,
});

function Section({ section }: { section: InfoSection }) {
  return (
    <section className="panel p-5">
      <h2 className="mb-2 text-xl font-semibold">{section.title}</h2>
      {section.body ? <p className="mb-3 whitespace-pre-line text-foreground">{section.body}</p> : null}
      {section.kind === "contacts" ? (
        <ul className="space-y-2">
          {section.items.map((item) => (
            <li key={`${item.label}${item.value}`}>
              <a
                href={`tel:${item.value.replace(/[^\d+]/g, "")}`}
                className="press flex min-h-14 items-center gap-3 rounded-xl border border-border bg-card px-4 py-2 hover:bg-accent"
              >
                <span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-primary text-primary-foreground">
                  <Phone className="h-5 w-5" aria-hidden />
                </span>
                <span className="min-w-0">
                  <span className="block font-semibold">{item.label}</span>
                  <span className="block text-primary">{item.value}</span>
                </span>
              </a>
            </li>
          ))}
        </ul>
      ) : null}
      {section.kind === "list" ? (
        <dl className="divide-y divide-border">
          {section.items.map((item) => (
            <div key={item.label} className="flex flex-wrap justify-between gap-x-4 gap-y-1 py-2.5">
              <dt className="text-muted-foreground">{item.label}</dt>
              <dd className="font-semibold">{item.value}</dd>
            </div>
          ))}
        </dl>
      ) : null}
      {section.kind === "faq" ? (
        <Accordion type="single" collapsible>
          {section.items.map((item) => (
            <AccordionItem key={item.label} value={item.label}>
              <AccordionTrigger className="min-h-12 text-left text-base font-semibold">{item.label}</AccordionTrigger>
              <AccordionContent className="text-base">{item.value}</AccordionContent>
            </AccordionItem>
          ))}
        </Accordion>
      ) : null}
    </section>
  );
}

function InfoPage() {
  const { data } = useGuest();
  if (!data) return <SkeletonCards />;
  return (
    <div>
      <PageTitle title="Info" />
      {data.info.length === 0 ? (
        <EmptyState icon={Info} text="Useful information will be added soon." />
      ) : (
        <div className="grid gap-4 lg:grid-cols-2 lg:items-start">
          {data.info.map((s) => (
            <Section key={s.id} section={s} />
          ))}
        </div>
      )}
    </div>
  );
}
