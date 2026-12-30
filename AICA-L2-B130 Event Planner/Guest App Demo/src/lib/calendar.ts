import type { WeddingEvent } from "./wedding";

function pad(n: number): string {
  return String(n).padStart(2, "0");
}

function utcStamp(date: Date): string {
  return `${date.getUTCFullYear()}${pad(date.getUTCMonth() + 1)}${pad(date.getUTCDate())}T${pad(date.getUTCHours())}${pad(date.getUTCMinutes())}${pad(date.getUTCSeconds())}Z`;
}

function escapeText(text: string): string {
  return text
    .replace(/\\/g, "\\\\")
    .replace(/;/g, "\\;")
    .replace(/,/g, "\\,")
    .replace(/\r?\n/g, "\\n");
}

/** India has no daylight saving: local time is always UTC+5:30. */
function indiaToUtc(day: string, time: string): Date | null {
  const d = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day);
  const t = /^(\d{1,2}):(\d{2})/.exec(time);
  if (!d || !t) return null;
  const ms = Date.UTC(Number(d[1]), Number(d[2]) - 1, Number(d[3]), Number(t[1]), Number(t[2]));
  return new Date(ms - 330 * 60_000);
}

/** One calendar file with every event. Events without an end time last one hour. */
export function buildIcs(events: ReadonlyArray<WeddingEvent>, stamp: Date): string {
  const lines = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//Sean and Karen Wedding//Guest app//EN",
    "CALSCALE:GREGORIAN",
    "METHOD:PUBLISH",
    "X-WR-CALNAME:Sean & Karen Wedding",
  ];
  for (const event of events) {
    const start = indiaToUtc(event.day, event.start_time);
    lines.push("BEGIN:VEVENT", `UID:${event.id}@sean-karen-wedding`, `DTSTAMP:${utcStamp(stamp)}`);
    if (start) {
      const end =
        indiaToUtc(event.day, event.end_time) ?? new Date(start.getTime() + 60 * 60_000);
      lines.push(`DTSTART:${utcStamp(start)}`, `DTEND:${utcStamp(end)}`);
    } else {
      const compact = event.day.replace(/-/g, "");
      const next = new Date(`${event.day}T00:00:00Z`);
      next.setUTCDate(next.getUTCDate() + 1);
      lines.push(
        `DTSTART;VALUE=DATE:${compact}`,
        `DTEND;VALUE=DATE:${next.toISOString().slice(0, 10).replace(/-/g, "")}`,
      );
    }
    lines.push(`SUMMARY:${escapeText(event.title)}`);
    if (event.place) lines.push(`LOCATION:${escapeText(event.place)}`);
    const description = [event.notes, event.map_url].filter(Boolean).join("\n");
    if (description) lines.push(`DESCRIPTION:${escapeText(description)}`);
    lines.push("END:VEVENT");
  }
  lines.push("END:VCALENDAR");
  return `${lines.join("\r\n")}\r\n`;
}

function csvCell(value: string): string {
  const phoneLike = /^[+-]?[\d ()-]+$/.test(value);
  const safe = /^[=+\-@]/.test(value) && !phoneLike ? `'${value}` : value;
  return `"${safe.replace(/"/g, '""')}"`;
}

/** Comma-separated text. Cells are quoted; a leading = + - @ is neutralised for spreadsheets, except in phone numbers. */
export function toCsv(rows: ReadonlyArray<ReadonlyArray<string>>): string {
  return `${rows.map((row) => row.map(csvCell).join(",")).join("\r\n")}\r\n`;
}

export function downloadText(text: string, filename: string, type: string): void {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30_000);
}
