# POL-01 Credit & Collections Policy (Gulf Equipment Trading LLC)
Owner: Chief Financial Officer | Version 3.2 | Effective 1 January 2026

## 1. Purpose and scope
This policy sets how credit is granted to customers of all business units and how overdue receivables are escalated.

## 2. Credit limits
Every customer must have an approved credit limit recorded in the customer master before a sales order is released. A customer whose outstanding balance exceeds the approved limit is placed on credit hold: new orders require CFO approval. Limits are reviewed annually and whenever a customer's payment behaviour deteriorates.
THRESHOLD credit_limit_utilisation_hold = 100 % | Customer balance above this percentage of the credit limit triggers a credit hold.
THRESHOLD credit_limit_utilisation_warn = 85 % | Early-warning level for credit utilisation.

## 3. Collection escalation
Receivables are chased on a fixed escalation ladder. Day 1-30 overdue: reminder by the sales administrator. Day 31-60: call from the credit controller and BU head. Day 61-90: formal demand letter and credit hold. Over 90 days: referral to the CFO, legal notice and a recovery plan.
THRESHOLD overdue_over_90_ratio_max = 10 % | Receivables more than 90 days overdue should not exceed this share of total receivables.
THRESHOLD dso_target_days = 70 | Group target for days sales outstanding (DSO).
THRESHOLD dso_alert_days = 85 | DSO above this level must be reported to the Board with a recovery plan.
THRESHOLD customer_concentration_max = 15 % | No single customer should exceed this share of total receivables.

## 4. Expected credit loss (ECL)
Provision matrix applied to trade receivables by days overdue (IFRS 9 simplified approach): current 0.5%, 1-30 days 2%, 31-60 days 5%, 61-90 days 12%, 91-180 days 30%, over 180 days 60%. Specific provisions are raised for customers in dispute or insolvency.
THRESHOLD ecl_coverage_min = 3 % | The ECL allowance should cover at least this share of gross receivables.
