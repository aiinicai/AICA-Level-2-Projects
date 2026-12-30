const KEY = "sk_mode";

export type AppMode = "organiser" | "guest";

/** Which view this phone opens in. An organiser who signed in keeps the organiser view until they switch. */
export function getMode(): AppMode {
  try {
    return localStorage.getItem(KEY) === "organiser" ? "organiser" : "guest";
  } catch {
    return "guest";
  }
}

export function setMode(mode: AppMode): void {
  try {
    localStorage.setItem(KEY, mode);
  } catch {
    // Storage blocked: the phone simply opens in guest view next time.
  }
}