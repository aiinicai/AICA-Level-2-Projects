/** "Good morning" before noon, "Good afternoon" until 5 pm, then "Good evening" — in India time. */
export function greeting(now: Date, timeZone = "Asia/Kolkata"): string {
  const hour = Number(new Intl.DateTimeFormat("en-GB", { hour: "numeric", hourCycle: "h23", timeZone }).format(now));
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}
