let locale = "en-IN"
let currency = "INR"

export function setFormat(l: string, c: string) {
  locale = l || "en-IN"
  currency = c || "INR"
}

export function money(v: number | string | null | undefined, cur = currency, digits = 2) {
  if (v === null || v === undefined || v === "") return "—"
  const n = typeof v === "string" ? Number(v) : v
  try {
    return new Intl.NumberFormat(locale, { style: "currency", currency: cur, maximumFractionDigits: digits, minimumFractionDigits: digits }).format(n)
  } catch {
    return `${cur} ${n.toFixed(digits)}`
  }
}

export function compact(v: number, cur = currency) {
  try {
    return new Intl.NumberFormat(locale, { style: "currency", currency: cur, notation: "compact", maximumFractionDigits: 1 }).format(v)
  } catch {
    return `${cur} ${Math.round(v)}`
  }
}

export function date(v: string | null | undefined, withTime = false) {
  if (!v) return "—"
  const d = new Date(v.length === 10 ? `${v}T00:00:00` : v)
  if (Number.isNaN(d.getTime())) return v
  return new Intl.DateTimeFormat(locale, withTime ? { dateStyle: "medium", timeStyle: "short" } : { dateStyle: "medium" }).format(d)
}

export function relative(v: string | null | undefined) {
  if (!v) return ""
  const diff = (Date.now() - new Date(v).getTime()) / 1000
  const rtf = new Intl.RelativeTimeFormat(locale.split("-")[0], { numeric: "auto" })
  const steps: [number, Intl.RelativeTimeFormatUnit][] = [[60, "second"], [3600, "minute"], [86400, "hour"], [604800, "day"], [2629800, "week"], [31557600, "month"], [Infinity, "year"]]
  let prev = 1
  for (const [limit, unit] of steps) {
    if (Math.abs(diff) < limit) return rtf.format(-Math.round(diff / prev), unit)
    prev = limit
  }
  return ""
}

export const today = () => new Date().toISOString().slice(0, 10)

export const baseCurrency = () => currency
