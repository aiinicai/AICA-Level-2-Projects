/**
 * Non-destructive fix: recompute dueDate/period on every existing
 * ComplianceItem (and the Task linked to it) using the real statutory
 * rules in src/lib/complianceRules.ts, replacing the old arbitrary
 * placeholder dates. No rows are deleted.
 */
import { PrismaClient } from "@prisma/client";
import { PrismaPg } from "@prisma/adapter-pg";
import {
  gstDueDateForRecentMonth,
  gstr1DueDateForRecentMonth,
  tdsReturnDueDate,
  currentTdsQuarter,
  itrDueDate,
  taxAuditDueDate,
  statutoryAuditTargetDate,
  aoc4DueDate,
  mgt7DueDate,
  lastCompletedFyEndYear,
} from "../src/lib/complianceRules";

process.loadEnvFile?.(".env.local");

const adapter = new PrismaPg(process.env.DATABASE_URL!);
const prisma = new PrismaClient({ adapter });

type ComplianceType = "GST" | "GSTR1" | "INCOME_TAX" | "TDS" | "ROC" | "TAX_AUDIT" | "STATUTORY_AUDIT";

function pickComplianceDates(type: ComplianceType, variant: 0 | 1, today: Date) {
  switch (type) {
    case "GST":
      return gstDueDateForRecentMonth(variant === 0 ? 2 : 1, today);
    case "GSTR1":
      return gstr1DueDateForRecentMonth(variant === 0 ? 2 : 1, today);
    case "TDS": {
      const { quarter, fyStartYear } = currentTdsQuarter(today);
      if (variant === 1) return tdsReturnDueDate(quarter, fyStartYear);
      const prevQuarter = quarter === 1 ? 4 : ((quarter - 1) as 1 | 2 | 3 | 4);
      const prevFyStart = quarter === 1 ? fyStartYear - 1 : fyStartYear;
      return tdsReturnDueDate(prevQuarter, prevFyStart);
    }
    case "INCOME_TAX":
      return itrDueDate(lastCompletedFyEndYear(today), variant === 1);
    case "TAX_AUDIT":
      return taxAuditDueDate(lastCompletedFyEndYear(today));
    case "STATUTORY_AUDIT":
      return statutoryAuditTargetDate(lastCompletedFyEndYear(today));
    case "ROC":
      return variant === 0 ? aoc4DueDate(lastCompletedFyEndYear(today)) : mgt7DueDate(lastCompletedFyEndYear(today));
  }
}

async function main() {
  const today = new Date();
  const items = await prisma.complianceItem.findMany({ include: { tasks: true } });
  console.log(`Found ${items.length} compliance items to fix.`);

  let i = 0;
  for (const item of items) {
    const variant: 0 | 1 = i % 2 === 0 ? 0 : 1;
    const { dueDate, period } = pickComplianceDates(item.type as ComplianceType, variant, today);

    await prisma.complianceItem.update({
      where: { id: item.id },
      data: { dueDate, period },
    });

    for (const task of item.tasks) {
      const priority = dueDate < today ? "CRITICAL" : dueDate < new Date(today.getTime() + 5 * 86_400_000) ? "HIGH" : "MEDIUM";
      await prisma.task.update({ where: { id: task.id }, data: { dueDate, priority } });
    }

    console.log(`  ${item.type.padEnd(16)} -> ${period.padEnd(28)} due ${dueDate.toDateString()}`);
    i++;
  }

  console.log(`\nDone: updated ${items.length} compliance items and their linked tasks.`);
}

main()
  .catch((e) => {
    console.error(e);
    process.exitCode = 1;
  })
  .finally(async () => {
    await prisma.$disconnect();
  });
