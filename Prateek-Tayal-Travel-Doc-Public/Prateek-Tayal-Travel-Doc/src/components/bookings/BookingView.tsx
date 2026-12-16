import React, { useState } from 'react';
import { Booking, Customer, Quotation, Enquiry, Vendor, VendorBill, Invoice } from '../../types';
import { Briefcase, CheckCircle, Truck, FileText, Receipt, Users, Plus, Calendar } from 'lucide-react';

interface BookingViewProps {
  bookings: Booking[];
  customers: Customer[];
  vendors: Vendor[];
  quotations: Quotation[];
  enquiries: Enquiry[];
  vendorBills: VendorBill[];
  invoices: Invoice[];
  onSaveBooking: (booking: Booking) => void;
}

export const BookingView: React.FC<BookingViewProps> = ({
  bookings,
  customers,
  vendors,
  quotations,
  enquiries,
  vendorBills,
  invoices,
  onSaveBooking,
}) => {
  const [selectedBooking, setSelectedBooking] = useState<Booking>(bookings[0] || null);
  const [activeTab, setActiveTab] = useState<'overview' | 'services' | 'invoices' | 'bills' | 'history'>('overview');

  if (!selectedBooking) {
    return <div className="p-6 text-slate-500">No bookings available. Convert an enquiry to create a booking.</div>;
  }

  const customer = customers.find((c) => c.id === selectedBooking.customerId);
  const bookingInvoices = invoices.filter((inv) => inv.bookingId === selectedBooking.id);
  const bookingBills = vendorBills.filter((b) => b.items.some((item) => item.bookingId === selectedBooking.id));

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-slate-900 tracking-tight">Booking Management & 360° View</h2>
          <p className="text-sm text-slate-600">Multi-service supplier allocation, confirmation status, and profitability margins.</p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        {/* Bookings List Sidebar */}
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-4 space-y-3">
          <h3 className="font-bold text-xs text-slate-500 uppercase tracking-wider mb-2">All Bookings</h3>
          <div className="space-y-2 max-h-[600px] overflow-y-auto pr-1">
            {bookings.map((bk) => {
              const cust = customers.find((c) => c.id === bk.customerId);
              const isSelected = bk.id === selectedBooking.id;
              return (
                <div
                  key={bk.id}
                  onClick={() => setSelectedBooking(bk)}
                  className={`p-3 rounded-lg border cursor-pointer transition ${
                    isSelected ? 'bg-indigo-50 border-indigo-300 shadow-sm' : 'bg-white border-slate-100 hover:bg-slate-550'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-xs text-slate-900">{bk.bookingReference}</span>
                    <span className="text-[10px] bg-emerald-100 text-emerald-800 px-2 py-0.5 rounded font-bold">
                      {bk.customerConfirmationStatus}
                    </span>
                  </div>
                  <p className="text-xs font-medium text-slate-800 mt-1">{cust?.name}</p>
                  <p className="text-[11px] text-slate-500">{bk.destination} ({bk.startDate})</p>
                </div>
              );
            })}
          </div>
        </div>

        {/* Selected Booking Detail Area */}
        <div className="lg:col-span-3 bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-6">
          <div className="flex items-start justify-between border-b border-slate-200 pb-4">
            <div>
              <div className="flex items-center space-x-3">
                <h3 className="text-lg font-bold text-slate-900">{selectedBooking.bookingReference}</h3>
                <span className="bg-indigo-100 text-indigo-800 text-xs font-semibold px-2.5 py-0.5 rounded-full">
                  {selectedBooking.destination}
                </span>
              </div>
              <p className="text-xs text-slate-600 mt-1">
                Customer: <span className="font-semibold">{customer?.name}</span> | Traveller Count: {selectedBooking.travellerCount} Pax
              </p>
              <p className="text-xs text-slate-500 mt-0.5">Travel Dates: {selectedBooking.startDate} to {selectedBooking.endDate}</p>
            </div>

            <div className="flex space-x-2">
              <span className="bg-emerald-50 text-emerald-700 text-xs font-semibold px-3 py-1 rounded-lg border border-emerald-200">
                Supplier: {selectedBooking.supplierConfirmationStatus}
              </span>
            </div>
          </div>

          {/* Subtabs */}
          <div className="flex space-x-2 border-b border-slate-200 pb-3">
            {[
              { id: 'overview', label: 'Overview & Margin', icon: Briefcase },
              { id: 'services', label: `Services & Suppliers (${selectedBooking.services.length})`, icon: Truck },
              { id: 'invoices', label: `Customer Invoices (${bookingInvoices.length})`, icon: Receipt },
              { id: 'bills', label: `Vendor Bills (${bookingBills.length})`, icon: FileText },
            ].map((tab) => {
              const Icon = tab.icon;
              const isActive = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id as any)}
                  className={`flex items-center space-x-2 px-3 py-2 rounded-lg text-xs font-semibold transition ${
                    isActive ? 'bg-indigo-600 text-white shadow' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  <span>{tab.label}</span>
                </button>
              );
            })}
          </div>

          {/* Tab Content */}
          {activeTab === 'overview' && (
            <div className="space-y-6">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                {(() => {
                  const estRev = selectedBooking.services.reduce((s, x) => s + x.confirmedRevenue, 0);
                  const estCost = selectedBooking.services.reduce((s, x) => s + x.estimatedCost, 0);
                  const actCost = selectedBooking.services.reduce((s, x) => s + x.actualCost, 0);
                  const margin = estRev - actCost;
                  const marginPct = estRev > 0 ? ((margin / estRev) * 100).toFixed(1) : '0';
                  return (
                    <>
                      <div className="bg-slate-50 p-4 rounded-xl border">
                        <p className="text-xs text-slate-500">Confirmed Revenue</p>
                        <p className="text-xl font-bold text-slate-900 mt-1">₹{estRev.toLocaleString('en-IN')}</p>
                      </div>
                      <div className="bg-slate-50 p-4 rounded-xl border">
                        <p className="text-xs text-slate-500">Actual Supplier Cost</p>
                        <p className="text-xl font-bold text-rose-600 mt-1">₹{actCost.toLocaleString('en-IN')}</p>
                      </div>
                      <div className="bg-slate-50 p-4 rounded-xl border">
                        <p className="text-xs text-slate-500">Estimated Profit Margin</p>
                        <p className="text-xl font-bold text-emerald-600 mt-1">₹{margin.toLocaleString('en-IN')} ({marginPct}%)</p>
                      </div>
                    </>
                  );
                })()}
              </div>

              <div className="bg-indigo-50/50 p-4 rounded-xl border border-indigo-100 text-xs text-indigo-900 space-y-2">
                <h4 className="font-bold">Workflow Status Checklist</h4>
                <div className="grid grid-cols-2 gap-2">
                  <div className="flex items-center space-x-2">
                    <CheckCircle className="w-4 h-4 text-emerald-600" />
                    <span>Customer Confirmation: <strong>{selectedBooking.customerConfirmationStatus}</strong></span>
                  </div>
                  <div className="flex items-center space-x-2">
                    <CheckCircle className="w-4 h-4 text-emerald-600" />
                    <span>Supplier Confirmation: <strong>{selectedBooking.supplierConfirmationStatus}</strong></span>
                  </div>
                </div>
              </div>
            </div>
          )}

          {activeTab === 'services' && (
            <div className="space-y-4">
              <h4 className="font-bold text-sm text-slate-900">Linked Services & Suppliers</h4>
              <div className="space-y-3">
                {selectedBooking.services.map((srv) => {
                  const vend = vendors.find((v) => v.id === srv.vendorId);
                  return (
                    <div key={srv.id} className="p-4 bg-slate-50 rounded-xl border flex items-center justify-between text-xs">
                      <div>
                        <div className="flex items-center space-x-2">
                          <span className="font-bold text-slate-900">{srv.serviceType}</span>
                          <span className="bg-slate-200 text-slate-700 px-2 py-0.5 rounded">{vend?.name || 'Supplier'}</span>
                        </div>
                        <p className="text-slate-600 mt-1">{srv.description}</p>
                        <p className="text-slate-400 mt-0.5">Service Date: {srv.serviceDate}</p>
                      </div>
                      <div className="text-right">
                        <p className="text-slate-500">Revenue: ₹{srv.confirmedRevenue.toLocaleString('en-IN')}</p>
                        <p className="text-rose-600 font-bold">Cost: ₹{srv.actualCost.toLocaleString('en-IN')}</p>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {activeTab === 'invoices' && (
            <div className="space-y-4">
              <h4 className="font-bold text-sm text-slate-900">Customer Invoices Linked</h4>
              {bookingInvoices.map((inv) => (
                <div key={inv.id} className="p-4 bg-slate-50 rounded-xl border flex items-center justify-between text-xs">
                  <div>
                    <span className="font-bold text-slate-900">{inv.invoiceNumber}</span>
                    <p className="text-slate-500 mt-1">Date: {inv.invoiceDate} | Due: {inv.dueDate}</p>
                  </div>
                  <div className="text-right">
                    <p className="font-bold text-slate-900">₹{inv.grandTotal.toLocaleString('en-IN')}</p>
                    <p className="text-rose-600 font-semibold">Balance Due: ₹{inv.balanceDue.toLocaleString('en-IN')}</p>
                  </div>
                </div>
              ))}
            </div>
          )}

          {activeTab === 'bills' && (
            <div className="space-y-4">
              <h4 className="font-bold text-sm text-slate-900">Vendor Bills Linked</h4>
              {bookingBills.map((b) => (
                <div key={b.id} className="p-4 bg-slate-50 rounded-xl border flex items-center justify-between text-xs">
                  <div>
                    <span className="font-bold text-slate-900">{b.systemBillId} (Vendor Inv: {b.billNumber})</span>
                    <p className="text-slate-500 mt-1">Due: {b.dueDate}</p>
                  </div>
                  <div className="text-right">
                    <p className="font-bold text-slate-900">₹{b.grandTotal.toLocaleString('en-IN')}</p>
                    <span className="bg-blue-100 text-blue-800 px-2 py-0.5 rounded font-bold">{b.status}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
