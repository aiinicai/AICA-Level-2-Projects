import { type NextRequest } from "next/server";
import { createClient } from "@/lib/supabase/server";
import { getCurrentPerson, getSettings } from "@/lib/session";
import { certificatePdf, type CertificateData } from "@/lib/pdf/certificate";
import { canDownload } from "@/lib/rules/certificates";

export const runtime = "nodejs";

/**
 * Certificate PDF (S09, R33). Who may download it is decided in the database (certificate_view
 * follows the rules for viewing a declaration); the fingerprint printed is the one stored when
 * the declaration was filed.
 */
export async function GET(req: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const me = await getCurrentPerson();
  if (!me) return new Response("Not found", { status: 404 });
  const { id } = await params;
  if (!/^[0-9a-f-]{36}$/i.test(id)) return new Response("Not found", { status: 404 });
  const supabase = await createClient();
  const { data, error } = await supabase.rpc("certificate_view", { p_declaration: id });
  if (error || !data) return new Response("Not found", { status: 404 });
  const c = data as CertificateData;
  // The person gets their certificate once cleared; reviewers may print any declaration they can open.
  if (c.declaration && (data as { person?: { id: string } }).person?.id === me.id && !canDownload(c.status_now)) {
    return new Response("This certificate is available once the declaration is cleared.", { status: 409 });
  }
  const settings = await getSettings();
  const pdf = await certificatePdf(c, {
    firmName: settings.firmName, firmDescription: settings.firmDescription, firmCity: settings.firmCity,
    disclaimer: settings.disclaimer,
  });
  return new Response(new Uint8Array(pdf), {
    headers: {
      "Content-Type": "application/pdf",
      "Content-Disposition": `${req.nextUrl.searchParams.has("view") ? "inline" : "attachment"}; filename="${c.certificate_id}.pdf"`,
      "Cache-Control": "private, no-store",
    },
  });
}
