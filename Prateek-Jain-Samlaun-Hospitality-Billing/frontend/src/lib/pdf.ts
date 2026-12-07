import { getToken } from "./api";
import { toast } from "@/components/ui";

function withThermal(path: string) {
  if (/[?&]thermal=/.test(path)) return path;
  return path + (path.includes("?") ? "&" : "?") + "thermal=true";
}

/** True only inside the Samlaun Android WebView (not PC localhost). */
function isAndroidApp() {
  try {
    if (typeof window.SamlaunAndroid?.isAndroidApp === "function") {
      return !!window.SamlaunAndroid.isAndroidApp();
    }
    return typeof window.SamlaunAndroid?.shareWhatsApp === "function";
  } catch {
    return false;
  }
}

/**
 * Open print view immediately (no wait-for-fetch).
 * On Android WebView, navigate same window to the thermal page.
 */
export async function openPdf(path: string) {
  const token = getToken() || "";
  const apiPath = withThermal(path);
  const qs = apiPath.includes("?") ? "&" : "?";
  const url = `/api${apiPath}${qs}access_token=${encodeURIComponent(token)}`;

  if (isAndroidApp()) {
    toast("Opening thermal print…");
    sessionStorage.setItem("samlaun_print_return", "/");
    window.location.assign(url);
    return;
  }

  const w = window.open(url, "_blank", "noopener,noreferrer");
  if (!w) {
    toast("Allow pop-ups for this site to open the print page", "err");
    return;
  }
  try {
    w.focus();
  } catch {
    /* ignore */
  }
  toast("Print page opened");
}

export async function downloadPdf(path: string, filename: string) {
  toast("Preparing PDF…");
  const res = await fetch(`/api${withThermal(path)}`, {
    headers: { Authorization: `Bearer ${getToken()}` },
  });
  if (!res.ok) throw new Error(await res.text());
  const blob = await res.blob();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
  toast("PDF downloaded");
}
