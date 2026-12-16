/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState } from 'react';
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
  UserRole,
} from './types';
import { AppDatabase } from './lib/storage';
import { Navbar } from './components/Navbar';
import { Sidebar, ActiveTab } from './components/Sidebar';
import { Dashboard } from './components/dashboard/Dashboard';
import { CustomerView } from './components/customers/CustomerView';
import { EnquiryPipeline } from './components/enquiries/EnquiryPipeline';
import { QuotationView } from './components/quotations/QuotationView';
import { BookingView } from './components/bookings/BookingView';
import { InvoiceView } from './components/invoices/InvoiceView';
import { VendorView } from './components/vendors/VendorView';
import { VendorBillInbox } from './components/bills/VendorBillInbox';
import { PaymentQueue } from './components/bills/PaymentQueue';
import { AccountingView } from './components/accounting/AccountingView';
import { AuditView } from './components/audit/AuditView';
import { CompanySettingsModal } from './components/settings/CompanySettingsModal';
import { ItineraryBuilder } from './components/itineraries/ItineraryBuilder';
import { TourCalendar } from './components/calendar/TourCalendar';
import { PictorialItinerary } from './components/itineraries/PictorialItinerary';
import { CustomerFeedbackView, CustomerFeedback } from './components/feedback/CustomerFeedbackView';
import { EmployeeKRAView } from './components/kra/EmployeeKRAView';

