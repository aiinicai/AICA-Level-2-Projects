import { getCurrentUser } from "@/lib/dal";
import { getScopedUsers } from "@/lib/tenant";
import { prisma } from "@/lib/prisma";
import { InviteUserForm } from "@/components/settings/InviteUserForm";
import { TeamMemberRow } from "@/components/settings/TeamMemberRow";
import { EditFirmForm } from "@/components/settings/EditFirmForm";
import { can } from "@/lib/rbac";

export default async function SettingsPage() {
  const user = await getCurrentUser();
  const [firm, users] = await Promise.all([
    prisma.firm.findUniqueOrThrow({ where: { id: user.firmId } }),
    getScopedUsers(user.firmId),
  ]);
  const canManageUsers = can(user, "user:manage");
  const canManageFirm = can(user, "settings:manage");

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-lg font-semibold text-(--color-text)">Settings</h1>
        <p className="text-sm text-(--color-text-soft)">Firm and team configuration</p>
      </div>

      <section className="rounded-lg border border-(--color-border) bg-(--color-surface) p-4">
        <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-(--color-text-soft)">Firm</h2>
        {canManageFirm ? <EditFirmForm name={firm.name} /> : <p className="text-(--color-text)">{firm.name}</p>}
      </section>

      <section className="space-y-3">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-(--color-text-soft)">
          Team ({users.length})
        </h2>

        {canManageUsers && <InviteUserForm />}

        <div className="overflow-hidden rounded-lg border border-(--color-border) bg-(--color-surface)">
          <table className="w-full text-sm">
            <thead className="border-b border-(--color-border) bg-(--color-surface-alt) text-left text-xs uppercase tracking-wide text-(--color-text-soft)">
              <tr>
                <th className="px-4 py-2.5 font-medium">Name</th>
                <th className="px-4 py-2.5 font-medium">Email</th>
                <th className="px-4 py-2.5 font-medium">Role</th>
                <th className="px-4 py-2.5 font-medium">Status</th>
                {canManageUsers && <th className="px-4 py-2.5 font-medium"></th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-(--color-border)">
              {users.map((u) => (
                <TeamMemberRow key={u.id} member={u} isSelf={u.id === user.id} canManage={canManageUsers} />
              ))}
            </tbody>
          </table>
        </div>
        {!canManageUsers && (
          <p className="text-xs text-(--color-text-soft)">Only a Partner can invite or deactivate team members.</p>
        )}
      </section>
    </div>
  );
}
