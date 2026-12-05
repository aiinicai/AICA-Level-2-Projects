/** Same rule as the server (API_CONTRACT "Import feeds"): lower-case, every run of
 * non-alphanumerics -> '_', trimmed of '_'. "Business Partner" -> business_partner */
export function normaliseKey(k: string): string {
  return String(k)
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '');
}
