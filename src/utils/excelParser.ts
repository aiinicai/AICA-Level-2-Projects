import * as XLSX from 'xlsx';
import {
  AccountGroup,
  BudgetPnLMap,
  FISCAL_MONTHS,
  FiscalMonth,
  MonthlyPnLMatrixRow,
  PnLCategoryKey,
  TrialBalanceRow,
} from '../types/finance';
import {
  SEASONALITY_CURVE,
  buildBudgetFromTrialBalance,
  inferAccountGroup,
} from '../data/sampleDatasets';
import {PNL_GROUP_MAP, sumMonthly} from './accountingEngine';

export interface ParsedTrialBalanceResult {
  rows: TrialBalanceRow[];
  totalDebit: number;
  totalCredit: number;
  hasMonthlyColumns: boolean;
  hasBudgetColumns: boolean;
  parsedBudget?: BudgetPnLMap;
  warnings: string[];
}

function cleanNumber(val: unknown): number {
  if (typeof val === 'number') return isFinite(val) ? val : 0;
  if (typeof val === 'string') {
    const cleaned = val.replace(/[₹$,\s]/g, '').replace(/\((.*)\)/, '-$1');
    const num = parseFloat(cleaned);
    return isFinite(num) ? num : 0;
  }
  return 0;
}

const INCOME_GROUPS: AccountGroup[] = [
  'Revenue from Operations',
  'Other Income',
];

const GROUP_TO_PNL_KEY: Partial<Record<AccountGroup, PnLCategoryKey>> = {
  'Revenue from Operations': 'revenue',
  'Other Income': 'otherIncome',
  'Cost of Materials & Direct Expenses': 'cogs',
  'Employee Benefit Expenses': 'employee',
  'Operating & Admin Expenses': 'opex',
  'Finance Costs': 'finance',
  'Depreciation & Amortization': 'depreciation',
  'Tax Expense': 'tax',
};

const PNL_KEY_LABELS: Record<
  PnLCategoryKey,
  {label: string; type: 'income' | 'expense'; group: AccountGroup}
> = {
  revenue: {
    label: 'Revenue from Operations',
    type: 'income',
    group: 'Revenue from Operations',
  },
  otherIncome: {
    label: 'Other Income',
    type: 'income',
    group: 'Other Income',
  },
  cogs: {
    label: 'Cost of Materials & Direct Expenses',
    type: 'expense',
    group: 'Cost of Materials & Direct Expenses',
  },
  employee: {
    label: 'Employee Benefit Expenses',
    type: 'expense',
    group: 'Employee Benefit Expenses',
  },
  opex: {
    label: 'Operating & Admin Expenses',
    type: 'expense',
    group: 'Operating & Admin Expenses',
  },
  finance: {
    label: 'Finance Costs',
    type: 'expense',
    group: 'Finance Costs',
  },
  depreciation: {
    label: 'Depreciation & Amortization',
    type: 'expense',
    group: 'Depreciation & Amortization',
  },
  tax: {
    label: 'Tax Expense',
    type: 'expense',
    group: 'Tax Expense',
  },
};

function createEmptyBudgetMap(): BudgetPnLMap {
  const emptyMonthly = () =>
    FISCAL_MONTHS.reduce(
      (acc, m) => {
        acc[m] = 0;
        return acc;
      },
      {} as Record<FiscalMonth, number>
    );

  return (Object.keys(PNL_KEY_LABELS) as PnLCategoryKey[]).reduce(
    (acc, key) => {
      acc[key] = {
        key,
        label: PNL_KEY_LABELS[key].label,
        type: PNL_KEY_LABELS[key].type,
        group: PNL_KEY_LABELS[key].group,
        monthly: emptyMonthly(),
      };
      return acc;
    },
    {} as BudgetPnLMap
  );
}