export default function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>('dashboard');
  const [currentUser, setCurrentUser] = useState<UserProfile>(AppDatabase.getCurrentUser());
  const [settings, setSettings] = useState<CompanySettings>(AppDatabase.getSettings());
  const [customers, setCustomers] = useState<Customer[]>(AppDatabase.getCustomers());
  const [vendors, setVendors] = useState<Vendor[]>(AppDatabase.getVendors());
  const [enquiries, setEnquiries] = useState<Enquiry[]>(AppDatabase.getEnquiries());
  const [quotations, setQuotations] = useState<Quotation[]>(AppDatabase.getQuotations());
  const [bookings, setBookings] = useState<Booking[]>(AppDatabase.getBookings());
  const [invoices, setInvoices] = useState<Invoice[]>(AppDatabase.getInvoices());
  const [receipts, setReceipts] = useState<Receipt[]>(AppDatabase.getReceipts());
  const [vendorBills, setVendorBills] = useState<VendorBill[]>(AppDatabase.getVendorBills());
  const [vendorPayments, setVendorPayments] = useState<VendorPayment[]>(AppDatabase.getVendorPayments());
  const [accounts, setAccounts] = useState<Account[]>(AppDatabase.getAccounts());
  const [journalEntries, setJournalEntries] = useState<JournalEntry[]>(AppDatabase.getJournalEntries());
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>(AppDatabase.getAuditLogs());
  const [feedbacks, setFeedbacks] = useState<CustomerFeedback[]>([
    {
      id: 'fb-1',
      bookingId: 'bk-1',
      customerId: 'cust-1',
      rating: 5,
      npsScore: 10,
      comments: 'Phenomenal attention to detail on the European rail passes and hotel upgrades.',
      date: '2026-03-09',
    },
  ]);

  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);

  const handleRoleChange = (role: UserRole) => {
    const updated = { ...currentUser, role };
    setCurrentUser(updated);
    AppDatabase.setCurrentUser(updated);
  };

  const handleSaveSettings = (newSettings: CompanySettings) => {
    setSettings(newSettings);
    AppDatabase.saveSettings(newSettings);
  };

  const handleSaveCustomer = (customer: Customer) => {
    const updated = [customer, ...customers];
    setCustomers(updated);
    AppDatabase.saveCustomers(updated);
    AppDatabase.logAction(currentUser.name, currentUser.role, 'Create Customer', 'Customer', customer.id, `Created customer ${customer.name}`);
    setAuditLogs(AppDatabase.getAuditLogs());
  };

  const handleSaveVendor = (vendor: Vendor) => {
    const updated = [vendor, ...vendors];
    setVendors(updated);
    AppDatabase.saveVendors(updated);
    AppDatabase.logAction(currentUser.name, currentUser.role, 'Create Vendor', 'Vendor', vendor.id, `Created vendor ${vendor.name}`);
    setAuditLogs(AppDatabase.getAuditLogs());
  };

  const handleSaveEnquiry = (enquiry: Enquiry) => {
    const exists = enquiries.some((e) => e.id === enquiry.id);
    const updated = exists ? enquiries.map((e) => (e.id === enquiry.id ? enquiry : e)) : [enquiry, ...enquiries];
    setEnquiries(updated);
    AppDatabase.saveEnquiries(updated);
    AppDatabase.logAction(currentUser.name, currentUser.role, exists ? 'Update Enquiry' : 'Create Enquiry', 'Enquiry', enquiry.id, `Enquiry ${enquiry.enquiryNumber} updated to stage ${enquiry.stage}`);
    setAuditLogs(AppDatabase.getAuditLogs());
  };

  const handleConvertToBooking = (enquiry: Enquiry) => {
    const updatedEnq = { ...enquiry, stage: 'Confirmed' as const };
    handleSaveEnquiry(updatedEnq);

    const newBooking: Booking = {
      id: `bk-${Date.now()}`,
      bookingReference: `BK-2026-${Math.floor(100 + Math.random() * 900)}`,
      enquiryId: enquiry.id,
      customerId: enquiry.customerId,
      destination: enquiry.destination,
      startDate: enquiry.travelStartDate,
      endDate: enquiry.travelEndDate,
      travellerCount: enquiry.travellerCount,
      services: [
        {
          id: `bs-${Date.now()}`,
          serviceType: enquiry.serviceType,
          vendorId: vendors[0]?.id || 'vend-1',
          description: `${enquiry.serviceType} package to ${enquiry.destination}`,
          serviceDate: enquiry.travelStartDate,
          estimatedCost: enquiry.budget * 0.7,
          actualCost: enquiry.budget * 0.7,
          quotedRevenue: enquiry.budget,
          confirmedRevenue: enquiry.budget,
        },
      ],
      customerConfirmationStatus: 'Confirmed',
      supplierConfirmationStatus: 'Confirmed',
      invoiceStatus: 'Not Invoiced',
      assignedExecutive: enquiry.assignedExecutive,
      createdAt: new Date().toISOString().split('T')[0],
    };

    const newBookings = [newBooking, ...bookings];
    setBookings(newBookings);
    AppDatabase.saveBookings(newBookings);
    AppDatabase.logAction(currentUser.name, currentUser.role, 'Convert Enquiry to Booking', 'Booking', newBooking.id, `Converted enquiry ${enquiry.enquiryNumber} to booking ${newBooking.bookingReference}`);
    setAuditLogs(AppDatabase.getAuditLogs());
    setActiveTab('bookings');
  };

  const handleSaveQuotation = (quotation: Quotation) => {
    const updated = [quotation, ...quotations];
    setQuotations(updated);
    AppDatabase.saveQuotations(updated);
    AppDatabase.logAction(currentUser.name, currentUser.role, 'Create Quotation', 'Quotation', quotation.id, `Created quotation ${quotation.quotationNumber}`);
    setAuditLogs(AppDatabase.getAuditLogs());
  };

  const handleSaveInvoice = (invoice: Invoice) => {
    const updated = [invoice, ...invoices];
    setInvoices(updated);
    AppDatabase.saveInvoices(updated);
    AppDatabase.logAction(currentUser.name, currentUser.role, 'Issue Invoice', 'Invoice', invoice.id, `Issued invoice ${invoice.invoiceNumber}`);
    setAuditLogs(AppDatabase.getAuditLogs());
  };

  const handleSaveReceipt = (receipt: Receipt) => {
    const updated = [receipt, ...receipts];
    setReceipts(updated);
    AppDatabase.saveReceipts(updated);
    AppDatabase.logAction(currentUser.name, currentUser.role, 'Record Receipt', 'Receipt', receipt.id, `Recorded receipt ${receipt.receiptNumber} for ₹${receipt.amount}`);
    setAuditLogs(AppDatabase.getAuditLogs());
  };

  const handleSaveBill = (bill: VendorBill) => {
    const exists = vendorBills.some((b) => b.id === bill.id);
    const updated = exists ? vendorBills.map((b) => (b.id === bill.id ? bill : b)) : [bill, ...vendorBills];
    setVendorBills(updated);
    AppDatabase.saveVendorBills(updated);
    AppDatabase.logAction(currentUser.name, currentUser.role, exists ? 'Update Vendor Bill' : 'Submit Vendor Bill', 'VendorBill', bill.id, `Bill ${bill.systemBillId} status: ${bill.status}`);
    setAuditLogs(AppDatabase.getAuditLogs());
  };

  const handleSavePayment = (payment: VendorPayment, updatedBill: VendorBill) => {
    const newPayments = [payment, ...vendorPayments];
    setVendorPayments(newPayments);
    AppDatabase.saveVendorPayments(newPayments);
    handleSaveBill(updatedBill);
    AppDatabase.logAction(currentUser.name, currentUser.role, 'Record Vendor Payment', 'VendorPayment', payment.id, `Disbursed ₹${payment.amount} against bill ${updatedBill.systemBillId}`);
    setAuditLogs(AppDatabase.getAuditLogs());
  };

  const handleSaveFeedback = (feedback: CustomerFeedback) => {
    const updated = [feedback, ...feedbacks];
    setFeedbacks(updated);
    AppDatabase.logAction(currentUser.name, currentUser.role, 'Record Feedback', 'CustomerFeedback', feedback.id, `Recorded CSAT rating ${feedback.rating}/5 for booking ${feedback.bookingId}`);
    setAuditLogs(AppDatabase.getAuditLogs());
  };

  const pendingBillsCount = vendorBills.filter((b) => b.status === 'Submitted' || b.status === 'Under Finance Review').length;
  const pendingPaymentCount = vendorBills.filter((b) => b.status === 'Approved' || b.status === 'Part Paid').length;

  return (
    <div className="min-h-screen bg-slate-100 flex flex-col font-sans text-slate-900">
      <Navbar
        currentUser={currentUser}
        onRoleChange={handleRoleChange}
        settings={settings}
        onOpenSettings={() => setIsSettingsOpen(true)}
        onToggleSidebar={() => setIsSidebarOpen(!isSidebarOpen)}
      />

      <div className="flex flex-1">
        <Sidebar
          activeTab={activeTab}
          onTabChange={setActiveTab}
          pendingBillsCount={pendingBillsCount}
          pendingPaymentCount={pendingPaymentCount}
          isOpen={isSidebarOpen}
          onClose={() => setIsSidebarOpen(false)}
        />

        <main className="flex-1 p-8 overflow-y-auto max-w-7xl mx-auto w-full">
          {activeTab === 'dashboard' && (
            <Dashboard
              enquiries={enquiries}
              bookings={bookings}
              invoices={invoices}
              vendorBills={vendorBills}
              customers={customers}
              vendors={vendors}
              onNavigate={setActiveTab}
            />
          )}
          {activeTab === 'customers' && (
            <CustomerView
              customers={customers}
              onSaveCustomer={handleSaveCustomer}
              enquiries={enquiries}
              quotations={quotations}
              bookings={bookings}
              invoices={invoices}
              receipts={receipts}
            />
          )}
          {activeTab === 'enquiries' && (
            <EnquiryPipeline
              enquiries={enquiries}
              customers={customers}
              onSaveEnquiry={handleSaveEnquiry}
              onConvertToBooking={handleConvertToBooking}
            />
          )}
          {activeTab === 'calendar' && (
            <TourCalendar bookings={bookings} customers={customers} />
          )}
          {activeTab === 'itineraries' && (
            <ItineraryBuilder
              quotations={quotations}
              settings={settings}
              onUpdateItinerary={(qtId, days) => {
                const updated = quotations.map((q) =>
                  q.id === qtId ? { ...q, itinerary: days.map((d) => `Day ${d.dayNumber}: ${d.title} - ${d.activities}`).join('\n') } : q
                );
                setQuotations(updated);
                AppDatabase.saveQuotations(updated);
              }}
            />
          )}
          {activeTab === 'pictorial' && (
            <PictorialItinerary quotations={quotations} settings={settings} />
          )}
          {activeTab === 'quotations' && (
            <QuotationView
              quotations={quotations}
              customers={customers}
              enquiries={enquiries}
              settings={settings}
              onSaveQuotation={handleSaveQuotation}
            />
          )}
          {activeTab === 'bookings' && (
            <BookingView
              bookings={bookings}
              customers={customers}
              vendors={vendors}
              quotations={quotations}
              enquiries={enquiries}
              vendorBills={vendorBills}
              invoices={invoices}
              onSaveBooking={(b) => {
                const updated = bookings.map((item) => (item.id === b.id ? b : item));
                setBookings(updated);
                AppDatabase.saveBookings(updated);
              }}
            />
          )}
          {activeTab === 'invoices' && (
            <InvoiceView
              invoices={invoices}
              receipts={receipts}
              customers={customers}
              settings={settings}
              onSaveReceipt={handleSaveReceipt}
            />
          )}
          {activeTab === 'vendors' && (
            <VendorView
              vendors={vendors}
              vendorBills={vendorBills}
              onSaveVendor={handleSaveVendor}
            />
          )}
          {activeTab === 'bills' && (
            <VendorBillInbox
              vendorBills={vendorBills}
              vendors={vendors}
              bookings={bookings}
              currentUser={currentUser}
              onSaveBill={handleSaveBill}
            />
          )}
          {activeTab === 'payments' && (
            <PaymentQueue
              vendorBills={vendorBills}
              vendorPayments={vendorPayments}
              vendors={vendors}
              currentUser={currentUser}
              settings={settings}
              onSavePayment={handleSavePayment}
            />
          )}
          {activeTab === 'feedback' && (
            <CustomerFeedbackView
              feedbacks={feedbacks}
              bookings={bookings}
              customers={customers}
              onSaveFeedback={handleSaveFeedback}
            />
          )}
          {activeTab === 'kra' && (
            <EmployeeKRAView enquiries={enquiries} bookings={bookings} />
          )}
          {activeTab === 'accounting' && (
            <AccountingView
              accounts={accounts}
              journalEntries={journalEntries}
            />
          )}
          {activeTab === 'audit' && (
            <AuditView auditLogs={auditLogs} />
          )}
        </main>
      </div>

      <CompanySettingsModal
        settings={settings}
        isOpen={isSettingsOpen}
        onClose={() => setIsSettingsOpen(false)}
        onSave={handleSaveSettings}
      />
    </div>
  );
}
