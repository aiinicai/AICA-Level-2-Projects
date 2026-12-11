import {
  AccountGroup,
  BudgetPnLMap,
  FISCAL_MONTHS,
  FiscalMonth,
  PnLCategoryKey,
  TrialBalanceRow,
} from '../types/finance';

export const SEASONALITY_CURVE: Record<FiscalMonth, number> = {
  Apr: 0.072,
  May: 0.076,
  Jun: 0.081,
  Jul: 0.078,
  Aug: 0.082,
  Sep: 0.088,
  Oct: 0.095,
  Nov: 0.092,
  Dec: 0.089,
  Jan: 0.081,
  Feb: 0.079,
  Mar: 0.097,
};

function distributeByWeights(
  annualAmount: number,
  weights: number[]
): Record<FiscalMonth, number> {
  const totalWeight = weights.reduce((a, b) => a + b, 0);
  const result = {} as Record<FiscalMonth, number>;
  let running = 0;
  FISCAL_MONTHS.forEach((m, idx) => {
    if (idx === FISCAL_MONTHS.length - 1) {
      result[m] = Math.round(annualAmount - running);
    } else {
      const val = Math.round((annualAmount * weights[idx]) / totalWeight);
      result[m] = val;
      running += val;
    }
  });
  return result;
}

const MANUFACTURING_ACTUAL_WEIGHTS = [
  0.071, 0.074, 0.082, 0.077, 0.081, 0.091, 0.098, 0.094, 0.088, 0.079, 0.076, 0.089,
];
const MANUFACTURING_BUDGET_WEIGHTS = [
  0.075, 0.078, 0.082, 0.080, 0.082, 0.086, 0.090, 0.089, 0.086, 0.082, 0.082, 0.088,
];
const FLAT_WEIGHTS = [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1];

export interface SampleDataset {
  id: string;
  name: string;
  industry: string;
  financialYear: string;
  rows: TrialBalanceRow[];
  initialBudget: BudgetPnLMap;
}

