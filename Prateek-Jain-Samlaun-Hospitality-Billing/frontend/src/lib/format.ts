/** Indian currency: ₹1,23,456.00 */
export function formatInr(value: string | number | null | undefined): string {
  const n = Number(String(value ?? "0").replace(/,/g, ""));
  if (Number.isNaN(n)) return "₹0.00";
  const neg = n < 0;
  const abs = Math.abs(n);
  const [whole, frac = "00"] = abs.toFixed(2).split(".");
  let grouped: string;
  if (whole.length <= 3) {
    grouped = whole;
  } else {
    const last3 = whole.slice(-3);
    let rest = whole.slice(0, -3);
    const parts: string[] = [];
    while (rest.length > 0) {
      parts.unshift(rest.slice(-2));
      rest = rest.slice(0, -2);
    }
    grouped = parts.join(",") + "," + last3;
  }
  return `${neg ? "-" : ""}₹${grouped}.${frac}`;
}

export function todayIso(): string {
  const d = new Date(
    new Date().toLocaleString("en-US", { timeZone: "Asia/Kolkata" })
  );
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export function isoToDisplay(iso: string): string {
  if (!iso) return "";
  const [y, m, d] = iso.split("-");
  if (!y || !m || !d) return iso;
  return `${d}-${m}-${y}`;
}

export function displayToIso(display: string): string {
  if (!display) return "";
  if (display.includes("-") && display.split("-")[0].length === 4) return display;
  const [d, m, y] = display.split(/[/-]/);
  if (!y) return display;
  return `${y}-${m}-${d}`;
}
