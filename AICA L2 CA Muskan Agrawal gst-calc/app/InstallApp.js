"use client";

import { useEffect, useState } from "react";

// Turns on offline support and shows an "Install app" button when the browser allows it.
export default function InstallApp() {
  const [prompt, setPrompt] = useState(null);

  useEffect(() => {
    const onPrompt = (event) => {
      event.preventDefault();
      setPrompt(event);
    };
    const onInstalled = () => setPrompt(null);
    window.addEventListener("beforeinstallprompt", onPrompt);
    window.addEventListener("appinstalled", onInstalled);

    // Only in the real build: caching during "npm run dev" would be confusing.
    if (process.env.NODE_ENV === "production" && "serviceWorker" in navigator) {
      saveForOffline().catch(() => {});
    }

    return () => {
      window.removeEventListener("beforeinstallprompt", onPrompt);
      window.removeEventListener("appinstalled", onInstalled);
    };
  }, []);

  async function install() {
    prompt.prompt();
    await prompt.userChoice;
    setPrompt(null);
  }

  if (!prompt) return null;
  return (
    <button type="button" className="install" onClick={install}>
      ⬇ Install app
    </button>
  );
}

async function saveForOffline() {
  await navigator.serviceWorker.register("/sw.js");
  await navigator.serviceWorker.ready;

  // Load the PDF tools now, so "Download PDF" also works offline.
  await Promise.all([import("html-to-image"), import("jspdf")]);

  // Save everything this first visit has already loaded.
  const loaded = performance
    .getEntriesByType("resource")
    .map((entry) => entry.name)
    .filter((url) => url.startsWith(location.origin));
  const cache = await caches.open("bahi-v1");
  await cache.addAll([...new Set(["/", "/manifest.webmanifest", "/icon-192.png", ...loaded])]);
}
