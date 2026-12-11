import { useState } from "react";
import { Link, useNavigate } from "@tanstack/react-router";
import { useQueryClient } from "@tanstack/react-query";
import { Menu, X, LogOut, ShieldCheck } from "lucide-react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { useCurrentUser } from "@/lib/use-current-user";
import { Button } from "@/components/ui/button";
import logoAsset from "@/assets/gyan-gurucull-logo.jpeg.asset.json";

const links = [
  { to: "/", label: "Home" },
  { to: "/mcqs", label: "MCQs" },
  { to: "/book", label: "Book Doubts Session" },
  { to: "/subscribe", label: "Subscribe" },
] as const;

export function SiteHeader() {
  const [open, setOpen] = useState(false);
  const { data: user } = useCurrentUser();
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  async function signOut() {
    await queryClient.cancelQueries();
    queryClient.clear();
    await supabase.auth.signOut();
    toast.success("Signed out");
    await navigate({ to: "/login", replace: true });
  }

  return (
    <header className="sticky top-0 z-50 border-b border-primary/10 bg-background/90 backdrop-blur-xl">
      <div className="section-shell flex min-h-[76px] items-center justify-between gap-4">
        <Link to="/" aria-label="Gyan Gurucull home" className="shrink-0" onClick={() => setOpen(false)}>
          <img src={logoAsset.url} alt="Gyan Gurucull — An Initiative by CA J S Johar" className="h-12 w-auto max-w-[220px] object-contain object-left md:h-14 md:max-w-[270px]" />
        </Link>
        <nav className="hidden items-center gap-1 lg:flex" aria-label="Main navigation">
          {links.map((link) => (
            <Link key={link.to} to={link.to} className="rounded-lg px-3 py-2 text-sm font-semibold text-muted-foreground transition-colors hover:bg-sky/50 hover:text-primary" activeProps={{ className: "bg-sky/60 text-primary" }}>{link.label}</Link>
          ))}
          {user?.isAdmin && <Link to="/admin" className="flex items-center gap-1 rounded-lg px-3 py-2 text-sm font-semibold text-primary hover:bg-sky/50"><ShieldCheck className="size-4" /> Admin</Link>}
          {user ? (
            <Button variant="outline" size="sm" className="ml-2" onClick={signOut}><LogOut /> Logout</Button>
          ) : (
            <Button asChild size="sm" className="ml-2"><Link to="/login">Login</Link></Button>
          )}
        </nav>
        <button type="button" className="flex size-11 items-center justify-center rounded-xl border border-primary/15 text-primary lg:hidden" aria-label={open ? "Close menu" : "Open menu"} aria-expanded={open} onClick={() => setOpen((value) => !value)}>
          {open ? <X /> : <Menu />}
        </button>
      </div>
      {open && (
        <nav className="section-shell animate-enter-up flex flex-col gap-1 border-t border-primary/10 py-4 lg:hidden" aria-label="Mobile navigation">
          {links.map((link) => (
            <Link key={link.to} to={link.to} onClick={() => setOpen(false)} className="flex min-h-11 items-center rounded-xl px-4 font-semibold text-foreground hover:bg-sky/50" activeProps={{ className: "bg-sky/60 text-primary" }}>{link.label}</Link>
          ))}
          {user?.isAdmin && <Link to="/admin" onClick={() => setOpen(false)} className="flex min-h-11 items-center gap-2 rounded-xl px-4 font-semibold text-primary"><ShieldCheck className="size-4" /> Admin</Link>}
          <div className="mt-2 border-t border-primary/10 pt-3">
            {user ? <Button variant="outline" className="w-full" onClick={signOut}><LogOut /> Logout</Button> : <Button asChild className="w-full"><Link to="/login" onClick={() => setOpen(false)}>Login</Link></Button>}
          </div>
        </nav>
      )}
    </header>
  );
}
