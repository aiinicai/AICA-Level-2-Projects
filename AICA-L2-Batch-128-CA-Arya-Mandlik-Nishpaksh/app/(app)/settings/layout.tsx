import { SectionTabs } from "@/components/shell/SectionTabs";
import { guardPage } from "@/lib/guard";
import { SETTINGS_TABS } from "@/lib/rules/navigation";

/**
 * Settings: General, Email Log, Audit Log and Integrations as tabs of one page, linked from
 * the bottom of the Admin's sidebar (Arya, 13 Dec 2026). Admin only.
 */
export default async function SettingsLayout({ children }: { children: React.ReactNode }) {
  await guardPage("/settings");
  return (
    <>
      <div className="phead">
        <div>
          <h1>Settings</h1>
          <p className="pdesc">Firm configuration, sent emails, the audit trail and connections to Microsoft 365. Changes are recorded in the audit log.</p>
        </div>
      </div>
      <SectionTabs tabs={SETTINGS_TABS} label="Settings sections" />
      {children}
    </>
  );
}
