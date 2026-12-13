import "server-only";
import { prisma } from "@/lib/prisma";
import { aiProvider } from "@/lib/ai/claude";
import { logAudit } from "@/lib/audit";
import { formatComplianceType } from "@/lib/complianceLabels";

export async function getKPIs(firmId: string) {
  const now = new Date();
  const in7Days = new Date(now.getTime() + 7 * 24 * 60 * 60 * 1000);

  const [
    totalClients,
    complianceDue,
    overdue,
    documentsPending,
    partnerReview,
    highRiskClients,
    outstandingFeesAgg,
    invoicesRaised,
  ] = await Promise.all([
    prisma.client.count({ where: { firmId } }),
    prisma.complianceItem.count({
      where: { firmId, status: { not: "COMPLETED" }, dueDate: { lte: in7Days } },
    }),
    prisma.complianceItem.count({
      where: { firmId, status: { not: "COMPLETED" }, dueDate: { lt: now } },
    }),
    prisma.documentChecklistItem.count({
      where: { received: false, complianceItem: { firmId } },
    }),
    prisma.complianceItem.count({ where: { firmId, status: "PARTNER_REVIEW" } }),
    // Phase 1 has no real AI risk score yet — "high risk" is approximated as
    // clients with an overdue item, which is honest given what we actually compute.
    prisma.client.count({
      where: { firmId, complianceItems: { some: { status: { not: "COMPLETED" }, dueDate: { lt: now } } } },
    }),
    prisma.fee.aggregate({ where: { firmId, received: false }, _sum: { amount: true } }),
    prisma.client.count({ where: { firmId, invoiceRaised: true } }),
  ]);

  return {
    totalClients,
    complianceDue,
    overdue,
    documentsPending,
    invoicesRaised,
    partnerReview,
    highRiskClients,
    feesOutstanding: outstandingFeesAgg._sum.amount ?? 0,
  };
}

export type PriorityCard = {
  id: string;
  severity: "critical" | "attention" | "followup";
  clientName: string;
  clientId: string;
  complianceType: string;
  headline: string;
  explanation: string;
  recommendedAction: string;
  daysUntilDue: number;
  aiGenerated: boolean;
};

export async function getPriorities(firmId: string, limit = 5): Promise<PriorityCard[]> {
  const now = new Date();

  const items = await prisma.complianceItem.findMany({
    where: { firmId, status: { not: "COMPLETED" } },
    include: {
      client: { select: { id: true, name: true } },
      checklistItems: { where: { received: false }, select: { label: true } },
    },
    orderBy: { dueDate: "asc" },
    take: 20,
  });

  // Deterministic ranking (rules engine): overdue first, then by proximity
  // to deadline, then by how many documents are still missing. The AI is
  // only used afterwards, to write the explanation text — see claude.ts.
  const ranked = items
    .map((item) => {
      const daysUntilDue = Math.ceil((item.dueDate.getTime() - now.getTime()) / 86_400_000);
      const missing = item.checklistItems.map((c) => c.label);
      const urgencyScore = (daysUntilDue < 0 ? 1000 : 0) - daysUntilDue + missing.length * 2;
      return { item, daysUntilDue, missing, urgencyScore };
    })
    .sort((a, b) => b.urgencyScore - a.urgencyScore)
    .slice(0, limit);

  const cards: PriorityCard[] = [];

  for (const { item, daysUntilDue, missing } of ranked) {
    const severity: PriorityCard["severity"] =
      daysUntilDue < 0 || missing.length >= 3 ? "critical" : daysUntilDue <= 5 ? "attention" : "followup";

    let headline = `${item.client.name} — ${formatComplianceType(item.type)} due ${
      daysUntilDue < 0 ? `${Math.abs(daysUntilDue)} day(s) overdue` : `in ${daysUntilDue} day(s)`
    }`;
    let explanation = missing.length
      ? `${missing.length} document(s) still pending: ${missing.join(", ")}.`
      : "All checklist documents received; awaiting review.";
    let recommendedAction = missing.length ? "Send a reminder for the missing documents." : "Move to review.";
    let aiGenerated = false;

    try {
      const ai = await aiProvider.explainPriority({
        clientName: item.client.name,
        complianceType: item.type,
        status: item.status,
        dueDate: item.dueDate.toISOString().slice(0, 10),
        daysUntilDue,
        missingDocuments: missing,
      });
      headline = ai.headline;
      explanation = ai.explanation;
      recommendedAction = ai.recommendedAction;
      aiGenerated = true;
      await logAudit({
        firmId,
        action: "AI_PRIORITY_EXPLAIN",
        entityType: "ComplianceItem",
        entityId: item.id,
      });
    } catch {
      // No API key configured yet, or the call failed — fall back to the
      // deterministic text above rather than breaking the dashboard.
    }

    cards.push({
      id: item.id,
      severity,
      clientName: item.client.name,
      clientId: item.client.id,
      complianceType: item.type,
      headline,
      explanation,
      recommendedAction,
      daysUntilDue,
      aiGenerated,
    });
  }

  return cards;
}

export async function getComplianceHealth(firmId: string) {
  const types = ["GST", "GSTR1", "INCOME_TAX", "TDS", "ROC", "TAX_AUDIT", "STATUTORY_AUDIT"] as const;

  const results = await Promise.all(
    types.map(async (type) => {
      const [total, completed] = await Promise.all([
        prisma.complianceItem.count({ where: { firmId, type } }),
        prisma.complianceItem.count({ where: { firmId, type, status: "COMPLETED" } }),
      ]);
      const score = total === 0 ? null : Math.round((completed / total) * 100);
      return { type, score, total, completed };
    })
  );

  const withScores = results.filter((r) => r.score !== null) as Array<{ type: string; score: number; total: number; completed: number }>;
  const overall = withScores.length
    ? Math.round(withScores.reduce((sum, r) => sum + r.score, 0) / withScores.length)
    : 0;

  return { overall, byType: results };
}

export async function getPipelineCounts(firmId: string) {
  const statuses = [
    "DATA_REQUIRED",
    "DATA_RECEIVED",
    "AI_PROCESSING",
    "STAFF_REVIEW",
    "PARTNER_REVIEW",
    "COMPLETED",
  ] as const;

  const counts = await Promise.all(
    statuses.map((status) => prisma.complianceItem.count({ where: { firmId, status } }))
  );

  return statuses.map((status, i) => ({ status, count: counts[i] }));
}
