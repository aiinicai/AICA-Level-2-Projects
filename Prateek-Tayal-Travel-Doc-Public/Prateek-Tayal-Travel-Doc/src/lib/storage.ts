import {
  CompanySettings,
  Customer,
  Vendor,
  Enquiry,
  Quotation,
  Booking,
  Invoice,
  Receipt,
  VendorBill,
  VendorPayment,
  Account,
  JournalEntry,
  AuditLog,
  UserProfile,
} from '../types';
import {
  initialCompanySettings,
  initialCustomers,
  initialVendors,
  initialEnquiries,
  initialQuotations,
  initialBookings,
  initialInvoices,
  initialReceipts,
  initialVendorBills,
  initialVendorPayments,
  initialAccounts,
  initialJournalEntries,
  initialAuditLogs,
} from '../data/initialData';

const STORAGE_KEYS = {
  SETTINGS: 'travel_doc_settings',
  CUSTOMERS: 'travel_doc_customers',
  VENDORS: 'travel_doc_vendors',
  ENQUIRIES: 'travel_doc_enquiries',
  QUOTATIONS: 'travel_doc_quotations',
  BOOKINGS: 'travel_doc_bookings',
  INVOICES: 'travel_doc_invoices',
  RECEIPTS: 'travel_doc_receipts',
  VENDOR_BILLS: 'travel_doc_vendor_bills',
  VENDOR_PAYMENTS: 'travel_doc_vendor_payments',
  ACCOUNTS: 'travel_doc_accounts',
  JOURNAL_ENTRIES: 'travel_doc_journal_entries',
  AUDIT_LOGS: 'travel_doc_audit_logs',
  CURRENT_USER: 'travel_doc_current_user',
};

export const loadStoredData = <T>(key: string, fallback: T): T => {
  try {
    const stored = localStorage.getItem(key);
    if (stored) {
      return JSON.parse(stored);
    }
  } catch (e) {
    console.error('Error loading from localStorage', e);
  }
  return fallback;
};

export const saveStoredData = <T>(key: string, data: T): void => {
  try {
    localStorage.setItem(key, JSON.stringify(data));
  } catch (e) {
    console.error('Error saving to localStorage', e);
  }
};

export const defaultCurrentUser: UserProfile = {
  uid: 'user-admin-01',
  name: 'Demo Executive / Admin',
  email: 'admin@traveldoc.example',
  role: 'Admin',
};

export class AppDatabase {
  static getSettings(): CompanySettings {
    return loadStoredData<CompanySettings>(STORAGE_KEYS.SETTINGS, initialCompanySettings);
  }
  static saveSettings(settings: CompanySettings) {
    saveStoredData(STORAGE_KEYS.SETTINGS, settings);
  }

  static getCustomers(): Customer[] {
    return loadStoredData<Customer[]>(STORAGE_KEYS.CUSTOMERS, initialCustomers);
  }
  static saveCustomers(customers: Customer[]) {
    saveStoredData(STORAGE_KEYS.CUSTOMERS, customers);
  }

  static getVendors(): Vendor[] {
    return loadStoredData<Vendor[]>(STORAGE_KEYS.VENDORS, initialVendors);
  }
  static saveVendors(vendors: Vendor[]) {
    saveStoredData(STORAGE_KEYS.VENDORS, vendors);
  }

  static getEnquiries(): Enquiry[] {
    return loadStoredData<Enquiry[]>(STORAGE_KEYS.ENQUIRIES, initialEnquiries);
  }
  static saveEnquiries(enquiries: Enquiry[]) {
    saveStoredData(STORAGE_KEYS.ENQUIRIES, enquiries);
  }

  static getQuotations(): Quotation[] {
    return loadStoredData<Quotation[]>(STORAGE_KEYS.QUOTATIONS, initialQuotations);
  }
  static saveQuotations(quotations: Quotation[]) {
    saveStoredData(STORAGE_KEYS.QUOTATIONS, quotations);
  }

  static getBookings(): Booking[] {
    return loadStoredData<Booking[]>(STORAGE_KEYS.BOOKINGS, initialBookings);
  }
  static saveBookings(bookings: Booking[]) {
    saveStoredData(STORAGE_KEYS.BOOKINGS, bookings);
  }

  static getInvoices(): Invoice[] {
    return loadStoredData<Invoice[]>(STORAGE_KEYS.INVOICES, initialInvoices);
  }
  static saveInvoices(invoices: Invoice[]) {
    saveStoredData(STORAGE_KEYS.INVOICES, invoices);
  }

  static getReceipts(): Receipt[] {
    return loadStoredData<Receipt[]>(STORAGE_KEYS.RECEIPTS, initialReceipts);
  }
  static saveReceipts(receipts: Receipt[]) {
    saveStoredData(STORAGE_KEYS.RECEIPTS, receipts);
  }

  static getVendorBills(): VendorBill[] {
    return loadStoredData<VendorBill[]>(STORAGE_KEYS.VENDOR_BILLS, initialVendorBills);
  }
  static saveVendorBills(bills: VendorBill[]) {
    saveStoredData(STORAGE_KEYS.VENDOR_BILLS, bills);
  }

  static getVendorPayments(): VendorPayment[] {
    return loadStoredData<VendorPayment[]>(STORAGE_KEYS.VENDOR_PAYMENTS, initialVendorPayments);
  }
  static saveVendorPayments(payments: VendorPayment[]) {
    saveStoredData(STORAGE_KEYS.VENDOR_PAYMENTS, payments);
  }

  static getAccounts(): Account[] {
    return loadStoredData<Account[]>(STORAGE_KEYS.ACCOUNTS, initialAccounts);
  }
  static saveAccounts(accounts: Account[]) {
    saveStoredData(STORAGE_KEYS.ACCOUNTS, accounts);
  }

  static getJournalEntries(): JournalEntry[] {
    return loadStoredData<JournalEntry[]>(STORAGE_KEYS.JOURNAL_ENTRIES, initialJournalEntries);
  }
  static saveJournalEntries(entries: JournalEntry[]) {
    saveStoredData(STORAGE_KEYS.JOURNAL_ENTRIES, entries);
  }

  static getAuditLogs(): AuditLog[] {
    return loadStoredData<AuditLog[]>(STORAGE_KEYS.AUDIT_LOGS, initialAuditLogs);
  }
  static logAction(user: string, role: string, action: string, entityType: string, entityId: string, details: string) {
    const logs = this.getAuditLogs();
    const newLog: AuditLog = {
      id: `al-${Date.now()}`,
      timestamp: new Date().toISOString().replace('T', ' ').substring(0, 19),
      user,
      role: role as any,
      action,
      entityType,
      entityId,
      details,
    };
    saveStoredData(STORAGE_KEYS.AUDIT_LOGS, [newLog, ...logs]);
  }

  static getCurrentUser(): UserProfile {
    return loadStoredData<UserProfile>(STORAGE_KEYS.CURRENT_USER, defaultCurrentUser);
  }
  static setCurrentUser(user: UserProfile) {
    saveStoredData(STORAGE_KEYS.CURRENT_USER, user);
  }
}
