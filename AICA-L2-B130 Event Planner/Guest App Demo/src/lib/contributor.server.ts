import { supabaseAdmin } from "@/integrations/supabase/client.server";

import { CODE_PAUSE_MINUTES, MAX_CODE_TRIES, normaliseFamilyCode } from "./family";
import { sameText, sha256Hex } from "./guest.server";
import { MAX_CONTRIBUTOR_DEVICES, resourceFilePath, type ResourceInput } from "./songbook";

const BUCKET = "wedding-files";

function fail(what: string, error: { message: string }): never {
  console.error(`[songbook] ${what}: ${error.message}`);
  throw new Error("The wedding app could not reach its data. Please try again.");
}

export type ContributorUnlock =
  | { ok: true; name: string }
  | { ok: false; reason: "too-many" }
  | { ok: false; reason: "paused"; minutes: number }
  | { ok: false; reason: "wrong"; triesLeft: number };

/** Who this phone is, if a contributor code was entered on it. Null otherwise. */
export async function contributorFor(sessionId: string): Promise<{ id: string; name: string } | null> {
  const session = await supabaseAdmin
    .from("guest_sessions")
    .select("contributor_id")
    .eq("id", sessionId)
    .maybeSingle();
  if (session.error) fail("read session", session.error);
  const id = session.data?.contributor_id;
  if (!id) return null;
  const who = await supabaseAdmin.from("contributors").select("id, guest_name").eq("id", id).maybeSingle();
  if (who.error) fail("read contributor", who.error);
  return who.data ? { id: who.data.id, name: who.data.guest_name } : null;
}

/** Checks a personal contributor code. At most two phones per person; five wrong tries pause the phone. */
export async function unlockContributor(sessionId: string, code: string): Promise<ContributorUnlock> {
  const session = await supabaseAdmin
    .from("guest_sessions")
    .select("contributor_id, code_fails, code_locked_until")
    .eq("id", sessionId)
    .maybeSingle();
  if (session.error) fail("read session", session.error);
  const s = session.data;
  if (!s) return { ok: false, reason: "wrong", triesLeft: 0 };

  const pausedUntil = s.code_locked_until ? Date.parse(s.code_locked_until) : 0;
  if (pausedUntil > Date.now()) {
    return { ok: false, reason: "paused", minutes: Math.ceil((pausedUntil - Date.now()) / 60_000) };
  }

  const all = await supabaseAdmin.from("contributors").select("id, guest_name, access_code");
  if (all.error) fail("read contributors", all.error);
  const given = await sha256Hex(normaliseFamilyCode(code));
  let match: { id: string; guest_name: string } | null = null;
  for (const c of all.data) {
    if (sameText(given, await sha256Hex(normaliseFamilyCode(c.access_code)))) match = c;
  }

  if (!match) {
    const fails = s.code_fails + 1;
    const pause = fails >= MAX_CODE_TRIES;
    const update = await supabaseAdmin
      .from("guest_sessions")
      .update({
        code_fails: pause ? 0 : fails,
        code_locked_until: pause ? new Date(Date.now() + CODE_PAUSE_MINUTES * 60_000).toISOString() : null,
      })
      .eq("id", sessionId);
    if (update.error) fail("count wrong code", update.error);
    return pause
      ? { ok: false, reason: "paused", minutes: CODE_PAUSE_MINUTES }
      : { ok: false, reason: "wrong", triesLeft: MAX_CODE_TRIES - fails };
  }

  if (s.contributor_id !== match.id) {
    const others = await supabaseAdmin
      .from("guest_sessions")
      .select("id", { count: "exact", head: true })
      .eq("contributor_id", match.id)
      .neq("id", sessionId);
    if (others.error) fail("count phones", others.error);
    if ((others.count ?? 0) >= MAX_CONTRIBUTOR_DEVICES) return { ok: false, reason: "too-many" };
  }

  const done = await supabaseAdmin
    .from("guest_sessions")
    .update({ contributor_id: match.id, code_fails: 0, code_locked_until: null })
    .eq("id", sessionId);
  if (done.error) fail("unlock contributor", done.error);
  return { ok: true, name: match.guest_name };
}

export async function lockContributor(sessionId: string): Promise<void> {
  const { error } = await supabaseAdmin.from("guest_sessions").update({ contributor_id: null }).eq("id", sessionId);
  if (error) fail("lock contributor", error);
}

/** Organisers: signs every phone of one contributor out. */
export async function resetContributorPhones(contributorId: string): Promise<void> {
  const { error } = await supabaseAdmin
    .from("guest_sessions")
    .update({ contributor_id: null })
    .eq("contributor_id", contributorId);
  if (error) fail("sign out contributor phones", error);
}

/** A one-time address a contributor's phone uploads a songbook file to. Only under resources/. */
export async function contributorUploadTarget(fileName: string): Promise<{ path: string; token: string }> {
  const path = resourceFilePath(fileName);
  const { data, error } = await supabaseAdmin.storage.from(BUCKET).createSignedUploadUrl(path);
  if (error) fail("make upload address", error);
  return { path, token: data.token };
}

async function removeObject(path: string | null | undefined): Promise<void> {
  if (!path || !path.startsWith("resources/")) return;
  await supabaseAdmin.storage.from(BUCKET).remove([path]);
}

export type ResourceSave = {
  id: string | null;
  input: ResourceInput;
  /** A file uploaded through contributorUploadTarget, or null to keep or clear. */
  upload: { path: string; name: string } | null;
  removeFile: boolean;
};

/** Adds or edits a songbook item for a contributor. */
export async function contributorSaveResource(by: string, save: ResourceSave): Promise<void> {
  if (save.upload && !save.upload.path.startsWith("resources/")) throw new Error("That file cannot be used.");
  const now = new Date().toISOString();
  if (!save.id) {
    const { error } = await supabaseAdmin.from("resources").insert({
      ...save.input,
      file_path: save.upload?.path ?? null,
      file_name: save.upload?.name ?? null,
      updated_by: by,
    });
    if (error) fail("add item", error);
    return;
  }
  const old = await supabaseAdmin.from("resources").select("file_path").eq("id", save.id).maybeSingle();
  if (old.error) fail("read item", old.error);
  if (!old.data) throw new Error("That item no longer exists.");
  const clearing = save.removeFile && !save.upload;
  const { error } = await supabaseAdmin
    .from("resources")
    .update({
      ...save.input,
      ...(save.upload
        ? { file_path: save.upload.path, file_name: save.upload.name }
        : clearing
          ? { file_path: null, file_name: null }
          : {}),
      updated_by: by,
      updated_at: now,
    })
    .eq("id", save.id);
  if (error) fail("save item", error);
  if (save.upload || clearing) await removeObject(old.data.file_path);
}

export async function contributorDeleteResource(id: string): Promise<void> {
  const old = await supabaseAdmin.from("resources").select("file_path").eq("id", id).maybeSingle();
  if (old.error) fail("read item", old.error);
  const { error } = await supabaseAdmin.from("resources").delete().eq("id", id);
  if (error) fail("delete item", error);
  await removeObject(old.data?.file_path);
}