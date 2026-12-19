import {
  DisplayUnit,
  FinancialStatement,
  WarningLevel,
  WarningSignal,
  WarningThresholdConfig,
} from '../types/financial';
import { formatDays, formatINR, formatPercent, formatRatio } from '../utils/formatters';
import { ComputedRatioBundle } from './financialEngine';

export const DEFAULT_WARNING_THRESHOLDS: WarningThresholdConfig = {
  revenueDeclineAmberPct: 0,
  revenueDeclineRedPct: -10,
  ebitdaMarginDropAmberBps: 150,
  ebitdaMarginDropRedBps: 350,
  currentRatioAmberMin: 1.33,
  currentRatioRedMin: 1.0,
  debtIncreaseAmberPct: 15,
  debtIncreaseRedPct: 30,
  receivableDaysAmberMax: 60,
  receivableDaysRedMax: 90,
  receivableDaysSpikeAmber: 12,
  inventoryDaysAmberMax: 75,
  inventoryDaysRedMax: 110,
  inventoryDaysSpikeAmber: 15,
  payableDaysAmberMax: 60,
  payableDaysRedMax: 90,
  interestCoverageAmberMin: 2.5,
  interestCoverageRedMin: 1.5,
  dscrAmberMin: 1.25,
  dscrRedMin: 1.0,
  cccSpikeAmberDays: 15,
  cccSpikeRedDays: 30,
  netWorthAmberMax: 0,
};

