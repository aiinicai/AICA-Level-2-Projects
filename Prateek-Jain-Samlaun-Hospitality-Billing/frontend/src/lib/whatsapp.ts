import { api, getToken } from "./api";
import { toast } from "@/components/ui";

type WaPayload = {
  invoice_no: string;
  mobile?: string;
  text: string;
  public_url?: string;
  pdf_url?: string;
  share_mode?: string;
};

declare global {
  interface Window {
    SamlaunAndroid?: {
      shareWhatsApp: (text: string, phone: string) => void;
      shareInvoiceWhatsApp?: (invoiceNo: string) => void;
      shareWhatsAppPdf?: (base64: string, filename: string, phone: string) => void;
      isAndroidApp?: () => boolean;
    };
  }
}

function isAndroidWebView() {
  return (
    (typeof window.SamlaunAndroid?.isAndroidApp === "function" &&
      window.SamlaunAndroid.isAndroidApp()) ||
    typeof window.SamlaunAndroid?.shareWhatsApp === "function"
  );
}

function safePdfName(invoiceNo: string) {
  return `${invoiceNo.replace(/[^\w.\-]+/g, "_")}.pdf`;
}

/** Digits only; 10-digit Indian → prepend 91. */
function normalizeWaPhone(raw: string): string {
  let d = (raw || "").replace(/\D/g, "");
  if (!d) return "";
  if (d.length === 11 && d.startsWith("0")) d = d.slice(1);
  if (d.length === 10) return "91" + d;
  return d;
}

function isUsableWaPhone(raw: string): boolean {
  return normalizeWaPhone(raw).length >= 10;
}

/**
 * Use invoice mobile when present — never prompt.
 * Prompt only when the bill has no usable number.
 */
function resolveWhatsAppNumber(existing?: string): string | null {
  const fromBill = normalizeWaPhone(existing || "");
  if (isUsableWaPhone(fromBill)) return fromBill;

  const entered = window.prompt(
    "WhatsApp number (10-digit Indian mobile, or with country code):",
    ""
  );
  if (entered === null) return null;
  const phone = normalizeWaPhone(entered);
  if (!isUsableWaPhone(phone)) {
    toast("Enter a valid WhatsApp number", "err");
    return null;
  }
  return phone;
}

function closeTab(tab: Window | null) {
  try {
    tab?.close();
  } catch {
    /* ignore */
  }
}

/** Navigate a pre-opened tab, or open a new one — never replace the app tab. */
function openWhatsAppInNewTab(phone: string, text: string, preOpened: Window | null) {
  const url = `https://wa.me/${phone}?text=${encodeURIComponent(text)}`;
  if (preOpened && !preOpened.closed) {
    try {
      preOpened.opener = null;
      preOpened.location.replace(url);
      preOpened.focus();
      return;
    } catch {
      closeTab(preOpened);
    }
  }
  const a = document.createElement("a");
  a.href = url;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

async function preparePdf(invoiceNo: string): Promise<Blob | null> {
  try {
    const token = getToken() || "";
    const res = await fetch(`/api/invoices/${encodeURIComponent(invoiceNo)}/pdf?thermal=true`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) return null;
    const type = res.headers.get("content-type") || "";
    if (!type.includes("application/pdf")) return null;
    return await res.blob();
  } catch {
    return null;
  }
}

async function blobToBase64(blob: Blob): Promise<string> {
  const buf = await blob.arrayBuffer();
  const bytes = new Uint8Array(buf);
  let binary = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}

/**
 * WhatsApp invoice share (web):
 * - Uses invoice mobile when present (no prompt)
 * - Opens WhatsApp in a new browser tab (app tab stays open)
 */
export async function shareInvoiceWhatsApp(invoiceNo: string) {
  // Open during the click gesture so the browser allows a new tab after await
  let waTab: Window | null = null;
  try {
    waTab = window.open("about:blank", "_blank");
  } catch {
    waTab = null;
  }

  toast("Opening WhatsApp…");

  let mobileFromBill = "";
  let caption = `Bill ${invoiceNo}\nPlease find your invoice PDF.`;
  let pdfUrl = "";

  // Prefer fast caption+link; don't block the UI on PDF generation
  const meta = await api<WaPayload>(`/invoices/${encodeURIComponent(invoiceNo)}/whatsapp`).catch(
    () => null
  );
  if (meta) {
    mobileFromBill = (meta.mobile || "").trim();
    if (meta.text?.trim()) caption = meta.text.trim();
    pdfUrl = (meta.pdf_url || "").trim();
  }

  const phone = resolveWhatsAppNumber(mobileFromBill);
  if (!phone) {
    closeTab(waTab);
    return;
  }

  if (isAndroidWebView()) {
    closeTab(waTab);
    // Native share with invoice no. is fastest; PDF attach is optional/fallback
    if (typeof window.SamlaunAndroid?.shareInvoiceWhatsApp === "function") {
      window.SamlaunAndroid.shareInvoiceWhatsApp(invoiceNo);
      toast("Opening WhatsApp");
      return;
    }
    if (typeof window.SamlaunAndroid?.shareWhatsAppPdf === "function") {
      const blob = await preparePdf(invoiceNo);
      if (blob) {
        const b64 = await blobToBase64(blob);
        window.SamlaunAndroid.shareWhatsAppPdf(b64, safePdfName(invoiceNo), phone);
        toast("Opening WhatsApp with invoice PDF");
        return;
      }
    }
  }

  openWhatsAppInNewTab(phone, caption, waTab);
  toast(
    pdfUrl
      ? "WhatsApp opened in a new tab — guest can tap the 1-hour PDF link"
      : "WhatsApp opened in a new tab"
  );
}

export async function shareInvoiceWhatsAppRaw(invoiceNo: string) {
  return shareInvoiceWhatsApp(invoiceNo);
}
