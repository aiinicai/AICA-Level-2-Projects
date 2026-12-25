import { useEffect } from "react";
import { createFileRoute, Outlet, useNavigate } from "@tanstack/react-router";
import { Loader2 } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { AppShell } from "@/components/app/AppShell";

export const Route = createFileRoute("/_app")({ component: AppLayout });

function AppLayout() {
  const { loading, session } = useAuth();
  const navigate = useNavigate();
  useEffect(() => { if (!loading && !session) navigate({ to: "/login" }); }, [loading, session, navigate]);
  if (loading || !session) return <div className="flex min-h-screen items-center justify-center"><Loader2 className="size-6 animate-spin text-brand" /></div>;
  return <AppShell><Outlet /></AppShell>;
}
