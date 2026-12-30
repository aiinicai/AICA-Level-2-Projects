import { VAPID_PUBLIC_KEY } from "./push-config";

/** What this device can do about alerts right now. */
export type PushStatus = "unsupported" | "needs-install" | "blocked" | "off" | "on";

function keyBytes(base64Url: string): Uint8Array<ArrayBuffer> {
  const padded = base64Url.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(base64Url.length / 4) * 4, "=");
  const raw = atob(padded);
  const bytes = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i += 1) bytes[i] = raw.charCodeAt(i);
  return bytes;
}

function onAppleDevice(): boolean {
  return /iPhone|iPad|iPod/.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
}

function installedOnHomeScreen(): boolean {
  const nav = navigator as Navigator & { standalone?: boolean };
  return window.matchMedia("(display-mode: standalone)").matches || nav.standalone === true;
}

async function registration(): Promise<ServiceWorkerRegistration> {
  await navigator.serviceWorker.register("/sw.js");
  return navigator.serviceWorker.ready;
}

export async function readPushStatus(): Promise<PushStatus> {
  // iPhones and iPads only allow alerts for an app that was added to the home screen.
  if (onAppleDevice() && !installedOnHomeScreen()) return "needs-install";
  if (!("serviceWorker" in navigator) || !("PushManager" in window) || !("Notification" in window)) return "unsupported";
  if (Notification.permission === "denied") return "blocked";
  const existing = await navigator.serviceWorker.getRegistration("/sw.js");
  const subscription = existing ? await existing.pushManager.getSubscription() : null;
  return subscription && Notification.permission === "granted" ? "on" : "off";
}

/** Asks permission and subscribes this device. Returns the details the server needs, or null if the guest said no. */
export async function subscribeToPush(): Promise<PushSubscriptionJSON | null> {
  const permission = await Notification.requestPermission();
  if (permission !== "granted") return null;
  const reg = await registration();
  const subscription =
    (await reg.pushManager.getSubscription()) ??
    (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(VAPID_PUBLIC_KEY) }));
  return subscription.toJSON();
}

/** Turns alerts off on this device and returns the address that was removed, if there was one. */
export async function unsubscribeFromPush(): Promise<string | null> {
  const existing = await navigator.serviceWorker.getRegistration("/sw.js");
  const subscription = existing ? await existing.pushManager.getSubscription() : null;
  if (!subscription) return null;
  const endpoint = subscription.endpoint;
  await subscription.unsubscribe();
  return endpoint;
}