export async function parseTrialBalanceFile(
  file: File
): Promise<ParsedTrialBalanceResult> {
  const buffer = await file.arrayBuffer();
  const workbook = XLSX.read(buffer, {type: 'array'});
  const firstSheetName = workbook.SheetNames[0];
  if (!firstSheetName) {
    throw new Error('The uploaded workbook contains no sheets.');
  }

  const sheet = workbook.Sheets[firstSheetName];
  const rawRows = XLSX.utils.sheet_to_json<Record<string, unknown>>(sheet, {
    defval: '',
  });

  if (rawRows.length === 0) {
    throw new Error('The uploaded sheet has no data rows.');
  }

  const warnings: string[] = [];
  const sampleKeys = Object.keys(rawRows[0]);
  const findKey = (candidates: string[]) =>
    sampleKeys.find((k) =>
      candidates.some((c) => k.trim().toLowerCase() === c.toLowerCase())
    ) ||
    sampleKeys.find((k) =>
      candidates.some((c) => k.trim().toLowerCase().includes(c.toLowerCase()))
    );

  const codeKey = findKey(['Account Code', 'Code', 'Ledger Code', 'GL Code']);
  const nameKey = findKey([
    'Ledger Name',
    'Particulars',
    'Account Name',
    'Ledger',
    'Account',
    'Description',
  ]);
  const groupKey = findKey([
    'Schedule III Group',
    'Group',
    'Category',
    'Account Group',
    'Head',
  ]);
  const debitKey = findKey(['Debit', 'Dr', 'Debit (INR)', 'Closing Debit']);
  const creditKey = findKey(['Credit', 'Cr', 'Credit (INR)', 'Closing Credit']);
  const annualBudgetKey = findKey([
    'Annual Budget',
    'Budget Total',
    'FY Budget',
    'Budgeted Amount',
  ]);

  if (!nameKey) {
    throw new Error(
      'Could not find a "Ledger Name" or "Particulars" column in the uploaded file.'
    );
  }

  // Detect monthly Actual columns (Apr / Apr Actual / Apr Act / Actual Apr)
  // AND monthly Budget columns (Apr Budget / Apr Bgt / Budget Apr)
  const monthActualKeyMap: Partial<Record<FiscalMonth, string>> = {};
  const monthBudgetKeyMap: Partial<Record<FiscalMonth, string>> = {};

  FISCAL_MONTHS.forEach((m) => {
    const ml = m.toLowerCase();
    const budgetMatch = sampleKeys.find((k) => {
      const kl = k.trim().toLowerCase();
      return (
        kl === `${ml} budget` ||
        kl === `${ml} bgt` ||
        kl === `${ml}-budget` ||
        kl === `${ml}_budget` ||
        kl === `budget ${ml}` ||
        kl === `bgt ${ml}` ||
        kl === `${ml} (budget)`
      );
    });
    if (budgetMatch) {
      monthBudgetKeyMap[m] = budgetMatch;
    }

    const actualMatch = sampleKeys.find((k) => {
      if (k === budgetMatch) return false;
      const kl = k.trim().toLowerCase();
      return (
        kl === ml ||
        kl === `${ml} actual` ||
        kl === `${ml} act` ||
        kl === `${ml}-actual` ||
        kl === `${ml}_actual` ||
        kl === `actual ${ml}` ||
        kl === `act ${ml}` ||
        kl === `${ml} (actual)` ||
        (kl.startsWith(`${ml} `) && !/(budget|bgt)/.test(kl)) ||
        (kl.startsWith(`${ml}-`) && !/(budget|bgt)/.test(kl))
      );
    });
    if (actualMatch) {
      monthActualKeyMap[m] = actualMatch;
    }
  });

  const hasMonthlyColumns = Object.keys(monthActualKeyMap).length >= 6;
  const hasMonthlyBudgetCols = Object.keys(monthBudgetKeyMap).length >= 6;

  if (!debitKey && !creditKey && !hasMonthlyColumns) {
    throw new Error(
      'Could not find "Debit"/"Credit" or monthly Actual columns in the uploaded file.'
    );
  }

  const rows: TrialBalanceRow[] = [];
  const accumulatedBudget = createEmptyBudgetMap();
  let foundAnyBudgetData = false;

  rawRows.forEach((raw, idx) => {
    const ledgerName = String(raw[nameKey] ?? '').trim();
    if (!ledgerName || /^(total|grand total|sum)$/i.test(ledgerName)) {
      return;
    }

    let debit = debitKey ? Math.max(0, cleanNumber(raw[debitKey])) : 0;
    let credit = creditKey ? Math.max(0, cleanNumber(raw[creditKey])) : 0;

    let monthlyActuals: Record<FiscalMonth, number> | undefined;
    let monthlySum = 0;
    if (hasMonthlyColumns) {
      const mRecord = {} as Record<FiscalMonth, number>;
      FISCAL_MONTHS.forEach((m) => {
        const mk = monthActualKeyMap[m];
        const v = mk ? Math.abs(cleanNumber(raw[mk])) : 0;
        mRecord[m] = v;
        monthlySum += v;
      });
      monthlyActuals = mRecord;
    }

    const explicitGroup = groupKey ? String(raw[groupKey] ?? '').trim() : '';
    const group = inferAccountGroup(ledgerName, debit, credit, explicitGroup);

    // If Debit & Credit are both 0 but monthly actuals were provided, derive Dr/Cr from monthly sum
    if (debit === 0 && credit === 0 && monthlySum > 0) {
      if (INCOME_GROUPS.includes(group)) {
        credit = monthlySum;
      } else {
        debit = monthlySum;
      }
    }

    // Check if ledger has budget numbers even when actual is 0
    const pnlKey = GROUP_TO_PNL_KEY[group];
    let rowBudgetSum = 0;
    if (pnlKey && hasMonthlyBudgetCols) {
      FISCAL_MONTHS.forEach((m) => {
        const bk = monthBudgetKeyMap[m];
        const bVal = bk ? Math.max(0, cleanNumber(raw[bk])) : 0;
        if (bVal > 0) {
          accumulatedBudget[pnlKey].monthly[m] += Math.round(bVal);
          rowBudgetSum += bVal;
          foundAnyBudgetData = true;
        }
      });
    } else if (pnlKey && annualBudgetKey) {
      const annBgt = Math.max(0, cleanNumber(raw[annualBudgetKey]));
      if (annBgt > 0) {
        FISCAL_MONTHS.forEach((m) => {
          accumulatedBudget[pnlKey].monthly[m] += Math.round(
            annBgt * SEASONALITY_CURVE[m]
          );
        });
        rowBudgetSum = annBgt;
        foundAnyBudgetData = true;
      }
    }

    if (debit === 0 && credit === 0 && rowBudgetSum === 0) return;

    const code = codeKey
      ? String(raw[codeKey] ?? '').trim() || `${1000 + idx}`
      : `${1000 + idx}`;

    rows.push({
      id: `upload-${idx}-${Date.now()}`,
      code,
      ledgerName,
      group,
      debit,
      credit,
      monthlyActuals,
    });
  });

  if (rows.length === 0) {
    throw new Error(
      'No valid ledger rows with Debit, Credit, or Monthly balances found.'
    );
  }

  // Check if a second sheet named "Budget" / "Budgeted PnL" exists and no budget cols on Sheet 1
  if (!foundAnyBudgetData && workbook.SheetNames.length > 1) {
    const budgetSheetName = workbook.SheetNames.find((s) =>
      /(budget|bgt)/i.test(s)
    );
    if (budgetSheetName) {
      const bSheet = workbook.Sheets[budgetSheetName];
      const bRows = XLSX.utils.sheet_to_json<Record<string, unknown>>(bSheet, {
        defval: '',
      });
      if (bRows.length > 0) {
        const bKeys = Object.keys(bRows[0]);
        const headCol = bKeys.find((k) =>
          /(head|particular|group|category|ledger)/i.test(k)
        );
        if (headCol) {
          bRows.forEach((br) => {
            const label = String(br[headCol] ?? '').trim();
            if (!label) return;
            const inferred = inferAccountGroup(label, 0, 0, label);
            const pKey = GROUP_TO_PNL_KEY[inferred];
            if (!pKey) return;
            FISCAL_MONTHS.forEach((m) => {
              const col = bKeys.find(
                (k) => k.trim().toLowerCase() === m.toLowerCase()
              );
              if (col) {
                const v = Math.max(0, cleanNumber(br[col]));
                if (v > 0) {
                  accumulatedBudget[pKey].monthly[m] += Math.round(v);
                  foundAnyBudgetData = true;
                }
              }
            });
          });
        }
      }
    }
  }

  const totalDebit = rows.reduce((s, r) => s + r.debit, 0);
  const totalCredit = rows.reduce((s, r) => s + r.credit, 0);

  if (Math.abs(totalDebit - totalCredit) > 10) {
    warnings.push(
      `Trial Balance is out of balance by ₹ ${Math.abs(
        totalDebit - totalCredit
      ).toLocaleString('en-IN')}. Review ledger mappings or figures.`
    );
  }

  return {
    rows,
    totalDebit,
    totalCredit,
    hasMonthlyColumns,
    hasBudgetColumns: foundAnyBudgetData,
    parsedBudget: foundAnyBudgetData
      ? accumulatedBudget
      : buildBudgetFromTrialBalance(rows),
    warnings,
  };
}

