import Link from "next/link";
import { getCurrentUser } from "@/lib/dal";
import { getScopedClients, getScopedUsers } from "@/lib/tenant";
import { Badge } from "@/components/ui/Badge";
import { NewClientForm } from "@/components/clients/NewClientForm";
import { DeleteClientButton } from "@/components/clients/DeleteClientButton";
import { can } from "@/lib/rbac";

const ENTITY_LABEL: Record<string, string> = {
  INDIVIDUAL: "Individual",
  PROPRIETORSHIP: "Proprietorship",
  PARTNERSHIP: "Partnership",
  LLP: "LLP",
  COMPANY: "Company",
  TRUST: "Trust",
  OTHER: "Other",
};

export default async function ClientsPage() {
  const user = await getCurrentUser();
  const [clients, users] = await Promise.all([getScopedClients(user.firmId), getScopedUsers(user.firmId)]);
  const canDelete = can(user, "client:delete");

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold text-(--color-text)">Clients</h1>
          <p className="text-sm text-(--color-text-soft)">{clients.length} clients in this firm</p>
        </div>
      </div>

      <NewClientForm relationshipManagers={users.map((u) => ({ id: u.id, name: u.name }))} />

      <div className="overflow-hidden rounded-lg border border-(--color-border) bg-(--color-surface)">
        <table className="w-full text-sm">
          <thead className="border-b border-(--color-border) bg-(--color-surface-alt) text-left text-xs uppercase tracking-wide text-(--color-text-soft)">
            <tr>
              <th className="px-4 py-2.5 font-medium">Client</th>
              <th className="px-4 py-2.5 font-medium">Entity Type</th>
              <th className="px-4 py-2.5 font-medium">PAN</th>
              <th className="px-4 py-2.5 font-medium">GSTIN</th>
              <th className="px-4 py-2.5 font-medium">Mobile</th>
              <th className="px-4 py-2.5 font-medium">Relationship Manager</th>
              {canDelete && <th className="px-4 py-2.5 font-medium"></th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-(--color-border)">
            {clients.map((c) => (
              <tr key={c.id} className="hover:bg-(--color-surface-alt)">
                <td className="px-4 py-2.5 font-medium text-(--color-text)">
                  <Link href={`/clients/${c.id}`} className="hover:underline">
                    {c.name}
                  </Link>
                </td>
                <td className="px-4 py-2.5">
                  <Badge tone="neutral">{ENTITY_LABEL[c.entityType] ?? c.entityType}</Badge>
                </td>
                <td className="px-4 py-2.5 text-(--color-text-muted)">{c.pan ?? "—"}</td>
                <td className="px-4 py-2.5 text-(--color-text-muted)">{c.gstin ?? "—"}</td>
                <td className="px-4 py-2.5 text-(--color-text-muted)">{c.mobile ?? "—"}</td>
                <td className="px-4 py-2.5 text-(--color-text-muted)">
                  {c.relationshipManager?.name ?? "Unassigned"}
                </td>
                {canDelete && (
                  <td className="px-4 py-2.5">
                    <DeleteClientButton clientId={c.id} clientName={c.name} />
                  </td>
                )}
              </tr>
            ))}
            {clients.length === 0 && (
              <tr>
                <td colSpan={canDelete ? 7 : 6} className="px-4 py-10 text-center text-(--color-text-soft)">
                  No clients yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
