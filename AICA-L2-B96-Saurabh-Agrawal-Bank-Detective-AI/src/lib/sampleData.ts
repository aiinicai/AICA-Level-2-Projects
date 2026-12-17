import type { ExtractedTransaction, LedgerEntry } from '../types/finance.ts';

export const DEMO_ACCOUNT = {
  accountName: 'Apex Precision Components Pvt Ltd (Main Current)',
  bankName: 'HDFC Bank',
  accountNumberMasked: 'XXXX4821',
  accountType: 'Current',
  ifscCode: 'HDFC0000240',
  currency: 'INR',
};

const RAW_DEMO_TXS: Array<Omit<ExtractedTransaction, 'balance'>> = [
  // October 2026
  {
    txDate: '2026-10-03',
    description: 'NEFT CR-BHARAT FORGE LTD-INV/26-27/418',
    referenceNo: 'HDFCN2627601142',
    debit: 0,
    credit: 485000,
    category: 'Sales Receipts',
    counterparty: 'Bharat Forge Ltd',
    isGstRelated: true,
    gstType: 'B2B GST Sales',
    confidence: 0.98,
  },
  {
    txDate: '2026-10-05',
    description: 'RTGS DR-TATA STEEL PROCESSING-RAW COILS',
    referenceNo: 'HDFCR52026100591',
    debit: 312000,
    credit: 0,
    category: 'Purchase Payments',
    counterparty: 'Tata Steel Processing',
    isGstRelated: true,
    gstType: 'GST Input Vendor',
    confidence: 0.97,
  },
  {
    txDate: '2026-10-07',
    description: 'ACH DR-HDFC BUSINESS TERM LOAN EMI 084',
    referenceNo: 'ACH99201451',
    debit: 68500,
    credit: 0,
    category: 'EMI & Loan Repayments',
    counterparty: 'HDFC Bank Term Loan',
    isGstRelated: false,
    gstType: '',
    confidence: 0.99,
  },
  {
    txDate: '2026-10-10',
    description: 'NEFT CR-MAHINDRA AUTO COMP-INV/422',
    referenceNo: 'ICICN2628311094',
    debit: 0,
    credit: 390000,
    category: 'Sales Receipts',
    counterparty: 'Mahindra Auto Components',
    isGstRelated: true,
    gstType: 'B2B GST Sales',
    confidence: 0.98,
  },
  {
    txDate: '2026-10-12',
    description: 'ATM CASH WDL-PUNE MIDC CHAKAN BRANCH',
    referenceNo: 'ATM612904',
    debit: 35000,
    credit: 0,
    category: 'Cash Withdrawals',
    counterparty: 'Self / ATM Cash',
    isGstRelated: false,
    gstType: '',
    confidence: 0.98,
  },
  {
    txDate: '2026-10-15',
    description: 'IMPS DR-SHREE GANESH LOGISTICS-FREIGHT',
    referenceNo: 'IMPS628801421',
    debit: 42500,
    credit: 0,
    category: 'Purchase Payments',
    counterparty: 'Shree Ganesh Logistics',
    isGstRelated: true,
    gstType: 'GST RCM / Freight',
    confidence: 0.94,
  },
  {
    txDate: '2026-10-15',
    description: 'IMPS DR-SHREE GANESH LOGISTICS-FREIGHT',
    referenceNo: 'IMPS628801498',
    debit: 42500,
    credit: 0,
    category: 'Purchase Payments',
    counterparty: 'Shree Ganesh Logistics',
    isGstRelated: true,
    gstType: 'GST RCM / Freight',
    confidence: 0.94,
  },
  {
    txDate: '2026-10-19',
    description: 'UPI DR-GSTN PORTAL-PMT06-OCT26 CHALLAN',
    referenceNo: 'UPI629200412881',
    debit: 118400,
    credit: 0,
    category: 'GST & Tax Payments',
    counterparty: 'GSTN Portal (CBIC)',
    isGstRelated: true,
    gstType: 'GST Output Challan',
    confidence: 0.99,
  },
  {
    txDate: '2026-10-25',
    description: 'UPI DR-SWIGGY INSTAMART ORDER 88412',
    referenceNo: 'UPI629877120442',
    debit: 2840,
    credit: 0,
    category: 'Other Income & Expenses',
    counterparty: 'Swiggy',
    isGstRelated: false,
    gstType: '',
    confidence: 0.91,
  },
  {
    txDate: '2026-10-30',
    description: 'NEFT BULK-OCTOBER STAFF SALARY PAYROLL',
    referenceNo: 'SAL202610',
    debit: 265000,
    credit: 0,
    category: 'Salary Payments',
    counterparty: 'Employee Payroll',
    isGstRelated: false,
    gstType: '',
    confidence: 0.99,
  },
  // November 2026
  {
    txDate: '2026-11-02',
    description: 'NEFT CR-BHARAT FORGE LTD-INV/26-27/459',
    referenceNo: 'HDFCN2630601902',
    debit: 0,
    credit: 520000,
    category: 'Sales Receipts',
    counterparty: 'Bharat Forge Ltd',
    isGstRelated: true,
    gstType: 'B2B GST Sales',
    confidence: 0.98,
  },
  {
    txDate: '2026-11-05',
    description: 'NEFT CR-BOSCH INDIA LTD-INV/26-27/463',
    referenceNo: 'CITIN2630981140',
    debit: 0,
    credit: 275000,
    category: 'Sales Receipts',
    counterparty: 'Bosch India Ltd',
    isGstRelated: true,
    gstType: 'B2B GST Sales',
    confidence: 0.98,
  },
  {
    txDate: '2026-11-07',
    description: 'ACH DR-HDFC BUSINESS TERM LOAN EMI 085',
    referenceNo: 'ACH99201899',
    debit: 68500,
    credit: 0,
    category: 'EMI & Loan Repayments',
    counterparty: 'HDFC Bank Term Loan',
    isGstRelated: false,
    gstType: '',
    confidence: 0.99,
  },
  {
    txDate: '2026-11-09',
    description: 'RTGS DR-HINDALCO ALLOYS-ALUMINIUM RODS',
    referenceNo: 'HDFCR52026110922',
    debit: 410000,
    credit: 0,
    category: 'Purchase Payments',
    counterparty: 'Hindalco Alloys',
    isGstRelated: true,
    gstType: 'GST Input Vendor',
    confidence: 0.97,
  },
  {
    txDate: '2026-11-12',
    description: 'NEFT CR-UNIDENTIFIED PARTY-KALYAN TRADING',
    referenceNo: 'SBINN2631688401',
    debit: 0,
    credit: 195000,
    category: 'Other Income & Expenses',
    counterparty: 'Kalyan Trading',
    isGstRelated: false,
    gstType: '',
    confidence: 0.85,
  },
  {
    txDate: '2026-11-13',
    description: 'RTGS DR-OWN A/C ICICI OD-SELF TRANSFER',
    referenceNo: 'HDFCR52026111388',
    debit: 192000,
    credit: 0,
    category: 'Fund Transfers',
    counterparty: 'Own / Inter-Account Transfer',
    isGstRelated: false,
    gstType: '',
    confidence: 0.96,
  },
  {
    txDate: '2026-11-16',
    description: 'SELF CHQ CASH WITHDRAWAL-CHQ 004192',
    referenceNo: '004192',
    debit: 48000,
    credit: 0,
    category: 'Cash Withdrawals',
    counterparty: 'Self / ATM Cash',
    isGstRelated: false,
    gstType: '',
    confidence: 0.98,
  },
  {
    txDate: '2026-11-19',
    description: 'UPI DR-GSTN PORTAL-PMT06-NOV26 CHALLAN',
    referenceNo: 'UPI632319004412',
    debit: 134200,
    credit: 0,
    category: 'GST & Tax Payments',
    counterparty: 'GSTN Portal (CBIC)',
    isGstRelated: true,
    gstType: 'GST Output Challan',
    confidence: 0.99,
  },
  {
    txDate: '2026-11-21',
    description: 'ACH DR-BAJAJ FINSERV MACHINERY LOAN EMI',
    referenceNo: 'BFL881024',
    debit: 34200,
    credit: 0,
    category: 'EMI & Loan Repayments',
    counterparty: 'Bajaj Finserv Equipment Loan',
    isGstRelated: false,
    gstType: '',
    confidence: 0.98,
  },
  {
    txDate: '2026-11-24',
    description: 'NEFT DR-OWN A/C ICICI OD-WORKING CAP TRF',
    referenceNo: 'HDFCN2632800411',
    debit: 85000,
    credit: 0,
    category: 'Fund Transfers',
    counterparty: 'Own / Inter-Account Transfer',
    isGstRelated: false,
    gstType: '',
    confidence: 0.96,
  },
  {
    txDate: '2026-11-26',
    description: 'UPI DR-MAKEMYTRIP FLIGHT GOA HOLIDAY',
    referenceNo: 'UPI633009184421',
    debit: 18400,
    credit: 0,
    category: 'Other Income & Expenses',
    counterparty: 'MakeMyTrip',
    isGstRelated: false,
    gstType: '',
    confidence: 0.9,
  },
  {
    txDate: '2026-11-28',
    description: 'SMS ALERT & IMPS CHG + GST ON CHG',
    referenceNo: 'BNKCHG1126',
    debit: 1475,
    credit: 0,
    category: 'Bank Charges',
    counterparty: 'HDFC Bank Charges',
    isGstRelated: true,
    gstType: 'Bank Charge GST',
    confidence: 0.98,
  },
  {
    txDate: '2026-11-30',
    description: 'NEFT BULK-NOVEMBER STAFF SALARY PAYROLL',
    referenceNo: 'SAL202611',
    debit: 268000,
    credit: 0,
    category: 'Salary Payments',
    counterparty: 'Employee Payroll',
    isGstRelated: false,
    gstType: '',
    confidence: 0.99,
  },
  // December 2026
  {
    txDate: '2026-12-01',
    description: 'INT ON OD / OVERDRAFT FACILITY CHARGED',
    referenceNo: 'INTOD1226',
    debit: 11250,
    credit: 0,
    category: 'Interest Payments',
    counterparty: 'HDFC OD Interest',
    isGstRelated: false,
    gstType: '',
    confidence: 0.96,
  },
  {
    txDate: '2026-12-02',
    description: 'NEFT CR-MAHINDRA AUTO COMP-INV/501',
    referenceNo: 'ICICN2633609120',
    debit: 0,
    credit: 460000,
    category: 'Sales Receipts',
    counterparty: 'Mahindra Auto Components',
    isGstRelated: true,
    gstType: 'B2B GST Sales',
    confidence: 0.98,
  },
  {
    txDate: '2026-12-04',
    description: 'NEFT CR-BHARAT FORGE LTD-INV/26-27/509',
    referenceNo: 'HDFCN2633841102',
    debit: 0,
    credit: 540000,
    category: 'Sales Receipts',
    counterparty: 'Bharat Forge Ltd',
    isGstRelated: true,
    gstType: 'B2B GST Sales',
    confidence: 0.98,
  },
  {
    txDate: '2026-12-05',
    description: 'RTGS DR-TATA STEEL PROCESSING-INV/TS-992',
    referenceNo: 'HDFCR52026120519',
    debit: 690000,
    credit: 0,
    category: 'Purchase Payments',
    counterparty: 'Tata Steel Processing',
    isGstRelated: true,
    gstType: 'GST Input Vendor',
    confidence: 0.97,
  },
  {
    txDate: '2026-12-06',
    description: 'NEFT DR-OWN A/C ICICI OD-SWEEP TRF',
    referenceNo: 'HDFCN2634001122',
    debit: 75000,
    credit: 0,
    category: 'Fund Transfers',
    counterparty: 'Own / Inter-Account Transfer',
    isGstRelated: false,
    gstType: '',
    confidence: 0.96,
  },
  {
    txDate: '2026-12-07',
    description: 'ACH DR-HDFC BUSINESS TERM LOAN EMI 086',
    referenceNo: 'ACH99202311',
    debit: 68500,
    credit: 0,
    category: 'EMI & Loan Repayments',
    counterparty: 'HDFC Bank Term Loan',
    isGstRelated: false,
    gstType: '',
    confidence: 0.99,
  },
  {
    txDate: '2026-12-08',
    description: 'NEFT CR-OWN A/C ICICI OD-FUND REVERSAL',
    referenceNo: 'ICICN2634209881',
    debit: 0,
    credit: 120000,
    category: 'Fund Transfers',
    counterparty: 'Own / Inter-Account Transfer',
    isGstRelated: false,
    gstType: '',
    confidence: 0.96,
  },
];