export function buildTrialBalanceWorkbook(
  rows: TrialBalanceRow[],
  includeMonthly = true
): XLSX.WorkBook {
  const sheetData = rows.map((r) => {
    const base: Record<string, string | number> = {
      'Account Code': r.code,
      'Ledger Name': r.ledgerName,
      'Schedule III Group': r.group,
      Debit: r.debit,
      Credit: r.credit,
    };
    if (includeMonthly && r.monthlyActuals) {
      FISCAL_MONTHS.forEach((m) => {
        base[m] = r.monthlyActuals?.[m] ?? 0;
      });
    }
    return base;
  });

  const ws = XLSX.utils.json_to_sheet(sheetData);
  const wb = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(wb, ws, 'Trial Balance');
  return wb;
}

export function buildMonthlyTBWithBudgetWorkbook(
  rows: TrialBalanceRow[],
  budget: BudgetPnLMap
): XLSX.WorkBook {
  // Compute group actual totals to distribute group-level budget proportionally down to ledgers
  const groupTotals: Partial<Record<AccountGroup, number>> = {};
  rows.forEach((r) => {
    const isInc = INCOME_GROUPS.includes(r.group);
    const val = Math.max(0, isInc ? r.credit - r.debit : r.debit - r.credit);
    groupTotals[r.group] = (groupTotals[r.group] || 0) + val;
  });

  const sheetData = rows.map((r) => {
    const base: Record<string, string | number> = {
      'Account Code': r.code,
      'Ledger Name': r.ledgerName,
      'Schedule III Group': r.group,
      Debit: r.debit,
      Credit: r.credit,
    };

    const isInc = INCOME_GROUPS.includes(r.group);
    const ledgerNet = Math.max(
      0,
      isInc ? r.credit - r.debit : r.debit - r.credit
    );
    const grpTotal = groupTotals[r.group] || 0;
    const share = grpTotal > 0 ? ledgerNet / grpTotal : 0;
    const pKey = GROUP_TO_PNL_KEY[r.group];

    FISCAL_MONTHS.forEach((m) => {
      const actM = r.monthlyActuals
        ? r.monthlyActuals[m] || 0
        : Math.round(ledgerNet * SEASONALITY_CURVE[m]);
      base[`${m} Actual`] = actM;

      if (pKey && budget[pKey]) {
        base[`${m} Budget`] = Math.round((budget[pKey].monthly[m] || 0) * share);
      } else {
        base[`${m} Budget`] = 0;
      }
    });

    return base;
  });

  const ws1 = XLSX.utils.json_to_sheet(sheetData);
  const wb = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(wb, ws1, 'Monthly TB & Budget');

  // Also include Budgeted PnL sheet for reference
  const bgtRows = Object.values(budget).map((line) => {
    const row: Record<string, string | number> = {
      'P&L Head': line.label,
      Type: line.type === 'income' ? 'Income' : 'Expense',
      'FY Total': sumMonthly(line.monthly),
    };
    FISCAL_MONTHS.forEach((m) => {
      row[m] = line.monthly[m];
    });
    return row;
  });
  const ws2 = XLSX.utils.json_to_sheet(bgtRows);
  XLSX.utils.book_append_sheet(wb, ws2, 'Budgeted PnL');
  return wb;
}

