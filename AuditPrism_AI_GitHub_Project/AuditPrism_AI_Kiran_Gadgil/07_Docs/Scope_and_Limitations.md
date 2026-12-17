# Scope, boundaries and limitations

## What AuditPrism AI is

An offline data-analytics tool for **internal audit**. It analyses the transactions of an engagement, raises **red flags** for the internal auditor to review, and produces working papers and reports. Each red flag needs the auditor's decision and reason; the tool gives no opinion.

## Not an audit of internal controls or risk management

AuditPrism analyses transactions to identify red flags. It does not evaluate the design, adequacy or operating effectiveness of internal controls or the entity's risk management framework, and gives no assurance or opinion on internal controls, internal financial controls or risk management (SIA 140, SIA 150). Where a red flag suggests a control weakness, this is recorded as the root cause in management's response.

## Not a forensic engagement

AuditPrism helps the internal auditor identify and report red flags under SIA 280. It does not carry out forensic investigations, which the Standard does not require of the internal auditor (para 1.3). Suspected fraud is reported promptly to senior management and, where needed, the Audit Committee (para 4.4(a)), who may decide to appoint a forensic specialist under ICAI's Forensic Accounting and Investigation Standards.

The tool does not scan e-mails or messages, profile individuals, decide intent, trace funds outside the entity or examine documents for forgery. Transactions are scored, never people.

## Compliance: only the provisions named

The compliance tests (when statutory compliance is in scope) cover only: GST (GSTIN format and tax type; input tax credit against GSTR-2B), MSME payments to micro and small enterprises (MSMED Act s.15-16 time limit, with the Income-tax Act consequence), and the related-party, stock-valuation and physical-verification points that arise within the processes audited. No tax or penalty is computed; MSMED Act interest is shown only as an approximate indicator.

**Not tested:**

- Income-tax Act beyond the MSME payment rule: TDS/TCS, cash payment limits, tax audit and other provisions
- Maharashtra State Tax on Professions, Trades, Callings and Employments Act, 1975 (profession tax) and other state levies
- Labour and employment laws: provident fund, ESI, the Payment of Gratuity Act (the gratuity test covers only the accounting provision and the actuary's work), bonus, minimum wages, contract labour, and the Labour Codes where applicable
- Companies Act, 2013 beyond related-party (s.188) checks, including the audit-trail requirement of the Companies (Accounts) Rules (the back-dated entries test uses entry dates but does not test that rule); SEBI requirements
- FEMA, customs and foreign trade (export realisation, import payments)
- Environmental, factory, shops and establishments and other industry-specific laws

## Other limitations

- Results depend on the completeness of the data provided; control totals and mappings are checked, and must be confirmed by the reviewer.
- Pictures and scans are not read by the tool: tables in pictures must be converted outside the tool, and the conversion is recorded and checked by control totals.
- Thresholds (approval limit, materiality, day limits) are settings; they are printed in the tool-use memo.
- The machine-learning score ranks unusual journals; it is one input for the auditor, not a finding by itself.
- Earlier audit reports are read from their text using their structure, keyword lists and what the auditor teaches the tool; there is no language model, so every suggested point and every repeat link is for the auditor to confirm. Scanned reports without text cannot be read; their points can be typed in.
- Observations and notes typed by the team are the auditor's own work; the tool records and reports them but does not check them.
- Validated on synthetic data with known outcomes (see 06_Validation); like any software, it may contain errors not found by those tests.
