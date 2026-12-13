import Link from "next/link";
import { getCurrentUser } from "@/lib/dal";
import { getKPIs, getPriorities, getComplianceHealth, getPipelineCounts } from "@/lib/dashboard";
import { KPICard } from "@/components/ui/KPICard";
import { AIInsightCard } from "@/components/ui/AIInsightCard";
import { formatComplianceType } from "@/lib/complianceLabels";

const SEVERITY_LABEL = {
  critical: { icon: "🔴", label: "CRITICAL" },
  attention: { icon: "🟠", label: "ATTENTION REQUIRED" },
  followup: { icon: "🟡", label: "FOLLOW-UP REQUIRED" },
};

const PIPELINE_LABEL: Record<string, string> = {
  DATA_REQUIRED: "Data Required",
  DATA_RECEIVED: "Data Received",
  AI_PROCESSING: "AI Processing",
  STAFF_REVIEW: "Staff Review",
  PARTNER_REVIEW: "Partner Review",
  COMPLETED: "Completed",
};

export default async function DashboardPage() {
  const user = await getCurrentUser();
  const [kpis, priorities, health, pipeline] = await Promise.all([
    getKPIs(user.firmId),
    getPriorities(user.firmId),
    getComplianceHealth(user.firmId),
    getPipelineCounts(user.firmId),
  ]);

  return (
    <div className="space-y-6">
      {/* KPI cards */}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <KPICard label="Total Clients" value={kpis.totalClients} href="/clients" />
        <KPICard label="Compliance Due (7d)" value={kpis.complianceDue} href="/calendar" tone="warning" />
        <KPICard label="Overdue" value={kpis.overdue} href="/calendar" tone="danger" />
        <KPICard label="Documents Pending" value={kpis.documentsPending} href="/documents" tone="warning" />
        <KPICard label="Invoice Raised" value={kpis.invoicesRaised} href="/invoices" />
        <KPICard label="Partner Review" value={kpis.partnerReview} href="/compliance" />
        <KPICard label="High-Risk Clients" value={kpis.highRiskClients} href="/clients" tone="danger" />
        <KPICard
          label="Fees Outstanding"
          value={`₹${kpis.feesOutstanding.toLocaleString("en-IN")}`}
          href="/fees"
          tone={kpis.feesOutstanding > 0 ? "danger" : "default"}
        />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* AI Priorities */}
        <div className="lg:col-span-2 space-y-3">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-(--color-text-soft)">
            AI Priorities
          </h2>
          {priorities.length === 0 && (
            <p className="rounded-lg border border-dashed border-(--color-border) p-6 text-center text-sm text-(--color-text-soft)">
              No pending compliance items requiring attention.
            </p>
          )}
          {priorities.map((p) => (
            <AIInsightCard
              key={p.id}
              headline={`${SEVERITY_LABEL[p.severity].icon} ${SEVERITY_LABEL[p.severity].label} — ${p.headline}`}
              body={p.explanation}
              confidence={p.aiGenerated ? 0.8 : null}
              action={
                <Link
                  href={`/clients/${p.clientId}`}
                  className="rounded-md bg-navy-900 px-3 py-1 text-xs font-medium text-white hover:bg-navy-800"
                >
                  Open
                </Link>
              }
            />
          ))}
        </div>

        {/* Compliance Health */}
        <div className="space-y-3">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-(--color-text-soft)">
            Firm Compliance Health
          </h2>
          <div className="rounded-lg border border-(--color-border) bg-(--color-surface) p-4">
            <p className="text-3xl font-bold text-navy-900">{health.overall} / 100</p>
            <div className="mt-4 space-y-2.5">
              {health.byType.map((h) => (
                <div key={h.type}>
                  <div className="mb-1 flex justify-between text-xs">
                    <span className="font-medium text-(--color-text-muted)">{formatComplianceType(h.type)}</span>
                    <span className="text-(--color-text-soft)">{h.score ?? "—"}</span>
                  </div>
                  <div className="h-1.5 w-full rounded-full bg-(--color-border)">
                    <div
                      className="h-1.5 rounded-full bg-gold-500"
                      style={{ width: `${h.score ?? 0}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Compliance Pipeline */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-(--color-text-soft)">
            Compliance Pipeline
          </h2>
          <Link href="/compliance" className="text-xs font-medium text-navy-700 hover:underline">
            Open full pipeline →
          </Link>
        </div>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-6">
          {pipeline.map((p) => (
            <div key={p.status} className="rounded-lg border border-(--color-border) bg-(--color-surface) p-3">
              <p className="text-xs font-medium text-(--color-text-soft)">{PIPELINE_LABEL[p.status]}</p>
              <p className="mt-1 text-xl font-semibold text-(--color-text)">{p.count}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
