import {
  BankAccount,
  BankingWorkspaceData,
  BankTransaction,
} from '../types/banking';
import { DEFAULT_BANKING_THRESHOLDS } from '../engines/bankingAnalysisEngine';
import { classifyNarration } from '../engines/bankingClassificationEngine';

interface DraftTxn {
  date: string;
  narration: string;
  debit?: number;
  credit?: number;
  ref: string;
}

function materializeAccountTransactions(
  account: BankAccount,
  openingBalance: number,
  drafts: DraftTxn[],
  context: { companyName: string; knownAccountLast4s: string[] }
): { account: BankAccount; transactions: BankTransaction[] } {
  const sorted = [...drafts].sort((a, b) => a.date.localeCompare(b.date));
  let balance = openingBalance;
  const transactions: BankTransaction[] = sorted.map((d, idx) => {
    const debit = d.debit && d.debit > 0 ? d.debit : null;
    const credit = d.credit && d.credit > 0 ? d.credit : null;
    balance = Math.round((balance + (credit ?? 0) - (debit ?? 0)) * 100) / 100;
    const cls = classifyNarration(d.narration, debit, credit, context);
    return {
      id: `demo-${account.id}-${String(idx + 1).padStart(3, '0')}`,
      accountId: account.id,
      transactionDate: d.date,
      valueDate: d.date,
      narration: d.narration,
      debit,
      credit,
      closingBalance: balance,
      referenceNumber: d.ref,
      category: cls.category,
      confidence: cls.confidence,
      classificationSource: 'rule',
      classificationReason: cls.reason,
      isOwnAccountTransfer: cls.isOwnAccountTransfer,
      isSuspectedEmiReturn: cls.isSuspectedEmiReturn,
      isReturnOrBounce: cls.isReturnOrBounce,
      isPenalCharge: cls.isPenalCharge,
      needsReview: cls.needsReview,
      importSource: 'demo',
    };
  });

  const finalizedAccount: BankAccount = {
    ...account,
    openingBalanceDeclared: openingBalance,
    closingBalanceDeclared: balance,
    statementFrom: sorted[0]?.date ?? account.statementFrom,
    statementTo: sorted[sorted.length - 1]?.date ?? account.statementTo,
  };
  return { account: finalizedAccount, transactions };
}

