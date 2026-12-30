import { useServerFn } from "@tanstack/react-start";
import { BellRing, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { removePushSubscription, savePushSubscription } from "@/lib/guest.functions";
import { useGuest } from "@/lib/guest-store";
import { KEYS, readLocal, writeLocal } from "@/lib/local-store";
import { readPushStatus, subscribeToPush, unsubscribeFromPush, type PushStatus } from "@/lib/push";

const COPY: Record<Exclude<PushStatus, "off" | "on">, string> = {
  "needs-install":
    "On an iPhone or iPad, alerts only work once this app is on your home screen. Follow the steps above, open the app from your home screen, then come back here.",
  blocked:
    "Alerts are blocked for this app. To allow them, open your phone's Settings, find this app or website, and turn notifications on.",
  unsupported: "This browser cannot receive alerts. New messages will still show inside the app.",
};

/**
 * Lets a guest choose to get a phone alert for messages like "Dinner is ready".
 * `compact` is the dismissible card on the home page; it only appears while alerts are available but off.
 */
export function PushOptIn({ compact = false }: { compact?: boolean }) {
  const { token } = useGuest();
  const save = useServerFn(savePushSubscription);
  const remove = useServerFn(removePushSubscription);
  const [status, setStatus] = useState<PushStatus | null>(null);
  const [hidden, setHidden] = useState(true);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");

  const refresh = useCallback(() => {
    readPushStatus().then(setStatus, () => setStatus("unsupported"));
  }, []);

  useEffect(() => {
    refresh();
    setHidden(readLocal(KEYS.pushHidden) === "1");
  }, [refresh]);

  if (status === null || !token) return null;
  if (compact && (status !== "off" || hidden)) return null;

  const turnOn = async () => {
    setBusy(true);
    setProblem("");
    try {
      const subscription = await subscribeToPush();
      if (!subscription) {
        setProblem("Alerts were not allowed. You can try again, or turn them on in your phone's settings.");
      } else {
        const result = await save({ data: { token, subscription } });
        if (!result.ok) {
          await unsubscribeFromPush();
          setProblem("This phone needs the wedding code again. Please reopen the app.");
        }
      }
    } catch {
      setProblem("Could not turn on alerts. Check your signal and try again.");
    } finally {
      setBusy(false);
      refresh();
    }
  };

  const turnOff = async () => {
    setBusy(true);
    setProblem("");
    try {
      const endpoint = await unsubscribeFromPush();
      if (endpoint) await remove({ data: { token, endpoint } });
    } catch {
      setProblem("Could not turn off alerts. Please try again.");
    } finally {
      setBusy(false);
      refresh();
    }
  };

  return (
    <section className="panel p-5" aria-labelledby="alerts-heading">
      <div className="flex items-start gap-3">
        <span className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-soft text-primary">
          <BellRing className="h-6 w-6" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <h2 id="alerts-heading" className="text-2xl font-semibold">
            Get alerts on this phone
          </h2>
          <p className="text-muted-foreground">
            A short alert for things like &quot;Dinner is ready&quot;. You can turn it off at any time.
          </p>
        </div>
        {compact ? (
          <button
            type="button"
            className="grid h-11 w-11 shrink-0 place-items-center rounded-full text-muted-foreground hover:bg-soft"
            aria-label="Hide this for now"
            onClick={() => {
              writeLocal(KEYS.pushHidden, "1");
              setHidden(true);
            }}
          >
            <X className="h-5 w-5" aria-hidden />
          </button>
        ) : null}
      </div>

      <div className="mt-4 space-y-3">
        {status === "off" ? (
          <Button onClick={() => void turnOn()} disabled={busy}>
            Turn on alerts
          </Button>
        ) : null}
        {status === "on" ? (
          <>
            <p className="text-lg font-semibold">Alerts are on for this phone.</p>
            <Button variant="outline" onClick={() => void turnOff()} disabled={busy}>
              Turn off alerts
            </Button>
          </>
        ) : null}
        {status !== "off" && status !== "on" ? <p className="text-lg">{COPY[status]}</p> : null}
        {problem ? (
          <p role="alert" className="font-semibold text-destructive">
            {problem}
          </p>
        ) : null}
      </div>
    </section>
  );
}