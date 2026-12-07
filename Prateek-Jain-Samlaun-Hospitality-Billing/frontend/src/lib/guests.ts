import { api } from "./api";

export type GuestRow = {
  "Guest ID": string;
  "Guest Name": string;
  Mobile?: string;
  "Room No"?: string;
  Status?: string;
  due?: string;
  advance?: string;
  Remarks?: string;
};

export function digitsOnly(phone: string) {
  let d = (phone || "").replace(/\D/g, "");
  if (d.length > 10 && d.startsWith("91")) d = d.slice(-10);
  else if (d.length > 10) d = d.slice(-10);
  return d;
}

/** Lookup guest by phone; returns null if unknown. */
export async function lookupGuestByPhone(phone: string): Promise<GuestRow | null> {
  const mobile = digitsOnly(phone);
  if (mobile.length < 8) return null;
  try {
    return await api<GuestRow | null>(`/guests/lookup?mobile=${encodeURIComponent(mobile)}`);
  } catch {
    return null;
  }
}

/** Auto-save guest whenever name/phone entered anywhere in the app. */
export async function ensureGuest(name: string, phone: string): Promise<GuestRow | null> {
  const guest_name = (name || "").trim();
  const mobile = digitsOnly(phone);
  if (!guest_name && !mobile) return null;
  return api<GuestRow>("/guests/upsert", {
    body: { guest_name, mobile, status: "Walk-in" },
  });
}
