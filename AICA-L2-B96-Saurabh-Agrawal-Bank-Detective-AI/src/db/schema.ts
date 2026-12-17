import { relations } from 'drizzle-orm';
import {
  boolean,
  doublePrecision,
  integer,
  pgTable,
  serial,
  text,
  timestamp,
} from 'drizzle-orm/pg-core';

export const users = pgTable('users', {
  id: serial('id').primaryKey(),
  uid: text('uid').notNull().unique(),
  email: text('email').notNull(),
  displayName: text('display_name').default(''),
  plan: text('plan').notNull().default('starter'),
  retentionDays: integer('retention_days').notNull().default(90),
  monthlyUploadsUsed: integer('monthly_uploads_used').notNull().default(0),
  monthlyAiQueriesUsed: integer('monthly_ai_queries_used').notNull().default(0),
  billingCycleStart: timestamp('billing_cycle_start').defaultNow(),
  createdAt: timestamp('created_at').defaultNow(),
});

export const bankAccounts = pgTable('bank_accounts', {
  id: serial('id').primaryKey(),
  userId: integer('user_id')
    .references(() => users.id, { onDelete: 'cascade' })
    .notNull(),
  accountName: text('account_name').notNull(),
  bankName: text('bank_name').notNull(),
  accountNumberMasked: text('account_number_masked').notNull(),
  accountType: text('account_type').notNull().default('Current'),
  ifscCode: text('ifsc_code').default(''),
  currency: text('currency').notNull().default('INR'),
  createdAt: timestamp('created_at').defaultNow(),
});

export const statements = pgTable('statements', {
  id: serial('id').primaryKey(),
  userId: integer('user_id')
    .references(() => users.id, { onDelete: 'cascade' })
    .notNull(),
  bankAccountId: integer('bank_account_id')
    .references(() => bankAccounts.id, { onDelete: 'cascade' })
    .notNull(),
  fileName: text('file_name').notNull(),
  fileType: text('file_type').notNull(),
  bankFormat: text('bank_format').notNull().default('Auto-Detected'),
  periodStart: text('period_start').notNull().default(''),
  periodEnd: text('period_end').notNull().default(''),
  openingBalance: doublePrecision('opening_balance').notNull().default(0),
  closingBalance: doublePrecision('closing_balance').notNull().default(0),
  totalCredits: doublePrecision('total_credits').notNull().default(0),
  totalDebits: doublePrecision('total_debits').notNull().default(0),
  transactionCount: integer('transaction_count').notNull().default(0),
  isDemo: boolean('is_demo').notNull().default(false),
  status: text('status').notNull().default('analyzed'),
  uploadedAt: timestamp('uploaded_at').defaultNow(),
});

export const transactions = pgTable('transactions', {
  id: serial('id').primaryKey(),
  userId: integer('user_id')
    .references(() => users.id, { onDelete: 'cascade' })
    .notNull(),
  statementId: integer('statement_id')
    .references(() => statements.id, { onDelete: 'cascade' })
    .notNull(),
  bankAccountId: integer('bank_account_id')
    .references(() => bankAccounts.id, { onDelete: 'cascade' })
    .notNull(),
  txDate: text('tx_date').notNull(),
  description: text('description').notNull(),
  referenceNo: text('reference_no').notNull().default(''),
  debit: doublePrecision('debit').notNull().default(0),
  credit: doublePrecision('credit').notNull().default(0),
  balance: doublePrecision('balance').notNull().default(0),
  category: text('category').notNull().default('Other Income & Expenses'),
  counterparty: text('counterparty').notNull().default('Unassigned'),
  isGstRelated: boolean('is_gst_related').notNull().default(false),
  gstType: text('gst_type').default(''),
  confidence: doublePrecision('confidence').notNull().default(0.85),
  isReviewed: boolean('is_reviewed').notNull().default(false),
  createdAt: timestamp('created_at').defaultNow(),
});

export const categorizationRules = pgTable('categorization_rules', {
  id: serial('id').primaryKey(),
  userId: integer('user_id')
    .references(() => users.id, { onDelete: 'cascade' })
    .notNull(),
  keyword: text('keyword').notNull(),
  category: text('category').notNull(),
  counterparty: text('counterparty').default(''),
  isGstRelated: boolean('is_gst_related').notNull().default(false),
  createdAt: timestamp('created_at').defaultNow(),
});

export const detectiveAlerts = pgTable('detective_alerts', {
  id: serial('id').primaryKey(),
  userId: integer('user_id')
    .references(() => users.id, { onDelete: 'cascade' })
    .notNull(),
  statementId: integer('statement_id')
    .references(() => statements.id, { onDelete: 'cascade' })
    .notNull(),
  alertType: text('alert_type').notNull(),
  severity: text('severity').notNull().default('medium'),
  title: text('title').notNull(),
  reason: text('reason').notNull(),
  evidenceDetails: text('evidence_details').notNull(),
  transactionIds: text('transaction_ids').notNull().default('[]'),
  totalAmount: doublePrecision('total_amount').notNull().default(0),
  status: text('status').notNull().default('open'),
  createdAt: timestamp('created_at').defaultNow(),
});

export const reconciliations = pgTable('reconciliations', {
  id: serial('id').primaryKey(),
  userId: integer('user_id')
    .references(() => users.id, { onDelete: 'cascade' })
    .notNull(),
  statementId: integer('statement_id')
    .references(() => statements.id, { onDelete: 'cascade' })
    .notNull(),
  ledgerFileName: text('ledger_file_name').notNull(),
  matchedCount: integer('matched_count').notNull().default(0),
  unmatchedBankCount: integer('unmatched_bank_count').notNull().default(0),
  unmatchedLedgerCount: integer('unmatched_ledger_count').notNull().default(0),
  duplicateCandidateCount: integer('duplicate_candidate_count').notNull().default(0),
  discrepancyCount: integer('discrepancy_count').notNull().default(0),
  summaryJson: text('summary_json').notNull(),
  createdAt: timestamp('created_at').defaultNow(),
});

export const auditLogs = pgTable('audit_logs', {
  id: serial('id').primaryKey(),
  userId: integer('user_id')
    .references(() => users.id, { onDelete: 'cascade' })
    .notNull(),
  action: text('action').notNull(),
  resourceType: text('resource_type').notNull(),
  resourceId: text('resource_id').default(''),
  details: text('details').notNull(),
  createdAt: timestamp('created_at').defaultNow(),
});

export const usersRelations = relations(users, ({ many }) => ({
  bankAccounts: many(bankAccounts),
  statements: many(statements),
  transactions: many(transactions),
  categorizationRules: many(categorizationRules),
  detectiveAlerts: many(detectiveAlerts),
  reconciliations: many(reconciliations),
  auditLogs: many(auditLogs),
}));

export const bankAccountsRelations = relations(bankAccounts, ({ one, many }) => ({
  user: one(users, {
    fields: [bankAccounts.userId],
    references: [users.id],
  }),
  statements: many(statements),
  transactions: many(transactions),
}));

export const statementsRelations = relations(statements, ({ one, many }) => ({
  user: one(users, {
    fields: [statements.userId],
    references: [users.id],
  }),
  bankAccount: one(bankAccounts, {
    fields: [statements.bankAccountId],
    references: [bankAccounts.id],
  }),
  transactions: many(transactions),
  detectiveAlerts: many(detectiveAlerts),
  reconciliations: many(reconciliations),
}));
