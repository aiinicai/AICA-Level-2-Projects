"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

export function UploadForm() {
  const router = useRouter();
  const [status, setStatus] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const fileInput = form.elements.namedItem("file") as HTMLInputElement;
    if (!fileInput.files?.length) return;

    setBusy(true);
    setStatus("Uploading…");

    const formData = new FormData();
    formData.append("file", fileInput.files[0]);

    try {
      const res = await fetch("/api/documents/upload", { method: "POST", body: formData });
      const data = await res.json();
      if (!res.ok) {
        setStatus(data.error ?? "Upload failed.");
      } else {
        setStatus(
          data.ai
            ? `Uploaded — AI classified as "${data.ai.documentType}" (${Math.round(data.ai.confidence * 100)}% confidence).`
            : "Uploaded — AI classification unavailable (configure ANTHROPIC_API_KEY, or this file type isn't text-readable yet)."
        );
        form.reset();
        router.refresh();
      }
    } catch {
      setStatus("Upload failed — check your connection and try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="flex items-center gap-3 rounded-lg border border-dashed border-(--color-border) bg-(--color-surface) p-4">
      <input
        type="file"
        name="file"
        required
        className="flex-1 text-sm text-(--color-text-muted) file:mr-3 file:rounded-md file:border-0 file:bg-navy-900 file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-white"
      />
      <button
        type="submit"
        disabled={busy}
        className="rounded-md bg-gold-500 px-4 py-1.5 text-sm font-semibold text-navy-950 hover:bg-gold-400 disabled:opacity-60"
      >
        {busy ? "Uploading…" : "Upload"}
      </button>
      {status && <p className="text-xs text-(--color-text-soft)">{status}</p>}
    </form>
  );
}
