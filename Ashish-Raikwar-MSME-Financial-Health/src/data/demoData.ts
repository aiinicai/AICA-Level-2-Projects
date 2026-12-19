import { DEFAULT_WARNING_THRESHOLDS } from '../engines/warningEngine';
import { createDeccanDemoBanking, createKaveriDemoBanking } from './bankingDemoData';
import {
  CashFlowWeek,
  CompanyWorkspace,
  InvoiceRecord,
  WorkspaceStore,
} from '../types/financial';

function buildWeeks(
  startDateIso: string,
  openingCash: number,
  rows: Array<{
    collections: number;
    otherInflows?: number;
    suppliers: number;
    salaries: number;
    opex: number;
    taxes?: number;
    interest?: number;
    principal?: number;
    capex?: number;
    otherOutflows?: number;
  }>
): CashFlowWeek[] {
  const start = new Date(`${startDateIso}T00:00:00Z`);
  return rows.map((r, i) => {
    const dt = new Date(start.getTime() + i * 7 * 86400000);
    return {
      weekNumber: i + 1,
      weekStartDate: dt.toISOString().slice(0, 10),
      openingCash: i === 0 ? openingCash : 0,
      expectedCollections: r.collections,
      otherInflows: r.otherInflows ?? 0,
      supplierPayments: r.suppliers,
      salaries: r.salaries,
      operatingExpenses: r.opex,
      taxes: r.taxes ?? 0,
      interest: r.interest ?? 0,
      principalRepayments: r.principal ?? 0,
      capex: r.capex ?? 0,
      otherOutflows: r.otherOutflows ?? 0,
    };
  });
}

// Company 1 — Financially Stable MSME (standard 45–60 day OEM manufacturing credit terms)
const deccanReceivables: InvoiceRecord[] = [
  { id: 'd1-r1', type: 'debtor', counterpartyName: 'Bharat Automotive Systems Ltd', invoiceNumber: 'DPE/25-26/412', invoiceDate: '2026-03-14', dueDate: '2026-04-28', outstandingAmount: 6800000 },
  { id: 'd1-r2', type: 'debtor', counterpartyName: 'Sahyadri Industrial Gears Pvt Ltd', invoiceNumber: 'DPE/25-26/408', invoiceDate: '2026-03-08', dueDate: '2026-04-22', outstandingAmount: 5200000 },
  { id: 'd1-r3', type: 'debtor', counterpartyName: 'Western Rail Components Corp', invoiceNumber: 'DPE/25-26/396', invoiceDate: '2026-02-25', dueDate: '2026-04-11', outstandingAmount: 4600000 },
  { id: 'd1-r4', type: 'debtor', counterpartyName: 'Poona Hydraulics & Valves', invoiceNumber: 'DPE/25-26/389', invoiceDate: '2026-02-20', dueDate: '2026-04-06', outstandingAmount: 3800000 },
  { id: 'd1-r5', type: 'debtor', counterpartyName: 'Konkan Machine Tools LLP', invoiceNumber: 'DPE/25-26/374', invoiceDate: '2026-02-18', dueDate: '2026-04-04', outstandingAmount: 3400000 },
  { id: 'd1-r6', type: 'debtor', counterpartyName: 'Narmada Fluid Tech Pvt Ltd', invoiceNumber: 'DPE/25-26/351', invoiceDate: '2026-01-29', dueDate: '2026-03-15', outstandingAmount: 2400000 },
  { id: 'd1-r7', type: 'debtor', counterpartyName: 'Satara Precision Assemblies', invoiceNumber: 'DPE/25-26/328', invoiceDate: '2026-01-12', dueDate: '2026-02-26', outstandingAmount: 1300000 },
]; // Sum = 2,75,00,000 (₹275.00 L); Overdue = ₹37.00 L (13.5%)