export function buildBudgetWorkbook(budget: BudgetPnLMap): XLSX.WorkBook {
  const sheetData = Object.values(budget).map((line) => {
    const row: Record<string, string | number> = {
      'P&L Head': line.label,
      Type: line.type === 'income' ? 'Income' : 'Expense',
      'FY Total': sumMonthly(line.monthly),
    };
    FISCAL_MONTHS.forEach((m) => {
      row[m] = line.monthly[m];
    });
    return row;
  });

  const ws = XLSX.utils.json_to_sheet(sheetData);
  const wb = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(wb, ws, 'Budgeted PnL');
  return wb;
}

export function downloadTrialBalanceExcel(
  rows: TrialBalanceRow[],
  filename = 'Trial_Balance_Template.xlsx'
) {
  const wb = buildTrialBalanceWorkbook(rows, true);
  XLSX.writeFile(wb, filename);
}

export function downloadMonthlyTBWithBudgetExcel(
  rows: TrialBalanceRow[],
  budget: BudgetPnLMap,
  filename = 'Monthly_Trial_Balance_With_Budget.xlsx'
) {
  const wb = buildMonthlyTBWithBudgetWorkbook(rows, budget);
  XLSX.writeFile(wb, filename);
}

export function downloadBudgetExcel(
  budget: BudgetPnLMap,
  filename = 'Budgeted_PnL_Schedule.xlsx'
) {
  const wb = buildBudgetWorkbook(budget);
  XLSX.writeFile(wb, filename);
}

export function downloadMonthlyMISComparisonExcel(
  matrixRows: MonthlyPnLMatrixRow[],
  filename = 'Monthly_MIS_Comparison_Report.xlsx'
) {
  const data = matrixRows.map((row) => {
    const rec: Record<string, string | number> = {
      Particulars: row.label,
      'FY Actual': row.fyTotal.actual,
      'FY Budget': row.fyTotal.budget,
      'FY Variance': row.fyTotal.variance,
      'FY Var %': Number(row.fyTotal.variancePct.toFixed(1)),
    };
    FISCAL_MONTHS.forEach((m) => {
      const c = row.months[m];
      rec[`${m} Actual`] = c.actual;
      rec[`${m} Budget`] = c.budget;
      rec[`${m} Variance`] = c.variance;
    });
    return rec;
  });

  const ws = XLSX.utils.json_to_sheet(data);
  const wb = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(wb, ws, 'Monthly MIS Comparison');
  XLSX.writeFile(wb, filename);
}

export function workbookToArrayBuffer(wb: XLSX.WorkBook): ArrayBuffer {
  return XLSX.write(wb, {bookType: 'xlsx', type: 'array'}) as ArrayBuffer;
}

void PNL_GROUP_MAP;
