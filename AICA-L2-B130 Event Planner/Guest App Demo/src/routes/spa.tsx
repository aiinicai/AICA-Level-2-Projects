import { createFileRoute } from "@tanstack/react-router";
import { Clock, FileText, MapPin, MessageCircle, Phone, Sparkles } from "lucide-react";

import { RichText } from "@/components/app/RichText";
import { EmptyState, PageTitle, SkeletonCards } from "@/components/app/ui";
import { Button } from "@/components/ui/button";
import { useGuest } from "@/lib/guest-store";
import { pageHead } from "@/lib/route-utils";
import { hasSpaContent, telLink, whatsappLink } from "@/lib/spa";

export const Route = createFileRoute("/spa")({
  head: () => pageHead("Spa", "Treatments, opening hours and who to contact at the resort spa."),
  component: SpaPage,
});

function SpaPage() {
  const { data } = useGuest();
  if (!data) return <SkeletonCards count={2} />;
  const spa = data.spa;
  if (!hasSpaContent(spa)) {
    return (
      <div>
        <PageTitle title="Spa" />
        <EmptyState icon={Sparkles} text="Spa details will be added soon." />
      </div>
    );
  }
  const call = telLink(spa.contact_phone);
  const chat = whatsappLink(spa.contact_whatsapp);
  const hasContact = Boolean(spa.contact_name.trim() || call || chat);
  return (
    <div className="space-y-4">
      <PageTitle title="Spa" />

      {spa.intro.trim() || spa.location.trim() || spa.hours.trim() ? (
        <section className="panel space-y-3 p-5">
          {spa.intro.trim() ? <RichText text={spa.intro} className="text-lg" /> : null}
          {spa.hours.trim() ? (
            <div className="flex items-start gap-3">
              <Clock className="mt-1 h-5 w-5 shrink-0 text-primary" aria-hidden />
              <div className="min-w-0">
                <span className="block text-sm font-semibold uppercase tracking-wider text-gold-ink">Opening hours</span>
                <RichText text={spa.hours} />
              </div>
            </div>
          ) : null}
          {spa.location.trim() ? (
            <div className="flex items-start gap-3">
              <MapPin className="mt-1 h-5 w-5 shrink-0 text-primary" aria-hidden />
              <div className="min-w-0">
                <span className="block text-sm font-semibold uppercase tracking-wider text-gold-ink">Where to find it</span>
                <RichText text={spa.location} />
              </div>
            </div>
          ) : null}
        </section>
      ) : null}

      {hasContact ? (
        <section className="panel space-y-3 p-5">
          <h2 className="text-xl font-semibold">Who to contact</h2>
          {spa.contact_name.trim() ? <p className="text-lg">{spa.contact_name}</p> : null}
          <div className="flex flex-wrap gap-2">
            {call ? (
              <Button asChild>
                <a href={call}>
                  <Phone aria-hidden />
                  Call {spa.contact_phone.trim()}
                </a>
              </Button>
            ) : null}
            {chat ? (
              <Button asChild variant="outline">
                <a href={chat} target="_blank" rel="noreferrer">
                  <MessageCircle aria-hidden />
                  WhatsApp
                </a>
              </Button>
            ) : null}
          </div>
        </section>
      ) : null}

      {spa.facilities.length > 0 ? (
        <section className="panel p-5">
          <h2 className="mb-3 text-xl font-semibold">Treatments and facilities</h2>
          <ul className="divide-y divide-border">
            {spa.facilities.map((f, i) => (
              <li key={`${f.name}-${i}`} className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1 py-3">
                <div className="min-w-0 flex-1">
                  <span className="block font-semibold">{f.name}</span>
                  {f.details ? <RichText text={f.details} className="text-muted-foreground" /> : null}
                </div>
                {f.price ? <span className="shrink-0 font-semibold text-gold-ink">{f.price}</span> : null}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {spa.file_url ? (
        <Button asChild variant="outline" size="lg" className="w-full sm:w-auto">
          <a href={spa.file_url} target="_blank" rel="noreferrer">
            <FileText aria-hidden />
            {spa.file_name ? `Open ${spa.file_name}` : "Open the price list (PDF)"}
          </a>
        </Button>
      ) : null}
    </div>
  );
}