function ym(year: number, month: number, day: number): string {
  return `${year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
}

export function createDeccanDemoBanking(): BankingWorkspaceData {
  const companyName = 'Deccan Precision Engineering Pvt. Ltd.';
  const knownAccountLast4s = ['4821', '7304'];

  const months: Array<{ y: number; m: number; r1: number; r2: number; r3: number; s1: number; s2: number; gst: number; sweep: number }> = [
    { y: 2025, m: 4, r1: 8200000, r2: 6400000, r3: 5400000, s1: 7200000, s2: 4100000, gst: 1420000, sweep: 1800000 },
    { y: 2025, m: 5, r1: 8400000, r2: 6600000, r3: 5600000, s1: 7300000, s2: 4200000, gst: 1480000, sweep: 1600000 },
    { y: 2025, m: 6, r1: 8600000, r2: 6800000, r3: 5800000, s1: 7500000, s2: 4300000, gst: 1510000, sweep: 2000000 },
    { y: 2025, m: 7, r1: 8500000, r2: 6700000, r3: 5700000, s1: 7400000, s2: 4250000, gst: 1490000, sweep: 1500000 },
    { y: 2025, m: 8, r1: 8800000, r2: 6900000, r3: 5900000, s1: 7600000, s2: 4400000, gst: 1550000, sweep: 1700000 },
    { y: 2025, m: 9, r1: 9100000, r2: 7100000, r3: 6100000, s1: 7800000, s2: 4500000, gst: 1600000, sweep: 1900000 },
    { y: 2025, m: 10, r1: 9000000, r2: 7000000, r3: 6000000, s1: 7750000, s2: 4450000, gst: 1580000, sweep: 1600000 },
    { y: 2025, m: 11, r1: 9200000, r2: 7200000, r3: 6100000, s1: 7900000, s2: 4550000, gst: 1620000, sweep: 1800000 },
    { y: 2025, m: 12, r1: 9400000, r2: 7400000, r3: 6200000, s1: 8050000, s2: 4650000, gst: 1650000, sweep: 2100000 },
    { y: 2026, m: 1, r1: 9300000, r2: 7200000, r3: 6100000, s1: 7950000, s2: 4600000, gst: 1610000, sweep: 1700000 },
    { y: 2026, m: 2, r1: 9600000, r2: 7400000, r3: 6300000, s1: 8150000, s2: 4700000, gst: 1680000, sweep: 1900000 },
    { y: 2026, m: 3, r1: 9800000, r2: 7600000, r3: 6500000, s1: 8300000, s2: 4800000, gst: 1720000, sweep: 2200000 },
  ];

  const caDrafts: DraftTxn[] = [];
  const ccDrafts: DraftTxn[] = [];

  months.forEach((mo, idx) => {
    const tag = `${mo.y}${String(mo.m).padStart(2, '0')}`;
    caDrafts.push(
      { date: ym(mo.y, mo.m, 3), narration: `RTGS CR Bharat Automotive Systems INV-DPE-${401 + idx}`, credit: mo.r1, ref: `RTGS${tag}001` },
      { date: ym(mo.y, mo.m, 5), narration: 'SALARIES STAFF PAYROLL NEFT BULK', debit: 2150000, ref: `PAY${tag}005` },
      { date: ym(mo.y, mo.m, 7), narration: 'NACH DR Term Loan EMI HDFC TL-9012', debit: 520000, ref: `NACH${tag}007` },
      { date: ym(mo.y, mo.m, 9), narration: `NEFT CR Sahyadri Industrial Gears INV-${210 + idx}`, credit: mo.r2, ref: `NEFT${tag}009` },
      { date: ym(mo.y, mo.m, 11), narration: 'RTGS DR Vardhman Alloy Steels Vendor INV', debit: mo.s1, ref: `RTGS${tag}011` },
      { date: ym(mo.y, mo.m, 14), narration: 'MSEDCL Electricity Power Bill Chakan Plant', debit: 340000, ref: `EB${tag}014` },
      { date: ym(mo.y, mo.m, 15), narration: 'Factory Lease Rent Chakan Industrial Plot', debit: 420000, ref: `RNT${tag}015` },
      { date: ym(mo.y, mo.m, 18), narration: `NEFT CR Western Rail Components INV-${550 + idx}`, credit: mo.r3, ref: `NEFT${tag}018` },
      { date: ym(mo.y, mo.m, 20), narration: `GST PAYMENT CBIC CPIN${tag}442190`, debit: mo.gst, ref: `GST${tag}020` },
      { date: ym(mo.y, mo.m, 23), narration: 'NEFT DR Deccan Forgings Supply Co Vendor PO', debit: mo.s2, ref: `NEFT${tag}023` },
      { date: ym(mo.y, mo.m, 26), narration: 'Own A/c Transfer Sweep to ICICI CC 7304', debit: mo.sweep, ref: `SWP${tag}026` },
      { date: ym(mo.y, mo.m, 28), narration: 'NEFT CR Interest / FD Income / Misc Receipt', credit: 180000, ref: `MSC${tag}028` },
    );

    if (mo.m === 6 || mo.m === 9 || mo.m === 12 || mo.m === 3) {
      caDrafts.push({
        date: ym(mo.y, mo.m, 15),
        narration: `Advance Tax Income Tax OLTAS Q${Math.floor(idx / 3) + 1}`,
        debit: 1750000,
        ref: `ITX${tag}015`,
      });
    }

    // CC account shows healthy low-to-moderate utilisation (~32%–55% of ₹1.40 Cr DP)
    ccDrafts.push(
      { date: ym(mo.y, mo.m, 4), narration: `NEFT CR Poona Hydraulics & Valves INV-${300 + idx}`, credit: 2200000, ref: `CCCR${tag}04` },
      { date: ym(mo.y, mo.m, 12), narration: 'RTGS DR Shree Sai Fasteners Raw Material Vendor', debit: 2650000, ref: `CCDR${tag}12` },
      { date: ym(mo.y, mo.m, 19), narration: 'NEFT DR Apex Industrial Lubricants Vendor INV', debit: 1250000, ref: `CCDR${tag}19` },
      { date: ym(mo.y, mo.m, 26), narration: 'Own A/c Transfer Sweep from HDFC CA 4821', credit: mo.sweep, ref: `CCSWP${tag}26` },
      { date: ym(mo.y, mo.m, 28), narration: 'CC Int Debited Monthly Interest Applied', debit: 95000, ref: `INT${tag}28` },
    );
  });

  const caBase: BankAccount = {
    id: 'deccan-hdfc-ca-4821',
    bankName: 'HDFC Bank',
    branchName: 'Chakan Industrial Area, Pune',
    accountType: 'Current',
    accountNumberMasked: 'XXXX XXXX 4821',
    accountLast4: '4821',
    statementFrom: '2025-04-01',
    statementTo: '2026-03-31',
    sanctionedLimit: null,
    drawingPower: null,
    openingBalanceDeclared: 15200000,
    closingBalanceDeclared: null,
    notes: 'Primary operating Current Account (fictional demo data).',
    createdAt: '2026-03-31T10:00:00.000Z',
    updatedAt: '2026-03-31T10:00:00.000Z',
  };

  const ccBase: BankAccount = {
    id: 'deccan-icici-cc-7304',
    bankName: 'ICICI Bank',
    branchName: 'Pimpri Corporate Branch, Pune',
    accountType: 'CC',
    accountNumberMasked: 'XXXX XXXX 7304',
    accountLast4: '7304',
    statementFrom: '2025-04-01',
    statementTo: '2026-03-31',
    sanctionedLimit: 15000000,
    drawingPower: 14000000,
    openingBalanceDeclared: -5400000,
    closingBalanceDeclared: null,
    notes: 'Working capital Cash Credit facility — conservative utilisation (fictional demo data).',
    createdAt: '2026-03-31T10:00:00.000Z',
    updatedAt: '2026-03-31T10:00:00.000Z',
  };

  const ca = materializeAccountTransactions(caBase, 15200000, caDrafts, { companyName, knownAccountLast4s });
  const cc = materializeAccountTransactions(ccBase, -5400000, ccDrafts, { companyName, knownAccountLast4s });

  return {
    accounts: [ca.account, cc.account],
    transactions: [...ca.transactions, ...cc.transactions],
    thresholds: { ...DEFAULT_BANKING_THRESHOLDS },
  };
}

export function createKaveriDemoBanking(): BankingWorkspaceData {
  const companyName = 'Kaveri Agro Components LLP';
  const knownAccountLast4s = ['9152'];

  // Cash-stressed pattern: H2 receipts fall >25% vs H1, CC utilisation breaches ₹3.50 Cr DP,
  // 3 EMI/NACH returns + bounce charges, 3 NBFC/short-term loan disbursements, elevated cash deposits,
  // and 2 large unclassified/related-party transfers.
  const months: Array<{
    y: number; m: number; r1: number; r2: number; s1: number; s2: number;
    gst: number; intAmt: number; cashDep?: number; loanDisb?: number;
    emiReturn?: boolean; rpTransfer?: number;
  }> = [
    { y: 2025, m: 4, r1: 7200000, r2: 5200000, s1: 6800000, s2: 3400000, gst: 920000, intAmt: 520000, cashDep: 950000 },
    { y: 2025, m: 5, r1: 6900000, r2: 4900000, s1: 6600000, s2: 3300000, gst: 880000, intAmt: 540000, cashDep: 1100000 },
    { y: 2025, m: 6, r1: 7400000, r2: 4700000, s1: 6900000, s2: 3500000, gst: 900000, intAmt: 560000, cashDep: 1200000 },
    { y: 2025, m: 7, r1: 6200000, r2: 4400000, s1: 6400000, s2: 3200000, gst: 780000, intAmt: 610000, cashDep: 1350000 },
    { y: 2025, m: 8, r1: 5800000, r2: 4200000, s1: 6300000, s2: 3100000, gst: 740000, intAmt: 640000, cashDep: 1400000, loanDisb: 3500000 },
    { y: 2025, m: 9, r1: 5600000, r2: 3900000, s1: 6200000, s2: 3000000, gst: 700000, intAmt: 650000, cashDep: 1250000, emiReturn: true },
    { y: 2025, m: 10, r1: 5100000, r2: 3400000, s1: 5900000, s2: 2950000, gst: 640000, intAmt: 680000, cashDep: 1500000, rpTransfer: 2800000 },
    { y: 2025, m: 11, r1: 4800000, r2: 3200000, s1: 5800000, s2: 2850000, gst: 610000, intAmt: 700000, cashDep: 1300000, loanDisb: 2500000 },
    { y: 2025, m: 12, r1: 4500000, r2: 3000000, s1: 5700000, s2: 2800000, gst: 580000, intAmt: 720000, cashDep: 1650000, emiReturn: true },
    { y: 2026, m: 1, r1: 4700000, r2: 3100000, s1: 5600000, s2: 2700000, gst: 590000, intAmt: 740000, cashDep: 1400000, loanDisb: 2000000 },
    { y: 2026, m: 2, r1: 4300000, r2: 2900000, s1: 5400000, s2: 2650000, gst: 560000, intAmt: 760000, cashDep: 1550000, emiReturn: true },
    { y: 2026, m: 3, r1: 4900000, r2: 3300000, s1: 5500000, s2: 2700000, gst: 620000, intAmt: 780000, cashDep: 1450000, rpTransfer: 1950000 },
  ];

  const drafts: DraftTxn[] = [];
  months.forEach((mo, idx) => {
    const tag = `${mo.y}${String(mo.m).padStart(2, '0')}`;
    drafts.push(
      { date: ym(mo.y, mo.m, 4), narration: `NEFT CR Southern Tractors & Implements INV-${180 + idx}`, credit: mo.r1, ref: `KCR${tag}04` },
      { date: ym(mo.y, mo.m, 6), narration: 'SALARIES FACTORY WORKERS PAYROLL', debit: 1220000, ref: `KPAY${tag}06` },
      { date: ym(mo.y, mo.m, 8), narration: 'NACH DR Term Loan EMI SBI TL-4401', debit: 720000, ref: `KNACH${tag}08` },
      { date: ym(mo.y, mo.m, 11), narration: 'RTGS DR Salem Castings & Foundry Vendor INV', debit: mo.s1, ref: `KDR${tag}11` },
      { date: ym(mo.y, mo.m, 14), narration: 'TANGEDCO Electricity EB Bill Coimbatore Unit', debit: 260000, ref: `KEB${tag}14` },
      { date: ym(mo.y, mo.m, 16), narration: `NEFT CR Cauvery Farm Equipments INV-${290 + idx}`, credit: mo.r2, ref: `KCR${tag}16` },
      { date: ym(mo.y, mo.m, 19), narration: 'GST PAYMENT CBIC CPIN', debit: mo.gst, ref: `KGST${tag}19` },
      { date: ym(mo.y, mo.m, 22), narration: 'NEFT DR Kovai Specialty Alloys Vendor PO', debit: mo.s2, ref: `KDR${tag}22` },
      { date: ym(mo.y, mo.m, 28), narration: 'Interest Debited OD/CC Int Coll Monthly', debit: mo.intAmt, ref: `KINT${tag}28` },
    );
    if (mo.cashDep) {
      drafts.push({
        date: ym(mo.y, mo.m, 13),
        narration: 'CASH DEPOSIT BY CASH CDM COIMBATORE MAIN',
        credit: mo.cashDep,
        ref: `KCSH${tag}13`,
      });
    }
    if (mo.loanDisb) {
      drafts.push({
        date: ym(mo.y, mo.m, 17),
        narration: 'NEFT CR NBFC Disb Short Term Working Cap Loan',
        credit: mo.loanDisb,
        ref: `KLNB${tag}17`,
      });
    }
    if (mo.emiReturn) {
      drafts.push(
        {
          date: ym(mo.y, mo.m, 9),
          narration: 'NACH RET EMI Return Insufficient Funds SBI TL',
          debit: 720000,
          ref: `KRET${tag}09`,
        },
        {
          date: ym(mo.y, mo.m, 10),
          narration: 'Penal Charges NACH Return Fee Bounce Chg',
          debit: 5900,
          ref: `KPNL${tag}10`,
        },
      );
    }
    if (mo.rpTransfer) {
      drafts.push({
        date: ym(mo.y, mo.m, 24),
        narration: 'RTGS DR Partner Related Party Transfer Group Co',
        debit: mo.rpTransfer,
        ref: `KRP${tag}24`,
      });
    }
  });

  // Add one extra unclassified large debit and routine folio charge for realistic review indicators
  drafts.push(
    { date: '2025-11-26', narration: 'TRN 998120341 MISC OUTWARD REMITTANCE', debit: 1850000, ref: 'KUNC251126' },
    { date: '2026-01-29', narration: 'Ledger Folio Chg & Overdraw TOD Chg', debit: 14500, ref: 'KCHG260129' },
    { date: '2026-02-27', narration: 'Late Payment Charges Overdue Chg CC Account', debit: 11800, ref: 'KLAT260227' },
    { date: '2026-03-29', narration: 'Min Bal Chg / Bank Chg Service Fee', debit: 3540, ref: 'KSVC260329' },
  );

  const odBase: BankAccount = {
    id: 'kaveri-sbi-od-9152',
    bankName: 'State Bank of India',
    branchName: 'Peelamedu SME Branch, Coimbatore',
    accountType: 'CC',
    accountNumberMasked: 'XXXX XXXX 9152',
    accountLast4: '9152',
    statementFrom: '2025-04-01',
    statementTo: '2026-03-31',
    sanctionedLimit: 38500000,
    drawingPower: 35000000,
    openingBalanceDeclared: -24500000,
    closingBalanceDeclared: null,
    notes: 'Stressed CC/OD account demonstrating elevated utilisation, EMI returns, and overdrawn days (fictional demo data).',
    createdAt: '2026-03-31T10:00:00.000Z',
    updatedAt: '2026-03-31T10:00:00.000Z',
  };

  const od = materializeAccountTransactions(odBase, -24500000, drafts, { companyName, knownAccountLast4s });

  return {
    accounts: [od.account],
    transactions: od.transactions,
    thresholds: { ...DEFAULT_BANKING_THRESHOLDS },
  };
}
