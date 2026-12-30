import { supabaseAdmin } from "@/integrations/supabase/client.server";

import {
  CODE_PAUSE_MINUTES,
  INVOICE_KINDS,
  MAX_CODE_TRIES,
  MAX_HEAD_DEVICES,
  effectiveDue,
  invoiceStatus,
  normaliseFamilyCode,
  type FamilyView,
} from "./family";
import { sameText, sha256Hex, signedUrls } from "./guest.server";

const FAMILY_BUCKET = "family-files";
/** Invoice links last ten minutes and are made fresh each time the page opens. */
const LINK_SECONDS = 600;

function fail(what: string, error: { message: string }): never {
  console.error(`[family] ${what}: ${error.message}`);
  throw new Error("The wedding app could not reach its data. Please try again.");
}

/** Remembers which name and family this phone picked, so the organiser can see who has opened the app. */
export async function recordPick(sessionId: string, name: string, family: string): Promise<void> {
  if (sessionId === "demo-session") return; // DEMO COPY: nothing is recorded
  const current = await supabaseAdmin
    .from("guest_sessions")
    .select("picked_family, family_id")
    .eq("id", sessionId)
    .maybeSingle();
  if (current.error) fail("read pick", current.error);
  // Choosing a different family closes any family account this phone had open.
  const sameFamily = current.data?.picked_family === family;
  const { error } = await supabaseAdmin
    .from("guest_sessions")
    .update({
      picked_name: name.trim().slice(0, 120),
      picked_family: family.trim().slice(0, 120),
      picked_at: new Date().toISOString(),
      ...(sameFamily ? {} : { family_id: null }),
    })
    .eq("id", sessionId);
  if (error) fail("save pick", error);
}

export type UnlockResult =
  | { ok: true }
  | { ok: false; reason: "pick-name" | "no-account" | "too-many" }
  | { ok: false; reason: "paused"; minutes: number }
  | { ok: false; reason: "wrong"; triesLeft: number };

/** Checks the family code for the family this phone picked. At most two phones may be open at once. */
export async function unlockFamily(sessionId: string, code: string): Promise<UnlockResult> {
  const session = await supabaseAdmin
    .from("guest_sessions")
    .select("picked_family, family_id, code_fails, code_locked_until")
    .eq("id", sessionId)
    .maybeSingle();
  if (session.error) fail("read session", session.error);
  const s = session.data;
  if (!s || !s.picked_family) return { ok: false, reason: "pick-name" };

  const pausedUntil = s.code_locked_until ? Date.parse(s.code_locked_until) : 0;
  if (pausedUntil > Date.now()) {
    return { ok: false, reason: "paused", minutes: Math.ceil((pausedUntil - Date.now()) / 60_000) };
  }

  const family = await supabaseAdmin
    .from("families")
    .select("id, access_code")
    .eq("name", s.picked_family)
    .maybeSingle();
  if (family.error) fail("read family", family.error);
  if (!family.data) return { ok: false, reason: "no-account" };

  const [given, wanted] = await Promise.all([
    sha256Hex(normaliseFamilyCode(code)),
    sha256Hex(normaliseFamilyCode(family.data.access_code)),
  ]);
  if (!sameText(given, wanted)) {
    const fails = s.code_fails + 1;
    const pause = fails >= MAX_CODE_TRIES;
    const update = await supabaseAdmin
      .from("guest_sessions")
      .update({
        code_fails: pause ? 0 : fails,
        code_locked_until: pause
          ? new Date(Date.now() + CODE_PAUSE_MINUTES * 60_000).toISOString()
          : null,
      })
      .eq("id", sessionId);
    if (update.error) fail("count wrong code", update.error);
    return pause
      ? { ok: false, reason: "paused", minutes: CODE_PAUSE_MINUTES }
      : { ok: false, reason: "wrong", triesLeft: MAX_CODE_TRIES - fails };
  }

  if (s.family_id !== family.data.id) {
    const others = await supabaseAdmin
      .from("guest_sessions")
      .select("id", { count: "exact", head: true })
      .eq("family_id", family.data.id)
      .neq("id", sessionId);
    if (others.error) fail("count phones", others.error);
    if ((others.count ?? 0) >= MAX_HEAD_DEVICES) return { ok: false, reason: "too-many" };
  }

  const done = await supabaseAdmin
    .from("guest_sessions")
    .update({ family_id: family.data.id, code_fails: 0, code_locked_until: null })
    .eq("id", sessionId);
  if (done.error) fail("unlock family", done.error);
  return { ok: true };
}

