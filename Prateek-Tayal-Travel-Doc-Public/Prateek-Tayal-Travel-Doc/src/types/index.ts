export type UserRole = 'Executive' | 'Manager' | 'Finance Reviewer' | 'Payment Operator' | 'Admin';

export interface UserProfile {
  uid: string;
  name: string;
  email: string;
  role: UserRole;
  executiveId?: string;
}

export interface CompanySettings {
  companyName: string;
  tagline: string;
  address: string;
  state: string;
  gstin: string;
  email: string;
  phone: string;
  website: string;
  currencySymbol: string;
  currencyCode: string;
  bookingPrefix: string;
  invoicePrefix: string;
  quotePrefix: string;
  billPrefix: string;
  receiptPrefix: string;
  bankName: string;
  bankAccountNo: string;
  bankIfsc: string;
  bankBranch: string;
}

export interface Customer {
  id: string;
  type: 'Individual' | 'Company';
  name: string;
  contactPerson?: string;
  mobile: string;
  email: string;
  billingAddress: string;
  state: string;
  gstin?: string;
  createdAt: string;
}

export interface Vendor {
  id: string;
  type: 'Airline' | 'Hotel' | 'DMC' | 'Transporter' | 'Consolidator' | 'Other';
  name: string;
  contactPerson: string;
  mobile: string;
  email: string;
  address: string;
  state: string;
  gstin?: string;
  paymentTerms: string;
  bankDetails: {
    bankName: string;
    accountNumber: string;
    ifsc: string;
    beneficiaryName: string;
  };
  createdAt: string;
}

export type ServiceType = 'Flight' | 'Hotel' | 'Holiday Package' | 'Visa' | 'Transfer' | 'Insurance' | 'Other';
export type EnquiryStage = 'New' | 'In Progress' | 'Quoted' | 'Confirmed' | 'Lost' | 'Cancelled';

export interface Enquiry {
  id: string;
  enquiryNumber: string;
  customerId: string;
  serviceType: ServiceType;
  destination: string;
  travelStartDate: string;
  travelEndDate: string;
  travellerCount: number;
  budget: number;
  source: string;
  assignedExecutive: string;
  stage: EnquiryStage;
  nextFollowUpDate: string;
  notes: string;
  createdAt: string;
}

export interface QuotationItem {
  id: string;
  serviceType: ServiceType;
  description: string;
  quantity: number;
  unitRate: number;
  taxRate: number; // percentage eg 5 or 18
  amount: number;
}

export interface Quotation {
  id: string;
  quotationNumber: string;
  enquiryId: string;
  version: number;
  validUntil: string;
  itinerary: string;
  inclusions: string[];
  exclusions: string[];
  paymentTerms: string;
  cancellationTerms: string;
  items: QuotationItem[];
  subtotal: number;
  taxTotal: number;
  discount: number;
  grandTotal: number;
  status: 'Draft' | 'Sent' | 'Accepted' | 'Rejected' | 'Revised';
  createdAt: string;
}

export interface BookingService {
  id: string;
  serviceType: ServiceType;
  vendorId: string;
  description: string;
  serviceDate: string;
  estimatedCost: number;
  actualCost: number;
  quotedRevenue: number;
  confirmedRevenue: number;
}

export interface Booking {
  id: string;
  bookingReference: string;
  enquiryId?: string;
  quotationId?: string;
  customerId: string;
  destination: string;
  startDate: string;
  endDate: string;
  travellerCount: number;
  services: BookingService[];
  customerConfirmationStatus: 'Pending' | 'Confirmed' | 'Cancelled';
  supplierConfirmationStatus: 'Pending' | 'Confirmed' | 'Partially Confirmed';
  invoiceStatus: 'Not Invoiced' | 'Partially Invoiced' | 'Invoiced';
  assignedExecutive: string;
  createdAt: string;
}

export interface InvoiceItem {
  id: string;
  description: string;
  hsnSac?: string;
  quantity: number;
  unitRate: number;
  taxRate: number;
  amount: number;
}

export interface Invoice {
  id: string;
  invoiceNumber: string;
  bookingId: string;
  customerId: string;
  invoiceDate: string;
  dueDate: string;
  items: InvoiceItem[];
  subtotal: number;
  taxTotal: number;
  discount: number;
  advancesApplied: number;
  grandTotal: number;
  balanceDue: number;
  status: 'Draft' | 'Issued' | 'Part Paid' | 'Paid' | 'Cancelled' | 'Credit Note Issued';
  createdAt: string;
}

export interface ReceiptAllocation {
  invoiceId: string;
  allocatedAmount: number;
}

export interface Receipt {
  id: string;
  receiptNumber: string;
  customerId: string;
  receiptDate: string;
  amount: number;
  paymentMode: 'Bank Transfer' | 'UPI' | 'Credit Card' | 'Cheque' | 'Cash';
  bankAccount: string;
  transactionReference: string;
  allocations: ReceiptAllocation[];
  unappliedAmount: number;
  notes: string;
  createdAt: string;
}

export type VendorBillStatus = 'Draft' | 'Submitted' | 'Under Finance Review' | 'Approved' | 'Rejected' | 'Returned for Correction' | 'Scheduled for Payment' | 'Part Paid' | 'Paid';

export interface VendorBillItem {
  id: string;
  description: string;
  hsnSac?: string;
  taxableValue: number;
  taxRate: number;
  taxAmount: number;
  total: number;
  bookingId?: string;
}

export interface VendorBill {
  id: string;
  billNumber: string; // vendor's invoice number
  systemBillId: string;
  vendorId: string;
  billDate: string;
  dueDate: string;
  serviceStartDate: string;
  serviceEndDate: string;
  items: VendorBillItem[];
  subtotal: number;
  taxTotal: number;
  grandTotal: number;
  paidAmount: number;
  balanceAmount: number;
  status: VendorBillStatus;
  attachmentUrl?: string;
  attachmentName?: string;
  isOverhead: boolean;
  duplicateFlag: boolean;
  submittedBy: string;
  financeReviewer?: string;
  reviewComments?: string;
  returnReason?: string;
  holdPayment: boolean;
  holdReason?: string;
  createdAt: string;
  history: {
    timestamp: string;
    user: string;
    action: string;
    comment?: string;
  }[];
}

export interface PaymentAllocation {
  vendorBillId: string;
  allocatedAmount: number;
}

export interface VendorPayment {
  id: string;
  paymentNumber: string;
  vendorId: string;
  paymentDate: string;
  amount: number;
  paymentMode: 'Bank Transfer' | 'UPI' | 'Cheque' | 'Cash' | 'RTGS/NEFT';
  bankAccount: string;
  transactionReference: string; // UTR
  allocations: PaymentAllocation[];
  proofUrl?: string;
  createdAt: string;
  createdBy: string;
}

export interface Account {
  id: string;
  code: string;
  name: string;
  type: 'Asset' | 'Liability' | 'Equity' | 'Revenue' | 'Direct Expense' | 'Indirect Expense';
  balance: number;
}

export interface JournalEntryLine {
  accountId: string;
  debit: number;
  credit: number;
}

export interface JournalEntry {
  id: string;
  entryNumber: string;
  date: string;
  referenceType: 'Invoice' | 'Receipt' | 'Vendor Bill' | 'Payment' | 'Credit Note' | 'Manual Journal' | 'Reversal';
  referenceId: string;
  description: string;
  lines: JournalEntryLine[];
  createdAt: string;
}

export interface AuditLog {
  id: string;
  timestamp: string;
  user: string;
  role: UserRole;
  action: string;
  entityType: string;
  entityId: string;
  details: string;
}
