"use client";

import { createBrowserClient } from "@supabase/ssr";

/**
 * Supabase client for the browser. Used only to upload evidence files straight to
 * Supabase Storage (the bucket's policies allow a person to write into their own folder).
 */
export function createBrowserSupabase() {
  return createBrowserClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY!);
}

/** Upload one evidence file (PDF or image, max 10 MB) to <user id>/<prefix>-<time>-<name>. Returns its path. */
export async function uploadEvidence(userId: string, prefix: string, file: File): Promise<{ path: string } | { error: string }> {
  if (file.size > 10 * 1024 * 1024) return { error: "The file is larger than 10 MB." };
  if (!["application/pdf", "image/png", "image/jpeg"].includes(file.type)) return { error: "Attach a PDF, PNG or JPEG file." };
  const safe = file.name.replace(/[^A-Za-z0-9._-]+/g, "_").slice(-80);
  const path = `${userId}/${prefix}-${Date.now()}-${safe}`;
  const { error } = await createBrowserSupabase().storage.from("evidence").upload(path, file, { contentType: file.type });
  if (error) return { error: "The file could not be uploaded. Please try again." };
  return { path };
}
