import { NextResponse } from "next/server";
import { getCurrentUser } from "@/lib/dal";
import { getScopedDocumentById } from "@/lib/tenant";
import { readStoredFile } from "@/lib/storage";
import { logAudit } from "@/lib/audit";

export async function GET(_req: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const user = await getCurrentUser();

  // Tenant + existence check in one — returns null for both "not found"
  // and "belongs to another firm."
  const document = await getScopedDocumentById(user.firmId, id);
  if (!document) {
    return NextResponse.json({ error: "Not found." }, { status: 404 });
  }

  const buffer = await readStoredFile(document.storagePath);

  await logAudit({
    firmId: user.firmId,
    userId: user.id,
    action: "DOCUMENT_DOWNLOAD",
    entityType: "Document",
    entityId: document.id,
  });

  return new NextResponse(new Uint8Array(buffer), {
    headers: {
      "Content-Type": document.mimeType,
      "Content-Disposition": `inline; filename="${encodeURIComponent(document.fileName)}"`,
    },
  });
}
