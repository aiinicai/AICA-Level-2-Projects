/**
 * Certificates (R33, screens S09, S10): what a certificate is called, what its status means,
 * when it can be downloaded, and how answers print. The SHA-256 fingerprint itself is computed
 * and stored by the database when the declaration is submitted.
 */
import type { Chip } from "./engagements";

export type CertificateStatus =
  | "cleared" | "safeguards" | "conflict" | "clarification" | "recheck" | "disqualified"
  | "superseded" | "previous_year" | "cancelled" | "left_team";

export const CERT_CHIP: Record<CertificateStatus, Chip> = {
  cleared: { cls: "s-cleared", label: "Cleared", icon: "check-circle" },
  safeguards: { cls: "s-safeguards", label: "Cleared with safeguards", icon: "shield-check" },
  conflict: { cls: "s-conflict", label: "Conflict — review needed", icon: "alert" },
  clarification: { cls: "s-clarification", label: "Clarification requested", icon: "help" },
  recheck: { cls: "s-recheck", label: "Re-check required", icon: "refresh" },
  disqualified: { cls: "s-disqualified", label: "Disqualified", icon: "x-circle" },
  superseded: { cls: "s-neutral", label: "Superseded by a later declaration", icon: null },
  previous_year: { cls: "s-neutral", label: "Previous financial year", icon: null },
  cancelled: { cls: "s-neutral", label: "Request cancelled", icon: null },
  left_team: { cls: "s-neutral", label: "No longer on the team", icon: null },
};

/** "Status at the time": what the person declared when they submitted. */
export const THEN_CHIP: Record<"cleared" | "conflict", Chip> = {
  cleared: CERT_CHIP.cleared,
  conflict: { cls: "s-conflict", label: "Conflict declared", icon: "alert" },
};

/**
 * A certificate can be downloaded once the declaration is cleared (with or without safeguards).
 * Earlier certificates stay downloadable as evidence after they are superseded or the year ends,
 * provided nothing is still under review.
 */
export function canDownload(status: string): boolean {
  return ["cleared", "safeguards", "superseded", "previous_year", "left_team"].includes(status);
}

export const KIND_CERT_TITLE: Record<string, string> = {
  annual: "Annual declaration",
  new_joiner: "New joiner declaration",
  change: "Declaration update",
  engagement: "Engagement declaration",
  prospect: "Prospect declaration",
};

/** "Annual declaration FY 2026-27", "Engagement declaration · ENG-0142 Ather Energy Ltd". */
export function certificateTitle(c: { kind: string; fy: string; engagement_code?: string | null; client_name?: string | null }): string {
  const base = KIND_CERT_TITLE[c.kind] ?? "Declaration";
  if (c.kind === "engagement") return `${base} · ${[c.engagement_code, c.client_name].filter(Boolean).join(" ")}`;
  if (c.kind === "prospect") return `${base} · ${c.client_name ?? ""}`.trim();
  return `${base} ${c.fy}`;
}

/** The PDF heading. */
export function certificateHeading(kind: string): string {
  if (kind === "engagement") return "Engagement Independence Certificate";
  if (kind === "prospect") return "Prospect Independence Certificate";
  return "Annual Independence Certificate";
}

/** "d748b6d8…3c1d1b" */
export const shortHash = (h: string) => (h.length > 16 ? `${h.slice(0, 8)}…${h.slice(-6)}` : h);

/** How one answer prints on the certificate. */
export function formatAnswer(type: string, answer: unknown): string {
  if (answer === null || answer === undefined || answer === "") return "—";
  switch (type) {
    case "yes_no_na":
      return ({ yes: "Yes", no: "No", na: "Not applicable" } as Record<string, string>)[String(answer)] ?? String(answer);
    case "undertaking":
    case "affirmation":
      return answer === true || answer === "true" ? "Affirmed" : "Not affirmed";
    case "date": {
      const d = new Date(String(answer));
      return Number.isNaN(d.getTime()) ? String(answer)
        : new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }).format(d);
    }
    case "file_upload":
      return typeof answer === "object" && answer && "name" in answer ? `File: ${String((answer as { name: string }).name)}` : "File attached";
    default:
      return typeof answer === "object" ? JSON.stringify(answer) : String(answer);
  }
}

export interface CertAnswer { code: string; type: string; text: string; answer: unknown; comment: string | null }

/** Top-level questions numbered 1…n, each with its answered follow-ups as details (Section B). */
export function answerRows(answers: CertAnswer[]): { no: number; question: string; answer: string; details: string[] }[] {
  const top = answers.filter((a) => a.code.split(".").length === 2 && a.type !== "holdings_table");
  return top.map((a, i) => ({
    no: i + 1,
    question: a.text,
    answer: formatAnswer(a.type, a.answer),
    details: [
      ...answers.filter((c) => c.code.startsWith(a.code + ".") && c.answer !== null && c.answer !== undefined && c.answer !== "")
        .map((c) => `${c.text}: ${formatAnswer(c.type, c.answer)}`),
      ...(a.comment ? [a.comment] : []),
    ],
  }));
}

/** IST date and time, e.g. "8 May 2026, 18:12". */
export function fmtDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Asia/Kolkata" })
    .format(new Date(iso)).replace(" at ", ", ");
}
