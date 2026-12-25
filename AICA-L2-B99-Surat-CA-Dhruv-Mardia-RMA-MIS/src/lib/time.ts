/** Hours (decimal) -> "h:mm", e.g. 1.5 -> "1:30", 0.25 -> "0:15". */
export function hm(hours: number | null | undefined) {
  const m = Math.round((hours ?? 0) * 60);
  return `${Math.floor(m / 60)}:${String(m % 60).padStart(2, "0")}`;
}
/** Standard × factor, rounded to nearest 5 minutes, back in hours. */
export function scaled(hours: number, factor: number) {
  return Math.round((hours * factor * 60) / 5) * 5 / 60;
}
/** Hours + minutes inputs -> hours stored with 4 decimals. */
export function toHours(h: number, m: number) {
  return Math.round(((h || 0) + (m || 0) / 60) * 10000) / 10000;
}
export function split(hours: number) {
  const m = Math.round(hours * 60);
  return { h: Math.floor(m / 60), m: m % 60 };
}
