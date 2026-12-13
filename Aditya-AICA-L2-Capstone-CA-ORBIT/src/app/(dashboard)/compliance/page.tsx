import { getCurrentUser } from "@/lib/dal";
import { getScopedComplianceItems, getScopedClients, getScopedUsers } from "@/lib/tenant";
import { ComplianceCard } from "@/components/compliance/ComplianceCard";
import { NewComplianceForm } from "@/components/compliance/NewComplianceForm";

const COLUMNS = [
  "DATA_REQUIRED",
  "DATA_RECEIVED",
  "AI_PROCESSING",
  "STAFF_REVIEW",
  "PARTNER_REVIEW",
  "COMPLETED",
] as const;

const COLUMN_LABEL: Record<string, string> = {
  DATA_REQUIRED: "Data Required",
  DATA_RECEIVED: "Data Received",
  AI_PROCESSING: "AI Processing",
  STAFF_REVIEW: "Staff Review",
  PARTNER_REVIEW: "Partner Review",
  COMPLETED: "Completed",
};

export default async function CompliancePage() {
  const user = await getCurrentUser();
  const [items, clients, users] = await Promise.all([
    getScopedComplianceItems(user.firmId),
    getScopedClients(user.firmId),
    getScopedUsers(user.firmId),
  ]);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-semibold text-(--color-text)">Compliance Pipeline</h1>
        <p className="text-sm text-(--color-text-soft)">{items.length} active and completed items</p>
      </div>

      <NewComplianceForm
        clients={clients.map((c) => ({ id: c.id, name: c.name }))}
        users={users.map((u) => ({ id: u.id, name: u.name }))}
      />

      {/*
        grid-flow-col + auto-cols gives every column a real, guaranteed
        220px track. The previous grid-cols-6 (equal 1fr tracks, which
        Tailwind sizes as minmax(0,1fr)) let tracks shrink below each
        column's own min-w-[220px] on any screen under ~1500px wide,
        so a column's content spilled into its neighbour's track instead
        of the intended horizontal scroll — cards from adjacent columns
        visually overlapped (confirmed by measuring actual element
        positions, not just a hunch). This layout scrolls horizontally
        as a whole instead, with no per-column overflow possible.
      */}
      <div className="grid grid-flow-col auto-cols-[220px] gap-3 overflow-x-auto pb-2">
        {COLUMNS.map((status) => {
          const columnItems = items.filter((i) => i.status === status);
          return (
            <div key={status} className="rounded-lg bg-(--color-surface-alt) p-2">
              <div className="mb-2 flex items-center justify-between px-1">
                <p className="text-xs font-semibold uppercase tracking-wide text-(--color-text-soft)">
                  {COLUMN_LABEL[status]}
                </p>
                <span className="rounded-full bg-(--color-border) px-1.5 text-xs text-(--color-text-muted)">
                  {columnItems.length}
                </span>
              </div>
              <div className="space-y-2">
                {columnItems.map((item) => (
                  <ComplianceCard
                    key={item.id}
                    id={item.id}
                    clientName={item.client.name}
                    type={item.type}
                    status={item.status}
                    period={item.period}
                    dueDate={item.dueDate.toLocaleDateString("en-IN")}
                    dueDateISO={item.dueDate.toISOString().slice(0, 10)}
                    assigneeId={item.assigneeId}
                    users={users.map((u) => ({ id: u.id, name: u.name }))}
                  />
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
