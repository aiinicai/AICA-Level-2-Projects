import "server-only";
import { mkdir, writeFile, readFile, unlink } from "fs/promises";
import path from "path";
import { randomUUID } from "crypto";

/**
 * Local-disk storage adapter for Phase 1. Files live outside the public
 * dir and are only ever reachable through the authenticated route handler
 * at /api/documents/[id] — never linked to directly. Swapping to S3/Blob
 * storage later means replacing this one file, not any call site.
 */
const STORAGE_ROOT = path.join(process.cwd(), "storage");

export async function saveFile(params: {
  firmId: string;
  clientId?: string | null;
  originalName: string;
  buffer: Buffer;
}): Promise<{ storagePath: string }> {
  const dir = path.join(STORAGE_ROOT, params.firmId, params.clientId ?? "unfiled");
  await mkdir(dir, { recursive: true });

  const safeExt = path.extname(params.originalName).slice(0, 10);
  const fileName = `${randomUUID()}${safeExt}`;
  const fullPath = path.join(dir, fileName);
  await writeFile(fullPath, params.buffer);

  // Store the path relative to STORAGE_ROOT so the root can move if needed.
  return { storagePath: path.relative(STORAGE_ROOT, fullPath) };
}

export async function readStoredFile(storagePath: string): Promise<Buffer> {
  const fullPath = path.join(STORAGE_ROOT, storagePath);
  // Guard against path traversal — resolved path must stay inside STORAGE_ROOT.
  if (!fullPath.startsWith(STORAGE_ROOT)) {
    throw new Error("Invalid storage path");
  }
  return readFile(fullPath);
}

/** Best-effort delete — used when a Document row (or its owning Client) is
 * removed. Never throws: a missing/already-gone file shouldn't block a DB
 * deletion that has already been decided. */
export async function deleteStoredFile(storagePath: string): Promise<void> {
  const fullPath = path.join(STORAGE_ROOT, storagePath);
  if (!fullPath.startsWith(STORAGE_ROOT)) return;
  try {
    await unlink(fullPath);
  } catch {
    // Already gone, or never existed — fine either way.
  }
}
