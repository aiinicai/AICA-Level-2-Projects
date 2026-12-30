import { useEffect, useState } from "react";

import { WEDDING_DAY, WEDDING_START_MS, indiaDate } from "@/lib/wedding";

/** The current time, ticking each second. null until the page has loaded in the browser. */
export function useNowMs(intervalMs = 1000): number | null {
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => {
    const tick = () => setNow(Date.now());
    tick();
    const id = window.setInterval(tick, intervalMs);
    return () => window.clearInterval(id);
  }, [intervalMs]);
  return now;
}

function Unit({ value, label }: { value: number | null; label: string }) {
  return (
    <div className="min-w-16 rounded-2xl border border-border bg-card/80 px-3 py-2 text-center shadow-sm">
      <div className="font-display text-3xl font-semibold tabular-nums text-primary">
        {value === null ? "--" : String(value).padStart(2, "0")}
      </div>
      <div className="text-sm text-muted-foreground">{label}</div>
    </div>
  );
}

/** Counts down to 10:30 am on 21 Dec 2026 (India time), shows "Today" from then until the day ends, and a quiet line after. */
export function Countdown() {
  const now = useNowMs();
  if (now !== null && now >= WEDDING_START_MS && indiaDate(now) === WEDDING_DAY) {
    return (
      <p className="inline-block rounded-full bg-gold px-6 py-2 font-display text-3xl font-semibold text-gold-foreground shadow">
        Today
      </p>
    );
  }
  if (now !== null && now >= WEDDING_START_MS) {
    return <p className="font-display text-xl text-gold-ink">Married on 21 December 2026</p>;
  }
  const left = now === null ? null : Math.max(0, WEDDING_START_MS - now);
  const part = (ms: number, mod: number) => (left === null ? null : Math.floor(left / ms) % mod);
  return (
    <div role="timer" aria-label="Time until the wedding day" className="flex flex-wrap justify-center gap-2">
      <Unit value={left === null ? null : Math.floor(left / 86_400_000)} label="days" />
      <Unit value={part(3_600_000, 24)} label="hours" />
      <Unit value={part(60_000, 60)} label="min" />
      <Unit value={part(1000, 60)} label="sec" />
    </div>
  );
}
