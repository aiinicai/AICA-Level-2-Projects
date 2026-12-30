import { BellRing } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { supabase } from "@/integrations/supabase/client";
import { readPushStatus, subscribeToPush, type PushStatus } from "@/lib/push";

const COPY: Record<Exclude<PushStatus, "off" | "on">, string> = {
  "needs-install": "On an iPhone or iPad, alerts only work once the app is on the home screen. Add it, open it from there, then come back.",
  blocked: "Alerts are blocked for this app. Open your phone's Settings, find this app or website, and turn notifications on.",
  unsupported: "This browser cannot receive alerts.",
};

async function currentEndpoint(): Promise<string | null> {
  const reg = await navigator.serviceWorker?.getRegistration("/sw.js");
  const sub = reg ? await reg.pushManager.getSubscription() : null;
  return sub?.endpoint ?? null;
}

/** Lets an organiser or the host get a phone alert when a guest sends a message. */
export function StaffAlertsCard() {
  const [status, setStatus] = useState<PushStatus | null>(null);
  const [registered, setRegistered] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");

  const refresh = useCallback(async () => {
    try {
      const next = await readPushStatus();
      setStatus(next);
      const endpoint = next === "on" ? await currentEndpoint() : null;
      if (!endpoint) return setRegistered(false);
      const { data } = await supabase.from("staff_push_subscriptions").select("id").eq("endpoint", endpoint).maybeSingle();
      setRegistered(Boolean(data));
    } catch {
      setStatus("unsupported");
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const turnOn = async () => {
    setBusy(true);
    setProblem("");
    try {
      const sub = await subscribeToPush();
      const keys = sub?.keys;
      if (!sub?.endpoint || !keys?.["p256dh"] || !keys["auth"]) {
        setProblem("Alerts were not allowed. Try again, or turn them on in your phone's settings.");
      } else {
        const { data } = await supabase.auth.getSession();
        const userId = data.session?.user.id;
        if (!userId) throw new Error("Not signed in");
        const saved = await supabase
          .from("staff_push_subscriptions")
          .upsert({ user_id: userId, endpoint: sub.endpoint, p256dh: keys["p256dh"], auth: keys["auth"] }, { onConflict: "endpoint" });
        if (saved.error) throw new Error(saved.error.message);
      }
    } catch {
      setProblem("Could not turn on alerts. Check your signal and try again.");
    } finally {
      setBusy(false);
      void refresh();
    }
  };

  const turnOff = async () => {
    setBusy(true);
    setProblem("");
    try {
      const endpoint = await currentEndpoint();
      if (endpoint) await supabase.from("staff_push_subscriptions").delete().eq("endpoint", endpoint);
    } catch {
      setProblem("Could not turn off alerts. Please try again.");
    } finally {
      setBusy(false);
      void refresh();
    }
  };

  if (status === null) return null;
  return (
    <section className="panel p-5" aria-labelledby="staff-alerts">
      <div className="flex items-start gap-3">
        <span className="grid h-11 w-11 shrink-0 place-items-center rounded-2xl bg-soft text-primary">
          <BellRing className="h-6 w-6" aria-hidden />
        </span>
        <div className="min-w-0 flex-1 space-y-3">
          <div>
            <h2 id="staff-alerts" className="text-xl font-semibold">
              Alerts for guest messages
            </h2>
            <p className="text-sm text-muted-foreground">Get a phone alert when a guest writes to the organisers. Turn it on for each phone you use.</p>
          </div>
          {status === "on" && registered ? (
            <>
              <p className="font-semibold">Alerts are on for this phone.</p>
              <Button variant="outline" onClick={() => void turnOff()} disabled={busy}>
                Turn off
              </Button>
            </>
          ) : status === "on" || status === "off" ? (
            <Button onClick={() => void turnOn()} disabled={busy}>
              Turn on alerts
            </Button>
          ) : (
            <p>{COPY[status]}</p>
          )}
          {problem ? (
            <p role="alert" className="font-semibold text-destructive">
              {problem}
            </p>
          ) : null}
        </div>
      </div>
    </section>
  );
}