const deccanPayables: InvoiceRecord[] = [
  { id: 'd1-p1', type: 'creditor', counterpartyName: 'Vardhman Alloy Steels Ltd', invoiceNumber: 'VAS/2026/1190', invoiceDate: '2026-03-16', dueDate: '2026-04-30', outstandingAmount: 5400000 },
  { id: 'd1-p2', type: 'creditor', counterpartyName: 'Deccan Forgings Supply Co', invoiceNumber: 'DFC/883', invoiceDate: '2026-03-05', dueDate: '2026-04-19', outstandingAmount: 4200000 },
  { id: 'd1-p3', type: 'creditor', counterpartyName: 'Shree Sai Fasteners Pvt Ltd', invoiceNumber: 'SSF/4421', invoiceDate: '2026-02-26', dueDate: '2026-04-12', outstandingAmount: 3300000 },
  { id: 'd1-p4', type: 'creditor', counterpartyName: 'Apex Industrial Lubricants', invoiceNumber: 'AIL/774', invoiceDate: '2026-02-20', dueDate: '2026-04-06', outstandingAmount: 2600000 },
  { id: 'd1-p5', type: 'creditor', counterpartyName: 'Nashik Heat Treatment Works', invoiceNumber: 'NHT/309', invoiceDate: '2026-02-05', dueDate: '2026-03-22', outstandingAmount: 2000000 },
]; // Sum = 1,75,00,000 (₹175.00 L); Overdue = ₹20.00 L (11.4%)

const deccanCashFlow = buildWeeks('2026-04-06', 21500000, [
  { collections: 4200000, suppliers: 2700000, salaries: 1850000, opex: 380000 },
  { collections: 4400000, suppliers: 2650000, salaries: 0, opex: 360000, interest: 260000 },
  { collections: 4600000, suppliers: 2800000, salaries: 0, opex: 420000, taxes: 620000 },
  { collections: 4300000, otherInflows: 250000, suppliers: 2600000, salaries: 0, opex: 350000, principal: 1250000 },
  { collections: 4500000, suppliers: 2750000, salaries: 1850000, opex: 390000 },
  { collections: 4700000, suppliers: 2900000, salaries: 0, opex: 370000, interest: 260000 },
  { collections: 4400000, suppliers: 2600000, salaries: 0, opex: 400000, capex: 850000 },
  { collections: 4800000, suppliers: 2850000, salaries: 0, opex: 360000, principal: 1250000 },
  { collections: 4550000, suppliers: 2700000, salaries: 1850000, opex: 380000 },
  { collections: 4750000, otherInflows: 200000, suppliers: 2800000, salaries: 0, opex: 360000, interest: 260000 },
  { collections: 4600000, suppliers: 2750000, salaries: 0, opex: 410000, taxes: 1800000 },
  { collections: 4900000, suppliers: 2900000, salaries: 0, opex: 350000, principal: 1250000 },
  { collections: 4650000, suppliers: 2700000, salaries: 1850000, opex: 390000 },
]);

// Company 2 — MSME Facing Cash Flow Stress
const kaveriReceivables: InvoiceRecord[] = [
  { id: 'd2-r1', type: 'debtor', counterpartyName: 'Southern Tractors & Implements', invoiceNumber: 'KAC/25-26/192', invoiceDate: '2025-11-18', dueDate: '2026-01-02', outstandingAmount: 9800000 },
  { id: 'd2-r2', type: 'debtor', counterpartyName: 'Cauvery Farm Equipments Pvt Ltd', invoiceNumber: 'KAC/25-26/204', invoiceDate: '2025-12-09', dueDate: '2026-01-23', outstandingAmount: 8400000 },
  { id: 'd2-r3', type: 'debtor', counterpartyName: 'Malabar Agri Distributors', invoiceNumber: 'KAC/25-26/219', invoiceDate: '2025-12-28', dueDate: '2026-02-11', outstandingAmount: 7600000 },
  { id: 'd2-r4', type: 'debtor', counterpartyName: 'Erode Tillers & Parts Co', invoiceNumber: 'KAC/25-26/241', invoiceDate: '2026-01-22', dueDate: '2026-02-21', outstandingAmount: 6200000 },
  { id: 'd2-r5', type: 'debtor', counterpartyName: 'Deccan Harvest Solutions', invoiceNumber: 'KAC/25-26/263', invoiceDate: '2026-02-14', dueDate: '2026-03-16', outstandingAmount: 5400000 },
  { id: 'd2-r6', type: 'debtor', counterpartyName: 'Kongu Irrigation Hardware', invoiceNumber: 'KAC/25-26/281', invoiceDate: '2026-03-04', dueDate: '2026-04-03', outstandingAmount: 3800000 },
  { id: 'd2-r7', type: 'debtor', counterpartyName: 'Madurai Spares Syndicate', invoiceNumber: 'KAC/25-26/295', invoiceDate: '2026-03-19', dueDate: '2026-04-18', outstandingAmount: 2600000 },
]; // Sum = 4,38,00,000 (₹438.00 L)

