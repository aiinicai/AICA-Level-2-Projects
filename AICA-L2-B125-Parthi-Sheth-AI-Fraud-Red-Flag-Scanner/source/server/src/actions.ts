import { defineAction, z, type ActionsModule, type Ctx } from "#runtime";
import { asc, eq } from "drizzle-orm";
import * as schema from "./schema";
import { connect } from "./dots";
import { invoiceKey, readLedger, toTable, type Cell, type ImportReport } from "./reader";

/* ------------------------------------------------------------------ types */

type Txn = typeof schema.transactions.$inferSelect;
type Employee = typeof schema.employees.$inferSelect;
type Vendor = typeof schema.vendors.$inferSelect;

interface Params {
  approvalLimit: number;
  duplicateWindowDays: number;
  roundMin: number;
  unusualMultiplier: number;
  splitWindowDays: number;
  weekend: "sat_sun" | "sun";
}

const DEFAULT_PARAMS: Params = {
  approvalLimit: 50000,
  duplicateWindowDays: 30,
  roundMin: 50000,
  unusualMultiplier: 3,
  splitWindowDays: 3,
  weekend: "sat_sun",
};

type FlagType =
  | "bank_change"
  | "bank_match"
  | "sod_conflict"
  | "self_approval"
  | "gstin_mismatch"
  | "dormant_vendor"
  | "vendor_created_same_day"
  | "duplicate"
  | "split"
  | "unusual"
  | "round"
  | "weekend";

interface Flag {
  key: string;
  type: FlagType;
  severity: "Critical" | "High" | "Medium";
  score: number;
  title: string;
  reason: string;
  procedure: string;
  vendor: string;
  date: string;
  amount: number;
  txnIds: number[];
}

const TYPE_META: Record<
  FlagType,
  { label: string; score: number; procedure: string; priority?: boolean }
> = {
  bank_change: {
    label: "Bank account changed just before payment",
    score: 96,
    priority: true,
    procedure:
      "Obtain the vendor's bank-change request on letterhead, cancelled cheque / bank proof for the new account, and evidence of independent call-back verification to a known vendor number (not the number on the change request). Check who requested, entered and approved the change in the vendor master, and confirm receipt of the payment directly with the vendor. Treat as possible payment diversion until the vendor confirms.",
  },
  sod_conflict: {
    label: "SoD conflict — creator approves payment",
    score: 94,
    priority: true,
    procedure:
      "The same user created the vendor in the master and approved payments to it, so no independent check existed. Inspect vendor onboarding documents and KYC, verify the vendor physically / through independent sources, trace goods or services received, and review every payment this user created or approved. Recommend system-enforced maker–checker on vendor creation and payment approval.",
  },
  self_approval: {
    label: "Same person entered and approved",
    score: 90,
    priority: true,
    procedure:
      "The maker and the checker of the payment are the same person. Confirm from the system log whether maker-checker was switched off or bypassed. Trace the payment to the invoice, receipt of goods or services and bank advice, and obtain a review by an independent person.",
  },
  gstin_mismatch: {
    label: "GSTIN / PAN mismatch or inactive GSTIN",
    score: 92,
    priority: true,
    procedure:
      "Verify the GSTIN on the GST portal (status, legal name, registration date) and agree the PAN embedded in the GSTIN to the vendor's PAN card. If the GSTIN is inactive/cancelled or belongs to another person, input tax credit claimed on these invoices is at risk — quantify ITC, check GSTR-2B reflection, and ask why vendor onboarding did not validate GSTIN before first payment.",
  },
  dormant_vendor: {
    label: "Dormant vendor suddenly active",
    score: 90,
    priority: true,
    procedure:
      "A vendor with no transactions for over six months suddenly receiving large payments is a classic reactivation fraud pattern. Check who reactivated the vendor, whether bank details were changed during dormancy, obtain fresh KYC, and corroborate delivery of goods/services and business need. Confirm the balance and receipts directly with the vendor at independently sourced contact details.",
  },
  vendor_created_same_day: {
    label: "Vendor created and paid same day",
    score: 88,
    procedure:
      "Same-day creation and payment bypasses normal onboarding checks. Inspect the vendor creation approval, KYC, GSTIN/PAN verification and bank proof, and whether urgency was documented. Trace the purchase order, receipt of goods/services and who approved bypassing the usual lead time.",
  },
  bank_match: {
    label: "Vendor–employee bank match",
    score: 95,
    procedure:
      "Verify vendor master creation and approval, obtain vendor KYC and bank proof independently, check who created/changed the vendor bank details, and confirm whether the employee had any role in vendor onboarding or payment approval. Escalate before confronting anyone.",
  },
  duplicate: {
    label: "Duplicate payment",
    score: 85,
    procedure:
      "Trace both payments to the original invoice, goods/service receipt and approval. Check whether the second payment was reversed or adjusted, and confirm the outstanding balance directly with the vendor.",
  },
  split: {
    label: "Split payments below approval limit",
    score: 75,
    procedure:
      "Inspect the underlying purchase order and invoices: were these genuinely separate supplies, or one requirement split to stay below the approval limit? Check who approved each payment and whether the approver saw the total.",
  },
  unusual: {
    label: "Unusual amount for vendor",
    score: 65,
    procedure:
      "Agree the amount to contract/PO and proof of delivery or service completion. Ask management for the business reason for the spike and check for a matching credit note or reversal after period-end.",
  },
  round: {
    label: "Round-amount payment",
    score: 40,
    procedure:
      "Round amounts are common for advances and retainers, so first agree to the agreement/advance terms. Flag for follow-up only if there is no supporting computation or the advance was never adjusted.",
  },
  weekend: {
    label: "Weekend / holiday entry",
    score: 35,
    procedure:
      "Check who posted the entry and whether weekend posting is normal for this process. Corroborate with bank statement value date and approval timestamps; look for backdating.",
  },
};

// Same date every year. Festivals that move each year are not included.
const HOLIDAYS: Record<string, string> = {
  "01-01": "New Year's Day",
  "01-26": "Republic Day",
  "08-15": "Independence Day",
  "10-02": "Gandhi Jayanti",
  "12-25": "Christmas Day",
};

/* ------------------------------------------------------- dummy demo data */

