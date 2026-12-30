import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute, Link, Outlet, redirect, useLocation, useNavigate } from "@tanstack/react-router";
import { useEffect } from "react";
import {
  BookOpenText,
  Bus,
  CalendarDays,
  Compass,
  Eye,
  Images,
  Info,
  LayoutDashboard,
  LogOut,
  Megaphone,
  MessageSquareHeart,
  MessagesSquare,
  ReceiptText,
  Settings,
  ShieldAlert,
  Sparkles,
  UserCheck,
  Users,
  UsersRound,
  UtensilsCrossed,
} from "lucide-react";

import type { NavItem } from "@/components/app/AppNav";
import { ThemeButton } from "@/components/app/ThemePicker";
import { EmptyState } from "@/components/app/ui";
import { OrganiserShell, type NavGroup } from "@/components/organiser/OrganiserShell";
import { Button } from "@/components/ui/button";
import { supabase } from "@/integrations/supabase/client";
import { useCompactOrganiser } from "@/lib/density";
import { setMode } from "@/lib/mode";
import { must } from "@/lib/organiser";
import { pageHead } from "@/lib/route-utils";

// The organiser header is dark royal blue, so header buttons need light text and a translucent fill.
const ON_BLUE = "border-white/50 bg-white/10 text-white hover:bg-white/25 hover:text-white";

/** Switches this phone to the guest view. It stays signed in, so Organiser view brings it back. */
function GuestViewLink() {
  return (
    <Button asChild variant="outline" size="sm" className={ON_BLUE}>
      <Link to="/" onClick={() => setMode("guest")}>
        <Eye aria-hidden /> Guest view
      </Link>
    </Button>
  );
}

const HOST_PAGES = ["/organiser/announcements", "/organiser/messages", "/organiser/accounts", "/organiser/songbook"];

export const Route = createFileRoute("/_authenticated/organiser")({
  beforeLoad: async ({ context, location }) => {
    // Gives the first confirmed account the admin role, and an allowlisted email the organiser
    // role. Access to the data itself is enforced by the database, not by this check.
    const role = await context.queryClient.fetchQuery({
      queryKey: ["org-role", context.userEmail],
      queryFn: async () => must(await supabase.rpc("claim_organiser_role")) ?? null,
      staleTime: 60_000,
    });
    // The host sees only Updates, Accounts and Songbook. The database refuses the rest as well.
    if (role === "host") {
      const path = location.pathname.replace(/\/$/, "");
      if (!HOST_PAGES.includes(path)) throw redirect({ to: "/organiser/announcements", replace: true });
    }
    return { role };
  },
  head: () => pageHead("Organiser", "Organiser area for the wedding app."),
  component: OrganiserLayout,
});

function OrganiserLayout() {
  const { role, userEmail } = Route.useRouteContext();
  const pathname = useLocation({ select: (l) => l.pathname });
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  useCompactOrganiser();
  // Signed in as an organiser: this phone now opens in organiser view until you switch to guest view.
  useEffect(() => {
    if (role) setMode("organiser");
    // Ask the browser to keep the sign-in on this phone instead of clearing it when space is short.
    void navigator.storage?.persist?.().catch(() => undefined);
  }, [role]);
  const unreadQuery = useQuery({
    queryKey: ["org", "unread-messages"],
    queryFn: async () => {
      const { count } = await supabase
        .from("messages")
        .select("id", { count: "exact", head: true })
        .eq("from_staff", false)
        .eq("read_by_staff", false);
      return count ?? 0;
    },
    refetchInterval: 60_000,
  });
  const unread = unreadQuery.data ?? 0;

  const signOut = async () => {
    await queryClient.cancelQueries();
    queryClient.clear();
    setMode("guest");
    await supabase.auth.signOut();
    await navigate({ to: "/auth", replace: true });
  };

  if (!role) {
    return (
      <main className="grid min-h-dvh place-items-center bg-background p-4">
        <div className="w-full max-w-md">
          <EmptyState
            icon={ShieldAlert}
            text={`${userEmail} is not on the organiser list. Ask the wedding admin to add this email in Settings, then sign in again.`}
          >
            <Button onClick={signOut}>Sign out</Button>
            <Link to="/" className="min-h-11 underline">
              Back to the guest app
            </Link>
          </EmptyState>
        </div>
      </main>
    );
  }

  const path = pathname.replace(/\/$/, "");
  const item = (to: NavItem["to"], label: string, icon: NavItem["icon"], badge?: boolean): NavItem => ({
    to,
    label,
    icon,
    active: path === to,
    ...(badge ? { badge } : {}),
  });

  if (role === "host") {
    const hostGroups: NavGroup[] = [
      {
        items: [
          item("/organiser/announcements", "Updates", Megaphone),
          item("/organiser/messages", "Messages", MessagesSquare, unread > 0),
          item("/organiser/accounts", "Accounts", ReceiptText),
          item("/organiser/songbook", "Songbook", BookOpenText),
        ],
      },
    ];
    return (
      <OrganiserShell
        home="/organiser/announcements"
        title="Host"
        subtitle="Sean & Karen Wedding"
        groups={hostGroups}
        swipePaths={hostGroups.flatMap((g) => g.items.map((i) => i.to))}
        currentPath={path}
        pageKey={pathname}
        right={
          <>
            <ThemeButton className={ON_BLUE} />
            <Button variant="ghost" size="sm" className="text-white hover:bg-white/20 hover:text-white" onClick={signOut}>
              <LogOut aria-hidden /> Sign out
            </Button>
          </>
        }
      >
        <Outlet />
      </OrganiserShell>
    );
  }

  const groups: NavGroup[] = [
    {
      items: [
        item("/organiser", "Home", LayoutDashboard),
        item("/organiser/announcements", "Updates", Megaphone),
        item("/organiser/messages", "Messages", MessagesSquare, unread > 0),
        item("/organiser/guests", "Guests", Users),
      ],
    },
    {
      heading: "Families and money",
      items: [
        item("/organiser/families", "Families", UsersRound),
        item("/organiser/opened", "Who opened", UserCheck),
        item("/organiser/accounts", "Accounts", ReceiptText),
        item("/organiser/transport", "Transport", Bus),
      ],
    },
    {
      heading: "Content",
      items: [
        item("/organiser/events", "Events", CalendarDays),
        item("/organiser/menu", "Menu", UtensilsCrossed),
        item("/organiser/info", "Info pages", Info),
        item("/organiser/getting-there", "Getting there", Compass),
        item("/organiser/spa", "Spa", Sparkles),
        item("/organiser/songbook", "Songbook", BookOpenText),
        item("/organiser/photos", "Guest photos", Images),
      ],
    },
    {
      heading: "Admin",
      items: [item("/organiser/feedback", "Feedback", MessageSquareHeart), item("/organiser/settings", "Settings", Settings)],
    },
  ];
  const swipePaths: NavItem["to"][] = ["/organiser", "/organiser/announcements", "/organiser/messages", "/organiser/guests"];

  return (
    <OrganiserShell
      home="/organiser"
      title="Organiser"
      subtitle="Sean & Karen Wedding"
      groups={groups}
      swipePaths={swipePaths}
      currentPath={path}
      pageKey={pathname}
      right={
        <>
          <GuestViewLink />
          <ThemeButton className={ON_BLUE} />
        </>
      }
    >
      <Outlet />
    </OrganiserShell>
  );
}