const kaveriPayables: InvoiceRecord[] = [
  { id: 'd2-p1', type: 'creditor', counterpartyName: 'Salem Castings & Foundry Ltd', invoiceNumber: 'SCF/2025/991', invoiceDate: '2025-11-26', dueDate: '2026-01-10', outstandingAmount: 8200000 },
  { id: 'd2-p2', type: 'creditor', counterpartyName: 'Kovai Specialty Alloys', invoiceNumber: 'KSA/412', invoiceDate: '2025-12-19', dueDate: '2026-02-02', outstandingAmount: 6400000 },
  { id: 'd2-p3', type: 'creditor', counterpartyName: 'Nilgiri Rubber & Seals Pvt Ltd', invoiceNumber: 'NRS/815', invoiceDate: '2026-01-12', dueDate: '2026-02-26', outstandingAmount: 5100000 },
  { id: 'd2-p4', type: 'creditor', counterpartyName: 'Tiruppur Precision Machined Parts', invoiceNumber: 'TPM/219', invoiceDate: '2026-02-06', dueDate: '2026-03-08', outstandingAmount: 4200000 },
  { id: 'd2-p5', type: 'creditor', counterpartyName: 'Hosur Surface Coatings', invoiceNumber: 'HSC/664', invoiceDate: '2026-02-24', dueDate: '2026-03-26', outstandingAmount: 3200000 },
  { id: 'd2-p6', type: 'creditor', counterpartyName: 'Sri Lakshmi Packaging', invoiceNumber: 'SLP/138', invoiceDate: '2026-03-15', dueDate: '2026-04-14', outstandingAmount: 2400000 },
]; // Sum = 2,95,00,000 (₹295.00 L)

const kaveriCashFlow = buildWeeks('2026-04-06', 2200000, [
  { collections: 2100000, suppliers: 1950000, salaries: 1200000, opex: 290000 },
  { collections: 2050000, suppliers: 1850000, salaries: 0, opex: 260000, interest: 650000 },
  { collections: 1900000, suppliers: 2050000, salaries: 0, opex: 280000, taxes: 340000 },
  { collections: 1950000, suppliers: 2100000, salaries: 0, opex: 270000, principal: 1950000 },
  { collections: 2250000, suppliers: 1900000, salaries: 1200000, opex: 280000 },
  { collections: 2150000, suppliers: 1800000, salaries: 0, opex: 260000, interest: 650000 },
  { collections: 2050000, suppliers: 2000000, salaries: 0, opex: 300000, capex: 450000 },
  { collections: 2300000, suppliers: 1950000, salaries: 0, opex: 270000, principal: 1950000 },
  { collections: 2400000, suppliers: 1850000, salaries: 1200000, opex: 280000 },
  { collections: 2250000, suppliers: 1900000, salaries: 0, opex: 270000, interest: 650000 },
  { collections: 2350000, suppliers: 1950000, salaries: 0, opex: 290000, taxes: 280000 },
  { collections: 2450000, suppliers: 1850000, salaries: 0, opex: 270000, principal: 1950000 },
  { collections: 2550000, suppliers: 1800000, salaries: 1200000, opex: 280000 },
]);