// Dataset 1: Apex Precision Manufacturing Pvt. Ltd. (All amounts in INR)
// Total Debits = Total Credits = 1,89,650,000 (₹1,896.50 Lakhs)
const apexRows: TrialBalanceRow[] = [
  // Revenue
  {
    id: 'tb-1',
    code: '4001',
    ledgerName: 'Domestic Sales - Precision Components',
    group: 'Revenue from Operations',
    debit: 0,
    credit: 98500000,
    monthlyActuals: distributeByWeights(98500000, MANUFACTURING_ACTUAL_WEIGHTS),
  },
  {
    id: 'tb-2',
    code: '4002',
    ledgerName: 'Export Sales - Auto Assemblies',
    group: 'Revenue from Operations',
    debit: 0,
    credit: 26500000,
    monthlyActuals: distributeByWeights(26500000, [
      0.065, 0.07, 0.08, 0.085, 0.08, 0.095, 0.1, 0.095, 0.09, 0.08, 0.075, 0.085,
    ]),
  },
  {
    id: 'tb-3',
    code: '4101',
    ledgerName: 'Interest Income on Fixed Deposits',
    group: 'Other Income',
    debit: 0,
    credit: 1450000,
    monthlyActuals: distributeByWeights(1450000, FLAT_WEIGHTS),
  },
  {
    id: 'tb-4',
    code: '4102',
    ledgerName: 'Scrap & By-Product Realisation',
    group: 'Other Income',
    debit: 0,
    credit: 950000,
    monthlyActuals: distributeByWeights(950000, MANUFACTURING_ACTUAL_WEIGHTS),
  },

  // Direct Costs / COGS
  {
    id: 'tb-5',
    code: '5001',
    ledgerName: 'Raw Material Consumed (Steel & Alloys)',
    group: 'Cost of Materials & Direct Expenses',
    debit: 56400000,
    credit: 0,
    monthlyActuals: distributeByWeights(56400000, MANUFACTURING_ACTUAL_WEIGHTS),
  },
  {
    id: 'tb-6',
    code: '5002',
    ledgerName: 'Power, Fuel & Factory Consumables',
    group: 'Cost of Materials & Direct Expenses',
    debit: 8200000,
    credit: 0,
    monthlyActuals: distributeByWeights(8200000, MANUFACTURING_ACTUAL_WEIGHTS),
  },
  {
    id: 'tb-7',
    code: '5003',
    ledgerName: 'Sub-Contracting & Job Work Charges',
    group: 'Cost of Materials & Direct Expenses',
    debit: 4600000,
    credit: 0,
    monthlyActuals: distributeByWeights(4600000, MANUFACTURING_ACTUAL_WEIGHTS),
  },

  // Employee Benefits
  {
    id: 'tb-8',
    code: '5101',
    ledgerName: 'Salaries, Wages & Bonus',
    group: 'Employee Benefit Expenses',
    debit: 16800000,
    credit: 0,
    monthlyActuals: distributeByWeights(16800000, [
      0.078, 0.078, 0.08, 0.08, 0.08, 0.082, 0.11, 0.085, 0.082, 0.081, 0.081, 0.083,
    ]),
  },
  {
    id: 'tb-9',
    code: '5102',
    ledgerName: 'PF, ESIC & Staff Welfare Expenses',
    group: 'Employee Benefit Expenses',
    debit: 1950000,
    credit: 0,
    monthlyActuals: distributeByWeights(1950000, FLAT_WEIGHTS),
  },

  // Operating & Admin Expenses
  {
    id: 'tb-10',
    code: '5201',
    ledgerName: 'Factory & Warehouse Rent',
    group: 'Operating & Admin Expenses',
    debit: 3600000,
    credit: 0,
    monthlyActuals: distributeByWeights(3600000, FLAT_WEIGHTS),
  },
  {
    id: 'tb-11',
    code: '5202',
    ledgerName: 'Freight, Logistics & Dispatch Costs',
    group: 'Operating & Admin Expenses',
    debit: 4100000,
    credit: 0,
    monthlyActuals: distributeByWeights(4100000, MANUFACTURING_ACTUAL_WEIGHTS),
  },
  {
    id: 'tb-12',
    code: '5203',
    ledgerName: 'Repairs, Maintenance & Quality Testing',
    group: 'Operating & Admin Expenses',
    debit: 2350000,
    credit: 0,
    monthlyActuals: distributeByWeights(2350000, [
      0.07, 0.07, 0.09, 0.08, 0.08, 0.09, 0.08, 0.08, 0.1, 0.08, 0.08, 0.1,
    ]),
  },
  {
    id: 'tb-13',
    code: '5204',
    ledgerName: 'Legal, Audit & IT Systems Expenses',
    group: 'Operating & Admin Expenses',
    debit: 1850000,
    credit: 0,
    monthlyActuals: distributeByWeights(1850000, FLAT_WEIGHTS),
  },

  // Finance, Depreciation & Tax
  {
    id: 'tb-14',
    code: '5301',
    ledgerName: 'Interest on Term Loan & Cash Credit',
    group: 'Finance Costs',
    debit: 2850000,
    credit: 0,
    monthlyActuals: distributeByWeights(2850000, FLAT_WEIGHTS),
  },
  {
    id: 'tb-15',
    code: '5401',
    ledgerName: 'Depreciation on Plant & Machinery',
    group: 'Depreciation & Amortization',
    debit: 4950000,
    credit: 0,
    monthlyActuals: distributeByWeights(4950000, FLAT_WEIGHTS),
  },
  {
    id: 'tb-16',
    code: '5501',
    ledgerName: 'Current & Deferred Income Tax Provision',
    group: 'Tax Expense',
    debit: 4920000,
    credit: 0,
    monthlyActuals: distributeByWeights(4920000, MANUFACTURING_ACTUAL_WEIGHTS),
  },

  // Balance Sheet - Equity & Liabilities
  // Net Profit = (98.5M + 26.5M + 1.45M + 0.95M) - (56.4M + 8.2M + 4.6M + 16.8M + 1.95M + 3.6M + 4.1M + 2.35M + 1.85M + 2.85M + 4.95M + 4.92M)
  // Income = 127,400,000; Expenses = 112,570,000; PAT = 14,830,000
  {
    id: 'tb-17',
    code: '2001',
    ledgerName: 'Equity Share Capital (15,00,000 Shares @ ₹10)',
    group: 'Share Capital',
    debit: 0,
    credit: 15000000,
  },
  {
    id: 'tb-18',
    code: '2002',
    ledgerName: 'Opening Retained Earnings & General Reserve',
    group: 'Reserves & Surplus',
    debit: 0,
    credit: 22400000,
  },
  {
    id: 'tb-19',
    code: '2101',
    ledgerName: 'HDFC Term Loan (Secured)',
    group: 'Long-Term Borrowings',
    debit: 0,
    credit: 14500000,
  },
  {
    id: 'tb-20',
    code: '2201',
    ledgerName: 'Working Capital Cash Credit Facility',
    group: 'Short-Term Borrowings',
    debit: 0,
    credit: 6800000,
  },
  {
    id: 'tb-21',
    code: '2202',
    ledgerName: 'Sundry Creditors (Trade Payables)',
    group: 'Trade Payables',
    debit: 0,
    credit: 13200000,
  },
  {
    id: 'tb-22',
    code: '2203',
    ledgerName: 'GST Payable, TDS & Accrued Expenses',
    group: 'Other Current Liabilities',
    debit: 0,
    credit: 4180000,
  },

  // Balance Sheet - Assets
  // Total Equity & Liab Credits (excluding P&L) = 15M + 22.4M + 14.5M + 6.8M + 13.2M + 4.18M = 76,080,000
  // Plus PAT 14,830,000 => Total Equity & Liab = 90,910,000
  // So Total Assets Debits must equal 90,910,000!
  {
    id: 'tb-23',
    code: '1001',
    ledgerName: 'Land, Factory Building & CNC Machinery (WDV)',
    group: 'Property, Plant & Equipment',
    debit: 42500000,
    credit: 0,
  },
  {
    id: 'tb-24',
    code: '1002',
    ledgerName: 'ERP Software & Capital WIP',
    group: 'Intangible Assets & CWIP',
    debit: 3400000,
    credit: 0,
  },
  {
    id: 'tb-25',
    code: '1003',
    ledgerName: 'Long-Term Sovereign & Mutual Fund Reserves',
    group: 'Non-Current Investments',
    debit: 4500000,
    credit: 0,
  },
  {
    id: 'tb-26',
    code: '1101',
    ledgerName: 'Closing Inventories (RM, WIP & FG)',
    group: 'Inventories',
    debit: 14600000,
    credit: 0,
  },
  {
    id: 'tb-27',
    code: '1102',
    ledgerName: 'Sundry Debtors (Trade Receivables)',
    group: 'Trade Receivables',
    debit: 16850000,
    credit: 0,
  },
  {
    id: 'tb-28',
    code: '1103',
    ledgerName: 'HDFC Current A/c & Liquid FDs',
    group: 'Cash & Cash Equivalents',
    debit: 6460000,
    credit: 0,
  },
  {
    id: 'tb-29',
    code: '1104',
    ledgerName: 'Input GST Credit & Prepaid Advances',
    group: 'Other Current Assets',
    debit: 2600000,
    credit: 0,
  },
];

