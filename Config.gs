/**
 * File: Config.gs
 * Demo CA Firm – Office Management & Time Tracker
 * Central configuration: table schema, roles, service lines, default settings.
 */

var APP = {
  NAME: 'Office Management & Time Tracker',
  VERSION: '1.2.0',
  TZ: 'Asia/Kolkata'
};

var ROLES = { ADMIN: 'ADMIN', MANAGER: 'MANAGER', STAFF: 'STAFF', ARTICLE: 'ARTICLE' };
/** Display names for roles. ARTICLE has the same rights as STAFF (own entries only) but is reported separately. */
var ROLE_LABELS = { ADMIN: 'Admin / Partner', MANAGER: 'Manager', STAFF: 'Staff', ARTICLE: 'Articles' };

/** Designation renames applied by renameDesignations() (old name -> new name). */
var DESIGNATION_RENAMES = { 'Senior': 'Senior Associate', 'Semi-Senior': 'Executive', 'Semi Senior': 'Executive' };

/** Service lines: code used inside the Project ID -> display name */
var SERVICES = {
  DT: 'Direct Tax (ITR / Assessment)',
  GST: 'GST',
  SA: 'Statutory Audit',
  CA: 'Concurrent Audit',
  ROC: 'ROC / MCA Compliance',
  PAY: 'Payroll Processing',
  OTH: 'Others'
};

var PROJECT_STATUSES = ['Open', 'WIP', 'Under Review', 'Closed'];
var OPE_CATEGORIES = ['Travel', 'Conveyance', 'Printing & Stationery', 'Govt / Filing Fees', 'Courier', 'Food (outstation)', 'Other'];
var LEAVE_TYPES = ['CL', 'SL', 'PL', 'Exam/Study Leave', 'LOP'];

/**
 * Table schema. First column of each table is the primary key.
 * Every sheet is formatted as plain text so dates/IDs are never auto-converted;
 * numeric columns are parsed on read (see NUMERIC).
 * Schema changes must be ADDITIVE: only append new columns at the END of a table, never
 * rename, reorder or remove columns, so existing data keeps lining up. Missing trailing
 * columns are added automatically on first use (see Db.gs ensureHeader_).
 */
var SCHEMA = {
  Users: ['UserID', 'Name', 'Email', 'Designation', 'Role', 'ReportsTo', 'Salt', 'PwdHash', 'MustReset', 'Active', 'FailedCount', 'LockedUntil', 'LastLogin', 'CreatedAt', 'FillsTimesheet'],
  RateCard: ['Designation', 'HourlyRate', 'SortOrder', 'DailyRate'],
  Clients: ['ClientCode', 'Name', 'PAN', 'GSTIN', 'CIN', 'ContactPerson', 'Email', 'Phone', 'Address', 'Partner', 'Status', 'CreatedAt'],
  Projects: ['ProjectID', 'ClientCode', 'Service', 'FY', 'Description', 'DeskFileRef', 'Partner', 'Manager', 'AssignedStaff', 'StartDate', 'Deadline', 'BudgetHours', 'Fee', 'Status', 'CreatedAt'],
  NCCodes: ['Code', 'Name', 'Active'],
  Timesheets: ['EntryID', 'UserID', 'Date', 'ProjectID', 'Type', 'Hours', 'Task', 'Status', 'ApprovedBy', 'ApprovedAt', 'Comment', 'CreatedAt', 'UpdatedAt'],
  OPE: ['ClaimID', 'UserID', 'Date', 'ProjectID', 'Category', 'Amount', 'Description', 'Recoverable', 'ReceiptURL', 'Status', 'ApprovedBy', 'ApprovedAt', 'ReimbursedOn', 'ReimbRef', 'Comment', 'CreatedAt'],
  Leaves: ['LeaveID', 'UserID', 'Type', 'FromDate', 'ToDate', 'Days', 'Reason', 'Status', 'ApprovedBy', 'Comment', 'CreatedAt'],
  Holidays: ['Date', 'Name'],
  Compliance: ['DueID', 'Title', 'Category', 'DueDate', 'ProjectID', 'Notes'],
  AuditLog: ['Timestamp', 'UserID', 'Action', 'Table', 'RecordID', 'Field', 'OldValue', 'NewValue'],
  Settings: ['Key', 'Value', 'Description']
};

/** Columns parsed as numbers when read */
var NUMERIC = {
  RateCard: ['HourlyRate', 'SortOrder', 'DailyRate'],
  Projects: ['BudgetHours', 'Fee'],
  Timesheets: ['Hours'],
  OPE: ['Amount'],
  Leaves: ['Days'],
  Users: ['FailedCount']
};

/** Default settings written by setup(); editable later in Admin > Settings */
var DEFAULT_SETTINGS = [
  ['FIRM_NAME', 'Demo CA Firm', 'Shown in the header, emails and reports'],
  ['BACKDATE_DAYS', '7', 'How many days back staff may enter or edit time'],
  ['MAX_HOURS_DAY', '16', 'Hard limit of hours per person per day'],
  ['WARN_HOURS_DAY', '10', 'Warning shown above this many hours per day'],
  ['ALERT_AMBER_PCT', '80', 'Budget consumed % that triggers an amber alert'],
  ['ALERT_RED_PCT', '100', 'Budget consumed % that triggers a red alert'],
  ['DEADLINE_ALERT_DAYS', '7', 'Partners are alerted when a deadline is this many days away'],
  ['REMINDER_DAYS', '1,2,3,4,5', 'Days on which the 7 PM reminder runs (1=Mon ... 6=Sat, 7=Sun)'],
  ['EMAIL_MODE', 'AUTO', 'AUTO = individual emails if quota allows, else digests; INDIVIDUAL; DIGEST; OFF'],
  ['SESSION_HOURS', '6', 'Login session length in hours (max 6)'],
  ['MAX_RECEIPT_MB', '5', 'Maximum size of an OPE bill / receipt upload'],
  ['ROOT_FOLDER_ID', '', 'Drive folder that holds OPE receipts and exports (set by setup)'],
  ['APP_URL', '', 'Web app link used in emails (auto-filled on first use)'],
  ['STD_HOURS_DAY', '8', 'Standard working hours in a day. Cost per hour = daily rate ÷ this number'],
  ['MARGIN_ALERT_PCT', '20', 'Projects whose margin falls below this % of fee are flagged for fee renegotiation'],
  ['DEFAULT_PASSWORD', 'Welcome@123', 'First-login password for new users (they must change it at first sign-in). Password resets stay random.'],
  ['SENIOR_DESIGNATIONS', 'Partner,Director,Senior Manager', 'Designations (comma-separated) that may add clients and set project fees, in addition to admins']
];
