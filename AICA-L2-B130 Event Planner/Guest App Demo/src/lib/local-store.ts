import { useSyncExternalStore } from "react";

/** Keys this app keeps on the device. */
export const KEYS = {
  token: "sk_token",
  bundle: "sk_bundle",
  me: "sk_me",
  transportSeen: "sk_transport_seen",
  theme: "sk_theme",
  installHidden: "sk_install_hidden",
  bannerClosed: "sk_banner_closed",
  pushHidden: "sk_push_hidden",
};

const listeners = new Set<() => void>();

export function readLocal(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

export function writeLocal(key: string, value: string | null): void {
  try {
    if (value === null) window.localStorage.removeItem(key);
    else window.localStorage.setItem(key, value);
  } catch {
    // Storage can be full or blocked; the app still works for this visit.
  }
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  window.addEventListener("storage", listener);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", listener);
  };
}

/** A value saved on the device. null on the server and until the page has loaded. */
export function useLocal(key: string): string | null {
  return useSyncExternalStore(
    subscribe,
    () => readLocal(key),
    () => null,
  );
}
