import { useQuery } from "@tanstack/react-query";
import { useHydrated, useNavigate } from "@tanstack/react-router";
import { useServerFn } from "@tanstack/react-start";
import { createContext, useContext, useEffect, useMemo, useSyncExternalStore, type ReactNode } from "react";
import { z } from "zod";

import { recordPicked } from "./family.functions";
import { getGuestData } from "./guest.functions";
import { KEYS, useLocal, writeLocal } from "./local-store";
import { bundleSchema, type Guest, type GuestBundle } from "./wedding";

const meSchema = z.object({ id: z.string(), known: z.string(), official: z.string() });

type GuestState = {
  /** The device pass, or null when the wedding code has not been entered here. */
  token: string | null;
  /** Latest data, or the copy saved on the device when there is no signal. */
  data: GuestBundle | undefined;
  /** True while showing the saved copy because the latest could not be fetched. */
  offline: boolean;
  /** True when nothing could be loaded and nothing is saved on the device. */
  failed: boolean;
  refresh: () => void;
  me: Guest | null;
  setMe: (guest: Guest | null) => void;
  unreadTransport: number;
  markTransportSeen: () => void;
  forgetDevice: () => void;
};

const GuestContext = createContext<GuestState | null>(null);

function parseJson(raw: string | null): unknown {
  if (!raw) return null;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

/** `active` is true on guest pages; elsewhere the provider stays mounted but idle. */
function subscribeOnline(listener: () => void): () => void {
  window.addEventListener("online", listener);
  window.addEventListener("offline", listener);
  return () => {
    window.removeEventListener("online", listener);
    window.removeEventListener("offline", listener);
  };
}

export function GuestProvider({ active, children }: { active: boolean; children: ReactNode }) {
  const hydrated = useHydrated();
  const online = useSyncExternalStore(subscribeOnline, () => navigator.onLine, () => true);
  const navigate = useNavigate();
  const token = useLocal(KEYS.token);
  const savedRaw = useLocal(KEYS.bundle);
  const meRaw = useLocal(KEYS.me);
  const seen = useLocal(KEYS.transportSeen);
  const fetchBundle = useServerFn(getGuestData);
  const sendPick = useServerFn(recordPicked);

  const saved = useMemo(() => bundleSchema.safeParse(parseJson(savedRaw)).data, [savedRaw]);

  const query = useQuery({
    queryKey: ["guest-bundle", token],
    enabled: active && hydrated && Boolean(token),
    queryFn: async () => {
      const result = await fetchBundle({ data: { token: token ?? "" } });
      if (!result.ok) {
        writeLocal(KEYS.token, null);
        writeLocal(KEYS.bundle, null);
        throw new Error("This device needs the wedding code again.");
      }
      writeLocal(KEYS.bundle, JSON.stringify(result.bundle));
      return result.bundle;
    },
    staleTime: 30_000,
    refetchInterval: 180_000,
    retry: 1,
  });

  useEffect(() => {
    if (active && hydrated && !token) void navigate({ to: "/gate", replace: true });
  }, [active, hydrated, token, navigate]);

  const data = query.data ?? saved;
  const { refetch } = query;

  const value = useMemo<GuestState>(() => {
    const picked = meSchema.safeParse(parseJson(meRaw)).data;
    const guests = data?.guests ?? [];
    const me = picked
      ? (guests.find((g) => g.id === picked.id) ??
        guests.find((g) => g.known_name === picked.known && g.official_name === picked.official) ??
        null)
      : null;
    const messages = data?.transport.messages ?? [];
    return {
      token,
      data,
      offline: (!online || query.isError) && Boolean(data),
      failed: query.isError && !data,
      refresh: () => void refetch(),
      me,
      setMe: (guest) => {
        writeLocal(
          KEYS.me,
          guest
            ? JSON.stringify({ id: guest.id, known: guest.known_name, official: guest.official_name })
            : null,
        );
        // Tells the organiser who has opened the app. A failure here never blocks the guest.
        if (guest && token) {
          sendPick({ data: { token, name: guest.known_name, family: guest.family } }).catch(() => undefined);
        }
      },
      unreadTransport: messages.filter((m) => m.created_at > (seen ?? "")).length,
      markTransportSeen: () => {
        const newest = messages[0]?.created_at;
        if (newest && newest !== seen) writeLocal(KEYS.transportSeen, newest);
      },
      forgetDevice: () => {
        writeLocal(KEYS.token, null);
        writeLocal(KEYS.bundle, null);
        writeLocal(KEYS.me, null);
      },
    };
  }, [token, data, query.isError, online, refetch, meRaw, seen, sendPick]);

  return <GuestContext.Provider value={value}>{children}</GuestContext.Provider>;
}

export function useGuest(): GuestState {
  const state = useContext(GuestContext);
  if (!state) throw new Error("useGuest must be used inside GuestProvider");
  return state;
}
