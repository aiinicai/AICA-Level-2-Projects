import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import type { Session } from "@supabase/supabase-js";
import { supabase } from "@/integrations/supabase/client";
import type { Tables } from "@/integrations/supabase/types";

type Role = "partner" | "team_head" | "staff";
type AuthState = {
  loading: boolean;
  session: Session | null;
  profile: Tables<"profiles"> | null;
  roles: Role[];
  isPartner: boolean;
  isHead: boolean;
  isManager: boolean;
  roleLabel: string;
  refresh: () => Promise<void>;
};
const Ctx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [profile, setProfile] = useState<Tables<"profiles"> | null>(null);
  const [roles, setRoles] = useState<Role[]>([]);
  const [loading, setLoading] = useState(true);

  async function load(s: Session | null) {
    if (!s) { setSession(null); setProfile(null); setRoles([]); setLoading(false); return; }
    setLoading(true);
    const [{ data: p }, { data: r }] = await Promise.all([
      supabase.from("profiles").select("*").eq("id", s.user.id).maybeSingle(),
      supabase.rpc("my_roles"),
    ]);
    setProfile(p ?? null);
    setRoles(((r ?? []) as unknown as Role[]));
    setSession(s);
    setLoading(false);
  }

  useEffect(() => {
    const { data: sub } = supabase.auth.onAuthStateChange((event, s) => {
      if (event === "TOKEN_REFRESHED") { setSession(s); return; }
      setTimeout(() => { void load(s); }, 0);
    });
    supabase.auth.getSession().then(({ data }) => load(data.session));
    return () => sub.subscription.unsubscribe();
  }, []);

  const isPartner = roles.includes("partner");
  const isHead = roles.includes("team_head");
  const value: AuthState = {
    loading, session, profile, roles, isPartner, isHead, isManager: isPartner || isHead,
    roleLabel: isPartner ? "Partner" : isHead ? "Team Head" : "Staff",
    refresh: () => load(session),
  };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAuth outside AuthProvider");
  return v;
}