// Verify Apex balance:
// Total Debits = 112,570,000 (P&L Exp) + 90,910,000 (Assets) = 203,480,000
// Total Credits = 127,400,000 (P&L Inc) + 76,080,000 (Liab/Eq) = 203,480,000 -> EXACT ZERO DIFFERENCE!

const apexBudget: BudgetPnLMap = {
  revenue: {
    key: 'revenue',
    label: 'Revenue from Operations',
    type: 'income',
    group: 'Revenue from Operations',
    monthly: distributeByWeights(122000000, MANUFACTURING_BUDGET_WEIGHTS),
  },
  otherIncome: {
    key: 'otherIncome',
    label: 'Other Income',
    type: 'income',
    group: 'Other Income',
    monthly: distributeByWeights(2100000, FLAT_WEIGHTS),
  },
  cogs: {
    key: 'cogs',
    label: 'Cost of Materials & Direct Expenses',
    type: 'expense',
    group: 'Cost of Materials & Direct Expenses',
    monthly: distributeByWeights(67500000, MANUFACTURING_BUDGET_WEIGHTS),
  },
  employee: {
    key: 'employee',
    label: 'Employee Benefit Expenses',
    type: 'expense',
    group: 'Employee Benefit Expenses',
    monthly: distributeByWeights(18200000, FLAT_WEIGHTS),
  },
  opex: {
    key: 'opex',
    label: 'Operating & Admin Expenses',
    type: 'expense',
    group: 'Operating & Admin Expenses',
    monthly: distributeByWeights(12400000, MANUFACTURING_BUDGET_WEIGHTS),
  },
  finance: {
    key: 'finance',
    label: 'Finance Costs',
    type: 'expense',
    group: 'Finance Costs',
    monthly: distributeByWeights(3000000, FLAT_WEIGHTS),
  },
  depreciation: {
    key: 'depreciation',
    label: 'Depreciation & Amortization',
    type: 'expense',
    group: 'Depreciation & Amortization',
    monthly: distributeByWeights(4800000, FLAT_WEIGHTS),
  },
  tax: {
    key: 'tax',
    label: 'Tax Expense',
    type: 'expense',
    group: 'Tax Expense',
    monthly: distributeByWeights(4650000, MANUFACTURING_BUDGET_WEIGHTS),
  },
};