export function evaluateEarlyWarnings(
  current: FinancialStatement,
  previous: FinancialStatement | null,
  bundle: ComputedRatioBundle,
  thresholds: WarningThresholdConfig,
  unit: DisplayUnit = 'lakhs'
): WarningSignal[] {
  const c = bundle.rawCurrent;
  const p = bundle.rawPrevious;

  const signals: WarningSignal[] = [];

  // 1. Falling Revenue
  {
    const g = c.revenueGrowth;
    let level: WarningLevel = 'NA';
    let reason = 'Prior-year revenue is required to assess top-line trend.';
    if (g !== null) {
      if (g <= thresholds.revenueDeclineRedPct) {
        level = 'RED';
        reason = `Revenue contracted by ${formatPercent(Math.abs(g), 1)}, breaching the severe decline threshold of ${thresholds.revenueDeclineRedPct}%.`;
      } else if (g < thresholds.revenueDeclineAmberPct) {
        level = 'AMBER';
        reason = `Revenue declined by ${formatPercent(Math.abs(g), 1)} year-on-year.`;
      } else {
        level = 'GREEN';
        reason = `Revenue grew by ${formatPercent(g, 1)} year-on-year.`;
      }
    }
    signals.push({
      id: 'falling-revenue',
      ruleName: 'Falling Revenue',
      category: 'Profitability & Demand',
      level,
      riskDescription: 'Sustained top-line contraction weakens fixed-cost absorption and cash inflows.',
      supportingFigures: `Current Revenue: ${formatINR(current.pnl.revenueFromOperations, unit)} | YoY Growth: ${formatPercent(g, 1)}`,
      previousYearComparison: previous
        ? `Previous FY Revenue: ${formatINR(previous.pnl.revenueFromOperations, unit)}`
        : 'No prior FY data available',
      reasonForWarning: reason,
      suggestedAction:
        level === 'GREEN'
          ? 'Maintain customer diversification and track quarterly order book conversion.'
          : 'Audit lost accounts, price realization, and capacity utilization; review variable cost flex plan.',
      thresholdUsed: `Illustrative: AMBER < ${thresholds.revenueDeclineAmberPct}%, RED ≤ ${thresholds.revenueDeclineRedPct}% YoY`,
    });
  }

  // 2. Declining Profitability
  {
    const cm = c.ebitdaMargin;
    const pm = p?.ebitdaMargin ?? null;
    const bpsChange = cm !== null && pm !== null ? (cm - pm) * 100 : null;
    let level: WarningLevel = 'NA';
    let reason = 'EBITDA margin could not be calculated due to incomplete P&L inputs.';
    if (cm !== null) {
      if (cm < 4 || (bpsChange !== null && bpsChange <= -thresholds.ebitdaMarginDropRedBps)) {
        level = 'RED';
        reason =
          bpsChange !== null && bpsChange <= -thresholds.ebitdaMarginDropRedBps
            ? `EBITDA margin compressed by ${Math.abs(bpsChange).toFixed(0)} bps YoY.`
            : `EBITDA margin (${formatPercent(cm, 1)}) is severely thin (< 4%).`;
      } else if (
        cm < 8 ||
        (bpsChange !== null && bpsChange <= -thresholds.ebitdaMarginDropAmberBps)
      ) {
        level = 'AMBER';
        reason =
          bpsChange !== null && bpsChange <= -thresholds.ebitdaMarginDropAmberBps
            ? `EBITDA margin declined by ${Math.abs(bpsChange).toFixed(0)} bps YoY.`
            : `EBITDA margin (${formatPercent(cm, 1)}) offers a modest operating buffer.`;
      } else {
        level = 'GREEN';
        reason = `EBITDA margin of ${formatPercent(cm, 1)} remains healthy.`;
      }
    }
    signals.push({
      id: 'declining-profitability',
      ruleName: 'Declining Profitability',
      category: 'Profitability & Demand',
      level,
      riskDescription: 'Margin erosion reduces internal accruals available for debt service and reinvestment.',
      supportingFigures: `EBITDA: ${formatINR(c.derivedPnL.ebitda, unit)} (${formatPercent(cm, 2)} margin) | PAT: ${formatINR(c.derivedPnL.pat, unit)}`,
      previousYearComparison:
        pm !== null
          ? `Previous EBITDA Margin: ${formatPercent(pm, 2)} (${bpsChange !== null ? `${bpsChange >= 0 ? '+' : ''}${bpsChange.toFixed(0)} bps` : 'N/A'})`
          : 'No prior FY comparison',
      reasonForWarning: reason,
      suggestedAction:
        level === 'GREEN'
          ? 'Monitor raw material pass-through clauses and overhead growth.'
          : 'Review gross margin by SKU, renegotiate vendor rates, and contain discretionary operating overheads.',
      thresholdUsed: `Illustrative: AMBER drop ≥ ${thresholds.ebitdaMarginDropAmberBps} bps or margin < 8%; RED drop ≥ ${thresholds.ebitdaMarginDropRedBps} bps or margin < 4%`,
    });
  }

  // 3. Low Liquidity
  {
    const cr = c.currentRatio;
    const prevCr = p?.currentRatio ?? null;
    let level: WarningLevel = 'NA';
    let reason = 'Current ratio unavailable due to missing current assets/liabilities or zero denominator.';
    if (cr !== null) {
      if (cr < thresholds.currentRatioRedMin) {
        level = 'RED';
        reason = `Current ratio (${formatRatio(cr)}) is below ${thresholds.currentRatioRedMin.toFixed(2)}x, indicating negative working capital.`;
      } else if (cr < thresholds.currentRatioAmberMin) {
        level = 'AMBER';
        reason = `Current ratio (${formatRatio(cr)}) is below typical ${thresholds.currentRatioAmberMin.toFixed(2)}x banking benchmark.`;
      } else {
        level = 'GREEN';
        reason = `Current ratio (${formatRatio(cr)}) provides comfortable short-term coverage.`;
      }
    }
    signals.push({
      id: 'low-liquidity',
      ruleName: 'Low Liquidity',
      category: 'Liquidity',
      level,
      riskDescription: 'Insufficient current assets against maturing liabilities can interrupt operations and payments.',
      supportingFigures: `Current Ratio: ${formatRatio(cr)} | Quick Ratio: ${formatRatio(c.quickRatio)} | NWC: ${formatINR(c.nwc, unit)}`,
      previousYearComparison:
        prevCr !== null ? `Previous Current Ratio: ${formatRatio(prevCr)}` : 'No prior FY comparison',
      reasonForWarning: reason,
      suggestedAction:
        level === 'GREEN'
          ? 'Preserve undrawn working capital limits as contingency liquidity.'
          : 'Accelerate overdue receivable collections, monetize slow-moving stock, and avoid funding capex from short-term lines.',
      thresholdUsed: `Illustrative: AMBER < ${thresholds.currentRatioAmberMin.toFixed(2)}x, RED < ${thresholds.currentRatioRedMin.toFixed(2)}x`,
    });
  }

  // 4. Increasing Borrowings
  {
    const debt = c.derivedBS.totalDebt;
    const prevDebt = p?.derivedBS.totalDebt ?? null;
    const debtGrowth =
      debt !== null && prevDebt !== null && prevDebt > 0
        ? ((debt - prevDebt) / prevDebt) * 100
        : null;
    let level: WarningLevel = 'NA';
    let reason = 'Requires current and prior total borrowings to measure debt escalation.';
    if (debt !== null && prevDebt !== null && prevDebt === 0) {
      level = debt > 0 ? 'AMBER' : 'GREEN';
      reason =
        debt > 0
          ? `New borrowings of ${formatINR(debt, unit)} introduced from zero prior debt.`
          : 'Company remains debt-free.';
    } else if (debtGrowth !== null) {
      const revG = c.revenueGrowth;
      const fasterThanRev = revG !== null && debtGrowth > revG + 10;
      if (debtGrowth >= thresholds.debtIncreaseRedPct) {
        level = 'RED';
        reason = `Total borrowings jumped by ${formatPercent(debtGrowth, 1)} YoY${fasterThanRev ? ' — significantly outpacing revenue growth' : ''}.`;
      } else if (debtGrowth >= thresholds.debtIncreaseAmberPct) {
        level = 'AMBER';
        reason = `Total borrowings increased by ${formatPercent(debtGrowth, 1)} YoY.`;
      } else {
        level = 'GREEN';
        reason = `Borrowings changed by ${debtGrowth >= 0 ? '+' : ''}${formatPercent(debtGrowth, 1)} YoY, within comfortable range.`;
      }
    }
    signals.push({
      id: 'increasing-borrowings',
      ruleName: 'Increasing Borrowings',
      category: 'Leverage',
      level,
      riskDescription: 'Rapid debt build-up raises fixed interest obligations and refinancing risk.',
      supportingFigures: `Total Debt: ${formatINR(debt, unit)} (LT: ${formatINR(current.balanceSheet.longTermBorrowings, unit)}, ST: ${formatINR(current.balanceSheet.shortTermBorrowings, unit)})`,
      previousYearComparison:
        prevDebt !== null
          ? `Previous Total Debt: ${formatINR(prevDebt, unit)} (${debtGrowth !== null ? `${debtGrowth >= 0 ? '+' : ''}${formatPercent(debtGrowth, 1)}` : 'N/A'})`
          : 'No prior FY comparison',
      reasonForWarning: reason,
      suggestedAction:
        level === 'GREEN'
          ? 'Continue scheduled deleveraging and align debt tenor with asset life.'
          : 'Verify whether incremental short-term debt funded operating losses or trapped working capital; pause non-essential capex.',
      thresholdUsed: `Illustrative: AMBER ≥ +${thresholds.debtIncreaseAmberPct}%, RED ≥ +${thresholds.debtIncreaseRedPct}% YoY`,
    });
  }

  // 5. Rising Receivable Days
  {
    const rd = c.receivableDays;
    const prevRd = p?.receivableDays ?? null;
    const diff = rd !== null && prevRd !== null ? rd - prevRd : null;
    let level: WarningLevel = 'NA';
    let reason = 'Receivable days unavailable due to missing receivables or zero revenue.';
    if (rd !== null) {
      if (rd > thresholds.receivableDaysRedMax) {
        level = 'RED';
        reason = `Receivable days (${formatDays(rd)}) exceed high-concern cap of ${thresholds.receivableDaysRedMax} days.`;
      } else if (
        rd > thresholds.receivableDaysAmberMax ||
        (diff !== null && diff >= thresholds.receivableDaysSpikeAmber)
      ) {
        level = 'AMBER';
        reason =
          diff !== null && diff >= thresholds.receivableDaysSpikeAmber
            ? `Receivable days increased by ${diff.toFixed(1)} days YoY to ${formatDays(rd)}.`
            : `Receivable days (${formatDays(rd)}) exceed attention level of ${thresholds.receivableDaysAmberMax} days.`;
      } else {
        level = 'GREEN';
        reason = `Collections remain timely at ${formatDays(rd)}.`;
      }
    }
    signals.push({
      id: 'rising-receivable-days',
      ruleName: 'Rising Receivable Days',
      category: 'Working Capital',
      level,
      riskDescription: 'Slow customer collections lock up cash and heighten bad-debt exposure.',
      supportingFigures: `Receivable Days: ${formatDays(rd)}${c.recApprox ? ' (closing approx.)' : ''} | Closing Debtors: ${formatINR(current.balanceSheet.tradeReceivables, unit)}`,
      previousYearComparison:
        prevRd !== null
          ? `Previous Receivable Days: ${formatDays(prevRd)} (${diff !== null ? `${diff >= 0 ? '+' : ''}${diff.toFixed(1)} days` : 'N/A'})`
          : 'No prior FY comparison',
      reasonForWarning: reason,
      suggestedAction:
        level === 'GREEN'
          ? 'Keep enforcing credit limits and invoice follow-up cadence.'
          : 'Prioritize >60-day overdue invoices, tighten credit terms for slow payers, and reconcile disputed bills.',
      thresholdUsed: `Illustrative: AMBER > ${thresholds.receivableDaysAmberMax}d or +${thresholds.receivableDaysSpikeAmber}d YoY; RED > ${thresholds.receivableDaysRedMax}d`,
    });
  }

  // 6. Inventory Accumulation
  {
    const idays = c.inventoryDays;
    const prevIdays = p?.inventoryDays ?? null;
    const diff = idays !== null && prevIdays !== null ? idays - prevIdays : null;
    let level: WarningLevel = 'NA';
    let reason = 'Inventory days unavailable due to missing inventory or zero COGS.';
    if (idays !== null) {
      if (idays > thresholds.inventoryDaysRedMax) {
        level = 'RED';
        reason = `Inventory days (${formatDays(idays)}) exceed ${thresholds.inventoryDaysRedMax} days, indicating heavy stock buildup.`;
      } else if (
        idays > thresholds.inventoryDaysAmberMax ||
        (diff !== null && diff >= thresholds.inventoryDaysSpikeAmber)
      ) {
        level = 'AMBER';
        reason =
          diff !== null && diff >= thresholds.inventoryDaysSpikeAmber
            ? `Inventory holding period rose by ${diff.toFixed(1)} days YoY.`
            : `Inventory days (${formatDays(idays)}) exceed ${thresholds.inventoryDaysAmberMax} days.`;
      } else {
        level = 'GREEN';
        reason = `Inventory holding period (${formatDays(idays)}) is aligned with operations.`;
      }
    }
    signals.push({
      id: 'inventory-accumulation',
      ruleName: 'Inventory Accumulation',
      category: 'Working Capital',
      level,
      riskDescription: 'Excess inventory ties up borrowing limits and carries obsolescence or valuation risk.',
      supportingFigures: `Inventory Days: ${formatDays(idays)}${c.invApprox ? ' (closing approx.)' : ''} | Closing Stock: ${formatINR(current.balanceSheet.inventory, unit)}`,
      previousYearComparison:
        prevIdays !== null
          ? `Previous Inventory Days: ${formatDays(prevIdays)} (${diff !== null ? `${diff >= 0 ? '+' : ''}${diff.toFixed(1)} days` : 'N/A'})`
          : 'No prior FY comparison',
      reasonForWarning: reason,
      suggestedAction:
        level === 'GREEN'
          ? 'Maintain reorder levels linked to firm sales orders.'
          : 'Conduct slow-moving/non-moving stock audit, pause non-urgent raw material purchases, and liquidate aged stock.',
      thresholdUsed: `Illustrative: AMBER > ${thresholds.inventoryDaysAmberMax}d or +${thresholds.inventoryDaysSpikeAmber}d YoY; RED > ${thresholds.inventoryDaysRedMax}d`,
    });
  }

  // 7. Delayed Supplier Payments
  {
    const pd = c.payableDays;
    const prevPd = p?.payableDays ?? null;
    const diff = pd !== null && prevPd !== null ? pd - prevPd : null;
    let level: WarningLevel = 'NA';
    let reason = 'Payable days unavailable due to missing payables or zero COGS.';
    if (pd !== null) {
      if (pd > thresholds.payableDaysRedMax) {
        level = 'RED';
        reason = `Payable days (${formatDays(pd)}) exceed ${thresholds.payableDaysRedMax} days — elevated risk of supplier disruption and MSME 43B(h) compliance issues.`;
      } else if (pd > thresholds.payableDaysAmberMax) {
        level = 'AMBER';
        reason = `Payable days (${formatDays(pd)}) exceed ${thresholds.payableDaysAmberMax} days.`;
      } else {
        level = 'GREEN';
        reason = `Creditor payment cycle (${formatDays(pd)}) appears within normal commercial terms.`;
      }
    }
    signals.push({
      id: 'delayed-supplier-payments',
      ruleName: 'Delayed Supplier Payments',
      category: 'Working Capital',
      level,
      riskDescription: 'Stretching supplier payments beyond credit terms signals cash strain and risks supply stoppage.',
      supportingFigures: `Payable Days: ${formatDays(pd)}${c.payApprox ? ' (closing approx.)' : ''} | Closing Creditors: ${formatINR(current.balanceSheet.tradePayables, unit)}`,
      previousYearComparison:
        prevPd !== null
          ? `Previous Payable Days: ${formatDays(prevPd)} (${diff !== null ? `${diff >= 0 ? '+' : ''}${diff.toFixed(1)} days` : 'N/A'})`
          : 'No prior FY comparison',
      reasonForWarning: reason,
      suggestedAction:
        level === 'GREEN'
          ? 'Track statutory MSME vendor payment deadlines to preserve trade terms.'
          : 'Separate critical vendors, communicate payment schedules, and check tax disallowance risk for overdue MSME suppliers.',
      thresholdUsed: `Illustrative: AMBER > ${thresholds.payableDaysAmberMax}d, RED > ${thresholds.payableDaysRedMax}d`,
    });
  }

  // 8. Weak Interest Coverage
  {
    const icr = c.interestCoverage;
    const prevIcr = p?.interestCoverage ?? null;
    let level: WarningLevel = 'NA';
    let reason = 'Interest coverage unavailable (zero or missing interest expense / EBIT).';
    if (icr !== null) {
      if (icr < thresholds.interestCoverageRedMin) {
        level = 'RED';
        reason = `Interest coverage (${formatRatio(icr)}) is below ${thresholds.interestCoverageRedMin.toFixed(2)}x.`;
      } else if (icr < thresholds.interestCoverageAmberMin) {
        level = 'AMBER';
        reason = `Interest coverage (${formatRatio(icr)}) sits between ${thresholds.interestCoverageRedMin.toFixed(2)}x and ${thresholds.interestCoverageAmberMin.toFixed(2)}x.`;
      } else {
        level = 'GREEN';
        reason = `EBIT comfortably covers interest expense by ${formatRatio(icr)}.`;
      }
    }
    signals.push({
      id: 'weak-interest-coverage',
      ruleName: 'Weak Interest Coverage',
      category: 'Repayment Capacity',
      level,
      riskDescription: 'Thin interest coverage leaves operations vulnerable to earnings dips or rate hikes.',
      supportingFigures: `ICR: ${formatRatio(icr)} | EBIT: ${formatINR(c.derivedPnL.ebit, unit)} | Interest: ${formatINR(current.pnl.interest, unit)}`,
      previousYearComparison:
        prevIcr !== null ? `Previous ICR: ${formatRatio(prevIcr)}` : 'No prior FY comparison',
      reasonForWarning: reason,
      suggestedAction:
        level === 'GREEN'
          ? 'Evaluate prepayment or rate renegotiation opportunities as surplus accrues.'
          : 'Review borrowing cost across lenders, retire high-cost unsecured debt, and protect operating margins.',
      thresholdUsed: `Illustrative: AMBER < ${thresholds.interestCoverageAmberMin.toFixed(2)}x, RED < ${thresholds.interestCoverageRedMin.toFixed(2)}x`,
    });
  }

  // 9. Low DSCR
  {
    const dscr = c.dscr;
    const prevDscr = p?.dscr ?? null;
    let level: WarningLevel = 'NA';
    let reason = 'DSCR unavailable (missing PAT, depreciation, interest, or scheduled principal repayment).';
    if (dscr !== null) {
      if (dscr < thresholds.dscrRedMin) {
        level = 'RED';
        reason = `Cash-accrual DSCR (${formatRatio(dscr)}) is below 1.00x — internal accruals fall short of scheduled debt service.`;
      } else if (dscr < thresholds.dscrAmberMin) {
        level = 'AMBER';
        reason = `Cash-accrual DSCR (${formatRatio(dscr)}) is below preferred ${thresholds.dscrAmberMin.toFixed(2)}x buffer.`;
      } else {
        level = 'GREEN';
        reason = `Cash-accrual DSCR (${formatRatio(dscr)}) indicates adequate repayment capacity.`;
      }
    }
    signals.push({
      id: 'low-dscr',
      ruleName: 'Low DSCR',
      category: 'Repayment Capacity',
      level,
      riskDescription: 'Debt Service Coverage below threshold heightens installment default or restructuring pressure.',
      supportingFigures: `DSCR: ${formatRatio(dscr)} | Accruals: ${formatINR(c.dscrNum, unit)} | Debt Service: ${formatINR(c.dscrDen, unit)}`,
      previousYearComparison:
        prevDscr !== null ? `Previous DSCR: ${formatRatio(prevDscr)}` : 'No prior FY comparison',
      reasonForWarning: reason,
      suggestedAction:
        level === 'GREEN'
          ? 'Maintain DSCR covenant tracking prior to taking incremental term loans.'
          : 'Engage lenders proactively on amortization alignment, defer non-critical capex, and build cash reserve.',
      thresholdUsed: `Illustrative: AMBER < ${thresholds.dscrAmberMin.toFixed(2)}x, RED < ${thresholds.dscrRedMin.toFixed(2)}x`,
    });
  }

  // 10. Negative Operating Cash Flow
  {
    const ocf = current.additional.operatingCashFlow;
    const prevOcf = previous?.additional.operatingCashFlow ?? null;
    let level: WarningLevel = 'NA';
    let reason = 'Operating cash flow figure not provided in Additional Financial Information.';
    if (ocf !== null) {
      if (ocf < 0) {
        level = 'RED';
        reason = `Negative operating cash flow (${formatINR(ocf, unit)}) shows core operations consumed cash.`;
      } else if (c.derivedPnL.ebitda !== null && c.derivedPnL.ebitda > 0 && ocf < c.derivedPnL.ebitda * 0.4) {
        level = 'AMBER';
        reason = `Operating cash flow is positive but converts less than 40% of EBITDA into cash.`;
      } else {
        level = 'GREEN';
        reason = `Positive operating cash generation of ${formatINR(ocf, unit)}.`;
      }
    }
    signals.push({
      id: 'negative-ocf',
      ruleName: 'Negative Operating Cash Flow',
      category: 'Cash Flow',
      level,
      riskDescription: 'Sustained negative operating cash flow forces reliance on external borrowings or equity infusion.',
      supportingFigures: `Operating Cash Flow: ${formatINR(ocf, unit)} | EBITDA: ${formatINR(c.derivedPnL.ebitda, unit)} | Capex: ${formatINR(current.additional.capitalExpenditure, unit)}`,
      previousYearComparison:
        prevOcf !== null ? `Previous OCF: ${formatINR(prevOcf, unit)}` : 'No prior FY comparison',
      reasonForWarning: reason,
      suggestedAction:
        level === 'GREEN'
          ? 'Monitor cash conversion quarterly relative to EBITDA.'
          : 'Reconcile EBITDA-to-OCF bridge to isolate working capital leakage and restore positive cash conversion.',
      thresholdUsed: 'Illustrative: RED < ₹0; AMBER < 40% of positive EBITDA',
    });
  }

  // 11. Increasing Cash Conversion Cycle
  {
    const ccc = c.ccc;
    const prevCcc = p?.ccc ?? null;
    const diff = ccc !== null && prevCcc !== null ? ccc - prevCcc : null;
    let level: WarningLevel = 'NA';
    let reason = 'Cash conversion cycle unavailable due to missing turnover components.';
    if (ccc !== null) {
      if (diff !== null && diff >= thresholds.cccSpikeRedDays) {
        level = 'RED';
        reason = `Cash conversion cycle expanded by ${diff.toFixed(1)} days YoY to ${formatDays(ccc)}.`;
      } else if (diff !== null && diff >= thresholds.cccSpikeAmberDays) {
        level = 'AMBER';
        reason = `Cash conversion cycle lengthened by ${diff.toFixed(1)} days YoY to ${formatDays(ccc)}.`;
      } else if (ccc > 110) {
        level = 'AMBER';
        reason = `Absolute cash conversion cycle (${formatDays(ccc)}) is structurally long.`;
      } else {
        level = 'GREEN';
        reason = `Cash conversion cycle (${formatDays(ccc)}) remains disciplined.`;
      }
    }
    signals.push({
      id: 'increasing-ccc',
      ruleName: 'Increasing Cash Conversion Cycle',
      category: 'Working Capital',
      level,
      riskDescription: 'A widening cash cycle forces higher working capital debt even when revenues are stable.',
      supportingFigures: `CCC: ${formatDays(ccc)} (Rec: ${formatDays(c.receivableDays)} + Inv: ${formatDays(c.inventoryDays)} − Pay: ${formatDays(c.payableDays)})`,
      previousYearComparison:
        prevCcc !== null
          ? `Previous CCC: ${formatDays(prevCcc)} (${diff !== null ? `${diff >= 0 ? '+' : ''}${diff.toFixed(1)} days` : 'N/A'})`
          : 'No prior FY comparison',
      reasonForWarning: reason,
      suggestedAction:
        level === 'GREEN'
          ? 'Maintain tight alignment between collection, stock, and supplier cycles.'
          : 'Target the largest driver (receivables or inventory) to shorten the net cash lock-up period.',
      thresholdUsed: `Illustrative: AMBER +${thresholds.cccSpikeAmberDays}d YoY (or >110d); RED +${thresholds.cccSpikeRedDays}d YoY`,
    });
  }

  // 12. Negative Net Worth
  {
    const nw = c.derivedBS.netWorth;
    const prevNw = p?.derivedBS.netWorth ?? null;
    let level: WarningLevel = 'NA';
    let reason = 'Capital/Equity or Reserves missing.';
    if (nw !== null) {
      if (nw < 0) {
        level = 'RED';
        reason = `Negative net worth (${formatINR(nw, unit)}) indicates accumulated losses have eroded owner capital.`;
      } else if (nw <= thresholds.netWorthAmberMax || (prevNw !== null && nw < prevNw)) {
        level = 'AMBER';
        reason =
          prevNw !== null && nw < prevNw
            ? `Net worth declined from ${formatINR(prevNw, unit)} to ${formatINR(nw, unit)}.`
            : `Net worth is zero or at/below attention floor.`;
      } else {
        level = 'GREEN';
        reason = `Positive net worth cushion of ${formatINR(nw, unit)}.`;
      }
    }
    signals.push({
      id: 'negative-net-worth',
      ruleName: 'Negative Net Worth',
      category: 'Solvency',
      level,
      riskDescription: 'Eroded equity impairs borrowing eligibility, covenant compliance, and business continuity.',
      supportingFigures: `Net Worth: ${formatINR(nw, unit)} (Capital: ${formatINR(current.balanceSheet.capitalEquity, unit)}, Reserves: ${formatINR(current.balanceSheet.reserves, unit)})`,
      previousYearComparison:
        prevNw !== null ? `Previous Net Worth: ${formatINR(prevNw, unit)}` : 'No prior FY comparison',
      reasonForWarning: reason,
      suggestedAction:
        level === 'GREEN'
          ? 'Continue retaining adequate earnings to support future growth.'
          : 'Consider promoter equity infusion, halt drawings/dividends, and implement an operational turnaround plan.',
      thresholdUsed: `Illustrative: RED < ₹0; AMBER declining YoY or ≤ ${formatINR(thresholds.netWorthAmberMax, unit)}`,
    });
  }

  return signals;
}

export function summarizeWarningCounts(signals: WarningSignal[]) {
  return signals.reduce(
    (acc, s) => {
      if (s.level === 'RED') acc.red += 1;
      else if (s.level === 'AMBER') acc.amber += 1;
      else if (s.level === 'GREEN') acc.green += 1;
      else acc.na += 1;
      return acc;
    },
    { red: 0, amber: 0, green: 0, na: 0 }
  );
}