export function createDemoWorkspaces(): CompanyWorkspace[] {
  const stableCompany: CompanyWorkspace = {
    profile: {
      id: 'demo-deccan-precision',
      name: 'Deccan Precision Engineering Pvt. Ltd.',
      industry: 'Automotive & Industrial Precision Components',
      constitution: 'Private Limited Company',
      financialYear: 'FY 2025-26',
      state: 'Maharashtra',
      description:
        'Mid-sized CNC machining and precision sub-assembly manufacturer serving Tier-1 automotive OEMs and rail equipment suppliers from Chakan, Pune. Fictional demonstration dataset.',
      analysisDate: '2026-03-31',
      isDemo: true,
      updatedAt: '2026-03-31T10:00:00.000Z',
    },
    statements: [
      {
        id: 'deccan-fy2425',
        financialYear: 'FY 2024-25',
        pnl: {
          revenueFromOperations: 185000000,
          otherIncome: 2200000,
          costOfGoodsSold: 118400000,
          employeeExpenses: 22800000,
          otherOperatingExpenses: 16200000,
          depreciation: 5800000,
          interest: 3600000,
          tax: 5100000,
        },
        balanceSheet: {
          capitalEquity: 20000000,
          reserves: 48500000,
          longTermBorrowings: 21000000,
          shortTermBorrowings: 14500000,
          tradePayables: 16200000,
          otherCurrentLiabilities: 5300000,
          otherNonCurrentLiabilities: 2500000,
          netFixedAssets: 52000000,
          inventory: 22500000,
          tradeReceivables: 24800000,
          cashAndBank: 15200000,
          otherCurrentAssets: 7500000,
          otherNonCurrentAssets: 4500000,
          intangibleAssets: 1500000,
        },
        additional: {
          scheduledPrincipalRepayment: 5200000,
          operatingCashFlow: 19400000,
          capitalExpenditure: 6400000,
          openingReceivables: 23200000,
          openingInventory: 21000000,
          openingPayables: 15000000,
          prepaidExpenses: 1200000,
        },
        notes: 'Audited fictional comparative year.',
      },
      {
        id: 'deccan-fy2526',
        financialYear: 'FY 2025-26',
        pnl: {
          revenueFromOperations: 218000000,
          otherIncome: 2600000,
          costOfGoodsSold: 137400000,
          employeeExpenses: 26400000,
          otherOperatingExpenses: 18600000,
          depreciation: 6400000,
          interest: 3200000,
          tax: 7200000,
        },
        balanceSheet: {
          capitalEquity: 20000000,
          reserves: 67500000,
          longTermBorrowings: 16000000,
          shortTermBorrowings: 12500000,
          tradePayables: 17500000,
          otherCurrentLiabilities: 6000000,
          otherNonCurrentLiabilities: 2500000,
          netFixedAssets: 54800000,
          inventory: 24200000,
          tradeReceivables: 27500000,
          cashAndBank: 21500000,
          otherCurrentAssets: 7800000,
          otherNonCurrentAssets: 4800000,
          intangibleAssets: 1400000,
        },
        additional: {
          scheduledPrincipalRepayment: 5000000,
          operatingCashFlow: 24800000,
          capitalExpenditure: 9200000,
          openingReceivables: 24800000,
          openingInventory: 22500000,
          openingPayables: 16200000,
          prepaidExpenses: 1400000,
        },
        notes: 'Healthy growth, expanding margins, and disciplined working capital.',
      },
    ],
    receivables: deccanReceivables,
    payables: deccanPayables,
    cashFlowBaseline: deccanCashFlow,
    thresholds: { ...DEFAULT_WARNING_THRESHOLDS },
    banking: createDeccanDemoBanking(),
  };

  const stressedCompany: CompanyWorkspace = {
    profile: {
      id: 'demo-kaveri-agro',
      name: 'Kaveri Agro Components LLP',
      industry: 'Agricultural Machinery Parts & Castings',
      constitution: 'Limited Liability Partnership (LLP)',
      financialYear: 'FY 2025-26',
      state: 'Tamil Nadu',
      description:
        'Manufacturer of tractor linkages, gear housings, and farm implement assemblies operating from Coimbatore. Experiencing delayed OEM collections, inventory buildup, and tight liquidity. Fictional demonstration dataset.',
      analysisDate: '2026-03-31',
      isDemo: true,
      updatedAt: '2026-03-31T10:00:00.000Z',
    },
    statements: [
      {
        id: 'kaveri-fy2425',
        financialYear: 'FY 2024-25',
        pnl: {
          revenueFromOperations: 142000000,
          otherIncome: 900000,
          costOfGoodsSold: 101500000,
          employeeExpenses: 14800000,
          otherOperatingExpenses: 12200000,
          depreciation: 4600000,
          interest: 5200000,
          tax: 1400000,
        },
        balanceSheet: {
          capitalEquity: 18000000,
          reserves: 11500000,
          longTermBorrowings: 26000000,
          shortTermBorrowings: 24500000,
          tradePayables: 19500000,
          otherCurrentLiabilities: 5500000,
          otherNonCurrentLiabilities: 2000000,
          netFixedAssets: 44000000,
          inventory: 22800000,
          tradeReceivables: 26500000,
          cashAndBank: 5400000,
          otherCurrentAssets: 4800000,
          otherNonCurrentAssets: 2800000,
          intangibleAssets: 700000,
        },
        additional: {
          scheduledPrincipalRepayment: 6800000,
          operatingCashFlow: 4800000,
          capitalExpenditure: 4200000,
          openingReceivables: 22500000,
          openingInventory: 19200000,
          openingPayables: 16500000,
          prepaidExpenses: 800000,
        },
        notes: 'Comparative year showing early working capital softening.',
      },
      {
        id: 'kaveri-fy2526',
        financialYear: 'FY 2025-26',
        pnl: {
          revenueFromOperations: 124000000,
          otherIncome: 600000,
          costOfGoodsSold: 93800000,
          employeeExpenses: 14600000,
          otherOperatingExpenses: 11200000,
          depreciation: 4900000,
          interest: 7800000,
          tax: 0,
        },
        balanceSheet: {
          capitalEquity: 18000000,
          reserves: 3800000,
          longTermBorrowings: 31000000,
          shortTermBorrowings: 38500000,
          tradePayables: 29500000,
          otherCurrentLiabilities: 9000000,
          otherNonCurrentLiabilities: 2200000,
          netFixedAssets: 43200000,
          inventory: 34200000,
          tradeReceivables: 43800000,
          cashAndBank: 2200000,
          otherCurrentAssets: 5400000,
          otherNonCurrentAssets: 2600000,
          intangibleAssets: 600000,
        },
        additional: {
          scheduledPrincipalRepayment: 8500000,
          operatingCashFlow: -14500000,
          capitalExpenditure: 4100000,
          openingReceivables: 26500000,
          openingInventory: 22800000,
          openingPayables: 19500000,
          prepaidExpenses: 900000,
        },
        notes: 'Demonstrates falling revenue, high debtor days, rising borrowings, weak DSCR, and cash deficit.',
      },
    ],
    receivables: kaveriReceivables,
    payables: kaveriPayables,
    cashFlowBaseline: kaveriCashFlow,
    thresholds: { ...DEFAULT_WARNING_THRESHOLDS },
    banking: createKaveriDemoBanking(),
  };

  return [stableCompany, stressedCompany];
}

export function createInitialWorkspaceStore(): WorkspaceStore {
  const companies = createDemoWorkspaces();
  return {
    version: 1,
    activeCompanyId: companies[0].profile.id,
    activeFinancialYear: 'FY 2025-26',
    displayUnit: 'lakhs',
    companies,
  };
}
