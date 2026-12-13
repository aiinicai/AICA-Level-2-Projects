import { getCurrentUser } from "@/lib/dal";
import { getScopedDocuments } from "@/lib/tenant";
import { UploadForm } from "@/components/documents/UploadForm";
import { Badge } from "@/components/ui/Badge";

export default async function DocumentsPage() {
  const user = await getCurrentUser();
  const documents = await getScopedDocuments(user.firmId);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-semibold text-(--color-text)">Documents</h1>
        <p className="text-sm text-(--color-text-soft)">{documents.length} documents on file</p>
      </div>

      <UploadForm />

      <div className="overflow-hidden rounded-lg border border-(--color-border) bg-(--color-surface)">
        <table className="w-full text-sm">
          <thead className="border-b border-(--color-border) bg-(--color-surface-alt) text-left text-xs uppercase tracking-wide text-(--color-text-soft)">
            <tr>
              <th className="px-4 py-2.5 font-medium">File</th>
              <th className="px-4 py-2.5 font-medium">Client</th>
              <th className="px-4 py-2.5 font-medium">AI Type</th>
              <th className="px-4 py-2.5 font-medium">Uploaded By</th>
              <th className="px-4 py-2.5 font-medium">Date</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-(--color-border)">
            {documents.map((d) => (
              <tr key={d.id} className="hover:bg-(--color-surface-alt)">
                <td className="px-4 py-2.5 font-medium text-(--color-text)">
                  <a href={`/api/documents/${d.id}`} target="_blank" className="hover:underline">
                    {d.fileName}
                  </a>
                </td>
                <td className="px-4 py-2.5 text-(--color-text-muted)">{d.client?.name ?? "Unfiled"}</td>
                <td className="px-4 py-2.5">
                  {d.aiDocumentType ? <Badge tone="info">{d.aiDocumentType}</Badge> : <Badge tone="neutral">Unclassified</Badge>}
                </td>
                <td className="px-4 py-2.5 text-(--color-text-muted)">{d.uploadedBy.name}</td>
                <td className="px-4 py-2.5 text-(--color-text-muted)">{d.createdAt.toLocaleDateString("en-IN")}</td>
              </tr>
            ))}
            {documents.length === 0 && (
              <tr>
                <td colSpan={5} className="px-4 py-10 text-center text-(--color-text-soft)">
                  No documents uploaded yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
