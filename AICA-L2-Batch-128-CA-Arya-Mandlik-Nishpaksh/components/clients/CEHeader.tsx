import { SectionTabs } from "@/components/shell/SectionTabs";
import { clientEngagementTabs } from "@/lib/rules/navigation";
import type { FirmRole } from "@/lib/rules/roles";

/** Header of the Clients & Engagements page: title, actions, then the two tabs. */
export function CEHeader({ role, actions }: { role: FirmRole; actions?: React.ReactNode }) {
  const desc =
    role === "manager"
      ? "The firm's clients, and the engagements you can set up and staff under them."
      : "Every client of the firm and the engagements under them, with listing, PIE, group and independence status.";
  return (
    <>
      <div className="phead">
        <div>
          <h1>Clients &amp; Engagements</h1>
          <p className="pdesc">{desc}</p>
        </div>
        {actions && <div className="actions">{actions}</div>}
      </div>
      <SectionTabs tabs={clientEngagementTabs(role)} label="Clients and engagements" />
    </>
  );
}