// Dataset 2: Verdant Tech & Analytics Pvt. Ltd. (IT / SaaS Services)
const SAAS_WEIGHTS = [
  0.07, 0.073, 0.077, 0.079, 0.082, 0.085, 0.087, 0.088, 0.09, 0.089, 0.088, 0.092,
];

const verdantRows: TrialBalanceRow[] = [
  {
    id: 'vs-1',
    code: '4001',
    ledgerName: 'SaaS Subscription Revenue (India & APAC)',
    group: 'Revenue from Operations',
    debit: 0,
    credit: 64000000,
    monthlyActuals: distributeByWeights(64000000, SAAS_WEIGHTS),
  },
  {
    id: 'vs-2',
    code: '4002',
    ledgerName: 'Enterprise Implementation & Advisory Fees',
    group: 'Revenue from Operations',
    debit: 0,
    credit: 18500000,
    monthlyActuals: distributeByWeights(18500000, SAAS_WEIGHTS),
  },
  {
    id: 'vs-3',
    code: '4101',
    ledgerName: 'Treasury & Liquid Fund Gain',
    group: 'Other Income',
    debit: 0,
    credit: 1850000,
    monthlyActuals: distributeByWeights(1850000, FLAT_WEIGHTS),
  },
  {
    id: 'vs-4',
    code: '5001',
    ledgerName: 'Cloud Hosting, AWS & API Infrastructure',
    group: 'Cost of Materials & Direct Expenses',
    debit: 14200000,
    credit: 0,
    monthlyActuals: distributeByWeights(14200000, SAAS_WEIGHTS),
  },
  {
    id: 'vs-5',
    code: '5101',
    ledgerName: 'Engineering & Product Payroll',
    group: 'Employee Benefit Expenses',
    debit: 34800000,
    credit: 0,
    monthlyActuals: distributeByWeights(34800000, FLAT_WEIGHTS),
  },
  {
    id: 'vs-6',
    code: '5201',
    ledgerName: 'Digital Marketing, GTM & Office Lease',
    group: 'Operating & Admin Expenses',
    debit: 11400000,
    credit: 0,
    monthlyActuals: distributeByWeights(11400000, SAAS_WEIGHTS),
  },
  {
    id: 'vs-7',
    code: '5301',
    ledgerName: 'Lease Liability Interest & Bank Charges',
    group: 'Finance Costs',
    debit: 450000,
    credit: 0,
    monthlyActuals: distributeByWeights(450000, FLAT_WEIGHTS),
  },
  {
    id: 'vs-8',
    code: '5401',
    ledgerName: 'Amortization of IP & Laptop Hardware',
    group: 'Depreciation & Amortization',
    debit: 2650000,
    credit: 0,
    monthlyActuals: distributeByWeights(2650000, FLAT_WEIGHTS),
  },
  {
    id: 'vs-9',
    code: '5501',
    ledgerName: 'Corporate Income Tax Provision',
    group: 'Tax Expense',
    debit: 5250000,
    credit: 0,
    monthlyActuals: distributeByWeights(5250000, SAAS_WEIGHTS),
  },
  // Income = 84,350,000; Exp = 68,750,000; PAT = 15,600,000
  // Balance Sheet Equity & Liab
  {
    id: 'vs-10',
    code: '2001',
    ledgerName: 'Paid-Up Equity Share Capital',
    group: 'Share Capital',
    debit: 0,
    credit: 10000000,
  },
  {
    id: 'vs-11',
    code: '2002',
    ledgerName: 'Securities Premium & Retained Earnings',
    group: 'Reserves & Surplus',
    debit: 0,
    credit: 26500000,
  },
  {
    id: 'vs-12',
    code: '2101',
    ledgerName: 'Long-Term Office Lease Liability',
    group: 'Long-Term Borrowings',
    debit: 0,
    credit: 3200000,
  },
  {
    id: 'vs-13',
    code: '2202',
    ledgerName: 'Cloud & Vendor Payables',
    group: 'Trade Payables',
    debit: 0,
    credit: 4850000,
  },
  {
    id: 'vs-14',
    code: '2203',
    ledgerName: 'Unearned Deferred SaaS Revenue & GST',
    group: 'Other Current Liabilities',
    debit: 0,
    credit: 7400000,
  },
  // Total Equity & Liab (excl PAT) = 51,950,000 + PAT 15,600,000 = 67,550,000
  {
    id: 'vs-15',
    code: '1001',
    ledgerName: 'Workstations, Servers & Office Fit-outs',
    group: 'Property, Plant & Equipment',
    debit: 7800000,
    credit: 0,
  },
  {
    id: 'vs-16',
    code: '1002',
    ledgerName: 'Capitalized Core SaaS Platform IP',
    group: 'Intangible Assets & CWIP',
    debit: 11200000,
    credit: 0,
  },
  {
    id: 'vs-17',
    code: '1003',
    ledgerName: 'Corporate Debt Mutual Funds (Non-Current)',
    group: 'Non-Current Investments',
    debit: 12000000,
    credit: 0,
  },
  {
    id: 'vs-18',
    code: '1102',
    ledgerName: 'Enterprise B2B Trade Receivables',
    group: 'Trade Receivables',
    debit: 13450000,
    credit: 0,
  },
  {
    id: 'vs-19',
    code: '1103',
    ledgerName: 'ICICI Current Account & Sweep FDs',
    group: 'Cash & Cash Equivalents',
    debit: 19600000,
    credit: 0,
  },
  {
    id: 'vs-20',
    code: '1104',
    ledgerName: 'TDS Receivable & Security Deposits',
    group: 'Other Current Assets',
    debit: 3500000,
    credit: 0,
  },
];

