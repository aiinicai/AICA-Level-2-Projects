import type {
  ExtractedTransaction,
  LedgerEntry,
  ReconciliationSummary,
} from '../types/finance.ts';

export interface GeneratedAlert {
  alertType: string;
  severity: 'high' | 'medium' | 'low';
  title: string;
  reason: string;
  evidenceDetails: string;
  transactionIds: number[];
  totalAmount: number;
}

const PERSONAL_MERCHANTS = [
  'SWIGGY',
  'ZOMATO',
  'NETFLIX',
  'BOOKMYSHOW',
  'MAKEMYTRIP',
  'GOIBIBO',
  'MYNTRA',
  'NYKAA',
  'HOTSTAR',
  'SPOTIFY',
  'PLAYSTATION',
  'DECATHLON',
  'PVR',
  'INOX',
  'UBER EATS',
  'DOMINOS',
  'STARBUCKS',
];

function daysBetween(d1: string, d2: string): number {
  const t1 = new Date(d1).getTime();
  const t2 = new Date(d2).getTime();
  if (Number.isNaN(t1) || Number.isNaN(t2)) return 999;
  return Math.abs(Math.round((t1 - t2) / (1000 * 60 * 60 * 24)));
}

export function runDetectiveEngine(
  txs: Array<ExtractedTransaction & { id: number }>
): GeneratedAlert[] {
  const alerts: GeneratedAlert[] = [];
  if (txs.length === 0) return alerts;

  // 1. Duplicate Transaction Candidates (same/1-day date, exact amount, same/similar narration)
  const seenMap = new Map<string, Array<ExtractedTransaction & { id: number }>>();
  for (const t of txs) {
    const amt = t.debit > 0 ? `D:${t.debit.toFixed(2)}` : `C:${t.credit.toFixed(2)}`;
    const normDesc = t.description.toUpperCase().replace(/[^A-Z]/g, '').slice(0, 14);
    const key = `${amt}|${normDesc}`;
    const arr = seenMap.get(key) || [];
    arr.push(t);
    seenMap.set(key, arr);
  }
  for (const [, group] of seenMap.entries()) {
    if (group.length >= 2) {
      const sorted = [...group].sort((a, b) => a.txDate.localeCompare(b.txDate));
      for (let i = 0; i < sorted.length - 1; i++) {
        if (daysBetween(sorted[i].txDate, sorted[i + 1].txDate) <= 2) {
          const amt = sorted[i].debit || sorted[i].credit;
          alerts.push({
            alertType: 'Duplicate Candidate',
            severity: 'high',
            title: `Possible Duplicate Entry of ₹${amt.toLocaleString('en-IN')}`,
            reason:
              'Two transactions with identical amount and matching narration occurred within 48 hours. Verify with voucher/bank UTR before finalizing books.',
            evidenceDetails: `${sorted[i].txDate} (${sorted[i].description}) and ${sorted[i + 1].txDate} (${sorted[i + 1].description})`,
            transactionIds: [sorted[i].id, sorted[i + 1].id],
            totalAmount: amt * 2,
          });
          break;
        }
      }
    }
  }

  // 2. Unusual Cash Withdrawals (> ₹20,000 Sec 40A(3) IT Act threshold or multiple same-day withdrawals)
  const cashTxs = txs.filter(
    (t) => t.category === 'Cash Withdrawals' && t.debit > 0
  );
  const largeCash = cashTxs.filter((t) => t.debit > 20000);
  if (largeCash.length > 0) {
    const sum = largeCash.reduce((s, t) => s + t.debit, 0);
    alerts.push({
      alertType: 'Unusual Cash Withdrawal',
      severity: largeCash.some((t) => t.debit >= 50000) ? 'high' : 'medium',
      title: `${largeCash.length} Cash Withdrawal(s) Exceeding ₹20,000`,
      reason:
        'Single cash withdrawals above ₹20,000 require cash-book justification and may trigger Section 40A(3) Income Tax disallowance checks if used for vendor payments.',
      evidenceDetails: largeCash
        .map((t) => `${t.txDate}: ₹${t.debit.toLocaleString('en-IN')} (${t.description})`)
        .join(' · '),
      transactionIds: largeCash.map((t) => t.id),
      totalAmount: sum,
    });
  }

  // 3. Large-Value Transactions (statistical outlier > mean + 2.2 * stddev or >= ₹2,50,000)
  const amounts = txs.map((t) => t.debit || t.credit).filter((v) => v > 0);
  if (amounts.length >= 5) {
    const mean = amounts.reduce((a, b) => a + b, 0) / amounts.length;
    const variance =
      amounts.reduce((acc, val) => acc + Math.pow(val - mean, 2), 0) /
      amounts.length;
    const std = Math.sqrt(variance);
    const threshold = Math.max(mean + 2.2 * std, 250000);
    const largeOnes = txs.filter((t) => (t.debit || t.credit) >= threshold);
    if (largeOnes.length > 0) {
      alerts.push({
        alertType: 'Large-Value Transaction',
        severity: 'medium',
        title: `${largeOnes.length} High-Value Transaction(s) Above Account Baseline`,
        reason: `Transactions exceeded ₹${Math.round(threshold).toLocaleString('en-IN')} (statistical baseline threshold for this statement). Review supporting invoices or board approvals.`,
        evidenceDetails: largeOnes
          .slice(0, 4)
          .map(
            (t) =>
              `${t.txDate}: ₹${(t.debit || t.credit).toLocaleString('en-IN')} ${t.credit > 0 ? 'CR' : 'DR'} — ${t.counterparty}`
          )
          .join(' · '),
        transactionIds: largeOnes.map((t) => t.id),
        totalAmount: largeOnes.reduce((s, t) => s + (t.debit || t.credit), 0),
      });
    }
  }

  // 4. Repeated Payments within 7 days to same counterparty (non-EMI, non-salary)
  const debitsByParty = new Map<string, Array<ExtractedTransaction & { id: number }>>();
  for (const t of txs) {
    if (
      t.debit > 0 &&
      t.category !== 'EMI & Loan Repayments' &&
      t.category !== 'Salary Payments' &&
      t.category !== 'Bank Charges'
    ) {
      const partyKey = (t.counterparty || t.description).toUpperCase().slice(0, 18);
      const list = debitsByParty.get(partyKey) || [];
      list.push(t);
      debitsByParty.set(partyKey, list);
    }
  }
  for (const [, group] of debitsByParty.entries()) {
    if (group.length >= 3) {
      const sorted = [...group].sort((a, b) => a.txDate.localeCompare(b.txDate));
      if (daysBetween(sorted[0].txDate, sorted[sorted.length - 1].txDate) <= 14) {
        const sum = sorted.reduce((s, t) => s + t.debit, 0);
        alerts.push({
          alertType: 'Repeated Payments',
          severity: 'medium',
          title: `${sorted.length} Rapid Payments to ${sorted[0].counterparty}`,
          reason:
            'Multiple outgoing payments to the same recipient within a short window. Confirm split invoicing is not masking threshold limits or duplicate settlements.',
          evidenceDetails: sorted
            .slice(0, 4)
            .map((t) => `${t.txDate}: ₹${t.debit.toLocaleString('en-IN')}`)
            .join(' · '),
          transactionIds: sorted.map((t) => t.id),
          totalAmount: sum,
        });
      }
    }
  }

  // 5. Unexpected Credits (non-Sales high credits)
  const unexpectedCredits = txs.filter(
    (t) =>
      t.credit >= 50000 &&
      t.category !== 'Sales Receipts' &&
      t.category !== 'Fund Transfers'
  );
  if (unexpectedCredits.length > 0) {
    alerts.push({
      alertType: 'Unexpected Credit',
      severity: 'medium',
      title: `${unexpectedCredits.length} Non-Operating / Unexpected Credit(s)`,
      reason:
        'Credits categorized outside normal sales receipts or inter-account transfers. Verify source documentation for GST & Income Tax compliance.',
      evidenceDetails: unexpectedCredits
        .map(
          (t) =>
            `${t.txDate}: ₹${t.credit.toLocaleString('en-IN')} from ${t.counterparty} (${t.description})`
        )
        .join(' · '),
      transactionIds: unexpectedCredits.map((t) => t.id),
      totalAmount: unexpectedCredits.reduce((s, t) => s + t.credit, 0),
    });
  }

  // 6. Unusual Transaction Patterns (Rapid pass-through credit followed by similar debit within 48h)
  for (let i = 0; i < txs.length; i++) {
    const c = txs[i];
    if (c.credit < 50000) continue;
    const matchOut = txs.find(
      (d) =>
        d.id !== c.id &&
        d.debit > 0 &&
        daysBetween(c.txDate, d.txDate) <= 2 &&
        d.txDate >= c.txDate &&
        Math.abs(d.debit - c.credit) / c.credit <= 0.05
    );
    if (matchOut) {
      alerts.push({
        alertType: 'Unusual Pattern',
        severity: 'high',
        title: `Rapid Pass-Through Flow (~₹${c.credit.toLocaleString('en-IN')})`,
        reason:
          'A large inflow was followed within 48 hours by a nearly identical outflow. Review commercial substance to rule out accommodation/circular entries.',
        evidenceDetails: `Inflow ${c.txDate}: ₹${c.credit.toLocaleString('en-IN')} (${c.counterparty}) -> Outflow ${matchOut.txDate}: ₹${matchOut.debit.toLocaleString('en-IN')} (${matchOut.counterparty})`,
        transactionIds: [c.id, matchOut.id],
        totalAmount: c.credit,
      });
      break;
    }
  }

  // 7. Negative or Low Balance Periods (< ₹0 or < ₹25,000)
  const lowBalTxs = txs.filter((t) => t.balance < 25000);
  if (lowBalTxs.length > 0) {
    const minBalTx = lowBalTxs.reduce((min, cur) =>
      cur.balance < min.balance ? cur : min
    );
    const isNegative = minBalTx.balance < 0;
    alerts.push({
      alertType: isNegative ? 'Negative Balance Period' : 'Low Balance Period',
      severity: isNegative ? 'high' : 'low',
      title: isNegative
        ? `Overdraft / Negative Balance Detected (Min: ₹${minBalTx.balance.toLocaleString('en-IN')})`
        : `Low Liquidity Buffer on ${lowBalTxs.length} Transaction(s) (< ₹25,000)`,
      reason: isNegative
        ? 'Account dipped below zero, indicating overdraft utilization or cheque-return risk.'
        : 'Running balance fell below ₹25,000, leaving limited buffer for scheduled EMIs or GST challans.',
      evidenceDetails: `Lowest balance on ${minBalTx.txDate}: ₹${minBalTx.balance.toLocaleString('en-IN')} after "${minBalTx.description}"`,
      transactionIds: [minBalTx.id],
      totalAmount: Math.abs(minBalTx.balance),
    });
  }

  // 8. Possible Personal Expenses in Business Accounts
  const personalTxs = txs.filter((t) => {
    if (t.debit <= 0) return false;
    const upper = t.description.toUpperCase();
    return PERSONAL_MERCHANTS.some((m) => upper.includes(m));
  });
  if (personalTxs.length > 0) {
    const sum = personalTxs.reduce((s, t) => s + t.debit, 0);
    alerts.push({
      alertType: 'Personal Expense Candidate',
      severity: 'low',
      title: `${personalTxs.length} Potential Personal Expense(s) in Business Account`,
      reason:
        'Consumer lifestyle, food delivery, or entertainment merchants detected. Confirm whether these are staff welfare/client entertainment or director drawings.',
      evidenceDetails: personalTxs
        .map((t) => `${t.txDate}: ₹${t.debit.toLocaleString('en-IN')} (${t.description})`)
        .join(' · '),
      transactionIds: personalTxs.map((t) => t.id),
      totalAmount: sum,
    });
  }

  // 9. Frequent Transfers Between Accounts
  const transferTxs = txs.filter((t) => t.category === 'Fund Transfers');
  if (transferTxs.length >= 4) {
    const sum = transferTxs.reduce((s, t) => s + (t.debit || t.credit), 0);
    alerts.push({
      alertType: 'Frequent Inter-Account Transfers',
      severity: 'low',
      title: `${transferTxs.length} Inter-Account / Self Fund Transfers`,
      reason:
        'Frequent transfers between linked/own accounts can artificially inflate gross turnover if not netted out during financial statement preparation.',
      evidenceDetails: `${transferTxs.length} transfers totaling ₹${sum.toLocaleString('en-IN')} between ${transferTxs[0].txDate} and ${transferTxs[transferTxs.length - 1].txDate}`,
      transactionIds: transferTxs.map((t) => t.id),
      totalAmount: sum,
    });
  }

  return alerts;
}

