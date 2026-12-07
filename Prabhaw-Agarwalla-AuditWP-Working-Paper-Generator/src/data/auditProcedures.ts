import {
  AuditGroupMeta,
  AuditProcedureItem,
  ConclusionInfo,
  EntityInfo,
} from '../types/audit';

export const AUDIT_GROUPS: AuditGroupMeta[] = [
  {
    id: 'balance_sheet',
    label: 'Balance Sheet',
    shortLabel: 'Balance Sheet',
    description: 'Non-Current & Current Assets, Equity, and Non-Current & Current Liabilities',
  },
  {
    id: 'profit_and_loss',
    label: 'Profit & Loss',
    shortLabel: 'Profit & Loss',
    description: 'Revenue from Operations, Other Income, Expenses, Taxes & OCI',
  },
  {
    id: 'compliance',
    label: 'Compliance',
    shortLabel: 'Compliance',
    description: 'CARO 2020 Reporting and Schedule III / Reporting Framework Disclosures',
  },
  {
    id: 'other',
    label: 'Other Audit Areas',
    shortLabel: 'Other Areas',
    description: 'Related Party Transactions, Contingent Liabilities & Going Concern Assessment',
  },
];

export const DEFAULT_ENTITY_INFO: EntityInfo = {
  entityName: '',
  entityType: 'Pvt Ltd',
  registeredAddress: '',
  panTan: '',
  cinLlpin: '',
  financialYear: 'FY 2025-26',
  auditFirmName: 'ABC & Associates — Chartered Accountants',
  firmLocations: 'Guwahati | Mumbai | Delhi | Pune',
  engagementPartner: '',
  auditType: 'Statutory',
  reportingFramework: 'Ind AS',
  appointmentLetterDate: '',
  commencementDate: '',
  targetReportDate: '',
  actualReportDate: '',
  boardMeetingDate: '',
  agmSigningDate: '',
  totalRevenue: '',
  netProfitLoss: '',
  totalAssets: '',
  netWorth: '',
  overallMateriality: '',
  performanceMateriality: '',
  clearlyTrivialThreshold: '',
  priorYearComparatives: 'Yes',
  preparedBy: '',
  dateOfPreparation: '',
  reviewedBy: '',
  dateOfReview: '',
  approvedBy: '',
  dateOfApproval: '',
  specialNotes: '',
};

export const DEFAULT_CONCLUSION_INFO: ConclusionInfo = {
  overallConclusion: 'unmodified',
  auditReportParaNo: '',
  aqmNo: '',
  keyObservations: '',
  outstandingItems: '',
  mrlObtained: 'Yes',
  mrlDate: '',
  preparedBy: '',
  reviewedBy: '',
  approvedByPartner: '',
  dateOfFinalSignOff: '',
};

interface RawSubsectionSpec {
  group: AuditProcedureItem['group'];
  partTitle: string;
  subsection: string;
  procedures: string[];
}

