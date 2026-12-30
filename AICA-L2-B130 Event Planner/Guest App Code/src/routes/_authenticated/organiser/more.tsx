import { useQueryClient } from "@tanstack/react-query";
import { createFileRoute, Link, useNavigate, type LinkProps } from "@tanstack/react-router";
import { Bus, MessagesSquare, BookOpenText, ReceiptText, CalendarDays, ChevronRight, Compass, Images, Info, LogOut, MessageSquareHeart, Settings, Smartphone, Sparkles, UsersRound, UtensilsCrossed, type LucideIcon } from "lucide-react";

import { PageTitle } from "@/components/app/ui";
import { Button } from "@/components/ui/button";
import { supabase } from "@/integrations/supabase/client";
import { setMode } from "@/lib/mode";

export const Route = createFileRoute("/_authenticated/organiser/more")({
  component: OrganiserMore,
});

const LINKS: { to: NonNullable<LinkProps["to"]>; label: string; hint: string; icon: LucideIcon }[] = [
  { to: "/organiser/families", label: "Families and invoices", hint: "Family codes, invoices, payments", icon: UsersRound },
  { to: "/organiser/transport", label: "Transport", hint: "Morning transport sign-ups and messages", icon: Bus },
  { to: "/organiser/messages", label: "Messages", hint: "Questions and concerns from guests, with replies", icon: MessagesSquare },
  { to: "/organiser/accounts", label: "Accounts (read-only view)", hint: "Totals and status for every family, as the host sees them", icon: ReceiptText },
  { to: "/organiser/photos", label: "Guest photos", hint: "See, remove and download photos", icon: Images },
  { to: "/organiser/songbook", label: "Programme & Songbook", hint: "Songs, readings, the programme and helpers", icon: BookOpenText },
  { to: "/organiser/events", label: "Events", hint: "Add, edit and remove events", icon: CalendarDays },
  { to: "/organiser/menu", label: "Menu", hint: "Meals, dishes and menu files", icon: UtensilsCrossed },
  { to: "/organiser/info", label: "Info pages", hint: "Help desk numbers, Wi-Fi, FAQs", icon: Info },
  { to: "/organiser/getting-there", label: "Getting there", hint: "Resort, venue and parking", icon: Compass },
  { to: "/organiser/spa", label: "Spa", hint: "Spa details, contact and price list PDF", icon: Sparkles },
  { to: "/organiser/feedback", label: "Feedback inbox", hint: "Notes from guests", icon: MessageSquareHeart },
  { to: "/organiser/settings", label: "Settings", hint: "Wedding code, map pins, organisers", icon: Settings },
  { to: "/", label: "Open the guest app", hint: "See what guests see", icon: Smartphone },
];

function OrganiserMore() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const signOut = async () => {
    await queryClient.cancelQueries();
    queryClient.clear();
    setMode("guest");
    await supabase.auth.signOut();
    await navigate({ to: "/auth", replace: true });
  };
  return (
    <div>
      <PageTitle title="More" />
      <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
        {LINKS.map((item) => (
          <Link key={item.label} to={item.to} className="press panel flex min-h-20 items-center gap-4 p-4 hover:border-primary/50">
            <span className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-soft text-primary">
              <item.icon className="h-6 w-6" aria-hidden />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block font-display text-lg font-semibold">{item.label}</span>
              <span className="block text-sm text-muted-foreground">{item.hint}</span>
            </span>
            <ChevronRight className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden />
          </Link>
        ))}
      </div>
      <Button variant="outline" className="mt-6" onClick={signOut}>
        <LogOut aria-hidden />
        Sign out
      </Button>
    </div>
  );
}
