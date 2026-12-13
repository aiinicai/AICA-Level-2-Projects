/**
 * Demo data only — fictional firm, fictional clients, no real PAN/GSTIN/CIN/
 * Aadhaar or personal data, per the master spec's demo-data rule. Run with
 * `npx tsx prisma/seed.ts`.
 */
import { PrismaClient } from "@prisma/client";
import { PrismaPg } from "@prisma/adapter-pg";
import bcrypt from "bcryptjs";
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

const ENTITY_TYPES = ["INDIVIDUAL", "PROPRIETORSHIP", "PARTNERSHIP", "LLP", "COMPANY", "TRUST", "OTHER"] as const;
const COMPLIANCE_TYPES = ["GST", "GSTR1", "INCOME_TAX", "TDS", "ROC", "TAX_AUDIT", "STATUTORY_AUDIT"] as const;
const STATUSES = ["DATA_REQUIRED", "DATA_RECEIVED", "AI_PROCESSING", "STAFF_REVIEW", "PARTNER_REVIEW", "COMPLETED"] as const;

const CLIENT_NAMES = [
  "Aravali Textiles Pvt Ltd", "Bluewave Logistics LLP", "Chandra & Sons Trading Co",
  "Deepak Kumar (Proprietor)", "Everest Foods Pvt Ltd", "Falcon Engineering Works",
  "Ganga Realtors LLP", "Harish Traders", "Indigo Analytics Pvt Ltd", "Jaya Textiles",
  "Kavya Enterprises", "Lotus Charitable Trust", "Meridian Plastics Pvt Ltd",
  "Nandan Auto Components", "Omkar & Associates", "Prakash Fabricators",
  "Quantum Software Solutions Pvt Ltd", "Ravindra Exports", "Sunrise Hospitality LLP",
  "Trident Constructions Pvt Ltd",
];

const FAKE_PAN = (i: number) => `AAAPX${String(1000 + i).slice(-4)}${"CDEFG"[i % 5]}`;
const FAKE_GSTIN = (i: number) => `07AAAPX${String(1000 + i).slice(-4)}${"CDEFG"[i % 5]}1Z${i % 10}`;
const FAKE_TAN = (i: number) => `DELX${String(10000 + i).slice(-5)}A`;
const FAKE_CIN = (i: number) => `U${String(10000 + i).slice(-5)}DL2019PTC${String(300000 + i)}`;
// GST ARN shape (2 letters + 6-digit + 6-digit + 1 letter, ~15 chars) — fake
// but pattern-plausible, same convention as the other FAKE_* generators.
const FAKE_ARN = (i: number) =>
  `AA${String(220000 + i).padStart(6, "0")}${String(100000 + i * 13).slice(-6)}${"ABCDEF"[i % 6]}`;

function daysFromNow(days: number) {
  return new Date(Date.now() + days * 86_400_000);
}

/**
 * Real statutory due dates (via src/lib/complianceRules.ts), not arbitrary
 * offsets — variant 0/1 alternates between an overdue-realistic date and an
 * upcoming one per type, so the demo still has believable pipeline variety.
 */