export function reconcileBankAndLedger(
  statementId: number,
  ledgerFileName: string,
  bankTxs: ExtractedTransaction[],
  ledgerEntries: LedgerEntry[],
  bankClosingBalance: number
): ReconciliationSummary {
  const usedLedgerIdx = new Set<number>();
  const usedBankIdx = new Set<number>();

  const matched: ReconciliationSummary['matched'] = [];
  const discrepancies: ReconciliationSummary['discrepancies'] = [];

  // Pass 1: Exact amount + same side (Bank Credit == Ledger Debit, Bank Debit == Ledger Credit) within 3 days
  for (let bi = 0; bi < bankTxs.length; bi++) {
    const b = bankTxs[bi];
    const bIsCredit = b.credit > 0;
    const bAmt = bIsCredit ? b.credit : b.debit;

    for (let li = 0; li < ledgerEntries.length; li++) {
      if (usedLedgerIdx.has(li)) continue;
      const l = ledgerEntries[li];
      // In standard accounting books: Bank receipt (Bank Credit) = Bank Book Debit; Bank payment (Bank Debit) = Bank Book Credit
      // Also support matching same-column export formats if user exported raw statement-style ledger
      const lAmt = bIsCredit ? (l.debit || l.credit) : (l.credit || l.debit);
      const sameDirection = bIsCredit ? l.debit > 0 : l.credit > 0;
      const dayDiff = daysBetween(b.txDate, l.txDate);

      if (sameDirection && Math.abs(bAmt - lAmt) < 0.01 && dayDiff <= 3) {
        matched.push({
          bankTx: b,
          ledgerTx: l,
          matchType: dayDiff === 0 ? 'exact' : 'date_diff',
          dayDiff,
        });
        usedBankIdx.add(bi);
        usedLedgerIdx.add(li);
        break;
      }
    }
  }

  // Pass 2: Discrepancy detection (matching voucher/ref or close date + close amount within 10% or date diff > 3 days)
  for (let bi = 0; bi < bankTxs.length; bi++) {
    if (usedBankIdx.has(bi)) continue;
    const b = bankTxs[bi];
    const bIsCredit = b.credit > 0;
    const bAmt = bIsCredit ? b.credit : b.debit;

    for (let li = 0; li < ledgerEntries.length; li++) {
      if (usedLedgerIdx.has(li)) continue;
      const l = ledgerEntries[li];
      const lAmt = bIsCredit ? l.debit : l.credit;
      if (lAmt <= 0) continue;

      const dayDiff = daysBetween(b.txDate, l.txDate);
      const amountDiff = Number((bAmt - lAmt).toFixed(2));
      const refMatch =
        b.referenceNo &&
        l.voucherNo &&
        (b.referenceNo.includes(l.voucherNo) || l.voucherNo.includes(b.referenceNo));
      const closeAmt = Math.abs(amountDiff) <= Math.max(100, bAmt * 0.05) && dayDiff <= 5;
      const exactAmtLateClearance = Math.abs(amountDiff) < 0.01 && dayDiff <= 15;

      if (refMatch || closeAmt || exactAmtLateClearance) {
        const reason =
          Math.abs(amountDiff) >= 0.01
            ? `Amount mismatch of ₹${Math.abs(amountDiff).toLocaleString('en-IN')} (${dayDiff}d apart)`
            : `Clearing date difference of ${dayDiff} days`;
        discrepancies.push({
          bankTx: b,
          ledgerTx: l,
          reason,
          amountDiff,
          dayDiff,
        });
        usedBankIdx.add(bi);
        usedLedgerIdx.add(li);
        break;
      }
    }
  }

  const unmatchedBank = bankTxs.filter((_, idx) => !usedBankIdx.has(idx));
  const unmatchedLedger = ledgerEntries.filter((_, idx) => !usedLedgerIdx.has(idx));

  // Duplicate candidates in bank & ledger
  const duplicateCandidates: ReconciliationSummary['duplicateCandidates'] = [];
  const checkDupes = (
    items: Array<{ date: string; amount: number; description: string }>,
    source: 'bank' | 'ledger'
  ) => {
    const freq = new Map<string, { date: string; amount: number; description: string; count: number }>();
    for (const item of items) {
      const key = `${item.date}|${item.amount.toFixed(2)}`;
      const existing = freq.get(key);
      if (existing) {
        existing.count++;
      } else {
        freq.set(key, { ...item, count: 1 });
      }
    }
    for (const val of freq.values()) {
      if (val.count > 1) {
        duplicateCandidates.push({ source, ...val });
      }
    }
  };

  checkDupes(
    bankTxs.map((b) => ({
      date: b.txDate,
      amount: b.credit || b.debit,
      description: b.description,
    })),
    'bank'
  );
  checkDupes(
    ledgerEntries.map((l) => ({
      date: l.txDate,
      amount: l.debit || l.credit,
      description: l.particulars,
    })),
    'ledger'
  );

  // BRS computation
  const addUncreditedDeposits = unmatchedLedger.reduce((s, l) => s + l.debit, 0);
  const lessUnpresentedPayments = unmatchedLedger.reduce((s, l) => s + l.credit, 0);
  const addBankDebitsNotInBooks = unmatchedBank.reduce((s, b) => s + b.debit, 0);
  const lessBankCreditsNotInBooks = unmatchedBank.reduce((s, b) => s + b.credit, 0);

  const adjustedBalance = Number(
    (
      bankClosingBalance +
      addUncreditedDeposits -
      lessUnpresentedPayments +
      addBankDebitsNotInBooks -
      lessBankCreditsNotInBooks
    ).toFixed(2)
  );

  const ledgerNet = ledgerEntries.reduce((s, l) => s + l.debit - l.credit, 0);

  return {
    ledgerFileName,
    statementId,
    bankClosingBalance,
    ledgerClosingBalance: Number(ledgerNet.toFixed(2)),
    matched,
    discrepancies,
    unmatchedBank,
    unmatchedLedger,
    duplicateCandidates,
    brsStatement: {
      balanceAsPerBank: bankClosingBalance,
      addUncreditedDeposits: Number(addUncreditedDeposits.toFixed(2)),
      lessUnpresentedPayments: Number(lessUnpresentedPayments.toFixed(2)),
      addBankDebitsNotInBooks: Number(addBankDebitsNotInBooks.toFixed(2)),
      lessBankCreditsNotInBooks: Number(lessBankCreditsNotInBooks.toFixed(2)),
      adjustedBalance,
    },
  };
}
