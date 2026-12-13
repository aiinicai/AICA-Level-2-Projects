import { NextRequest, NextResponse } from "next/server";
import { getCurrentUser } from "@/lib/dal";
import { prisma } from "@/lib/prisma";
import { saveFile } from "@/lib/storage";
import { aiProvider } from "@/lib/ai/claude";
import { logAudit } from "@/lib/audit";

const TEXT_MIME_TYPES = new Set(["text/plain", "text/csv", "application/json"]);

export async function POST(req: NextRequest) {
  const user = await getCurrentUser();

  const formData = await req.formData();
  const file = formData.get("file");
  const clientId = formData.get("clientId");

  if (!(file instanceof File)) {
    return NextResponse.json({ error: "No file provided." }, { status: 400 });
  }

  // If a clientId was given, confirm it actually belongs to this firm
  // before linking the document to it.
  let resolvedClientId: string | null = null;
  if (typeof clientId === "string" && clientId) {
    const client = await prisma.client.findFirst({ where: { id: clientId, firmId: user.firmId } });
    if (!client) {
      return NextResponse.json({ error: "Client not found." }, { status: 404 });
    }
    resolvedClientId = client.id;
  }

  const arrayBuffer = await file.arrayBuffer();
  const buffer = Buffer.from(arrayBuffer);

  const { storagePath } = await saveFile({
    firmId: user.firmId,
    clientId: resolvedClientId,
    originalName: file.name,
    buffer,
  });

  const document = await prisma.document.create({
    data: {
      firmId: user.firmId,
      clientId: resolvedClientId,
      fileName: file.name,
      storagePath,
      mimeType: file.type || "application/octet-stream",
      sizeBytes: buffer.byteLength,
      uploadedById: user.id,
    },
  });

  await logAudit({
    firmId: user.firmId,
    userId: user.id,
    action: "DOCUMENT_UPLOAD",
    entityType: "Document",
    entityId: document.id,
    metadata: { fileName: file.name },
  });

  // Best-effort AI classification — Phase 1 only reads text-based files
  // (OCR of scanned images is Phase 2/3). Never blocks the upload response.
  let aiResult: { documentType: string; confidence: number } | null = null;
  if (TEXT_MIME_TYPES.has(document.mimeType) || document.mimeType.startsWith("text/")) {
    try {
      const classification = await aiProvider.classifyDocument({
        fileName: file.name,
        mimeType: document.mimeType,
        textContent: buffer.toString("utf-8"),
      });
      await prisma.document.update({
        where: { id: document.id },
        data: {
          aiDocumentType: classification.documentType,
          aiExtractedData: classification.extractedFields,
          aiConfidence: classification.confidence,
        },
      });
      await prisma.aIInteraction.create({
        data: {
          firmId: user.firmId,
          userId: user.id,
          type: "DOCUMENT_CLASSIFY",
          input: { fileName: file.name, mimeType: document.mimeType },
          output: classification,
          confidence: classification.confidence,
        },
      });
      aiResult = { documentType: classification.documentType, confidence: classification.confidence };
    } catch {
      // No ANTHROPIC_API_KEY configured yet, or the call failed — the
      // document is still saved and usable, just unclassified.
    }
  }

  return NextResponse.json({ id: document.id, fileName: document.fileName, ai: aiResult });
}
