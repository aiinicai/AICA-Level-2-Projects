import { Download, Share, Smartphone, X } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { KEYS, readLocal, writeLocal } from "@/lib/local-store";

type Device = "iphone" | "ipad" | "android" | "android-tablet";
type Browser = "safari" | "chrome" | "samsung" | "firefox" | "other";

const DEVICES: { id: Device; label: string }[] = [
  { id: "iphone", label: "iPhone" },
  { id: "ipad", label: "iPad" },
  { id: "android", label: "Android phone" },
  { id: "android-tablet", label: "Android tablet" },
];

const BROWSERS: Record<"ios" | "android", { id: Browser; label: string }[]> = {
  ios: [
    { id: "safari", label: "Safari" },
    { id: "chrome", label: "Chrome" },
  ],
  android: [
    { id: "chrome", label: "Chrome" },
    { id: "samsung", label: "Samsung Internet" },
    { id: "firefox", label: "Firefox" },
  ],
};

type Detected = { device: Device; browser: Browser; inApp: boolean; mobile: boolean; installed: boolean };

/** Works out the device and browser from the browser itself. Runs only in the browser, never on the server. */
function detect(): Detected {
  const ua = navigator.userAgent;
  const iPadOs = /Macintosh/.test(ua) && navigator.maxTouchPoints > 1;
  const nav = navigator as Navigator & { standalone?: boolean };
  const installed = window.matchMedia("(display-mode: standalone)").matches || nav.standalone === true;
  const ios = /iPhone|iPod|iPad/.test(ua) || iPadOs;
  const android = /Android/.test(ua);
  const device: Device = ios
    ? /iPad/.test(ua) || iPadOs
      ? "ipad"
      : "iphone"
    : android && !/Mobile/.test(ua)
      ? "android-tablet"
      : "android";
  // Browsers built into WhatsApp, Facebook, Instagram and similar cannot add to the home screen.
  const inApp = ios
    ? !/Safari\//.test(ua) || /FBAN|FBAV|Instagram|WhatsApp|Line\/|GSA\//.test(ua)
    : /FBAN|FBAV|Instagram|WhatsApp|Line\/|MicroMessenger|; wv\)/.test(ua);
  let browser: Browser = "other";
  if (/SamsungBrowser/.test(ua)) browser = "samsung";
  else if (/Firefox|FxiOS/.test(ua)) browser = "firefox";
  else if (/CriOS/.test(ua) || (/Chrome\//.test(ua) && !/Edg|OPR/.test(ua))) browser = "chrome";
  else if (ios && /Safari\//.test(ua)) browser = "safari";
  return { device, browser, inApp, mobile: ios || android, installed };
}

type BeforeInstallPromptEvent = Event & { prompt: () => Promise<void> };

function isInstallPrompt(e: Event): e is BeforeInstallPromptEvent {
  return "prompt" in e && typeof e.prompt === "function";
}

const pill = (active: boolean) =>
  `min-h-11 rounded-full border px-4 text-base font-semibold ${
    active ? "border-primary bg-primary text-primary-foreground" : "border-border bg-card text-foreground"
  }`;

function Steps({ children }: { children: ReactNode[] }) {
  return (
    <ol className="space-y-3">
      {children.map((step, i) => (
        <li key={i} className="flex items-start gap-3 text-lg">
          <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-primary font-semibold text-primary-foreground">
            {i + 1}
          </span>
          <span className="min-w-0 pt-0.5">{step}</span>
        </li>
      ))}
    </ol>
  );
}

const b = (text: string) => <strong className="font-semibold">{text}</strong>;

function stepsFor(device: Device, browser: Browser): { steps: ReactNode[]; note?: string } {
  const ios = device === "iphone" || device === "ipad";
  if (ios && browser === "safari") {
    return {
      steps: [
        device === "ipad" ? (
          <>Tap the {b("Share")} button at the top right: a square with an arrow pointing up.</>
        ) : (
          <>
            Tap the {b("Share")} button: a square with an arrow pointing up. It is at the bottom of the screen. On some
            iPhones it is inside the {b("⋯")} button instead.
          </>
        ),
        <>Scroll down and tap {b("Add to Home Screen")}.</>,
        <>Tap {b("Add")} at the top right.</>,
        <>The Sean &amp; Karen icon is now on your home screen. Open the app from there.</>,
      ],
      note: "The first time you open it from the home screen, it asks for the wedding code once more.",
    };
  }
  if (ios) {
    return {
      steps: [
        <>Tap the {b("Share")} button next to the web address: a square with an arrow pointing up.</>,
        <>Scroll down and tap {b("Add to Home Screen")}.</>,
        <>Tap {b("Add")}.</>,
      ],
      note: "Cannot see Add to Home Screen? Open this page in Safari instead and use the Safari steps. The first time you open it from the home screen, it asks for the wedding code once more.",
    };
  }
  if (browser === "samsung") {
    return {
      steps: [
        <>Tap the menu button: three lines at the bottom right of the screen.</>,
        <>Tap {b("Add page to")}, then {b("Home screen")}.</>,
        <>Tap {b("Add")}.</>,
        <>The icon is now on your home screen.</>,
      ],
    };
  }
  if (browser === "firefox") {
    return {
      steps: [
        <>Tap the menu: three dots at the top right.</>,
        <>
          Tap {b("Install")} (some versions say {b("Add to Home screen")}).
        </>,
        <>Tap {b("Add")}.</>,
      ],
    };
  }
  if (browser === "chrome") {
    return {
      steps: [
        <>Tap the menu: three dots at the top right of the screen.</>,
        <>
          Tap {b("Install app")} (some phones say {b("Add to Home screen")}).
        </>,
        <>Tap {b("Install")} or {b("Add")}.</>,
        <>The icon is now on your home screen. On some phones you are asked to place it first.</>,
      ],
    };
  }
  return {
    steps: [
      <>Open your browser&apos;s menu. It is usually three dots or three lines.</>,
      <>
        Look for {b("Install app")}, {b("Add to Home screen")} or {b("Add page to")}, and tap it.
      </>,
      <>Confirm when asked.</>,
    ],
    note: "If you cannot find it, open this page in Chrome and use the Chrome steps.",
  };
}

/**
 * Step-by-step instructions for putting the app on the home screen, matched to the guest's device and browser.
 * Guests can change the choice if we guess wrong. `compact` is the dismissible card on the home page.
 */
export function InstallGuide({ compact = false }: { compact?: boolean }) {
  const [info, setInfo] = useState<Detected | null>(null);
  const [device, setDevice] = useState<Device>("android");
  const [browser, setBrowser] = useState<Browser>("chrome");
  const [open, setOpen] = useState(!compact);
  const [hidden, setHidden] = useState(true);
  const [prompt, setPrompt] = useState<BeforeInstallPromptEvent | null>(null);

  useEffect(() => {
    const found = detect();
    setInfo(found);
    setDevice(found.device);
    setBrowser(found.browser === "other" ? (found.device === "iphone" || found.device === "ipad" ? "safari" : "chrome") : found.browser);
    setHidden(readLocal(KEYS.installHidden) === "1");
    const onPrompt = (e: Event) => {
      e.preventDefault();
      if (isInstallPrompt(e)) setPrompt(e);
    };
    window.addEventListener("beforeinstallprompt", onPrompt);
    return () => window.removeEventListener("beforeinstallprompt", onPrompt);
  }, []);

  if (!info) return null;
  // The home card only shows on phones and tablets, and only until the app is installed or the guest hides it.
  if (compact && (info.installed || !info.mobile || hidden)) return null;

  const ios = device === "iphone" || device === "ipad";
  const choices = BROWSERS[ios ? "ios" : "android"];
  const shown = choices.some((c) => c.id === browser) ? browser : (choices[0]?.id ?? "chrome");
  const { steps, note } = stepsFor(device, shown);

  return (
    <section className="panel p-5" aria-labelledby="install-heading">
      <div className="flex items-start gap-3">
        <span className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-soft text-primary">
          <Smartphone className="h-6 w-6" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <h2 id="install-heading" className="text-2xl font-semibold">
            Keep this on your home screen
          </h2>
          <p className="text-muted-foreground">One tap to open it, like any other app. No download from a store.</p>
        </div>
        {compact ? (
          <button
            type="button"
            className="grid h-11 w-11 shrink-0 place-items-center rounded-full text-muted-foreground hover:bg-soft"
            aria-label="Hide this for now"
            onClick={() => {
              writeLocal(KEYS.installHidden, "1");
              setHidden(true);
            }}
          >
            <X className="h-5 w-5" aria-hidden />
          </button>
        ) : null}
      </div>

      {!open ? (
        <Button className="mt-4" onClick={() => setOpen(true)}>
          Show me how
        </Button>
      ) : (
        <div className="mt-4 space-y-4">
          {info.inApp ? (
            <p role="note" className="rounded-xl border border-gold/60 bg-soft p-3 text-lg">
              You opened this from inside another app, such as WhatsApp or Instagram. Those cannot add it to your home
              screen. Tap the {b("⋮")} or {b("Share")} button and choose {b("Open in browser")}, or {b("Open in Chrome")}
              {" "}(on an iPhone, {b("Open in Safari")}). Then come back to these steps.
            </p>
          ) : null}

          {prompt && !ios ? (
            <Button
              size="lg"
              onClick={() => {
                void prompt.prompt();
                setPrompt(null);
              }}
            >
              <Download aria-hidden />
              Add to my home screen
            </Button>
          ) : null}

          <div>
            <p className="mb-2 text-sm font-semibold uppercase tracking-wider text-gold-ink">My device</p>
            <div className="flex flex-wrap gap-2" role="group" aria-label="My device">
              {DEVICES.map((d) => (
                <button
                  key={d.id}
                  type="button"
                  className={pill(device === d.id)}
                  aria-pressed={device === d.id}
                  onClick={() => setDevice(d.id)}
                >
                  {d.label}
                </button>
              ))}
            </div>
          </div>
          <div>
            <p className="mb-2 text-sm font-semibold uppercase tracking-wider text-gold-ink">My browser</p>
            <div className="flex flex-wrap gap-2" role="group" aria-label="My browser">
              {choices.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  className={pill(shown === c.id)}
                  aria-pressed={shown === c.id}
                  onClick={() => setBrowser(c.id)}
                >
                  {c.label}
                </button>
              ))}
            </div>
          </div>

          <Steps>{steps}</Steps>
          {note ? <p className="text-muted-foreground">{note}</p> : null}
          {ios ? (
            <p className="flex items-center gap-2 text-sm text-muted-foreground">
              <Share className="h-4 w-4 shrink-0" aria-hidden />
              Not sure which browser you use? On an iPhone or iPad it is almost always Safari.
            </p>
          ) : null}
        </div>
      )}
    </section>
  );
}