function pickComplianceDates(type: (typeof COMPLIANCE_TYPES)[number], variant: 0 | 1, today: Date) {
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
  console.log("Seeding CA ORBIT demo data...");

  const firm = await prisma.firm.create({ data: { name: "Orbit & Associates (Demo Firm)" } });

  const demoPassword = "Demo@1234";
  const passwordHash = await bcrypt.hash(demoPassword, 10);

  const [partner, manager, senior, staff1, staff2] = await Promise.all([
    prisma.user.create({
      data: { firmId: firm.id, name: "CA Rohan Mehta", email: "partner@orbitdemo.test", passwordHash, role: "PARTNER" },
    }),
    prisma.user.create({
      data: { firmId: firm.id, name: "CA Priya Nair", email: "manager@orbitdemo.test", passwordHash, role: "MANAGER" },
    }),
    prisma.user.create({
      data: { firmId: firm.id, name: "Sanjay Verma", email: "senior@orbitdemo.test", passwordHash, role: "SENIOR" },
    }),
    prisma.user.create({
      data: { firmId: firm.id, name: "Anita Desai", email: "staff1@orbitdemo.test", passwordHash, role: "STAFF" },
    }),
    prisma.user.create({
      data: { firmId: firm.id, name: "Rahul Singh", email: "staff2@orbitdemo.test", passwordHash, role: "STAFF" },
    }),
  ]);
  const staffPool = [manager, senior, staff1, staff2];

  const clients = [];
  for (let i = 0; i < CLIENT_NAMES.length; i++) {
    const entityType = ENTITY_TYPES[i % ENTITY_TYPES.length];
    const client = await prisma.client.create({
      data: {
        firmId: firm.id,
        name: CLIENT_NAMES[i],
        entityType,
        pan: FAKE_PAN(i),
        gstin: entityType === "INDIVIDUAL" ? null : FAKE_GSTIN(i),
        tan: FAKE_TAN(i),
        cin: entityType === "COMPANY" ? FAKE_CIN(i) : null,
        industry: ["Manufacturing", "Trading", "Services", "Real Estate", "Hospitality"][i % 5],
        relationshipManagerId: staffPool[i % staffPool.length].id,
      },
    });
    clients.push(client);
  }

  let complianceCount = 0;
  let taskCount = 0;
  let feeCount = 0;
  const today = new Date();

  for (let i = 0; i < clients.length; i++) {
    const client = clients[i];
    // 2-3 compliance items per client, spread across types/statuses/due dates.
    const itemCount = 2 + (i % 2);
    for (let j = 0; j < itemCount; j++) {
      const type = COMPLIANCE_TYPES[(i + j) % COMPLIANCE_TYPES.length];
      const status = STATUSES[(i + j * 2) % STATUSES.length];
      const variant: 0 | 1 = (i + j) % 2 === 0 ? 0 : 1;
      const { dueDate, period } = pickComplianceDates(type, variant, today);
      const assignee = staffPool[(i + j) % staffPool.length];

      // GST Filing Review demo data: only meaningful for GST (GSTR-3B) /
      // GSTR1 items. Deterministic by index, not random — 2 of every 3 are
      // marked filed (mixing on-time and a few days late), the rest left
      // unfiled so overdue-unfiled/pending statuses show up too.
      const isGstType = type === "GST" || type === "GSTR1";
      const gstFiled = isGstType && (i + j) % 3 !== 0;
      const gstFilingDate = gstFiled
        ? new Date(dueDate.getTime() + ((i + j) % 2 === 0 ? -2 : 3) * 86_400_000)
        : null;
      const gstArn = gstFiled ? FAKE_ARN(i + j) : null;
      const gstReviewNote = gstFiled
        ? gstFilingDate!.getTime() > dueDate.getTime()
          ? `Filed ${period} a few days after the due date. Check for a late fee / interest liability and note it in the file.`
          : `Filed ${period} on or before the due date. No action needed.`
        : null;

      // ITR Filing Review demo data: only meaningful for INCOME_TAX items.
      // Simpler than GST — just Yes/No, no filing date/ARN. ~2 of every 3
      // marked filed; the rest left unfiled so overdue-unfiled/pending show.
      const isItrType = type === "INCOME_TAX";
      const itrFiled = isItrType && (i + j) % 3 !== 0;
      const itrOverdue = isItrType && dueDate.getTime() < today.getTime();
      const itrReviewNote = isItrType && (itrFiled || itrOverdue)
        ? itrFiled
          ? `ITR filed for ${period}. Filing recorded. No filing date is tracked, so timeliness isn't assessed here. No action needed.`
          : `ITR overdue for ${period}. The due date has passed and this return is not yet marked filed. Follow up urgently — penalty/best-judgment assessment risk increases the longer this stays unfiled.`
        : null;

      const item = await prisma.complianceItem.create({
        data: {
          firmId: firm.id,
          clientId: client.id,
          type,
          period,
          dueDate,
          status,
          assigneeId: assignee.id,
          ...(isGstType ? { gstFiled, gstFilingDate, gstArn, gstReviewNote } : {}),
          ...(isItrType ? { itrFiled, itrReviewNote } : {}),
        },
      });
      complianceCount++;

      // Give ~half the items a document checklist, some still pending.
      if (j === 0) {
        await prisma.documentChecklistItem.createMany({
          data: [
            { complianceItemId: item.id, label: "Sales Register", received: i % 3 !== 0 },
            { complianceItemId: item.id, label: "Purchase Register", received: i % 4 !== 0 },
            { complianceItemId: item.id, label: "Bank Statement", received: i % 2 === 0 },
          ],
        });
      }

      // One task per compliance item.
      await prisma.task.create({
        data: {
          firmId: firm.id,
          clientId: client.id,
          complianceItemId: item.id,
          title: `${type.replace("_", " ")} — ${client.name}`,
          assigneeId: assignee.id,
          status: status === "COMPLETED" ? "DONE" : "OPEN",
          priority: dueDate < new Date() ? "CRITICAL" : dueDate < daysFromNow(5) ? "HIGH" : "MEDIUM",
          dueDate,
        },
      });
      taskCount++;
    }

    // 1-2 fee entries per client — most outstanding, some already received,
    // so the dashboard's Fees Outstanding KPI and each client's Fees
    // section have real, non-zero demo data to look at immediately.
    await prisma.fee.create({
      data: {
        firmId: firm.id,
        clientId: client.id,
        description: `Professional fees — ${["GST compliance", "Annual filing", "Audit engagement", "Advisory retainer"][i % 4]}`,
        amount: 5000 + (i % 6) * 2500,
        received: i % 3 === 0,
        receivedAt: i % 3 === 0 ? daysFromNow(-15) : null,
        createdById: staffPool[i % staffPool.length].id,
      },
    });
    feeCount++;
    if (i % 2 === 0) {
      await prisma.fee.create({
        data: {
          firmId: firm.id,
          clientId: client.id,
          description: "Out-of-pocket expenses reimbursement",
          amount: 1500 + (i % 4) * 500,
          received: false,
          createdById: staffPool[(i + 1) % staffPool.length].id,
        },
      });
      feeCount++;
    }
  }

  console.log(`Done: 1 firm, 5 users, ${clients.length} clients, ${complianceCount} compliance items, ${taskCount} tasks, ${feeCount} fee entries.`);
  console.log("\nDemo login (any of these, same password):");
  console.log(`  partner@orbitdemo.test / ${demoPassword}  (PARTNER)`);
  console.log(`  manager@orbitdemo.test / ${demoPassword}  (MANAGER)`);
  console.log(`  senior@orbitdemo.test  / ${demoPassword}  (SENIOR)`);
  console.log(`  staff1@orbitdemo.test  / ${demoPassword}  (STAFF)`);
  console.log(`  staff2@orbitdemo.test  / ${demoPassword}  (STAFF)`);
}

main()
  .catch((e) => {
    console.error(e);
    process.exitCode = 1;
  })
  .finally(async () => {
    await prisma.$disconnect();
  });
