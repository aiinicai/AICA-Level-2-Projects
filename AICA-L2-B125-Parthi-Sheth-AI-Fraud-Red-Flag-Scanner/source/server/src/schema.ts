import { integer, real, sqliteTable, text } from "drizzle-orm/sqlite-core";

export const transactions = sqliteTable("transactions", {
  id: integer("id").primaryKey({ autoIncrement: true }),
  date: text("date").notNull(),
  vendor: text("vendor").notNull(),
  invoiceNo: text("invoice_no").notNull(),
  amount: real("amount").notNull(),
  bankAccount: text("bank_account").notNull(),
  paymentMode: text("payment_mode").notNull().default("NEFT"),
  enteredBy: text("entered_by").notNull().default(""),
  approvedBy: text("approved_by").notNull().default(""),
  narration: text("narration").notNull().default(""),
});

export const employees = sqliteTable("employees", {
  id: integer("id").primaryKey({ autoIncrement: true }),
  name: text("name").notNull(),
  role: text("role").notNull().default(""),
  bankAccount: text("bank_account").notNull(),
});

export const vendors = sqliteTable("vendors", {
  id: integer("id").primaryKey({ autoIncrement: true }),
  name: text("name").notNull(),
  createdDate: text("created_date").notNull().default(""),
  createdBy: text("created_by").notNull().default(""),
  gstin: text("gstin").notNull().default(""),
  pan: text("pan").notNull().default(""),
  gstStatus: text("gst_status").notNull().default("active"),
  bankAccount: text("bank_account").notNull().default(""),
  previousBankAccount: text("previous_bank_account").notNull().default(""),
  bankChangedDate: text("bank_changed_date").notNull().default(""),
  lastActiveDate: text("last_active_date").notNull().default(""),
});

export const reviews = sqliteTable("reviews", {
  exceptionKey: text("exception_key").primaryKey(),
  status: text("status", { enum: ["open", "reviewed", "false_positive"] })
    .notNull()
    .default("open"),
  note: text("note").notNull().default(""),
  updatedAt: integer("updated_at", { mode: "timestamp_ms" })
    .notNull()
    .$defaultFn(() => new Date()),
});

export const settings = sqliteTable("settings", {
  key: text("key").primaryKey(),
  value: text("value").notNull(),
});