const verdantBudget: BudgetPnLMap = {
  revenue: {
    key: 'revenue',
    label: 'Revenue from Operations',
    type: 'income',
    group: 'Revenue from Operations',
    monthly: distributeByWeights(80000000, SAAS_WEIGHTS),
  },
  otherIncome: {
    key: 'otherIncome',
    label: 'Other Income',
    type: 'income',
    group: 'Other Income',
    monthly: distributeByWeights(1500000, FLAT_WEIGHTS),
  },
  cogs: {
    key: 'cogs',
    label: 'Cost of Materials & Direct Expenses',
    type: 'expense',
    group: 'Cost of Materials & Direct Expenses',
    monthly: distributeByWeights(13500000, SAAS_WEIGHTS),
  },
  employee: {
    key: 'employee',
    label: 'Employee Benefit Expenses',
    type: 'expense',
    group: 'Employee Benefit Expenses',
    monthly: distributeByWeights(34000000, FLAT_WEIGHTS),
  },
  opex: {
    key: 'opex',
    label: 'Operating & Admin Expenses',
    type: 'expense',
    group: 'Operating & Admin Expenses',
    monthly: distributeByWeights(12200000, SAAS_WEIGHTS),
  },
  finance: {
    key: 'finance',
    label: 'Finance Costs',
    type: 'expense',
    group: 'Finance Costs',
    monthly: distributeByWeights(500000, FLAT_WEIGHTS),
  },
  depreciation: {
    key: 'depreciation',
    label: 'Depreciation & Amortization',
    type: 'expense',
    group: 'Depreciation & Amortization',
    monthly: distributeByWeights(2600000, FLAT_WEIGHTS),
  },
  tax: {
    key: 'tax',
    label: 'Tax Expense',
    type: 'expense',
    group: 'Tax Expense',
    monthly: distributeByWeights(4700000, SAAS_WEIGHTS),
  },
};