function mulberry32(seed: number) {
  return () => {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const EMPLOYEES: Array<{ name: string; role: string; bankAccount: string }> = [
  { name: "Rohit Verma", role: "Accounts Executive", bankAccount: "50100234567890" },
  { name: "Sneha Patil", role: "Purchase Officer", bankAccount: "50100987654321" },
  { name: "Amit Desai", role: "Finance Manager", bankAccount: "50100112233445" },
  { name: "Priya Nair", role: "Accounts Executive", bankAccount: "50100556677889" },
  { name: "Karan Shah", role: "Store In-charge", bankAccount: "50100990011223" },
  { name: "Meera Joshi", role: "HR Executive", bankAccount: "50100334455667" },
  { name: "Vikram Singh", role: "Operations Head", bankAccount: "50100778899001" },
  { name: "Anita Rao", role: "Admin Officer", bankAccount: "50100223344556" },
];

interface VendorProfile {
  name: string;
  bank: string;
  min: number;
  max: number;
  count: number;
  prefix: string;
  narration: string;
  // Vendor-master fields used by the master-data checks.
  createdDate: string;
  createdBy: string;
  gstin: string;
  pan: string;
  gstStatus: string;
  previousBankAccount?: string;
  bankChangedDate?: string;
  lastActiveDate: string;
}

const VENDORS: VendorProfile[] = [
  { name: "Aarav Packaging", bank: "60200123456701", min: 28000, max: 46000, count: 9, prefix: "AP", narration: "Packaging material supply", createdDate: "2023-04-17", createdBy: "Sneha Patil", gstin: "24AAECA4821F1Z5", pan: "AAECA4821F", gstStatus: "active", lastActiveDate: "2026-09-24" },
  { name: "BrightLine Logistics", bank: "60200123456702", min: 118000, max: 212000, count: 8, prefix: "BL", narration: "Freight and transport charges", createdDate: "2022-11-08", createdBy: "Priya Nair", gstin: "24AABCB7392K1Z8", pan: "AABCB7392K", gstStatus: "active", lastActiveDate: "2026-09-29" },
  { name: "Crescent IT Services", bank: "60200123456703", min: 176000, max: 264000, count: 7, prefix: "CIT", narration: "IT support and AMC charges", createdDate: "2023-01-23", createdBy: "Anita Rao", gstin: "24AAICC2048P1Z3", pan: "AAICC2048P", gstStatus: "active", lastActiveDate: "2026-09-21" },
  { name: "Delta Office Supplies", bank: "50100987654321", min: 9000, max: 21000, count: 6, prefix: "DOS", narration: "Office stationery and supplies", createdDate: "2025-06-10", createdBy: "Sneha Patil", gstin: "24AAFCD9156R1Z6", pan: "AAFCD9156R", gstStatus: "active", lastActiveDate: "2026-09-26" },
  { name: "EverNest Facilities", bank: "60200123456705", min: 54000, max: 88000, count: 8, prefix: "ENF", narration: "Housekeeping and facility services", createdDate: "2023-08-14", createdBy: "Priya Nair", gstin: "24AAGCE3317T1Z9", pan: "AAGCE3317T", gstStatus: "active", lastActiveDate: "2026-09-28" },
  { name: "Falcon Steel Traders", bank: "60200123456706", min: 72000, max: 138000, count: 8, prefix: "FS", narration: "Steel material purchase", createdDate: "2022-05-30", createdBy: "Sneha Patil", gstin: "24AAFCF6084M1Z2", pan: "AAFCF6084M", gstStatus: "active", lastActiveDate: "2026-09-23" },
  { name: "GreenLeaf Catering", bank: "60200123456707", min: 26000, max: 48000, count: 8, prefix: "GL", narration: "Canteen catering services", createdDate: "2024-02-12", createdBy: "Anita Rao", gstin: "24AAHCG1275N1Z7", pan: "AAHCG1275N", gstStatus: "active", lastActiveDate: "2026-09-25" },
  { name: "Horizon Travels", bank: "60200123456708", min: 34000, max: 72000, count: 7, prefix: "HT", narration: "Employee travel bookings", createdDate: "2023-10-09", createdBy: "Priya Nair", gstin: "24AAICH8459Q1Z4", pan: "AAICH8459Q", gstStatus: "active", lastActiveDate: "2026-09-22" },
  { name: "Indigo Print Works", bank: "60200123456709", min: 14000, max: 32000, count: 7, prefix: "IPW", narration: "Printing and stationery", createdDate: "2024-07-01", createdBy: "Sneha Patil", gstin: "24AAFCI5623S1Z1", pan: "AAFCI5623S", gstStatus: "active", lastActiveDate: "2026-09-27" },
  { name: "Jain Hardware Co", bank: "60200123456710", min: 22000, max: 54000, count: 8, prefix: "JH", narration: "Hardware and spares", createdDate: "2022-09-19", createdBy: "Anita Rao", gstin: "24AAGCJ9981D1Z6", pan: "AAGCJ9981D", gstStatus: "active", lastActiveDate: "2026-09-24" },
  { name: "Kavya Consultancy", bank: "50100234567890", min: 45000, max: 78000, count: 5, prefix: "KC", narration: "Consultancy services", createdDate: "2026-08-19", createdBy: "Rohit Verma", gstin: "24AAHCK4416E1Z8", pan: "AAHCK4416E", gstStatus: "active", lastActiveDate: "2026-09-28" },
  { name: "Lotus Electricals", bank: "60200123456712", min: 24000, max: 44000, count: 8, prefix: "LE", narration: "Electrical material and repairs", createdDate: "2023-03-06", createdBy: "Priya Nair", gstin: "24AAECL7730G1Z5", pan: "AAECL7730G", gstStatus: "active", lastActiveDate: "2026-09-29" },
  { name: "Metro Courier", bank: "60200123456713", min: 6000, max: 14000, count: 9, prefix: "MC", narration: "Courier and dispatch charges", createdDate: "2024-05-20", createdBy: "Sneha Patil", gstin: "24AAFCM2294H1Z9", pan: "AAFCM2294H", gstStatus: "active", lastActiveDate: "2026-09-30" },
  { name: "NovaSoft Solutions", bank: "60200123456714", min: 38000, max: 62000, count: 8, prefix: "NS", narration: "Software subscription and support", createdDate: "2023-12-11", createdBy: "Anita Rao", gstin: "24AAGCN6608J1Z3", pan: "AAGCN6608J", gstStatus: "active", lastActiveDate: "2026-09-23" },
  // Planted master-data patterns (payments planted manually below).
  { name: "Vertex Components", bank: "60200123456721", min: 0, max: 0, count: 0, prefix: "VC", narration: "Electronic components supply", createdDate: "2024-03-12", createdBy: "Priya Nair", gstin: "24AAECV1187L1Z6", pan: "AAECV1187L", gstStatus: "active", previousBankAccount: "60200123456720", bankChangedDate: "2026-12-14", lastActiveDate: "2026-09-26" },
  { name: "Sahara Trading Co", bank: "60200123456722", min: 0, max: 0, count: 0, prefix: "ST", narration: "General trading supplies", createdDate: "2022-06-15", createdBy: "Anita Rao", gstin: "24AAFCS5542B1Z7", pan: "AAFCS5542B", gstStatus: "active", lastActiveDate: "2025-08-20" },
  { name: "QuickServe Manpower", bank: "60200123456723", min: 0, max: 0, count: 0, prefix: "QS", narration: "Manpower supply services", createdDate: "2024-09-02", createdBy: "Sneha Patil", gstin: "24AAGCQ8823K1Z4", pan: "AAGCQ8823K", gstStatus: "inactive", lastActiveDate: "2026-09-25" },
  { name: "Orbit Stationery", bank: "60200123456724", min: 0, max: 0, count: 0, prefix: "OS", narration: "Stationery and consumables", createdDate: "2023-11-20", createdBy: "Priya Nair", gstin: "24AAFCO3371C1Z8", pan: "AAEPO3371C", gstStatus: "active", lastActiveDate: "2026-09-24" },
  { name: "NexGen Traders", bank: "60200123456725", min: 0, max: 0, count: 0, prefix: "NG", narration: "Trading goods supply", createdDate: "2026-12-11", createdBy: "Rohit Verma", gstin: "27AAHCN9910P1Z2", pan: "AAHCN9910P", gstStatus: "active", lastActiveDate: "" },
  // Ordinary vendors with nothing planted, so the demo also shows clean results.
  { name: "Pearl Stationers", bank: "60200123456731", min: 8000, max: 19000, count: 7, prefix: "PS", narration: "Office supplies", createdDate: "2023-02-14", createdBy: "Sneha Patil", gstin: "24AAFCP1122A1Z4", pan: "AAFCP1122A", gstStatus: "active", lastActiveDate: "2026-09-22" },
  { name: "Ridge Security Services", bank: "60200123456732", min: 61000, max: 79000, count: 6, prefix: "RS", narration: "Security services", createdDate: "2022-08-03", createdBy: "Anita Rao", gstin: "24AAGCR3344B1Z6", pan: "AAGCR3344B", gstStatus: "active", lastActiveDate: "2026-09-29" },
  { name: "Sunrise Packaging", bank: "60200123456733", min: 31000, max: 58000, count: 8, prefix: "SP", narration: "Cartons and labels", createdDate: "2023-05-25", createdBy: "Priya Nair", gstin: "24AAHCS5566C1Z2", pan: "AAHCS5566C", gstStatus: "active", lastActiveDate: "2026-09-25" },
  { name: "Trident Calibration", bank: "60200123456734", min: 12000, max: 26000, count: 5, prefix: "TC", narration: "Instrument calibration", createdDate: "2024-01-16", createdBy: "Sneha Patil", gstin: "24AAICT7788D1Z9", pan: "AAICT7788D", gstStatus: "active", lastActiveDate: "2026-09-18" },
  { name: "Umang Water Supply", bank: "60200123456735", min: 5000, max: 11000, count: 8, prefix: "UW", narration: "Drinking water supply", createdDate: "2022-12-07", createdBy: "Anita Rao", gstin: "24AAJCU9900E1Z1", pan: "AAJCU9900E", gstStatus: "active", lastActiveDate: "2026-09-30" },
  // Planted: two managers who approve each other's entries for one vendor.
  { name: "Zenith Repairs", bank: "60200123456736", min: 0, max: 0, count: 0, prefix: "ZR", narration: "Machine repairs", createdDate: "2024-04-22", createdBy: "Sneha Patil", gstin: "24AAKCZ2211F1Z3", pan: "AAKCZ2211F", gstStatus: "active", lastActiveDate: "2026-09-20" },
];

type NewTxn = typeof schema.transactions.$inferInsert;

function iso(d: Date): string {
  return d.toISOString().slice(0, 10);
}

function buildDummyLedger(): NewTxn[] {
  const rand = mulberry32(20270101);
  const txns: NewTxn[] = [];
  const enteredByPool = ["Rohit Verma", "Priya Nair", "Amit Desai", "Sneha Patil"];
  // Normal approvals sit with managers who never create vendors, so the
  // SoD check only fires on the planted conflicts.
  const approvedByPool = ["Amit Desai", "Vikram Singh"];
  const modes = ["NEFT", "RTGS", "IMPS", "UPI"];

  // Dates reserved for planted patterns, per vendor, so normal traffic
  // does not accidentally create extra flags on those days.
  const reserved = new Set<string>([
    "Aarav Packaging|2026-12-17",
    "Lotus Electricals|2026-11-25",
    "BrightLine Logistics|2026-11-10",
    "BrightLine Logistics|2026-11-16",
    "Falcon Steel Traders|2026-12-08",
    "Falcon Steel Traders|2026-12-15",
    "GreenLeaf Catering|2026-10-20",
    "GreenLeaf Catering|2026-10-22",
    "Kavya Consultancy|2026-11-14",
    "NovaSoft Solutions|2026-12-21",
    "Metro Courier|2026-11-30",
    "Metro Courier|2026-10-18",
    "Indigo Print Works|2026-12-05",
    "Jain Hardware Co|2026-12-25",
    "Horizon Travels|2026-11-19",
    "Crescent IT Services|2026-12-10",
    "EverNest Facilities|2026-10-28",
  ]);

  for (const v of VENDORS) {
    const usedAmounts = new Set<number>();
    const usedDates: number[] = [];
    let made = 0;
    let guard = 0;
    while (made < v.count && guard < 400) {
      guard++;
      const dayOffset = Math.floor(rand() * 91); // 1 Oct – 30 Dec 2026
      const d = new Date(Date.UTC(2026, 9, 1 + dayOffset));
      const dow = d.getUTCDay();
      if (dow === 0 || dow === 6) continue;
      const dateStr = iso(d);
      if (HOLIDAYS[dateStr.slice(5)]) continue;
      if (reserved.has(`${v.name}|${dateStr}`)) continue;
      if (usedDates.some((u) => Math.abs(u - dayOffset) < 4)) continue;
      let amount = Math.round(v.min + rand() * (v.max - v.min));
      amount = amount - (amount % 10) + (1 + Math.floor(rand() * 9));
      if (amount % 1000 === 0) amount += 37;
      if (usedAmounts.has(amount)) continue;
      usedAmounts.add(amount);
      usedDates.push(dayOffset);
      made++;
      const invoice = `${v.prefix}-${1000 + Math.floor(rand() * 900)}`, mode = modes[Math.floor(rand() * modes.length)] ?? "NEFT";
      const maker = enteredByPool[Math.floor(rand() * enteredByPool.length)] ?? "Priya Nair";
      const picked = approvedByPool[Math.floor(rand() * approvedByPool.length)] ?? "Amit Desai";
      txns.push({
        date: dateStr,
        vendor: v.name,
        invoiceNo: invoice,
        amount,
        bankAccount: v.bank,
        paymentMode: mode,
        enteredBy: maker,
        approvedBy: picked === maker ? "Vikram Singh" : picked, // normal traffic respects maker-checker
        narration: v.narration,
      });
    }
  }

  const plant = (
    date: string,
    vendor: string,
    invoiceNo: string,
    amount: number,
    enteredBy: string,
    narration: string,
    opts: { bank?: string; approvedBy?: string } = {},
  ) => {
    const profile = VENDORS.find((v) => v.name === vendor);
    txns.push({
      date,
      vendor,
      invoiceNo,
      amount,
      bankAccount: opts.bank ?? profile?.bank ?? "60200123456799",
      paymentMode: "NEFT",
      enteredBy,
      approvedBy: opts.approvedBy ?? "Amit Desai",
      narration,
    });
  };

  // Duplicate payments — same invoice paid twice.
  plant("2026-11-10", "BrightLine Logistics", "BL-1042", 184500, "Rohit Verma", "Freight and transport charges");
  plant("2026-11-16", "BrightLine Logistics", "BL-1042", 184500, "Rohit Verma", "Freight and transport charges");
  plant("2026-12-08", "Falcon Steel Traders", "FS-2210", 96750, "Priya Nair", "Steel material purchase");
  plant("2026-12-15", "Falcon Steel Traders", "FS-2210", 96750, "Priya Nair", "Steel material purchase");
  // Possible duplicate — same amount, different invoice numbers, 2 days apart.
  plant("2026-10-20", "GreenLeaf Catering", "GL-881", 42360, "Sneha Patil", "Canteen catering services");
  plant("2026-10-22", "GreenLeaf Catering", "GL-884", 42360, "Sneha Patil", "Canteen catering services");

  // Split payments — each below the ₹50,000 approval limit, same day.
  plant("2026-12-17", "Aarav Packaging", "AP-3111", 48500, "Rohit Verma", "Packaging material supply");
  plant("2026-12-17", "Aarav Packaging", "AP-3112", 49200, "Rohit Verma", "Packaging material supply");
  plant("2026-12-17", "Aarav Packaging", "AP-3113", 47900, "Rohit Verma", "Packaging material supply");
  plant("2026-12-17", "Aarav Packaging", "AP-3114", 49800, "Rohit Verma", "Packaging material supply");
  plant("2026-11-25", "Lotus Electricals", "LE-2091", 49400, "Sneha Patil", "Electrical material and repairs");
  plant("2026-11-25", "Lotus Electricals", "LE-2092", 48900, "Sneha Patil", "Electrical material and repairs");
  plant("2026-11-25", "Lotus Electricals", "LE-2093", 49700, "Sneha Patil", "Electrical material and repairs");

  // Vendor sharing an employee's bank account + round + Saturday.
  // Rohit also created Kavya in the vendor master and approves this
  // payment himself — a segregation-of-duties conflict.
  plant("2026-11-14", "Kavya Consultancy", "KC-77", 200000, "Rohit Verma", "Consultancy services — special project", { approvedBy: "Rohit Verma" });

  // Round amounts.
  plant("2026-11-19", "Horizon Travels", "HT-552", 150000, "Anita Rao", "Advance for group travel booking");
  plant("2026-12-10", "Crescent IT Services", "CIT-901", 300000, "Amit Desai", "Annual IT AMC advance");
  plant("2026-10-28", "EverNest Facilities", "ENF-640", 100000, "Priya Nair", "Facility services advance");

  // Weekend / holiday entries.
  plant("2026-10-18", "Metro Courier", "MC-1180", 18420, "Rohit Verma", "Courier and dispatch charges");
  plant("2026-12-05", "Indigo Print Works", "IPW-733", 36750, "Rohit Verma", "Printing and stationery");
  plant("2026-12-25", "Jain Hardware Co", "JH-1905", 58240, "Sneha Patil", "Hardware and spares — urgent");

  // Unusual amounts vs the vendor's own history.
  plant("2026-12-21", "NovaSoft Solutions", "NS-4410", 485320, "Rohit Verma", "Software licence — enterprise upgrade");
  plant("2026-11-30", "Metro Courier", "MC-1299", 92480, "Priya Nair", "Courier and dispatch charges");

  // Bank account changed just before payment: Vertex was paid into its
  // old account through November; the master bank account changed on
  // 14 Dec and a large payment went to the new account two days later.
  plant("2026-10-14", "Vertex Components", "VC-1180", 214630, "Priya Nair", "Electronic components supply", { bank: "60200123456720" });
  plant("2026-11-04", "Vertex Components", "VC-1215", 238410, "Priya Nair", "Electronic components supply", { bank: "60200123456720" });
  plant("2026-11-26", "Vertex Components", "VC-1249", 196875, "Sneha Patil", "Electronic components supply", { bank: "60200123456720" });
  plant("2026-12-16", "Vertex Components", "VC-1271", 328450, "Rohit Verma", "Electronic components supply");
  plant("2026-12-22", "Vertex Components", "VC-1288", 187320, "Rohit Verma", "Electronic components supply");

  // Dormant vendor suddenly active: Sahara last transacted in Aug 2025,
  // then received two large payments in Dec 2026.
  plant("2026-12-09", "Sahara Trading Co", "ST-441", 584320, "Rohit Verma", "General trading supplies");
  plant("2026-12-18", "Sahara Trading Co", "ST-447", 296750, "Priya Nair", "General trading supplies");

  // Inactive GSTIN (QuickServe) and GSTIN/PAN mismatch (Orbit) — the
  // master data carries the defect; payments run normally all quarter.
  plant("2026-10-09", "QuickServe Manpower", "QS-310", 74250, "Sneha Patil", "Manpower supply services");
  plant("2026-11-06", "QuickServe Manpower", "QS-338", 81640, "Sneha Patil", "Manpower supply services");
  plant("2026-12-04", "QuickServe Manpower", "QS-365", 69380, "Priya Nair", "Manpower supply services");
  plant("2026-12-23", "QuickServe Manpower", "QS-392", 88910, "Sneha Patil", "Manpower supply services");
  plant("2026-10-21", "Orbit Stationery", "OS-512", 28640, "Priya Nair", "Stationery and consumables");
  plant("2026-11-18", "Orbit Stationery", "OS-540", 31275, "Priya Nair", "Stationery and consumables");
  plant("2026-12-14", "Orbit Stationery", "OS-571", 26940, "Sneha Patil", "Stationery and consumables");

  // Vendor created and paid the same day, created and approved by the
  // same user (SoD conflict as well).
  plant("2026-12-11", "NexGen Traders", "NG-101", 245680, "Rohit Verma", "Trading goods supply", { approvedBy: "Rohit Verma" });
  plant("2026-12-21", "NexGen Traders", "NG-118", 187340, "Rohit Verma", "Trading goods supply", { approvedBy: "Rohit Verma" });

  // Two managers approve each other's entries for the same vendor.
  plant("2026-10-13", "Zenith Repairs", "ZR-201", 41260, "Vikram Singh", "Machine repairs", { approvedBy: "Amit Desai" });
  plant("2026-10-29", "Zenith Repairs", "ZR-214", 38740, "Amit Desai", "Machine repairs", { approvedBy: "Vikram Singh" });
  plant("2026-11-17", "Zenith Repairs", "ZR-226", 44980, "Vikram Singh", "Machine repairs", { approvedBy: "Amit Desai" });
  plant("2026-12-03", "Zenith Repairs", "ZR-239", 36590, "Amit Desai", "Machine repairs", { approvedBy: "Vikram Singh" });
  plant("2026-12-22", "Zenith Repairs", "ZR-251", 43170, "Vikram Singh", "Machine repairs", { approvedBy: "Amit Desai" });

  return txns.sort((a, b) => a.date.localeCompare(b.date));
}

/* ------------------------------------------------------------ rule engine */

function median(values: number[]): number {
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  if (sorted.length % 2 === 1) return sorted[mid] ?? 0;
  return ((sorted[mid - 1] ?? 0) + (sorted[mid] ?? 0)) / 2;
}

function daysBetween(a: string, b: string): number {
  const ms =
    new Date(`${b}T00:00:00Z`).getTime() - new Date(`${a}T00:00:00Z`).getTime();
  return Math.round(ms / 86400000);
}

function inr(n: number): string {
  return `₹${Math.round(n).toLocaleString("en-IN")}`;
}

function maskAccount(acct: string): string {
  return acct.length > 4 ? `••${acct.slice(-4)}` : acct;
}

function severityFor(score: number): Flag["severity"] {
  if (score >= 85) return "Critical";
  if (score >= 60) return "High";
  return "Medium";
}

const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

function runRules(txns: Txn[], employees: Employee[], vendors: Vendor[], p: Params): Flag[] {
  const flags: Flag[] = [];
  const push = (
    type: FlagType,
    key: string,
    title: string,
    reason: string,
    vendor: string,
    date: string,
    amount: number,
    txnIds: number[],
    scoreBoost = 0,
  ) => {
    const score = Math.min(100, TYPE_META[type].score + scoreBoost);
    flags.push({
      key,
      type,
      severity: severityFor(score),
      score,
      title,
      reason,
      procedure: TYPE_META[type].procedure,
      vendor,
      date,
      amount,
      txnIds,
    });
  };

  const paymentsByVendor = new Map<string, Txn[]>();
  for (const t of txns) {
    paymentsByVendor.set(t.vendor, [...(paymentsByVendor.get(t.vendor) ?? []), t]);
  }
  for (const list of paymentsByVendor.values()) {
    list.sort((a, b) => a.date.localeCompare(b.date) || a.id - b.id);
  }
  const vendorMaster = new Map(vendors.map((v) => [v.name, v]));

  // 1. Bank account changed just before payment (priority check).
  // Master-data version: change date known. Fallback: the account paid
  // into changes inside the ledger after a run of payments to one account.
  for (const [vendor, list] of paymentsByVendor) {
    const master = vendorMaster.get(vendor);
    if (master && DATE_RE.test(master.bankChangedDate)) {
      const after = list.filter((t) => t.date >= master.bankChangedDate);
      const first = after[0];
      if (first) {
        const gap = daysBetween(master.bankChangedDate, first.date);
        if (gap <= 10) {
          const window = after.filter((t) => daysBetween(master.bankChangedDate, t.date) <= 14);
          const total = window.reduce((s, t) => s + t.amount, 0);
          push(
            "bank_change",
            `bankchange:${vendor}`,
            `${vendor} bank account changed ${gap} day${gap === 1 ? "" : "s"} before a ${inr(first.amount)} payment`,
            `The vendor-master bank account for ${vendor} was changed on ${master.bankChangedDate} (from ${maskAccount(master.previousBankAccount || "—")} to ${maskAccount(first.bankAccount)}), and ${window.length} payment(s) totalling ${inr(total)} were paid to the new account within 14 days, starting ${first.date}. A bank change immediately before payment is the classic payment-diversion pattern — the change request itself must be verified independently.`,
            vendor,
            first.date,
            total,
            window.map((t) => t.id),
            gap <= 3 ? 2 : 0,
          );
          continue;
        }
      }
    }
    // Ledger inference when no master change date is available.
    const seenAccounts = new Set<string>();
    let previousAccount = "";
    for (const t of list) {
      if (previousAccount && t.bankAccount !== previousAccount && !seenAccounts.has(t.bankAccount)) {
        const priorCount = list.filter((x) => x.date < t.date).length;
        if (priorCount >= 2) {
          push(
            "bank_change",
            `bankchange-inferred:${vendor}`,
            `${vendor} suddenly paid into a different bank account`,
            `After ${priorCount} payments to account ${maskAccount(previousAccount)}, the ${inr(t.amount)} payment to ${vendor} on ${t.date} (invoice ${t.invoiceNo}) went to a new account ${maskAccount(t.bankAccount)}. No bank-change date is in the vendor master, so verify when and on whose request the account was changed.`,
            vendor,
            t.date,
            t.amount,
            [t.id],
            -6,
          );
          break;
        }
      }
      seenAccounts.add(t.bankAccount);
      previousAccount = t.bankAccount;
    }
  }

  // 2. SoD conflict: user who created the vendor also approves payments.
  for (const v of vendors) {
    if (!v.createdBy) continue;
    const list = (paymentsByVendor.get(v.name) ?? []).filter(
      (t) => t.approvedBy && t.approvedBy === v.createdBy,
    );
    if (list.length === 0) continue;
    const total = list.reduce((s, t) => s + t.amount, 0);
    const first = list[0];
    if (!first) continue;
    push(
      "sod_conflict",
      `sod:${v.name}|${v.createdBy}`,
      `${v.createdBy} created ${v.name} and approved its payments`,
      `${v.createdBy} created vendor ${v.name} in the master${DATE_RE.test(v.createdDate) ? ` on ${v.createdDate}` : ""} and also approved ${list.length} payment(s) to it totalling ${inr(total)} (first on ${first.date}, invoice ${first.invoiceNo}). Maker and checker are the same person, so a fictitious or diverted vendor would face no independent check.`,
      v.name,
      first.date,
      total,
      list.map((t) => t.id),
    );
  }

  // Maker and checker of a payment are the same person (per vendor and person).
  const self = new Map<string, Txn[]>();
  for (const t of txns) if (t.enteredBy && t.enteredBy === t.approvedBy) self.set(`${t.vendor}|${t.enteredBy}`, [...(self.get(`${t.vendor}|${t.enteredBy}`) ?? []), t]);
  for (const [k, list] of self) {
    const person = k.split("|")[1] ?? "", first = list[0];
    if (!first) continue;
    const total = list.reduce((s, t) => s + t.amount, 0);
    push("self_approval", `self:${k}`, `${person} entered and approved ${list.length === 1 ? "a payment" : `${list.length} payments`} to ${first.vendor}`,
      `${person} is recorded as both maker and checker for ${list.length} payment(s) totalling ${inr(total)} to ${first.vendor} (first on ${first.date}, invoice ${first.invoiceNo}). No second person checked ${list.length === 1 ? "it" : "them"}.`,
      first.vendor, first.date, total, list.map((t) => t.id));
  }

  // 3. GSTIN / PAN mismatch or inactive GSTIN.
  const GSTIN_RE = /^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;
  for (const v of vendors) {
    const list = paymentsByVendor.get(v.name) ?? [];
    if (list.length === 0) continue;
    const issues: string[] = [];
    const gstin = v.gstin.trim().toUpperCase();
    const pan = v.pan.trim().toUpperCase();
    const inactive = v.gstStatus !== "" && !/^(active|regular|valid)$/i.test(v.gstStatus.trim());
    if (inactive) {
      issues.push(`the GSTIN ${gstin || "(not recorded)"} is marked ${v.gstStatus} in the vendor master`);
    }
    if (gstin && !GSTIN_RE.test(gstin)) {
      issues.push(`the GSTIN ${gstin} does not follow the valid 15-character format`);
    } else if (gstin && pan && gstin.slice(2, 12) !== pan) {
      issues.push(
        `the PAN embedded in GSTIN ${gstin} is ${gstin.slice(2, 12)}, but the vendor-master PAN is ${pan}`,
      );
    }
    if (issues.length === 0) continue;
    const total = list.reduce((s, t) => s + t.amount, 0);
    const first = list[0];
    if (!first) continue;
    push(
      "gstin_mismatch",
      `gstin:${v.name}`,
      `${v.name} — ${inactive ? "inactive GSTIN" : "GSTIN/PAN mismatch"}`,
      `${list.length} payment(s) totalling ${inr(total)} were made to ${v.name} while ${issues.join(" and ")}. Input tax credit on these invoices is at risk, and the mismatch suggests vendor onboarding never validated the GSTIN against the PAN.`,
      v.name,
      first.date,
      total,
      list.map((t) => t.id),
      issues.length > 1 ? 3 : 0,
    );
  }

  // 4. Dormant vendor suddenly active (priority check).
  for (const [vendor, list] of paymentsByVendor) {
    const first = list[0];
    if (!first) continue;
    const master = vendorMaster.get(vendor);
    let flagged = false;
    if (
      master &&
      DATE_RE.test(master.lastActiveDate) &&
      (!DATE_RE.test(master.createdDate) || master.createdDate <= master.lastActiveDate)
    ) {
      const gap = daysBetween(master.lastActiveDate, first.date);
      if (gap > 180) {
        const window = list.filter((t) => daysBetween(first.date, t.date) <= 30);
        const total = window.reduce((s, t) => s + t.amount, 0);
        const months = Math.round(gap / 30);
        push(
          "dormant_vendor",
          `dormant:${vendor}`,
          `${vendor} dormant for ~${months} months, then paid ${inr(total)}`,
          `${vendor} last transacted on ${master.lastActiveDate} and had no payments for ${gap} days, then received ${window.length} payment(s) totalling ${inr(total)} starting ${first.date}. Reactivating a dormant vendor is a known route to fictitious payments, especially if bank details changed during dormancy.`,
          vendor,
          first.date,
          total,
          window.map((t) => t.id),
          gap > 365 ? 2 : 0,
        );
        flagged = true;
      }
    }
    if (!flagged) {
      // In-ledger dormancy: a gap of over six months between payments.
      for (let i = 1; i < list.length; i++) {
        const prev = list[i - 1];
        const cur = list[i];
        if (!prev || !cur) continue;
        const gap = daysBetween(prev.date, cur.date);
        if (gap > 180) {
          const window = list.slice(i).filter((t) => daysBetween(cur.date, t.date) <= 30);
          const total = window.reduce((s, t) => s + t.amount, 0);
          push(
            "dormant_vendor",
            `dormant-ledger:${vendor}:${cur.date}`,
            `${vendor} inactive for ${gap} days, then paid ${inr(total)}`,
            `No payments to ${vendor} between ${prev.date} and ${cur.date} (${gap} days), then ${window.length} payment(s) totalling ${inr(total)} within 30 days. Verify who reactivated the vendor and corroborate the supplies.`,
            vendor,
            cur.date,
            total,
            window.map((t) => t.id),
          );
          break;
        }
      }
    }
  }

  // 5. Vendor created and paid the same day.
  for (const v of vendors) {
    if (!DATE_RE.test(v.createdDate)) continue;
    const list = paymentsByVendor.get(v.name) ?? [];
    const sameDay = list.filter((t) => t.date === v.createdDate);
    if (sameDay.length === 0) continue;
    const total = sameDay.reduce((s, t) => s + t.amount, 0);
    const later = list.filter((t) => t.date > v.createdDate);
    const laterTotal = later.reduce((s, t) => s + t.amount, 0);
    push(
      "vendor_created_same_day",
      `created-same-day:${v.name}`,
      `${v.name} created and paid ${inr(total)} on the same day`,
      `${v.name} was created in the vendor master on ${v.createdDate}${v.createdBy ? ` by ${v.createdBy}` : ""} and paid ${inr(total)} the same day (invoice ${sameDay[0]?.invoiceNo ?? "—"})${later.length ? `, followed by ${later.length} more payment(s) totalling ${inr(laterTotal)}` : ""}. Same-day creation and payment leaves no time for KYC, GSTIN or bank verification.`,
      v.name,
      v.createdDate,
      total,
      sameDay.map((t) => t.id),
    );
  }

  // 6. Vendor–employee bank account match (grouped per vendor+employee).
  const empByAccount = new Map(employees.map((e) => [e.bankAccount, e]));
  const bankGroups = new Map<string, Txn[]>();
  for (const t of txns) {
    const emp = empByAccount.get(t.bankAccount);
    if (!emp) continue;
    const k = `${t.vendor}|${emp.name}`;
    bankGroups.set(k, [...(bankGroups.get(k) ?? []), t]);
  }
  for (const [k, group] of bankGroups) {
    const [vendor = "", empName = ""] = k.split("|");
    const emp = employees.find((e) => e.name === empName);
    const total = group.reduce((s, t) => s + t.amount, 0);
    const first = group[0];
    if (!first) continue;
    push(
      "bank_match",
      `bank:${k}`,
      `${vendor} is paid into ${empName}'s bank account`,
      `${group.length} payment(s) totalling ${inr(total)} to ${vendor} went to account ${maskAccount(first.bankAccount)}, which matches employee ${empName} (${emp?.role ?? "employee"}). A vendor sharing an employee's bank account is a classic shell-vendor / diversion indicator.`,
      vendor,
      first.date,
      total,
      group.map((t) => t.id),
    );
  }

  // 2. Duplicate payments.
  const byVendorAmount = new Map<string, Txn[]>();
  for (const t of txns) {
    const k = `${t.vendor}|${t.amount}`;
    byVendorAmount.set(k, [...(byVendorAmount.get(k) ?? []), t]);
  }
  for (const group of byVendorAmount.values()) {
    if (group.length < 2) continue;
    const sorted = [...group].sort((a, b) => a.date.localeCompare(b.date));
    for (let i = 1; i < sorted.length; i++) {
      const prev = sorted[i - 1];
      const cur = sorted[i];
      if (!prev || !cur) continue;
      const gap = daysBetween(prev.date, cur.date);
      const sameInvoice = invoiceKey(prev.invoiceNo) !== "" && invoiceKey(prev.invoiceNo) === invoiceKey(cur.invoiceNo);
      // The same invoice is a duplicate whenever it is paid again; the window applies only to different invoices.
      if (gap > p.duplicateWindowDays && !sameInvoice) continue;
      push(
        "duplicate",
        `dup:${prev.id}:${cur.id}`,
        sameInvoice
          ? `Invoice ${cur.invoiceNo} paid twice — ${cur.vendor}`
          : `Possible duplicate — ${cur.vendor} paid ${inr(cur.amount)} twice`,
        sameInvoice
          ? `${inr(cur.amount)} was paid to ${cur.vendor} against invoice ${cur.invoiceNo} on ${prev.date} and again on ${cur.date} (${gap} days later). Same vendor, same invoice, same amount.`
          : `${inr(cur.amount)} was paid to ${cur.vendor} on ${prev.date} (invoice ${prev.invoiceNo}) and again on ${cur.date} (invoice ${cur.invoiceNo}), ${gap} days apart. Identical amounts with different invoice numbers can be a re-submitted bill.`,
        cur.vendor,
        cur.date,
        cur.amount,
        [prev.id, cur.id],
        sameInvoice ? 5 : -5,
      );
    }
  }

  // Same invoice paid again for a slightly different amount (within 5%).
  const byInvoice = new Map<string, Txn[]>();
  for (const t of txns) { const k = invoiceKey(t.invoiceNo); if (k) byInvoice.set(`${t.vendor}|${k}`, [...(byInvoice.get(`${t.vendor}|${k}`) ?? []), t]); }
  for (const group of byInvoice.values()) {
    const sorted = [...group].sort((a, b) => a.date.localeCompare(b.date));
    for (let i = 1; i < sorted.length; i++) {
      const prev = sorted[i - 1], cur = sorted[i];
      if (!prev || !cur || prev.amount === cur.amount || Math.abs(prev.amount - cur.amount) > 0.05 * Math.max(prev.amount, cur.amount)) continue;
      push("duplicate", `neardup:${prev.id}:${cur.id}`, `Invoice ${cur.invoiceNo} paid twice for slightly different amounts — ${cur.vendor}`,
        `${cur.vendor} was paid ${inr(prev.amount)} on ${prev.date} (invoice ${prev.invoiceNo}) and ${inr(cur.amount)} on ${cur.date} (invoice ${cur.invoiceNo}). The invoice is the same and the amounts differ by only ${inr(Math.abs(prev.amount - cur.amount))}.`,
        cur.vendor, cur.date, cur.amount, [prev.id, cur.id]);
    }
  }

  // 3. Split payments below the approval limit, on one day or within a few days.
  for (const [vendor, all] of paymentsByVendor) {
    const list = all.filter((t) => t.amount < p.approvalLimit);
    for (let i = 0; i < list.length; ) {
      const first = list[i]!;
      const sameDay: Txn[] = [], near: Txn[] = []; // the list is in date order, so stop at the end of the window
      for (let j = i; j < list.length; j++) {
        const t = list[j]!, gap = t.date === first.date ? 0 : daysBetween(first.date, t.date);
        if (gap > p.splitWindowDays) break;
        if (gap === 0) sameDay.push(t);
        if (t.amount >= p.approvalLimit * 0.6) near.push(t);
      }
      const group = near.length > sameDay.length ? near : sameDay;
      const total = group.reduce((s, t) => s + t.amount, 0);
      if (group.length < 3 || total <= p.approvalLimit) { i++; continue; }
      const last = group[group.length - 1]!, span = daysBetween(first.date, last.date), when = span ? `between ${first.date} and ${last.date}` : `on ${first.date}`;
      const nearLimit = group.every((t) => t.amount >= p.approvalLimit * 0.8);
      push("split", `split:${vendor}|${first.date}`, `${group.length} payments to ${vendor} ${when}, each below ${inr(p.approvalLimit)}`,
        `${group.slice(0, 8).map((t) => inr(t.amount)).join(" + ")}${group.length > 8 ? " + …" : ""} = ${inr(total)} paid to ${vendor} ${when}. Each payment is below the ${inr(p.approvalLimit)} approval limit${nearLimit ? " and within 20% of it" : ""}, but the total is above it. This may be one requirement split to avoid higher approval.`,
        vendor, first.date, total, group.map((t) => t.id), nearLimit ? 10 : 0);
      i = list.indexOf(last) + 1;
    }
  }

  // 4. Unusual amount vs vendor median.
  const byVendor = new Map<string, Txn[]>();
  for (const t of txns) byVendor.set(t.vendor, [...(byVendor.get(t.vendor) ?? []), t]);
  for (const [vendor, group] of byVendor) {
    if (group.length < 4) continue;
    const med = median(group.map((t) => t.amount));
    if (med <= 0) continue;
    for (const t of group) {
      if (t.amount >= med * p.unusualMultiplier && t.amount >= 25000) {
        const multiple = (t.amount / med).toFixed(1);
        push(
          "unusual",
          `unusual:${t.id}`,
          `${vendor} paid ${inr(t.amount)} — ${multiple}× its usual amount`,
          `The median payment to ${vendor} is ${inr(med)} across ${group.length} payments. The ${inr(t.amount)} payment on ${t.date} (invoice ${t.invoiceNo}, “${t.narration}”) is ${multiple} times that median.`,
          vendor,
          t.date,
          t.amount,
          [t.id],
          t.amount >= med * 6 ? 15 : 0,
        );
      }
    }
  }

  // 5. Round amounts and 6. weekend/holiday entries (per transaction).
  for (const t of txns) {
    if (t.amount >= p.roundMin && t.amount % 10000 === 0) {
      push(
        "round",
        `round:${t.id}`,
        `Round amount ${inr(t.amount)} to ${t.vendor}`,
        `${inr(t.amount)} paid to ${t.vendor} on ${t.date} (invoice ${t.invoiceNo}, “${t.narration}”) is an exact round figure. Genuine invoices rarely land on round thousands; round payments often indicate advances, estimates or made-up amounts.`,
        t.vendor,
        t.date,
        t.amount,
        [t.id],
      );
    }
    const dow = new Date(`${t.date}T00:00:00Z`).getUTCDay();
    const holiday = HOLIDAYS[t.date.slice(5)];
    if (dow === 0 || (dow === 6 && p.weekend === "sat_sun") || holiday) {
      const dayName = holiday ?? (dow === 0 ? "Sunday" : "Saturday");
      push(
        "weekend",
        `weekend:${t.id}`,
        `${t.vendor} payment posted on ${dayName} (${t.date})`,
        `${inr(t.amount)} to ${t.vendor} (invoice ${t.invoiceNo}) was entered by ${t.enteredBy || "unknown user"} on ${t.date}, a ${dayName}. Off-day posting can indicate backdating or entries made outside normal supervision.`,
        t.vendor,
        t.date,
        t.amount,
        [t.id],
        holiday ? 10 : 0,
      );
    }
  }

  return flags.sort((a, b) => b.score - a.score || b.amount - a.amount);
}

/* ------------------------------------------------------------- persistence */

async function getSetting(ctx: Ctx, key: string): Promise<string | null> {
  const db = ctx.db<typeof schema>();
  const rows = await db
    .select()
    .from(schema.settings)
    .where(eq(schema.settings.key, key));
  return rows[0]?.value ?? null;
}

async function setSetting(ctx: Ctx, key: string, value: string) {
  const db = ctx.db<typeof schema>();
  await db
    .insert(schema.settings)
    .values({ key, value })
    .onConflictDoUpdate({ target: schema.settings.key, set: { value } });
}

async function loadParams(ctx: Ctx): Promise<Params> {
  const raw = await getSetting(ctx, "params");
  if (!raw) return DEFAULT_PARAMS;
  try {
    return { ...DEFAULT_PARAMS, ...(JSON.parse(raw) as Partial<Params>) };
  } catch {
    return DEFAULT_PARAMS;
  }
}

async function seedDemo(ctx: Ctx) {
  const db = ctx.db<typeof schema>();
  await db.delete(schema.transactions);
  await db.delete(schema.employees);
  await db.delete(schema.vendors);
  await db.delete(schema.reviews);
  await db.insert(schema.employees).values(EMPLOYEES);
  await db.insert(schema.vendors).values(
    VENDORS.map((v) => ({
      name: v.name,
      createdDate: v.createdDate,
      createdBy: v.createdBy,
      gstin: v.gstin,
      pan: v.pan,
      gstStatus: v.gstStatus,
      bankAccount: v.bank,
      previousBankAccount: v.previousBankAccount ?? "",
      bankChangedDate: v.bankChangedDate ?? "",
      lastActiveDate: v.lastActiveDate,
    })),
  );
  const ledger = buildDummyLedger();
  for (let i = 0; i < ledger.length; i += 40) {
    await db.insert(schema.transactions).values(ledger.slice(i, i + 40));
  }
  await setSetting(ctx, "datasetName", "Dummy ledger — Oct to Dec 2026 (demo data)");
  await setSetting(ctx, "datasetVersion", "2");
  await setSetting(ctx, "isDemo", "1");
  await setSetting(ctx, "company", "Demo Company (fictional)");
  await setSetting(ctx, "importReport", "");
  await setSetting(ctx, "aiText", "");
  await setSetting(ctx, "aiSummary", "");
}

async function ensureSeeded(ctx: Ctx) {
  const db = ctx.db<typeof schema>();
  const existing = await db.select({ id: schema.transactions.id }).from(schema.transactions).limit(1);
  if (existing.length === 0) {
    await seedDemo(ctx);
    return;
  }
  // Upgrade path: an older dummy demo has no vendor master, so the five
  // master-data checks would find nothing. Refresh only the dummy demo;
  // a user-imported ledger is left untouched.
  const version = await getSetting(ctx, "datasetVersion");
  if (version !== "2") {
    const name = (await getSetting(ctx, "datasetName")) ?? "";
    if (name.startsWith("Dummy ledger")) await seedDemo(ctx);
    else await setSetting(ctx, "datasetVersion", "2");
  }
}

/* ------------------------------------------------------------------ state */

const aiSummarySchema = z.object({
  headline: z.string(),
  findings: z.array(z.string()),
  nextSteps: z.array(z.string()),
  caution: z.string(),
  source: z.string(),
});

async function buildState(ctx: Ctx) {
  await ensureSeeded(ctx);
  const db = ctx.db<typeof schema>();
  const params = await loadParams(ctx);
  const txns = await db
    .select()
    .from(schema.transactions)
    .orderBy(asc(schema.transactions.date), asc(schema.transactions.id));
  const employees = await db.select().from(schema.employees);
  const vendors = await db.select().from(schema.vendors);
  const reviewRows = await db.select().from(schema.reviews);
  const reviewMap = new Map(reviewRows.map((r) => [r.exceptionKey, r]));

  const flags = runRules(txns, employees, vendors, params);

  // Per-transaction risk: highest flag score + 8 per extra flag, capped.
  // Items marked false positive no longer count towards any total or the score.
  const active = flags.filter((f) => reviewMap.get(f.key)?.status !== "false_positive");
  const txnFlags = new Map<number, Flag[]>();
  for (const f of active) {
    for (const id of f.txnIds) txnFlags.set(id, [...(txnFlags.get(id) ?? []), f]);
  }
  const txnRisk = (id: number): number => {
    const list = txnFlags.get(id) ?? [];
    if (list.length === 0) return 0;
    const max = Math.max(...list.map((f) => f.score));
    return Math.min(100, max + (list.length - 1) * 8);
  };

  const flaggedIds = new Set(active.flatMap((f) => f.txnIds));
  const totalValue = txns.reduce((s, t) => s + t.amount, 0);
  const flaggedValue = txns
    .filter((t) => flaggedIds.has(t.id))
    .reduce((s, t) => s + t.amount, 0);

  // Risk score, out of 100, in two parts that do not grow just because the ledger is long:
  //   up to 60 for the variety of checks that failed (Critical 12, High 6, Medium 2 per check)
  //   up to 40 for the share of payment value under a Critical or High flag (full marks at 50%)
  // Any Critical flag keeps the score at 25 or more, so it is never shown as low risk.
  const worst = new Map<FlagType, number>();
  for (const f of active) worst.set(f.type, Math.max(worst.get(f.type) ?? 0, f.severity === "Critical" ? 12 : f.severity === "High" ? 6 : 2));
  const variety = Math.min(60, [...worst.values()].reduce((a, b) => a + b, 0));
  const seriousIds = new Set(active.filter((f) => f.severity !== "Medium").flatMap((f) => f.txnIds));
  const seriousValue = txns.filter((t) => seriousIds.has(t.id)).reduce((a, t) => a + t.amount, 0);
  const spread = totalValue ? 40 * Math.min(1, seriousValue / totalValue / 0.5) : 0;
  const riskScore = Math.max(active.some((f) => f.severity === "Critical") ? 25 : 0, Math.round(variety + spread));
  const riskBand =
    riskScore >= 75 ? "High risk" : riskScore >= 45 ? "Elevated risk" : riskScore >= 20 ? "Moderate risk" : "Low risk";

  // A check without its data is reported as not run, never as clean.
  const missing: Partial<Record<FlagType, string>> = {};
  if (!txns.some((t) => t.bankAccount !== "—")) missing.bank_change = "no bank account numbers";
  if (!employees.length || !txns.some((t) => t.bankAccount !== "—")) missing.bank_match = employees.length ? "no bank account numbers" : "no staff list loaded";
  if (!vendors.some((v) => v.createdBy) || !txns.some((t) => t.approvedBy)) missing.sod_conflict = "needs vendor creator and approver";
  if (!txns.some((t) => t.enteredBy && t.approvedBy)) missing.self_approval = "needs maker and checker names";
  if (!vendors.some((v) => v.gstin || v.gstStatus)) missing.gstin_mismatch = "no GSTIN details";
  if (!vendors.some((v) => v.createdDate)) missing.vendor_created_same_day = "no vendor creation dates";

  const byType = (Object.keys(TYPE_META) as FlagType[]).map((type) => {
    const list = active.filter((f) => f.type === type);
    return {
      type,
      label: TYPE_META[type].label,
      count: list.length,
      amount: list.reduce((s, f) => s + f.amount, 0),
      score: TYPE_META[type].score,
      priority: TYPE_META[type].priority ?? false,
      notRun: missing[type] ?? "",
    };
  });

  const monthMap = new Map<string, { month: string; total: number; flagged: number; flags: number }>();
  for (const t of txns) {
    const month = t.date.slice(0, 7);
    const row = monthMap.get(month) ?? { month, total: 0, flagged: 0, flags: 0 };
    row.total += t.amount;
    if (flaggedIds.has(t.id)) row.flagged += t.amount;
    monthMap.set(month, row);
  }
  for (const f of active) {
    const row = monthMap.get(f.date.slice(0, 7));
    if (row) row.flags += 1;
  }

  const vendorMap = new Map<string, { vendor: string; payments: number; total: number; flags: number; maxScore: number }>();
  for (const t of txns) {
    const row = vendorMap.get(t.vendor) ?? { vendor: t.vendor, payments: 0, total: 0, flags: 0, maxScore: 0 };
    row.payments += 1;
    row.total += t.amount;
    vendorMap.set(t.vendor, row);
  }
  for (const f of active) {
    const row = vendorMap.get(f.vendor);
    if (row) {
      row.flags += 1;
      row.maxScore = Math.max(row.maxScore, f.score);
    }
  }

  const reportRaw = await getSetting(ctx, "importReport");
  const aiRaw = await getSetting(ctx, "aiSummary");
  let aiSummary: z.infer<typeof aiSummarySchema> | null = null;
  if (aiRaw) {
    try {
      aiSummary = aiSummarySchema.parse(JSON.parse(aiRaw));
    } catch {
      aiSummary = null;
    }
  }

  return {
    datasetName: (await getSetting(ctx, "datasetName")) ?? "Dummy ledger (demo data)",
    company: (await getSetting(ctx, "company")) ?? "",
    firm: (await getSetting(ctx, "firm")) ?? "",
    preparedBy: (await getSetting(ctx, "preparedBy")) ?? "",
    title: (await getSetting(ctx, "company")) || ((await getSetting(ctx, "datasetName")) ?? "Payment ledger"),
    isDemo: (await getSetting(ctx, "isDemo")) === "1",
    importReport: (reportRaw ? JSON.parse(reportRaw) : null) as ImportReport | null,
    aiText: (await getSetting(ctx, "aiText")) ?? "",
    dots: connect(txns, vendors, employees, active),
    params,
    summary: {
      totalTxns: txns.length,
      totalValue,
      flaggedTxns: flaggedIds.size,
      flaggedValue,
      exceptionCount: active.length,
      clearedCount: flags.length - active.length,
      variety: Math.round(variety),
      spread: Math.round(spread),
      criticalCount: active.filter((f) => f.severity === "Critical").length,
      highCount: active.filter((f) => f.severity === "High").length,
      riskScore,
      riskBand,
      vendorCount: vendorMap.size,
      ruleCount: Object.keys(TYPE_META).length,
      rulesRun: Object.keys(TYPE_META).length - Object.keys(missing).length,
      periodFrom: txns[0]?.date ?? "",
      periodTo: txns[txns.length - 1]?.date ?? "",
    },
    byType,
    byMonth: [...monthMap.values()].sort((a, b) => a.month.localeCompare(b.month)),
    vendors: [...vendorMap.values()].sort((a, b) => b.maxScore - a.maxScore || b.flags - a.flags),
    exceptions: flags.map((f) => ({
      key: f.key,
      type: f.type,
      typeLabel: TYPE_META[f.type].label,
      severity: f.severity,
      score: f.score,
      title: f.title,
      reason: f.reason,
      procedure: f.procedure,
      vendor: f.vendor,
      date: f.date,
      amount: f.amount,
      txnIds: f.txnIds,
      status: reviewMap.get(f.key)?.status ?? "open",
      note: reviewMap.get(f.key)?.note ?? "",
    })),
    transactions: txns.map((t) => ({
      id: t.id,
      date: t.date,
      vendor: t.vendor,
      invoiceNo: t.invoiceNo,
      amount: t.amount,
      bankAccount: maskAccount(t.bankAccount),
      paymentMode: t.paymentMode,
      enteredBy: t.enteredBy,
      approvedBy: t.approvedBy,
      narration: t.narration,
      risk: txnRisk(t.id),
      flagTypes: [...new Set((txnFlags.get(t.id) ?? []).map((f) => TYPE_META[f.type].label))],
    })),
    employees: employees.map((e) => ({
      name: e.name,
      role: e.role,
      bankAccount: maskAccount(e.bankAccount),
    })),
    vendorMaster: vendors
      .map((v) => ({
        name: v.name,
        createdDate: v.createdDate,
        createdBy: v.createdBy,
        gstin: v.gstin,
        pan: v.pan,
        gstStatus: v.gstStatus,
        bankAccount: maskAccount(v.bankAccount),
        bankChangedDate: v.bankChangedDate,
        lastActiveDate: v.lastActiveDate,
      }))
      .sort((a, b) => a.name.localeCompare(b.name)),
    aiSummary,
  };
}

const stateResponse = z.any();

/* ---------------------------------------------------------------- actions */

export const Actions = {
  getState: defineAction({
    description:
      "Returns the ledger, all red-flag exceptions with reasons and risk scores, chart aggregates and review status. Seeds the dummy demo ledger on first use.",
    request: z.object({}),
    response: stateResponse,
    async handler(ctx) {
      return buildState(ctx);
    },
  }),

  updateParams: defineAction({
    description:
      "Updates detection thresholds (approval limit, duplicate window, round-amount minimum, unusual-amount multiplier) and re-runs the scan.",
    request: z.object({
      approvalLimit: z.number().min(5000).max(1000000),
      duplicateWindowDays: z.number().int().min(1).max(180),
      roundMin: z.number().min(1000).max(1000000),
      unusualMultiplier: z.number().min(1.5).max(10),
      splitWindowDays: z.number().int().min(0).max(30),
      weekend: z.enum(["sat_sun", "sun"]),
    }),
    response: stateResponse,
    async handler(ctx, args) {
      await ensureSeeded(ctx);
      await setSetting(ctx, "params", JSON.stringify(args));
      await setSetting(ctx, "aiSummary", "");
      ctx.invalidateQueries();
      return buildState(ctx);
    },
  }),

  setReview: defineAction({
    description:
      "Marks one exception as open, reviewed or false positive, with an optional auditor note.",
    request: z.object({
      key: z.string().min(1),
      status: z.enum(["open", "reviewed", "false_positive"]),
      note: z.string().max(500).default(""),
    }),
    response: z.object({ ok: z.boolean() }),
    async handler(ctx, args) {
      const db = ctx.db<typeof schema>();
      await db
        .insert(schema.reviews)
        .values({ exceptionKey: args.key, status: args.status, note: args.note })
        .onConflictDoUpdate({
          target: schema.reviews.exceptionKey,
          set: { status: args.status, note: args.note, updatedAt: new Date() },
        });
      ctx.invalidateQueries();
      return { ok: true };
    },
  }),

  resetDemo: defineAction({
    description: "Restores the original dummy demo ledger and clears review marks.",
    request: z.object({}),
    response: stateResponse,
    async handler(ctx) {
      await seedDemo(ctx);
      ctx.invalidateQueries();
      return buildState(ctx);
    },
  }),

  importLedger: defineAction({
    description: "Loads the auditor's own ledger and runs every check that has the data it needs.",
    request: z.object({ grid: z.array(z.array(z.any())), map: z.record(z.string(), z.number()), datasetName: z.string().min(1).max(160), company: z.string().max(160).default("") }),
    response: z.any(),
    async handler(ctx, args) {
      const { txns, vendors, rep } = readLedger(toTable(args.grid as Cell[][]), args.map);
      if (!txns.length) return { ok: false, message: `None of the ${rep.read} rows could be read. ${rep.issues[0] ? `Row ${rep.issues[0].row}: ${rep.issues[0].reason}.` : ""} Check the column choices and try again. Your earlier data is unchanged.` };
      await ensureSeeded(ctx);
      const db = ctx.db<typeof schema>();
      await db.delete(schema.transactions);
      await db.delete(schema.vendors);
      await db.delete(schema.reviews);
      // Never test a real ledger against the demo's fictional staff.
      if ((await getSetting(ctx, "isDemo")) === "1") await db.delete(schema.employees);
      await db.insert(schema.vendors).values(vendors);
      await db.insert(schema.transactions).values(txns);
      for (const [k, v] of [["datasetName", args.datasetName], ["company", args.company.trim()], ["isDemo", "0"], ["importReport", JSON.stringify(rep)], ["aiSummary", ""], ["aiText", ""]] as const) await setSetting(ctx, k, v);
      const skipped = rep.issues.length;
      return { ok: true, message: `${rep.tested} of ${rep.read} rows tested${skipped ? `. ${skipped} could not be tested and ${skipped === 1 ? "is" : "are"} listed below` : ""}.` };
    },
  }),

  importStaff: defineAction({
    description: "Loads the staff list used to match vendor bank accounts with employees.",
    request: z.object({ grid: z.array(z.array(z.any())), map: z.record(z.string(), z.number()) }),
    response: z.any(),
    async handler(ctx, args) {
      const t = toTable(args.grid as Cell[][]), get = (r: { c: Cell[] }, k: string) => String(args.map[k]! >= 0 ? (r.c[args.map[k]!] ?? "") : "").trim();
      const list = t.rows.map((r) => ({ name: get(r, "name"), role: get(r, "role"), bankAccount: get(r, "bank").replace(/[\s'-]/g, "") })).filter((e) => e.name && /^[A-Za-z0-9]{5,}$/.test(e.bankAccount));
      if (!list.length) return { ok: false, message: "No employee with a readable bank account was found." };
      const db = ctx.db<typeof schema>();
      await db.delete(schema.employees);
      await db.insert(schema.employees).values(list);
      return { ok: true, message: `${list.length} employees loaded${t.rows.length > list.length ? `; ${t.rows.length - list.length} rows had no name or readable account` : ""}.` };
    },
  }),

  saveDetails: defineAction({
    description: "Keeps the names printed on the reports.",
    request: z.object({ company: z.string().max(160), firm: z.string().max(160), preparedBy: z.string().max(160) }),
    response: z.any(),
    async handler(ctx, args) { for (const k of ["company", "firm", "preparedBy"] as const) await setSetting(ctx, k, args[k].trim()); return { ok: true }; },
  }),

  saveAiText: defineAction({
    description: "Keeps the auditor-reviewed AI reply for the report.",
    request: z.object({ text: z.string().max(20000) }),
    response: z.any(),
    async handler(ctx, args) { await setSetting(ctx, "aiText", args.text); return { ok: true }; },
  }),

  brief: defineAction({
    description: "Writes a short investigation brief from the results, using fixed rules only.",
    request: z.object({}),
    response: z.any(),
    async handler(ctx) {
      const st = await buildState(ctx), d = st.dots, s = st.summary;
      const findings: string[] = [], W: Record<string, string> = { created: "created the vendor", entered: "entered payments", approved: "approved payments", received: "owns the bank account that was paid" };
      for (const c of d.chains.slice(0, 3)) findings.push(`${c.person} holds ${c.links.length === 4 ? "all 4" : `${c.links.length} of the 4`} steps for ${c.vendor}: ${c.links.map((l) => W[l]).join(", ")} (${c.payments} payment${c.payments === 1 ? "" : "s"}, ${inr(c.amount)}).`);
      for (const p of d.pairs.slice(0, 2)) findings.push(`${p.a} and ${p.b} approve each other's entries: ${p.aEntered} one way and ${p.bEntered} the other${p.sharedVendors.length ? `, including ${p.sharedVendors.slice(0, 2).join(" and ")}` : ""}.`);
      const open = st.exceptions.filter((e) => e.status !== "false_positive"), told = new Set(d.chains.slice(0, 3).map((c) => c.vendor));
      for (const e of open.filter((e) => e.severity === "Critical" && !told.has(e.vendor)).slice(0, 4)) findings.push(`${e.title} (${inr(e.amount)}).`);
      const has = (t: FlagType) => open.some((e) => e.type === t), steps: string[] = [];
      if (d.chains.length) steps.push("Start with the people who hold three or four steps for one vendor. Do not alert them before the evidence is secured.");
      if (has("bank_change")) steps.push("Confirm each bank account change with the vendor, using a phone number from an independent source.");
      if (has("bank_match")) steps.push("Obtain vendor KYC and bank proof for vendors paid into staff accounts.");
      if (d.pairs.length) steps.push("Re-perform the approval of a sample from each pair who approve each other's entries.");
      if (has("duplicate")) steps.push("Trace repeated invoices to the originals and ask the vendor for a statement of account.");
      steps.push("Record management's explanation for every open item before concluding.");
      const out = { headline: s.exceptionCount ? `${s.exceptionCount} red flags on ${s.flaggedTxns} of ${s.totalTxns} payments. ${s.riskBand}, score ${s.riskScore} out of 100.` : `No open red flags in ${s.totalTxns} payments.`,
        findings, nextSteps: steps, caution: "A red flag is a reason to look further. It is not proof of fraud, and no person should be treated as guilty because of it.", source: "Written by fixed rules from the results on this screen" };
      await setSetting(ctx, "aiSummary", JSON.stringify(out));
      return out;
    },
  }),
} satisfies ActionsModule;