export const DEMO_OPENING_BALANCE = 425000;

export function getDemoStatementWithTransactions() {
  let running = DEMO_OPENING_BALANCE;
  const transactions: ExtractedTransaction[] = RAW_DEMO_TXS.map((tx) => {
    running = Number((running + tx.credit - tx.debit).toFixed(2));
    return {
      ...tx,
      balance: running,
    };
  });

  const totalCredits = Number(
    transactions.reduce((s, t) => s + t.credit, 0).toFixed(2)
  );
  const totalDebits = Number(
    transactions.reduce((s, t) => s + t.debit, 0).toFixed(2)
  );

  return {
    account: DEMO_ACCOUNT,
    statement: {
      fileName: 'SAMPLE_HDFC_Apex_Precision_Q3_2026.csv',
      fileType: 'csv',
      bankFormat: 'HDFC Bank (Sample Demo)',
      periodStart: transactions[0].txDate,
      periodEnd: transactions[transactions.length - 1].txDate,
      openingBalance: DEMO_OPENING_BALANCE,
      closingBalance: running,
      totalCredits,
      totalDebits,
      transactionCount: transactions.length,
      isDemo: true,
      status: 'analyzed',
    },
    transactions,
  };
}

export function getDemoAccountingLedger(): LedgerEntry[] {
  const { transactions } = getDemoStatementWithTransactions();
  // Create a realistic Tally ledger that matches most entries, omits bank charges/interest/duplicate, has 1 amount diff, and adds 2 unpresented cheques
  const entries: LedgerEntry[] = [];

  for (const t of transactions) {
    if (
      t.referenceNo === 'IMPS628801498' ||
      t.category === 'Bank Charges' ||
      t.category === 'Interest Payments'
    ) {
      continue; // Unrecorded in books yet (bank-side items!)
    }

    // Slight date difference or amount diff on one entry for realism
    if (t.referenceNo === 'UPI629877120442') {
      entries.push({
        txDate: t.txDate,
        particulars: 'Office Pantry Supplies - Swiggy',
        voucherNo: 'VCH/10/088',
        debit: 0,
        credit: 2500, // ₹340 discrepancy vs ₹2,840 bank debit
      });
      continue;
    }

    entries.push({
      txDate: t.txDate,
      particulars: `${t.counterparty} - ${t.description.slice(0, 28)}`,
      voucherNo: t.referenceNo,
      debit: t.credit, // In books: Bank Receipt = Debit
      credit: t.debit, // In books: Bank Payment = Credit
    });
  }

  // Cheques issued in books but not yet presented in bank
  entries.push({
    txDate: '2026-12-07',
    particulars: 'Chq Issued - Kirloskar Pneumatic Ltd',
    voucherNo: 'CHQ/004215',
    debit: 0,
    credit: 94500,
  });
  // Cheque deposited in bank not yet cleared
  entries.push({
    txDate: '2026-12-08',
    particulars: 'Chq Deposited - Escorts Kubota Ltd',
    voucherNo: 'CHQ/881092',
    debit: 145000,
    credit: 0,
  });

  return entries;
}
