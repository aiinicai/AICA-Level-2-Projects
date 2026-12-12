import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Outlet, Link, createRootRouteWithContext, useRouter, HeadContent, Scripts, type ErrorComponentProps } from "@tanstack/react-router";
import { useEffect, type ReactNode } from "react";
import appCss from "../styles.css?url";
import { reportLovableError } from "../lib/lovable-error-reporting";
import { supabase } from "@/integrations/supabase/client";
import { SiteHeader } from "@/components/site-header";
import { SiteFooter } from "@/components/site-footer";
import { Toaster } from "@/components/ui/sonner";

function NotFoundComponent() {
  return <div className="section-shell flex min-h-[60vh] flex-col items-center justify-center py-16 text-center"><p className="font-display text-7xl font-bold text-primary">404</p><h1 className="mt-4 font-display text-2xl font-bold text-navy">This page could not be found</h1><p className="mt-2 text-muted-foreground">Let’s get you back to your learning journey.</p><Link to="/" className="mt-6 inline-flex min-h-11 items-center rounded-xl bg-primary px-5 font-semibold text-primary-foreground">Go home</Link></div>;
}

function ErrorComponent({ error, reset }: ErrorComponentProps) {
  console.error(error);
  const router = useRouter();
  useEffect(() => { reportLovableError(error, { boundary: "tanstack_root_error_component" }); }, [error]);
  return <div className="section-shell flex min-h-[60vh] flex-col items-center justify-center py-16 text-center"><h1 className="font-display text-2xl font-bold text-navy">This page didn’t load</h1><p className="mt-2 text-muted-foreground">Please try again or return home.</p><div className="mt-6 flex gap-3"><button onClick={() => { router.invalidate(); reset(); }} className="min-h-11 rounded-xl bg-primary px-5 font-semibold text-primary-foreground">Try again</button><Link to="/" className="inline-flex min-h-11 items-center rounded-xl border border-input px-5 font-semibold">Go home</Link></div></div>;
}

export const Route = createRootRouteWithContext<{ queryClient: QueryClient }>()({
  head: () => ({
    meta: [
      { charSet: "utf-8" },
      { name: "viewport", content: "width=device-width, initial-scale=1" },
      { title: "Gyan Gurucull | Taxation Coaching by CA J S Johar" },
      { name: "description", content: "Taxation coaching and chapter-wise MCQs for CA Inter, CS Executive and CMA Inter." },
      { name: "author", content: "CA J S Johar" },
      { property: "og:title", content: "Gyan Gurucull" },
      { property: "og:description", content: "Concept-clear taxation learning with CA J S Johar." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
    links: [
      { rel: "stylesheet", href: appCss },
      { rel: "icon", href: "/favicon.ico", type: "image/x-icon" },
      { rel: "preconnect", href: "https://fonts.googleapis.com" },
      { rel: "preconnect", href: "https://fonts.gstatic.com", crossOrigin: "anonymous" },
      { rel: "stylesheet", href: "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Poppins:wght@600;700;800&display=swap" },
    ],
  }),
  shellComponent: RootShell,
  component: RootComponent,
  notFoundComponent: NotFoundComponent,
  errorComponent: ErrorComponent,
});

function RootShell({ children }: { children: ReactNode }) {
  return <html lang="en"><head><HeadContent /></head><body>{children}<Scripts /></body></html>;
}

function RootComponent() {
  const { queryClient } = Route.useRouteContext();
  const router = useRouter();
  useEffect(() => {
    const { data } = supabase.auth.onAuthStateChange((event) => {
      if (event !== "SIGNED_IN" && event !== "SIGNED_OUT" && event !== "USER_UPDATED") return;
      router.invalidate();
      if (event !== "SIGNED_OUT") queryClient.invalidateQueries({ queryKey: ["auth-user"] });
    });
    return () => data.subscription.unsubscribe();
  }, [queryClient, router]);

  return <QueryClientProvider client={queryClient}><SiteHeader /><main><Outlet /></main><SiteFooter /><Toaster position="top-center" richColors /></QueryClientProvider>;
}
