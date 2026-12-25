import { useEffect } from "react";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { Loader2 } from "lucide-react";
import { useAuth } from "@/lib/auth";

export const Route = createFileRoute("/")({
  head: () => ({ meta: [{ title: "RMA MIS" }, { name: "description", content: "Practice management for Rajeev Mardia & Associates" }] }),
  component: Index,
});

function Index() {
  const { loading, session, isManager } = useAuth();
  const navigate = useNavigate();
  useEffect(() => {
    if (loading) return;
    navigate({ to: !session ? "/login" : isManager ? "/cockpit" : "/my-day", replace: true });
  }, [loading, session, isManager, navigate]);
  return <div className="flex min-h-screen items-center justify-center"><Loader2 className="size-6 animate-spin text-brand" /></div>;
}
