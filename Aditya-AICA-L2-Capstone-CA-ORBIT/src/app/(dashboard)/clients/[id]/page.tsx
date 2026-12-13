import { notFound } from "next/navigation";
import { getCurrentUser } from "@/lib/dal";
import { getScopedClientById, getScopedUsers, getScopedFeesForClient } from "@/lib/tenant";
import { ComplianceStatusBadge } from "@/components/ui/Badge";
import { formatComplianceType } from "@/lib/complianceLabels";
import { can } from "@/lib/rbac";
import { DeleteClientButton } from "@/components/clients/DeleteClientButton";
import { EditClientForm } from "@/components/clients/EditClientForm";
import { FeesSection } from "@/components/fees/FeesSection";

export default async function ClientProfilePage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ addFee?: string }>;
}) {
  const { id } = await params;
  const { addFee } = await searchParams;
  const user = await getCurrentUser();
  const client = await getScopedClientById(user.firmId, id);

  // Returns null for both "doesn't exist" and "belongs to another firm" —
  // notFound() either way, so cross-tenant access never leaks a distinction.
  if (!client) notFound();

  const [users, fees] = await Promise.all([
    getScopedUsers(user.firmId),
    getScopedFeesForClient(user.firmId, client.id),
  ]);

  return (
    <div className="space-y-6">
      <div>
        <div className="flex items-start justify-between gap-4">
          <h1 className="text-xl font-semibold text-(--color-text)">{client.name}</h1>
          <div className="flex gap-2">
            {can(user, "client:create") && (
              <EditClientForm
                client={{
                  id: client.id,
                  name: client.name,
                  entityType: client.entityType,
                  pan: client.pan,
                  gstin: client.gstin,
                  tan: client.tan,
                  cin: client.cin,
                  industry: client.industry,
                  mobile: client.mobile,
                  email: client.email,
                  relationshipManagerId: client.relationshipManagerId,
                }}
                relationshipManagers={users.map((u) => ({ id: u.id, name: u.name }))}
              />
            )}
            {can(user, "client:delete") && <DeleteClientButton clientId={client.id} clientName={client.name} />}
          </div>
        </div>
        <div className="mt-2 grid grid-cols-2 gap-x-8 gap-y-1 text-sm text-(--color-text-muted) md:grid-cols-4">
          <p>
            <span className="text-(--color-text-soft)">PAN:</span> {client.pan ?? "—"}
          </p>
          <p>
            <span className="text-(--color-text-soft)">GSTIN:</span> {client.gstin ?? "—"}
          </p>
          <p>
            <span className="text-(--color-text-soft)">TAN:</span> {client.tan ?? "—"}
          </p>
          <p>
            <span className="text-(--color-text-soft)">CIN:</span> {client.cin ?? "—"}
          </p>
          <p>
            <span className="text-(--color-text-soft)">Industry:</span> {client.industry ?? "—"}
          </p>
          <p>
            <span className="text-(--color-text-soft)">Mobile:</span>{" "}
            {client.mobile ? <a href={`tel:${client.mobile}`} className="hover:underline">{client.mobile}</a> : "—"}
          </p>
          <p>
            <span className="text-(--color-text-soft)">Email:</span>{" "}
            {client.email ? <a href={`mailto:${client.email}`} className="hover:underline">{client.email}</a> : "—"}
          </p>
          <p>
            <span className="text-(--color-text-soft)">Relationship Manager:</span>{" "}
            {client.relationshipManager?.name ?? "Unassigned"}
          </p>
        </div>
      </div>

      <section>
        <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-(--color-text-soft)">
          Compliance
        </h2>
        <div className="overflow-hidden rounded-lg border border-(--color-border) bg-(--color-surface)">
          <table className="w-full text-sm">
            <thead className="border-b border-(--color-border) bg-(--color-surface-alt) text-left text-xs uppercase tracking-wide text-(--color-text-soft)">
              <tr>
                <th className="px-4 py-2 font-medium">Type</th>
                <th className="px-4 py-2 font-medium">Period</th>
                <th className="px-4 py-2 font-medium">Due Date</th>
                <th className="px-4 py-2 font-medium">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-(--color-border)">
              {client.complianceItems.map((ci) => (
                <tr key={ci.id}>
                  <td className="px-4 py-2 font-medium text-(--color-text)">{formatComplianceType(ci.type)}</td>
                  <td className="px-4 py-2 text-(--color-text-muted)">{ci.period}</td>
                  <td className="px-4 py-2 text-(--color-text-muted)">{ci.dueDate.toLocaleDateString("en-IN")}</td>
                  <td className="px-4 py-2">
                    <ComplianceStatusBadge status={ci.status} />
                  </td>
                </tr>
              ))}
              {client.complianceItems.length === 0 && (
                <tr>
                  <td colSpan={4} className="px-4 py-6 text-center text-(--color-text-soft)">
                    No compliance items yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      <FeesSection
        clientId={client.id}
        autoOpenAdd={addFee === "1"}
        fees={fees.map((f) => ({
          id: f.id,
          description: f.description,
          amount: f.amount,
          received: f.received,
          receivedAt: f.receivedAt,
          createdAt: f.createdAt,
        }))}
      />

      <section>
        <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-(--color-text-soft)">
          Documents
        </h2>
        <div className="overflow-hidden rounded-lg border border-(--color-border) bg-(--color-surface)">
          <ul className="divide-y divide-(--color-border) text-sm">
            {client.documents.map((d) => (
              <li key={d.id} className="flex items-center justify-between px-4 py-2">
                <span className="text-(--color-text)">{d.fileName}</span>
                <span className="text-xs text-(--color-text-soft)">{d.aiDocumentType ?? "Unclassified"}</span>
              </li>
            ))}
            {client.documents.length === 0 && (
              <li className="px-4 py-6 text-center text-(--color-text-soft)">No documents uploaded yet.</li>
            )}
          </ul>
        </div>
      </section>
    </div>
  );
}
