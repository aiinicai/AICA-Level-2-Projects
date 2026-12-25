const TZ = "Asia/Kolkata";
const MON = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];

export function inr(n: number | null | undefined) {
  return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(Math.round(n ?? 0));
}
export function num(n: number, digits = 0) {
  return new Intl.NumberFormat("en-IN", { maximumFractionDigits: digits }).format(n);
}
/** YYYY-MM-DD of an instant in IST */
export function isoDateIST(d: Date | string = new Date()) {
  return new Intl.DateTimeFormat("en-CA", { timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date(d));
}
export const todayIST = () => isoDateIST();
/** DD-MMM-YYYY for a plain date string or an instant */
export function fmtDate(v: string | Date | null | undefined) {
  if (!v) return "—";
  const s = typeof v === "string" && /^\d{4}-\d{2}-\d{2}$/.test(v) ? v : isoDateIST(v);
  const [y, m, d] = s.split("-");
  return `${d}-${MON[Number(m) - 1]}-${y}`;
}
export function fmtShort(s: string) {
  const [, m, d] = s.split("-");
  return `${d}-${MON[Number(m) - 1]}`;
}
export function fmtTime(v: string | Date | null | undefined) {
  if (!v) return "—";
  return new Intl.DateTimeFormat("en-IN", { timeZone: TZ, hour: "2-digit", minute: "2-digit", hour12: true }).format(new Date(v));
}
export function fmtDateTime(v: string | null | undefined) {
  return v ? `${fmtDate(v)}, ${fmtTime(v)}` : "—";
}
export function addDays(iso: string, n: number) {
  const d = new Date(iso + "T00:00:00Z");
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}
export function dow(iso: string) {
  return new Date(iso + "T00:00:00Z").getUTCDay();
}
/** Monday of the week containing iso */
export function weekStart(iso: string) {
  const w = dow(iso);
  return addDays(iso, w === 0 ? -6 : 1 - w);
}
export function weekdayName(iso: string) {
  return ["Sun","Mon","Tue","Wed","Thu","Fri","Sat"][dow(iso)];
}
export function hms(totalSec: number) {
  const s = Math.max(0, Math.floor(totalSec));
  const pad = (x: number) => String(x).padStart(2, "0");
  return `${pad(Math.floor(s / 3600))}:${pad(Math.floor((s % 3600) / 60))}:${pad(s % 60)}`;
}
export function hours(mins: number | null | undefined, digits = 1) {
  return `${num((mins ?? 0) / 60, digits)}h`;
}
/** IST wall-clock date + time -> ISO instant */
export function istToInstant(date: string, time: string) {
  return new Date(`${date}T${time}:00+05:30`).toISOString();
}
export function greeting() {
  const h = Number(new Intl.DateTimeFormat("en-GB", { timeZone: TZ, hour: "2-digit", hour12: false }).format(new Date()));
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}