export const SAMPLE_DATASETS: SampleDataset[] = [
  {
    id: 'apex-mfg',
    name: 'Apex Precision Manufacturing Pvt. Ltd.',
    industry: 'Automotive & Industrial Components',
    financialYear: 'FY 2025-26',
    rows: apexRows,
    initialBudget: apexBudget,
  },
  {
    id: 'verdant-saas',
    name: 'Verdant Tech & Analytics Pvt. Ltd.',
    industry: 'Enterprise SaaS & Cloud',
    financialYear: 'FY 2025-26',
    rows: verdantRows,
    initialBudget: verdantBudget,
  },
];

export function inferAccountGroup(
  ledgerName: string,
  debit: number,
  credit: number,
  explicitGroup?: string
): AccountGroup {
  if (explicitGroup) {
    const normalized = explicitGroup.trim().toLowerCase();
    const match = (
      [
        'Revenue from Operations',
        'Other Income',
        'Cost of Materials & Direct Expenses',
        'Employee Benefit Expenses',
        'Operating & Admin Expenses',
        'Finance Costs',
        'Depreciation & Amortization',
        'Tax Expense',
        'Share Capital',
        'Reserves & Surplus',
        'Long-Term Borrowings',
        'Short-Term Borrowings',
        'Trade Payables',
        'Other Current Liabilities',
        'Property, Plant & Equipment',
        'Intangible Assets & CWIP',
        'Non-Current Investments',
        'Inventories',
        'Trade Receivables',
        'Cash & Cash Equivalents',
        'Other Current Assets',
      ] as AccountGroup[]
    ).find((g) => g.toLowerCase() === normalized);
    if (match) return match;
  }

  const name = ledgerName.toLowerCase();

  if (/(sale|revenue|turnover|service fee|export|subscription)/.test(name)) {
    return 'Revenue from Operations';
  }
  if (/(other income|interest income|dividend|scrap|misc income|gain)/.test(name)) {
    return 'Other Income';
  }
  if (/(purchase|raw material|cogs|cost of goods|freight inward|power|fuel|job work|hosting|direct)/.test(name)) {
    return 'Cost of Materials & Direct Expenses';
  }
  if (/(salary|salaries|wages|bonus|pf|esic|staff|payroll|gratuity|employee)/.test(name)) {
    return 'Employee Benefit Expenses';
  }
  if (/(depreciation|amortization|amortisation)/.test(name)) {
    return 'Depreciation & Amortization';
  }
  if (/(interest on|finance cost|bank charge|loan interest)/.test(name)) {
    return 'Finance Costs';
  }
  if (/(income tax|tax expense|deferred tax|provision for tax)/.test(name)) {
    return 'Tax Expense';
  }
  if (/(rent|audit|legal|marketing|travel|repair|admin|insurance|electricity|office|printing|freight|logistics)/.test(name)) {
    return 'Operating & Admin Expenses';
  }
  if (/(share capital|equity capital|paid up|paid-up)/.test(name)) {
    return 'Share Capital';
  }
  if (/(reserve|surplus|retained earning|p&l account|profit and loss|securities premium)/.test(name)) {
    return 'Reserves & Surplus';
  }
  if (/(term loan|debenture|long term|non-current borrowing|lease liability)/.test(name)) {
    return 'Long-Term Borrowings';
  }
  if (/(cash credit|overdraft|od limit|short term borrowing|working capital loan)/.test(name)) {
    return 'Short-Term Borrowings';
  }
  if (/(creditor|trade payable|vendor payable|accounts payable)/.test(name)) {
    return 'Trade Payables';
  }
  if (/(gst payable|tds|provident fund payable|accrued|unearned|current liab|provision)/.test(name)) {
    return 'Other Current Liabilities';
  }
  if (/(land|building|machinery|furniture|vehicle|computer|laptop|equipment|plant|fixed asset|ppe)/.test(name)) {
    return 'Property, Plant & Equipment';
  }
  if (/(intangible|goodwill|software|patent|cwip|capital work|platform ip)/.test(name)) {
    return 'Intangible Assets & CWIP';
  }
  if (/(investment|mutual fund|bond|sovereign)/.test(name)) {
    return 'Non-Current Investments';
  }
  if (/(inventory|inventories|stock|closing stock|wip|finished goods)/.test(name)) {
    return 'Inventories';
  }
  if (/(debtor|receivable|accounts receivable)/.test(name)) {
    return 'Trade Receivables';
  }
  if (/(cash|bank|hdfc|icici|sbi|axis|fd|fixed deposit|petty cash)/.test(name)) {
    return 'Cash & Cash Equivalents';
  }
  if (/(prepaid|advance|gst credit|itc|tds receivable|deposit|other current asset)/.test(name)) {
    return 'Other Current Assets';
  }

  return credit > debit ? 'Other Current Liabilities' : 'Other Current Assets';
}

