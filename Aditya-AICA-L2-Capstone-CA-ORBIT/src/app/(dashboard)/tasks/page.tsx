import { getCurrentUser } from "@/lib/dal";
import { getScopedTasks, getScopedClients, getScopedUsers } from "@/lib/tenant";
import { Badge } from "@/components/ui/Badge";
import { NewTaskForm } from "@/components/tasks/NewTaskForm";

const PRIORITY_TONE: Record<string, "danger" | "warning" | "info" | "neutral"> = {
  CRITICAL: "danger",
  HIGH: "warning",
  MEDIUM: "info",
  LOW: "neutral",
};

const STATUS_TONE: Record<string, "success" | "warning" | "neutral" | "danger"> = {
  DONE: "success",
  IN_PROGRESS: "warning",
  OPEN: "neutral",
  BLOCKED: "danger",
};

export default async function TasksPage() {
  const user = await getCurrentUser();
  const [tasks, clients, users] = await Promise.all([
    getScopedTasks(user.firmId),
    getScopedClients(user.firmId),
    getScopedUsers(user.firmId),
  ]);

  const myTasks = tasks.filter((t) => t.assigneeId === user.id);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-lg font-semibold text-(--color-text)">Tasks</h1>
        <p className="text-sm text-(--color-text-soft)">
          {myTasks.length} assigned to you · {tasks.length} across the firm
        </p>
      </div>

      <NewTaskForm
        clients={clients.map((c) => ({ id: c.id, name: c.name }))}
        users={users.map((u) => ({ id: u.id, name: u.name }))}
      />

      <div className="overflow-hidden rounded-lg border border-(--color-border) bg-(--color-surface)">
        <table className="w-full text-sm">
          <thead className="border-b border-(--color-border) bg-(--color-surface-alt) text-left text-xs uppercase tracking-wide text-(--color-text-soft)">
            <tr>
              <th className="px-4 py-2.5 font-medium">Task</th>
              <th className="px-4 py-2.5 font-medium">Client</th>
              <th className="px-4 py-2.5 font-medium">Assignee</th>
              <th className="px-4 py-2.5 font-medium">Priority</th>
              <th className="px-4 py-2.5 font-medium">Status</th>
              <th className="px-4 py-2.5 font-medium">Due</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-(--color-border)">
            {tasks.map((t) => (
              <tr key={t.id} className="hover:bg-(--color-surface-alt)">
                <td className="px-4 py-2.5 font-medium text-(--color-text)">{t.title}</td>
                <td className="px-4 py-2.5 text-(--color-text-muted)">{t.client?.name ?? "—"}</td>
                <td className="px-4 py-2.5 text-(--color-text-muted)">{t.assignee?.name ?? "Unassigned"}</td>
                <td className="px-4 py-2.5">
                  <Badge tone={PRIORITY_TONE[t.priority] ?? "neutral"}>{t.priority}</Badge>
                </td>
                <td className="px-4 py-2.5">
                  <Badge tone={STATUS_TONE[t.status] ?? "neutral"}>{t.status.replace("_", " ")}</Badge>
                </td>
                <td className="px-4 py-2.5 text-(--color-text-muted)">
                  {t.dueDate ? t.dueDate.toLocaleDateString("en-IN") : "—"}
                </td>
              </tr>
            ))}
            {tasks.length === 0 && (
              <tr>
                <td colSpan={6} className="px-4 py-10 text-center text-(--color-text-soft)">
                  No tasks yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
