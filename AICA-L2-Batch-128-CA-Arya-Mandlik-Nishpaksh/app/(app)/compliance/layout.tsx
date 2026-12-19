import { SectionTabs } from "@/components/shell/SectionTabs";
import { guardPage } from "@/lib/guard";
import { COMPLIANCE_TABS } from "@/lib/rules/navigation";

/**
 * Compliance: Annual Campaign, Conflict Register, Questionnaires and Reports as tabs of one
 * page (Arya, 13 Dec 2026). Admin only.
 */
export default async function ComplianceLayout({ children }: { children: React.ReactNode }) {
  await guardPage("/compliance");
  return (
    <>
      <div className="phead">
        <div>
          <h1>Compliance</h1>
          <p className="pdesc">The annual declaration campaign, every conflict in the firm, the questionnaires people answer and the reports built from them.</p>
        </div>
      </div>
      <SectionTabs tabs={COMPLIANCE_TABS} label="Compliance sections" />
      {children}
    </>
  );
}