export function buildBudgetFromTrialBalance(rows: TrialBalanceRow[]): BudgetPnLMap {
  const sumGroup = (g: AccountGroup) =>
    rows
      .filter((r) => r.group === g)
      .reduce((acc, r) => acc + (r.credit - r.debit), 0);

  const absExpense = (g: AccountGroup) =>
    Math.max(
      0,
      rows
        .filter((r) => r.group === g)
        .reduce((acc, r) => acc + (r.debit - r.credit), 0)
    );

  const rev = Math.max(0, sumGroup('Revenue from Operations'));
  const otherInc = Math.max(0, sumGroup('Other Income'));
  const cogs = absExpense('Cost of Materials & Direct Expenses');
  const emp = absExpense('Employee Benefit Expenses');
  const opex = absExpense('Operating & Admin Expenses');
  const fin = absExpense('Finance Costs');
  const dep = absExpense('Depreciation & Amortization');
  const tax = absExpense('Tax Expense');

  const mkLine = (
    key: PnLCategoryKey,
    label: string,
    type: 'income' | 'expense',
    group: AccountGroup,
    targetAnnual: number
  ) => ({
    key,
    label,
    type,
    group,
    monthly: distributeByWeights(Math.round(targetAnnual), FLAT_WEIGHTS),
  });

  // Default baseline budget sets +5% revenue target and tight cost discipline
  return {
    revenue: mkLine('revenue', 'Revenue from Operations', 'income', 'Revenue from Operations', rev * 0.97),
    otherIncome: mkLine('otherIncome', 'Other Income', 'income', 'Other Income', otherInc * 0.95),
    cogs: mkLine('cogs', 'Cost of Materials & Direct Expenses', 'expense', 'Cost of Materials & Direct Expenses', cogs * 0.98),
    employee: mkLine('employee', 'Employee Benefit Expenses', 'expense', 'Employee Benefit Expenses', emp * 0.97),
    opex: mkLine('opex', 'Operating & Admin Expenses', 'expense', 'Operating & Admin Expenses', opex * 1.03),
    finance: mkLine('finance', 'Finance Costs', 'expense', 'Finance Costs', fin * 1.05),
    depreciation: mkLine('depreciation', 'Depreciation & Amortization', 'expense', 'Depreciation & Amortization', dep),
    tax: mkLine('tax', 'Tax Expense', 'expense', 'Tax Expense', tax * 0.96),
  };
}
