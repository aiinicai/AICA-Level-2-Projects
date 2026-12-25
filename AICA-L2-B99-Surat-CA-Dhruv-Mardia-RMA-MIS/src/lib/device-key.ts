/** SHA-256 hex of a device API key; the same in the browser and in the server runtime. */
export async function sha256Hex(s: string) {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
export function newDeviceKey() {
  const b = new Uint8Array(24);
  crypto.getRandomValues(b);
  return "rma_" + [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
}
