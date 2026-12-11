import { useState } from "react";
import { Check, Copy } from "lucide-react";
import { QRCodeSVG } from "qrcode.react";
import { toast } from "sonner";
import { siteConfig, upiLink } from "@/lib/site-config";

export function UpiPayment({ amount, note }: { amount: 500 | 1000 | 499; note: "Doubt Session" | "MCQ Course Unlock" }) {
  const [copied, setCopied] = useState(false);
  const link = upiLink(amount, note);

  async function copyUpi() {
    await navigator.clipboard.writeText(siteConfig.upiId);
    setCopied(true);
    toast.success("UPI ID copied");
    window.setTimeout(() => setCopied(false), 1800);
  }

  return (
    <div className="rounded-2xl border border-primary/15 bg-sky/45 p-5 text-center">
      <p className="text-sm font-semibold text-muted-foreground">Scan to pay exactly</p>
      <p className="mt-1 font-display text-3xl font-bold text-primary">₹{amount.toLocaleString("en-IN")}</p>
      <div className="mx-auto mt-4 w-fit rounded-2xl bg-background p-3 shadow-sm">
        <QRCodeSVG value={link} size={196} level="M" marginSize={1} />
      </div>
      <button type="button" onClick={copyUpi} className="mx-auto mt-4 flex min-h-11 items-center gap-2 rounded-lg px-3 text-sm font-semibold text-primary hover:bg-background/70">
        {copied ? <Check /> : <Copy />} {siteConfig.upiId}
      </button>
      <p className="mt-3 text-xs leading-relaxed text-muted-foreground">After paying, submit the form on this page. Your request is confirmed by the admin.</p>
    </div>
  );
}
