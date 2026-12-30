/** Letters and digits only, lower case, so "De Souza" and "de-souza" compare equal. */
function squash(text: string): string {
  return text.toLowerCase().replace(/[^a-z0-9]/g, "");
}

/**
 * Finds the family a file belongs to from its name. The planner names files like
 * "Thomas - Room confirmation.pdf", so the part before " - " (or the whole name) is compared
 * with each family name, with or without a trailing "family". Returns null unless exactly one fits.
 */
export function matchFamilyFile(fileName: string, familyNames: ReadonlyArray<string>): string | null {
  const noExt = fileName.replace(/\.[^.]+$/, "");
  const head = noExt.split(" - ")[0] ?? noExt;
  const wanted = squash(head).replace(/family$/, "");
  if (!wanted) return null;
  const hits = familyNames.filter((n) => squash(n).replace(/family$/, "") === wanted);
  return hits.length === 1 ? (hits[0] ?? null) : null;
}

export const FAMILY_FILE_TYPES = ["application/pdf", "image/png", "image/jpeg"];
export const FAMILY_FILE_MAX_BYTES = 10 * 1024 * 1024;

/** A plain-language problem with a file, or null when it can be uploaded. */
export function familyFileProblem(file: { name: string; type: string; size: number }): string | null {
  if (!FAMILY_FILE_TYPES.includes(file.type)) return `${file.name}: only PDF, PNG or JPEG files can be uploaded.`;
  if (file.size > FAMILY_FILE_MAX_BYTES) return `${file.name}: the file is over 10 MB.`;
  return null;
}

/** The storage path for an invoice file. Only safe characters, one folder per family. */
export function familyFilePath(familyId: string, kind: string, fileName: string): string {
  const ext = fileName.includes(".") ? (fileName.split(".").pop() ?? "pdf").toLowerCase().replace(/[^a-z0-9]/g, "") : "pdf";
  return `${familyId}/${kind}-${Date.now()}.${ext || "pdf"}`;
}