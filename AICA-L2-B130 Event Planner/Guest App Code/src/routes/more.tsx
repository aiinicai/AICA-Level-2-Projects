import { createFileRoute, Link, type LinkProps } from "@tanstack/react-router";
import { BookOpenText, ChevronRight, Sparkles, Compass, Images, Info, Map, Megaphone, MessageCircle, MessagesSquare, MessageSquareHeart, ReceiptText, UtensilsCrossed, type LucideIcon } from "lucide-react";

import { setMode } from "@/lib/mode";
import { InstallGuide } from "@/components/app/InstallGuide";
import { PushOptIn } from "@/components/app/PushOptIn";
import { ThemeSwatches } from "@/components/app/ThemePicker";
import { PageTitle } from "@/components/app/ui";
import { useGuest } from "@/lib/guest-store";
import { pageHead } from "@/lib/route-utils";

export const Route = createFileRoute("/more")({
  head: () => pageHead("More", "Updates, resort map, getting there, menu, info, feedback and appearance."),
  component: More,
});

const LINKS: { to: NonNullable<LinkProps["to"]>; label: string; hint: string; icon: LucideIcon }[] = [
  { to: "/updates", label: "Updates", hint: "Announcements from the organisers", icon: Megaphone },
  { to: "/map", label: "Resort map", hint: "Find rooms and places", icon: Map },
  { to: "/getting-there", label: "Getting there", hint: "Addresses and parking", icon: Compass },
  { to: "/menu", label: "Menu", hint: "Breakfast and wedding meals", icon: UtensilsCrossed },
  { to: "/info", label: "Info", hint: "Help desk, Wi-Fi, dress code, FAQs", icon: Info },
  { to: "/spa", label: "Spa", hint: "Treatments, hours and who to contact", icon: Sparkles },
  { to: "/songbook", label: "Programme & Songbook", hint: "Order of service, songs and readings", icon: BookOpenText },
  { to: "/photos", label: "Photos", hint: "Add and see photos from the celebration", icon: Images },
  { to: "/family", label: "My family", hint: "Head of family: invoices and payments", icon: ReceiptText },
  { to: "/contact", label: "Contact the organisers", hint: "Ask a question or raise a concern", icon: MessagesSquare },
  { to: "/feedback", label: "Feedback", hint: "Send a note to the organisers", icon: MessageSquareHeart },
];

const rowClass = "press panel flex min-h-20 items-center gap-4 p-4 hover:border-primary/50";

function RowBody({ icon: Icon, label, hint }: { icon: LucideIcon; label: string; hint: string }) {
  return (
    <>
      <span className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-soft text-primary">
        <Icon className="h-6 w-6" aria-hidden />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block font-display text-lg font-semibold">{label}</span>
        <span className="block text-sm text-muted-foreground">{hint}</span>
      </span>
      <ChevronRight className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden />
    </>
  );
}

function More() {
  const { data, forgetDevice } = useGuest();
  const group = data?.settings.whatsapp_group_link.trim() ?? "";
  return (
    <div>
      <PageTitle title="More" />
      <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
        {LINKS.map((item) => (
          <Link key={item.label} to={item.to} className={rowClass}>
            <RowBody icon={item.icon} label={item.label} hint={item.hint} />
          </Link>
        ))}
        {group ? (
          <a href={group} target="_blank" rel="noreferrer" className={rowClass}>
            <RowBody icon={MessageCircle} label="Join the wedding WhatsApp group" hint="Opens WhatsApp" />
          </a>
        ) : null}
      </div>

      <div className="mt-6">
        <InstallGuide />
      </div>

      <div className="mt-6">
        <PushOptIn />
      </div>

      <section className="panel mt-6 p-5">
        <h2 className="text-2xl font-semibold">Appearance</h2>
        <p className="mb-4 text-muted-foreground">Choose the look you find easiest to read.</p>
        <ThemeSwatches />
      </section>

      <div className="mt-6 flex flex-wrap gap-x-6 gap-y-2 text-muted-foreground">
        <Link to="/organiser" onClick={() => setMode("organiser")} className="flex min-h-11 items-center underline">
          Organiser or host view
        </Link>
        <button type="button" className="min-h-11 underline" onClick={forgetDevice}>
          Remove the wedding code from this device
        </button>
      </div>
    </div>
  );
}
