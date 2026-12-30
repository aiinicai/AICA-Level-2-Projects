import { supabaseAdmin } from "@/integrations/supabase/client.server";

import { signedUrls } from "./guest.server";
import { PHOTO_BUCKET, PHOTOS_PER_HOUR, PHOTOS_PER_PAGE, PHOTOS_PER_PHONE, photoPaths, type GalleryPhoto } from "./photos";

function fail(what: string, error: { message: string }): never {
  console.error(`[photos] ${what}: ${error.message}`);
  throw new Error("Something went wrong. Please try again.");
}

export type UploadTarget = { id: string; path: string; token: string; thumb: string; thumbToken: string };

/** Two one-time upload addresses (full photo and small preview), or why this phone cannot add more. */
export async function photoUploadTarget(sessionId: string): Promise<UploadTarget | "too-many" | "limit"> {
  const total = await supabaseAdmin.from("guest_photos").select("id", { count: "exact", head: true }).eq("session_id", sessionId);
  if (total.error) fail("count photos", total.error);
  if ((total.count ?? 0) >= PHOTOS_PER_PHONE) return "limit";

  const since = new Date(Date.now() - 60 * 60 * 1000).toISOString();
  const recent = await supabaseAdmin
    .from("guest_photos")
    .select("id", { count: "exact", head: true })
    .eq("session_id", sessionId)
    .gte("created_at", since);
  if (recent.error) fail("count recent photos", recent.error);
  if ((recent.count ?? 0) >= PHOTOS_PER_HOUR) return "too-many";

  const id = crypto.randomUUID();
  const { path, thumb } = photoPaths(id);
  const store = supabaseAdmin.storage.from(PHOTO_BUCKET);
  const [full, small] = await Promise.all([store.createSignedUploadUrl(path), store.createSignedUploadUrl(thumb)]);
  if (full.error) fail("make photo address", full.error);
  if (small.error) fail("make preview address", small.error);
  return { id, path, token: full.data.token, thumb, thumbToken: small.data.token };
}

/** Adds the photo to the gallery once both files have really arrived. */
export async function photoSave(sessionId: string, id: string, width: number, height: number): Promise<boolean> {
  const { path, thumb } = photoPaths(id);
  const store = supabaseAdmin.storage.from(PHOTO_BUCKET);
  const [a, b] = await Promise.all([store.exists(path), store.exists(thumb)]);
  if (!a.data || !b.data) return false;
  const who = await supabaseAdmin.from("guest_sessions").select("picked_name").eq("id", sessionId).maybeSingle();
  if (who.error) fail("read name", who.error);
  const { error } = await supabaseAdmin.from("guest_photos").insert({
    id,
    session_id: sessionId,
    guest_name: who.data?.picked_name?.trim() ?? "",
    path,
    thumb_path: thumb,
    width,
    height,
  });
  if (error) fail("save photo", error);
  return true;
}

/** One page of the gallery, newest first. `cursor` is the created_at of the last photo already shown. */
export async function photoPage(
  sessionId: string,
  cursor: string | null,
  onlyMine: boolean,
): Promise<{ photos: GalleryPhoto[]; next: string | null }> {
  let query = supabaseAdmin
    .from("guest_photos")
    .select("id, session_id, guest_name, path, thumb_path, width, height, created_at")
    .order("created_at", { ascending: false })
    .limit(PHOTOS_PER_PAGE + 1);
  if (cursor) query = query.lt("created_at", cursor);
  if (onlyMine) query = query.eq("session_id", sessionId);
  const { data, error } = await query;
  if (error) fail("read photos", error);
  const rows = data.slice(0, PHOTOS_PER_PAGE);
  const urls = await signedUrls(
    rows.flatMap((p) => [p.path, p.thumb_path]),
    PHOTO_BUCKET,
    60 * 60 * 6,
  );
  const photos = rows.flatMap((p) => {
    const thumb = urls.get(p.thumb_path);
    const full = urls.get(p.path);
    if (!thumb || !full) return [];
    return [{ id: p.id, guest_name: p.guest_name, thumb_url: thumb, full_url: full, width: p.width, height: p.height, created_at: p.created_at, mine: p.session_id === sessionId }];
  });
  const last = rows.at(-1);
  return { photos, next: data.length > PHOTOS_PER_PAGE && last ? last.created_at : null };
}

export async function photosLink(): Promise<string> {
  const { data, error } = await supabaseAdmin.from("settings").select("photos_link").maybeSingle();
  if (error) fail("read photos link", error);
  return data?.photos_link.trim() ?? "";
}

/** A guest removes a photo they added from this phone. Returns false when it is not theirs. */
export async function photoDelete(sessionId: string, id: string): Promise<boolean> {
  const { data, error } = await supabaseAdmin
    .from("guest_photos")
    .select("id, path, thumb_path")
    .eq("id", id)
    .eq("session_id", sessionId)
    .maybeSingle();
  if (error) fail("find photo", error);
  if (!data) return false;
  await supabaseAdmin.storage.from(PHOTO_BUCKET).remove([data.path, data.thumb_path]);
  const gone = await supabaseAdmin.from("guest_photos").delete().eq("id", id).eq("session_id", sessionId);
  if (gone.error) fail("delete photo", gone.error);
  return true;
}