export async function lockFamily(sessionId: string): Promise<void> {
  const { error } = await supabaseAdmin
    .from("guest_sessions")
    .update({ family_id: null })
    .eq("id", sessionId);
  if (error) fail("lock family", error);
}

/** The head's view, or null when this phone has not unlocked a family (or picked another family since). */
export async function familyViewFor(sessionId: string): Promise<FamilyView | null> {
  const session = await supabaseAdmin
    .from("guest_sessions")
    .select("family_id, picked_family")
    .eq("id", sessionId)
    .maybeSingle();
  if (session.error) fail("read session", session.error);
  const familyId = session.data?.family_id;
  if (!familyId) return null;

  const family = await supabaseAdmin
    .from("families")
    .select("id, name, payment_note")
    .eq("id", familyId)
    .maybeSingle();
  if (family.error) fail("read family", family.error);
  if (!family.data || family.data.name !== session.data?.picked_family) return null;

  const rows = await supabaseAdmin
    .from("family_invoices")
    .select("kind, amount_due, amount_received, note, file_path, file_name")
    .eq("family_id", familyId);
  if (rows.error) fail("read invoices", rows.error);

  const adj = await supabaseAdmin
    .from("family_adjustments")
    .select("kind, amount, note, created_at")
    .eq("family_id", familyId)
    .order("created_at");
  if (adj.error) fail("read adjustments", adj.error);

  const paths = rows.data.flatMap((r) => (r.file_path ? [r.file_path] : []));
  const urls = await signedUrls(paths, FAMILY_BUCKET, LINK_SECONDS);

  return {
    familyName: family.data.name,
    paymentNote: family.data.payment_note,
    invoices: INVOICE_KINDS.map((kind) => {
      const row = rows.data.find((r) => r.kind === kind);
      const due = row?.amount_due ?? 0;
      const received = row?.amount_received ?? 0;
      const hasFile = Boolean(row?.file_path);
      const adjustments = adj.data
        .filter((a) => a.kind === kind)
        .map((a) => ({ amount: a.amount, note: a.note }));
      const totalDue = effectiveDue(due, adjustments);
      return {
        kind,
        status: invoiceStatus(totalDue, received, hasFile, adjustments.length > 0),
        amountDue: due,
        adjustments,
        totalDue,
        amountReceived: received,
        note: row?.note ?? "",
        fileName: row?.file_name ?? null,
        fileUrl: row?.file_path ? (urls.get(row.file_path) ?? null) : null,
      };
    }),
  };
}

/** Organisers: who has picked a name on their phone, newest first. */
export async function pickedActivity() {
  const { data, error } = await supabaseAdmin
    .from("guest_sessions")
    .select("picked_name, picked_family, picked_at, family_id")
    .neq("picked_name", "")
    .order("picked_at", { ascending: false })
    .limit(1000);
  if (error) fail("read activity", error);
  return data.map((s) => ({
    name: s.picked_name,
    family: s.picked_family,
    at: s.picked_at,
    unlocked: s.family_id !== null,
  }));
}

/** Organisers: signs every phone out of one family's account, for when a head changes phone. */
export async function resetFamilyPhones(familyId: string): Promise<void> {
  const { error } = await supabaseAdmin
    .from("guest_sessions")
    .update({ family_id: null, code_fails: 0, code_locked_until: null })
    .eq("family_id", familyId);
  if (error) fail("reset phones", error);
}