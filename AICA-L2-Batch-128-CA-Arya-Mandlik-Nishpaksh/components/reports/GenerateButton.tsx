"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Icon } from "@/components/icons";

/**
 * Builds the report from the card's filters and downloads it, then refreshes "Recent exports".
 * The file is fetched here (not by submitting the form) so that a refusal or an error is shown
 * on the card instead of leaving the page, and the button can say what is happening.
 */
export function GenerateButton({ slow }: { slow?: boolean }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = async (form: HTMLFormElement) => {
    if (!form.reportValidity()) return;
    setBusy(true);
    setError(null);
    try {
      const params = new URLSearchParams();
      new FormData(form).forEach((v, k) => { if (typeof v === "string" && v) params.set(k, v); });
      const res = await fetch(`${form.getAttribute("action")}?${params}`, { cache: "no-store" });
      if (!res.ok) throw new Error((await res.text()) || `The export failed (${res.status}).`);
      const name = /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") ?? "")?.[1] ?? "nishpaksh-export";
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement("a");
      a.href = url;
      a.download = name;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
      router.refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "The export failed.");
    } finally {
      setBusy(false);
    }
  };
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8, alignItems: "flex-start" }}>
      <button className="btn btn-primary btn-sm" type="submit" aria-busy={busy} disabled={busy} onClick={(e) => {
        e.preventDefault();
        const form = e.currentTarget.form;
        if (form) void run(form);
      }}>
        <Icon name="download" size={16} />{busy ? (slow ? "Preparing… this can take a minute" : "Preparing…") : "Generate"}
      </button>
      {error && <div className="err" role="alert"><Icon name="alert" size={18} /><div style={{ fontWeight: 600 }}>{error}</div></div>}
    </div>
  );
}