const RAW_PROCEDURE_SPECS: RawSubsectionSpec[] = [
  // =========================================================================
  // 1. BALANCE SHEET — ASSETS — NON-CURRENT ASSETS
  // =========================================================================
  {
    group: 'balance_sheet',
    partTitle: 'PART B — ASSETS — NON-CURRENT ASSETS',
    subsection: 'Property, Plant & Equipment (PPE)',
    procedures: [
      'Obtain PPE Register; verify useful life, residual value and depreciation rate as per Schedule II / AS 10 / Ind AS 16',
      'Reperform depreciation computation to check accuracy',
      'Substantive testing of additions and disposals during the year',
      'Verify title deeds of immovable property; check joint-name disclosures',
      'Check revaluation of PPE during year; obtain registered valuer report',
      'Verify assets destroyed / decapitalised — check WDV written off',
      'Obtain ROU Asset working as per Ind AS 116; verify accuracy',
      'Check CARO disclosures for PPE (if applicable)',
    ],
  },
  {
    group: 'balance_sheet',
    partTitle: 'PART B — ASSETS — NON-CURRENT ASSETS',
    subsection: 'Capital Work-In-Progress (CWIP)',
    procedures: [
      'Obtain CWIP movement sheet; verify ageing schedule',
      'Obtain installation / completion certificates for CWIP capitalised during year',
      'Check disclosure of CWIP ageing as per Schedule III amendment',
      'Verify CWIP completion plan for overdue / cost-overrun projects',
      'Obtain status report of major projects as at year end',
    ],
  },
  {
    group: 'balance_sheet',
    partTitle: 'PART B — ASSETS — NON-CURRENT ASSETS',
    subsection: 'Intangible Assets / Intangible Assets under Development',
    procedures: [
      'Verify ownership of patents/trademarks from register / certificate',
      'Ensure trademark renewal not lapsed; verify renewal fee payment',
      'Review R&D expense account — check if any amount requires capitalisation',
      'Ensure internally generated intangibles are NOT recognised',
      'Verify Intangible Assets under Development — check approval and capitalisation criteria',
    ],
  },
  {
    group: 'balance_sheet',
    partTitle: 'PART B — ASSETS — NON-CURRENT ASSETS',
    subsection: 'Non-Current Investments',
    procedures: [
      'Obtain lead schedule; verify board approval for investments',
      'Carry out physical inspection of share certificates / demat statement',
      'Verify DP / custodial statement confirming holdings',
      'Check valuation as per AS 13 / Ind AS 109 / Ind AS 28',
      'Verify any permanent diminution / impairment in value',
    ],
  },
  {
    group: 'balance_sheet',
    partTitle: 'PART B — ASSETS — NON-CURRENT ASSETS',
    subsection: 'Non-Current Loans & Advances (Security Deposits)',
    procedures: [
      'Obtain schedule of security deposits; verify additions and deletions',
      'Check classification Current vs Non-Current on basis of agreements',
      'Verify Ind AS 109 / AS 30 discounting working for security deposits',
      'Check allowance for doubtful deposits on inactive / long-standing deposits',
    ],
  },
  {
    group: 'balance_sheet',
    partTitle: 'PART B — ASSETS — NON-CURRENT ASSETS',
    subsection: 'Other Financial Assets (NC) — Fixed Deposits > 12 months / Others',
    procedures: [
      'Obtain FD movement chart with interest working',
      'Verify FD certificates and bank confirmations',
      'Obtain schedule for insurance claims receivable; check allowance if any',
    ],
  },
  {
    group: 'balance_sheet',
    partTitle: 'PART B — ASSETS — NON-CURRENT ASSETS',
    subsection: 'Government Grants (NC)',
    procedures: [
      'Obtain list of Government Grants; verify acknowledgement letters',
      'Obtain EPCG licences and supporting documents',
      'Verify treatment as per AS 12 / Ind AS 20',
    ],
  },
  {
    group: 'balance_sheet',
    partTitle: 'PART B — ASSETS — NON-CURRENT ASSETS',
    subsection: 'Current Tax Assets (Advance Tax / TDS Receivable)',
    procedures: [
      'Obtain Form 26AS; reconcile with books of account',
      'Map refunds from refund orders / tax portal; reconcile with books',
      'Verify demand / refund status on Income Tax portal',
    ],
  },
  {
    group: 'balance_sheet',
    partTitle: 'PART B — ASSETS — NON-CURRENT ASSETS',
    subsection: 'Other Non-Current Assets (Prepaid / Capital Advances)',
    procedures: [
      'Obtain and verify Prepaid Expenses schedule; check Current vs NC bifurcation',
      'Obtain list of Capital Advances; verify agreements and ageing',
      'Check movement and status of capital advances — any impairment needed?',
    ],
  },

  // =========================================================================
  // 1. BALANCE SHEET — ASSETS — CURRENT ASSETS
  // =========================================================================
  {
    group: 'balance_sheet',
    partTitle: 'PART B — ASSETS — CURRENT ASSETS',
    subsection: 'Inventories',
    procedures: [
      'Check valuation — Weighted Average / FIFO as per accounting policy (AS 2 / Ind AS 2)',
      'Perform Cost vs NRV testing',
      'Obtain and verify physical verification report; check differences',
      'Obtain confirmations from inventory held at third-party locations',
      'Obtain inventory ageing; check provision for slow-moving / obsolete items',
      'Obtain schedule for stores, spares and consumables',
      'Verify roll-backward / roll-forward procedures if physical verification not at year end',
    ],
  },
  {
    group: 'balance_sheet',
    partTitle: 'PART B — ASSETS — CURRENT ASSETS',
    subsection: 'Trade Receivables',
    procedures: [
      'Obtain party-wise ageing schedule (disputed / undisputed)',
      'Float balance confirmations to sample customers (document SA 505 compliance)',
      'Obtain subsequent bank statements; check subsequent clearances',
      'Obtain reconciliation for parties confirming balance differences',
      'Verify ECL / provision for doubtful debts working (Ind AS 109 / AS 36)',
      'Check MSME-related receivables classification if applicable',
    ],
  },
  {
    group: 'balance_sheet',
    partTitle: 'PART B — ASSETS — CURRENT ASSETS',
    subsection: 'Cash & Cash Equivalents',
    procedures: [
      'Obtain list of all bank accounts; obtain bank statements for the year',
      'Obtain Bank Reconciliation Statement for year end; check long-pending items',
      'Float direct bank balance confirmations; receive confirmations',
      'Physically verify cash on hand; obtain cash certificate from management',
      'Verify FD certificates (upto 12 months maturity) and interest working',
    ],
  },
  {
    group: 'balance_sheet',
    partTitle: 'PART B — ASSETS — CURRENT ASSETS',
    subsection: 'Current Loans & Advances (Security Deposit — Current)',
    procedures: [
      'Obtain schedule; verify additions and deletions on sample basis',
      'Verify Current vs Non-Current classification per agreements',
      'Obtain balance confirmations from sample parties',
    ],
  },
  {
    group: 'balance_sheet',
    partTitle: 'PART B — ASSETS — CURRENT ASSETS',
    subsection: 'Other Current Assets',
    procedures: [
      'Obtain and verify Prepaid Expenses schedule; verify sample agreements',
      'Reconcile GST Input with GSTR-2B / 2A; obtain reasons for differences',
      'Obtain challans for Advance Custom Duty; map with purchase register',
      'Verify EDD Recoverable from customs portal; map with purchases',
      'Obtain list of Imprest Advances; check ageing and confirm from employees',
      'Obtain list of Advance to Suppliers; check ageing and allowance for doubtful advances',
      'Verify statutory receivables — VAT / Tax Receivable from Exports etc.',
    ],
  },

  // =========================================================================
  // 1. BALANCE SHEET — EQUITY
  // =========================================================================
  {
    group: 'balance_sheet',
    partTitle: 'PART B — EQUITY',
    subsection: "Equity Share Capital / Partners' Capital",
    procedures: [
      'Verify authorised and issued capital from MCA master data / Registration Certificate',
      'Obtain list of shareholders / partners as at year end',
      'Obtain and verify direct confirmation from shareholders / partners',
      'Trace movements in capital during the year; verify supporting documents',
      'Check statutory forms (PAS-3 / SH-7) for capital changes',
      'Verify disclosures — promoter holding, shares held by HUF etc.',
    ],
  },
  {
    group: 'balance_sheet',
    partTitle: 'PART B — EQUITY',
    subsection: 'Other Equity / Reserves & Surplus',
    procedures: [
      'Verify retained earnings / P&L balance with prior year financial statements',
      'Check correct transfer of current year profit / loss',
      'Verify impact of buyback, reissue of shares, revaluation reserve if any',
      'Check ESOP accounting as per Ind AS 102 / Guidance Note if applicable',
      'Verify other reserves movement — Capital Redemption Reserve, Securities Premium etc.',
    ],
  },

  // =========================================================================
  // 1. BALANCE SHEET — LIABILITIES — NON-CURRENT LIABILITIES
  // =========================================================================
  {
    group: 'balance_sheet',
    partTitle: 'PART B — LIABILITIES — NON-CURRENT LIABILITIES',
    subsection: 'Long-Term Borrowings',
    procedures: [
      'Obtain sanction letters and loan agreements for all outstanding borrowings',
      'Obtain balance confirmation from banks / lenders as at year end',
      'Obtain loan repayment schedule; verify principal repaid from bank statements',
      'Verify interest accrued working; map with loan agreements',
      'Check borrowing utilisation — verify purpose as per sanction letter',
      'Check stock statements / other returns submitted to banks are in agreement with books',
      'Verify charge registration with ROC within statutory timelines',
      'Check Current vs Non-Current classification of borrowings',
    ],
  },
  {
    group: 'balance_sheet',
    partTitle: 'PART B — LIABILITIES — NON-CURRENT LIABILITIES',
    subsection: 'Lease Liability (Non-Current)',
    procedures: [
      'Obtain and recompute Ind AS 116 / AS 19 lease liability working',
      'Obtain lease agreements; verify lease terms, rent escalation and options',
      'Verify discount rate used for PV computation',
      'Check correct bifurcation between Current and Non-Current lease liability',
      'Verify ROU Asset computation and depreciation',
    ],
  },
  {
    group: 'balance_sheet',
    partTitle: 'PART B — LIABILITIES — NON-CURRENT LIABILITIES',
    subsection: 'Deferred Grant (Non-Current)',
    procedures: [
      'Obtain schedule for Government Grants; verify active EPCG licences',
      'Obtain closure letters for licences closed during year',
      'Verify deferred grant derecognised against assets destroyed / disposed',
      'Verify interest and duty computation from customs department for lapsed licences',
    ],
  },
  {
    group: 'balance_sheet',
    partTitle: 'PART B — LIABILITIES — NON-CURRENT LIABILITIES',
    subsection: 'Non-Current Provisions (Gratuity / Leave Encashment / Decommissioning)',
    procedures: [
      'Obtain actuarial valuation report for Gratuity and Leave Encashment',
      'Verify data sent to actuary; check assumptions (discount rate, salary escalation, mortality)',
      'Obtain decommissioning / site restoration working; verify unwinding of provision',
      'Verify Current vs Non-Current split of provisions',
    ],
  },
  {
    group: 'balance_sheet',
    partTitle: 'PART B — LIABILITIES — NON-CURRENT LIABILITIES',
    subsection: 'Deferred Tax Liability / Asset (Net)',
    procedures: [
      'Obtain DTL/DTA computation; verify book value vs tax base of major items',
      'Check timing / temporary differences — depreciation, provisions, lease etc.',
      'Verify recognition of DTA — check probability of future taxable profits',
      'Verify correct recognition in P&L vs OCI',
    ],
  },

  // =========================================================================
  // 1. BALANCE SHEET — LIABILITIES — CURRENT LIABILITIES
  // =========================================================================
  {
    group: 'balance_sheet',
    partTitle: 'PART B — LIABILITIES — CURRENT LIABILITIES',
    subsection: 'Short-Term Borrowings / Current Maturities of Long-Term Debt',
    procedures: [
      'Obtain sanction letters; verify outstanding balance from bank statement / confirmation',
      'Check stock statement submitted to bank is in agreement with books',
      'Verify interest accrued but not due on borrowings',
      'Check charge registration with ROC',
    ],
  },
  {
    group: 'balance_sheet',
    partTitle: 'PART B — LIABILITIES — CURRENT LIABILITIES',
    subsection: 'Trade Payables',
    procedures: [
      'Obtain party-wise list of creditors with ageing (disputed / undisputed)',
      'Obtain vendor-wise list of open invoices',
      'Float balance confirmations to sample vendors (SA 505 compliance)',
      'Verify subsequent payments from April bank statement',
      'Identify MSME parties; verify 43B(h) disallowance for delayed payment',
      'Obtain MSME interest computation working',
    ],
  },
  {
    group: 'balance_sheet',
    partTitle: 'PART B — LIABILITIES — CURRENT LIABILITIES',
    subsection: 'Other Financial Liabilities (Current)',
    procedures: [
      'Verify employee benefits payable — obtain employee-wise schedule for salary payable',
      'Check pending Full & Final settlements if any',
      'Obtain PO / agreements for capital creditors to verify capital nature',
      'Obtain balance confirmation for capital creditors (related parties separately)',
      'Obtain active forward contracts; verify MTM liability working from bank',
      'Reperform MTM computation as per industry standard rates',
      'Obtain and recompute Current Lease Liability as per Ind AS 116',
    ],
  },
  {
    group: 'balance_sheet',
    partTitle: 'PART B — LIABILITIES — CURRENT LIABILITIES',
    subsection: 'Provisions (Current)',
    procedures: [
      'Obtain actuarial report for current portion of Gratuity and Leave Encashment',
      'Obtain details of expense provisions — verify authorisation and estimates',
      'Verify provision for Income Tax (current year) computation',
    ],
  },
  {
    group: 'balance_sheet',
    partTitle: 'PART B — LIABILITIES — CURRENT LIABILITIES',
    subsection: 'Other Current Liabilities / Statutory Dues Payable',
    procedures: [
      'Check and verify TDS returns and challans; reconcile with books',
      'Map sales with GST outward liability; reconcile GSTR-3B vs books',
      'Check PF, ESIC, PT, LWF returns and challans; reconcile dues with books',
      'Obtain list of customers from whom advances received; verify ageing',
      'Verify distributor scheme provision with approvals and calculations',
      'Check all statutory dues deposited within statutory timelines',
    ],
  },

  // =========================================================================
  // 2. PROFIT & LOSS — INCOME
  // =========================================================================
  {
    group: 'profit_and_loss',
    partTitle: 'PART B — INCOME',
    subsection: 'Revenue from Operations',
    procedures: [
      'Perform sales walkthrough; test operating effectiveness of controls',
      'Substantive testing on sample invoices — verify with delivery challans, e-way bills',
      'Perform sales analytical (month-wise, product-wise, segment-wise YoY)',
      'Perform cut-off testing — verify invoices raised just before and after year end',
      'Reconcile GST Output Liability with sales register (GSTR-1 vs books)',
      'Perform test of details for Other Operating Revenue (scrap, export incentives etc.)',
      'Verify revenue recognition criteria as per Ind AS 115 / AS 9 — performance obligations, transaction price etc.',
      'Check sequence of invoice series; identify cancelled invoices',
    ],
  },
  {
    group: 'profit_and_loss',
    partTitle: 'PART B — INCOME',
    subsection: 'Other Income',
    procedures: [
      'Verify Ind AS 109 / EIR working for interest income on financial assets',
      'Verify interest on Income Tax Refund from refund order and bank statement',
      'Obtain forex fluctuation working; verify gain computation',
      'Verify Government Grant income as per Ind AS 20 / AS 12 — match with deferred grant schedule',
      'Obtain and verify ECL written-back working',
      'Verify dividend income — accrual on establishment of right to receive',
      'Substantive testing for miscellaneous income items',
    ],
  },

  // =========================================================================
  // 2. PROFIT & LOSS — EXPENSES
  // =========================================================================
  {
    group: 'profit_and_loss',
    partTitle: 'PART B — EXPENSES',
    subsection: 'Cost of Materials Consumed / Purchase of Stock-in-Trade',
    procedures: [
      'Substantive testing of purchase invoices',
      'Test of Controls on purchase process',
      'Perform purchase cut-off testing',
      'Reconcile purchase register with books of account',
      'Reconcile Import purchases with BOE summary from ICEGATE',
      'Reconcile purchase register with GST portal (GSTR-2B / ITC ledger)',
      'Verify inventory destroyed / written off — check insurance claim filed',
    ],
  },
  {
    group: 'profit_and_loss',
    partTitle: 'PART B — EXPENSES',
    subsection: 'Changes in Inventories',
    procedures: [
      'Reconcile opening and closing stock with Balance Sheet inventory figures',
      'Cross-refer to Inventory caption work in Balance Sheet section',
      'Verify WIP, Finished Goods and SIT movement schedule',
    ],
  },
  {
    group: 'profit_and_loss',
    partTitle: 'PART B — EXPENSES',
    subsection: 'Employee Benefit Expenses',
    procedures: [
      'Obtain summary of monthly salary sheets; verify CTC structure',
      'Verify salary of sample employees from appointment letters',
      'Perform file testing for new joiners and leavers during the year',
      'Send confirmation mails to sample employees (ghost employee check)',
      'Verify bonus / ex-gratia — check management approval',
      'Obtain expat computation and verify from debit notes of parent company',
      'Verify contract manpower invoices and contractor agreements on sample basis',
      'Reconcile statutory dues (PF, ESIC, PT) as per salary sheets with books',
      'Verify actuarial report for Gratuity and Leave Encashment (refer Provisions)',
      'Substantive testing for Staff Welfare Expenses',
    ],
  },
  {
    group: 'profit_and_loss',
    partTitle: 'PART B — EXPENSES',
    subsection: 'Depreciation & Amortisation',
    procedures: [
      'Obtain PPE Register; verify useful life and residual value',
      'Reperform depreciation computation for accuracy',
      'Verify amortisation of leasehold land / intangibles',
      'Verify ROU Asset depreciation per Ind AS 116 working',
    ],
  },
  {
    group: 'profit_and_loss',
    partTitle: 'PART B — EXPENSES',
    subsection: 'Finance Costs',
    procedures: [
      'Obtain and verify interest schedule; reperform calculations',
      'Verify interest rates from sanction letters / bank advice',
      'Obtain and verify Ind AS 116 interest on Lease Liability',
      'Verify unwinding of discount on decommissioning provision',
      'Obtain MSME interest computation; verify 43B(h) compliance',
      'Obtain forex fluctuation working; verify exchange differences on borrowings',
    ],
  },
  {
    group: 'profit_and_loss',
    partTitle: 'PART B — EXPENSES',
    subsection: 'Other Expenses',
    procedures: [
      'Select sample vouchers; verify invoices, authorisation, TDS compliance',
      'Analytical review on major heads — Power & Fuel, Repairs, Rent, Travelling',
      'Verify Rent expenses — check agreements; test Ind AS 116 short-term / low-value exclusions',
      'Verify Royalty — obtain original agreement; check computation against sales',
      'Obtain Legal & Professional schedule; verify statutory audit / internal audit fees with proposals',
      'Check Legal case confirmation from legal vendors',
      'Verify Insurance — check from insurance policies; ensure pre-paid portion separated',
      'Obtain Selling & Distribution analytical — verify monthly provision vs actuals',
      'Verify Freight — obtain allocation sheets; test sample with invoices',
      'Obtain ECL provision working; verify as per Ind AS 109',
      'Verify EPCG Custom Duty computation from customs department',
      'Verify Loss on Sale of PPE — obtain disposal documents and sale invoices',
      'Verify MTM Loss on Derivatives — obtain forward contract notes and bank MTM calculations',
      'Verify Miscellaneous Expenses — substantive testing on sample',
      'Ensure capital expenditure not incorrectly charged to revenue',
    ],
  },
  {
    group: 'profit_and_loss',
    partTitle: 'PART B — EXPENSES',
    subsection: 'Exceptional Items / Prior Period Items',
    procedures: [
      'Obtain detailed breakup of exceptional items; verify materiality and non-recurring nature',
      'Substantive testing for exceptional items booked',
      'Verify appropriate disclosure in financial statements',
      'Check prior period errors — verify correct treatment as per AS 5 / Ind AS 8',
    ],
  },
  {
    group: 'profit_and_loss',
    partTitle: 'PART B — EXPENSES',
    subsection: 'Taxes (Current & Deferred)',
    procedures: [
      'Verify current tax computation with tax returns / advance tax challan',
      'Reconcile book profit vs taxable income (key differences)',
      'Verify deferred tax working (refer DTA/DTL in Balance Sheet section)',
      'Check correct recognition of prior year excess / short provision',
    ],
  },
  {
    group: 'profit_and_loss',
    partTitle: 'PART B — EXPENSES',
    subsection: 'Other Comprehensive Income (OCI) — if applicable',
    procedures: [
      'Verify actuarial gains/losses on defined benefit plans from actuarial report',
      'Verify fair value changes on equity instruments through OCI',
      'Check tax impact on OCI items',
    ],
  },

  // =========================================================================
  // 3. COMPLIANCE — STATUTORY & REPORTING DISCLOSURES
  // =========================================================================
  {
    group: 'compliance',
    partTitle: 'PART B — COMPLIANCE & STATUTORY REPORTING',
    subsection: 'CARO 2020 Reporting (Companies only)',
    procedures: [
      'Verify CARO clause 3(i) — PPE: physical verification, title deeds, revaluation',
      'Verify CARO clause 3(ii) — Inventories: physical verification frequency',
      'Verify CARO clause 3(iii) — Loans granted; verify interest/principal receipt',
      'Verify CARO clause 3(vi) — Cost records maintenance',
      'Verify CARO clause 3(vii) — Statutory dues — disputed amounts',
      'Verify CARO clause 3(viii) — Unrecorded income surrendered under any scheme',
      'Verify CARO clause 3(xiv) — Internal audit — check appointment and reports',
      'Verify CARO clause 3(xv) — Non-cash transactions with directors',
      'Verify CARO clause 3(xx) — CSR compliance (if applicable)',
    ],
  },
  {
    group: 'compliance',
    partTitle: 'PART B — COMPLIANCE & STATUTORY REPORTING',
    subsection: 'Disclosure Checklist — Schedule III / Reporting Framework',
    procedures: [
      'Verify all required notes to accounts as per applicable Schedule III',
      'Check disclosures for Crypto currency / Virtual Digital Assets if applicable',
      'Verify disclosure for borrowings — purpose and utilisation (Sch III amendment)',
      'Check compliance with MSME disclosure requirements in Trade Payables note',
      "Verify 'Ratios' disclosure as per Schedule III amendment (8 ratios) if applicable",
      'Check analytical notes — revenue recognition policy, segment reporting etc.',
    ],
  },

  // =========================================================================
  // 4. OTHER AUDIT AREAS — CROSS-CUTTING / GENERAL PROCEDURES
  // =========================================================================
  {
    group: 'other',
    partTitle: 'PART B — OTHER AUDIT AREAS / CROSS-CUTTING PROCEDURES',
    subsection: 'Related Party Transactions (AS 18 / Ind AS 24)',
    procedures: [
      'Obtain complete list of related parties from management',
      'Verify completeness of related party list with MCA data, shareholding etc.',
      'Obtain transaction-wise listing of all related party transactions during year',
      'Check approval from Board / Audit Committee for RPTs',
      "Verify pricing of RPTs — check arm's length / transfer pricing documentation",
      'Verify disclosures in Notes to Accounts as per Schedule III',
    ],
  },
  {
    group: 'other',
    partTitle: 'PART B — OTHER AUDIT AREAS / CROSS-CUTTING PROCEDURES',
    subsection: 'Contingent Liabilities & Commitments',
    procedures: [
      'Obtain list of pending litigations (Income Tax, GST, Civil, Labour)',
      'Obtain management representation on contingent liabilities',
      'Obtain legal opinion / external counsel confirmation for significant matters',
      'Verify capital commitments — check contracts signed but work not started',
      'Check disclosure adequacy in Notes to Accounts',
    ],
  },
  {
    group: 'other',
    partTitle: 'PART B — OTHER AUDIT AREAS / CROSS-CUTTING PROCEDURES',
    subsection: 'Going Concern Assessment',
    procedures: [
      'Review latest financial data — net worth, cash flows, profitability trend',
      'Identify indicators of going concern doubt (negative net worth, default in loans etc.)',
      "Obtain management's assessment and future business plan if applicable",
      'Verify adequacy of disclosures in financial statements',
    ],
  },
];

export function createInitialProcedures(): AuditProcedureItem[] {
  const items: AuditProcedureItem[] = [];
  let globalIdx = 1;
  for (const spec of RAW_PROCEDURE_SPECS) {
    spec.procedures.forEach((procText, idx) => {
      items.push({
        id: `proc-${globalIdx++}`,
        sNo: idx + 1,
        group: spec.group,
        partTitle: spec.partTitle,
        subsection: spec.subsection,
        text: procText,
        status: '',
        performedBy: '',
        customNote: '',
      });
    });
  }
  return items;
}

export function formatDoneRemark(name: string, procedureText: string): string {
  return `${name.trim()} did the work of ${procedureText.trim()} and there was no adverse findings.`;
}

export function formatProcedureRemark(item: AuditProcedureItem): string {
  if (item.status === 'Done') {
    if (!item.performedBy.trim()) {
      return '';
    }
    const base = formatDoneRemark(item.performedBy, item.text);
    return item.customNote.trim() ? `${base} (Ref: ${item.customNote.trim()})` : base;
  }
  if (item.status === 'NA') {
    return item.customNote.trim()
      ? `Not Applicable — ${item.customNote.trim()}`
      : 'Not Applicable to this entity / engagement.';
  }
  return item.customNote.trim() || 'Pending';
}
