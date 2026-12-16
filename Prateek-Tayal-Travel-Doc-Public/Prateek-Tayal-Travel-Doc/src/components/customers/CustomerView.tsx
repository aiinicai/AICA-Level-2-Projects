import React, { useState } from 'react';
import { Customer, Enquiry, Quotation, Booking, Invoice, Receipt } from '../../types';
import { Users, Building, Mail, Phone, MapPin, Plus, FileText, CheckCircle, Search } from 'lucide-react';

interface CustomerViewProps {
  customers: Customer[];
  onSaveCustomer: (customer: Customer) => void;
  enquiries: Enquiry[];
  quotations: Quotation[];
  bookings: Booking[];
  invoices: Invoice[];
  receipts: Receipt[];
}

export const CustomerView: React.FC<CustomerViewProps> = ({
  customers,
  onSaveCustomer,
  enquiries,
  quotations,
  bookings,
  invoices,
  receipts,
}) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedCustomer, setSelectedCustomer] = useState<Customer | null>(customers[0] || null);
  const [showModal, setShowModal] = useState(false);
  const [newCust, setNewCust] = useState<Partial<Customer>>({
    type: 'Company',
    name: '',
    contactPerson: '',
    mobile: '',
    email: '',
    billingAddress: '',
    state: 'Maharashtra',
    gstin: '',
  });

  const filteredCustomers = customers.filter(
    (c) =>
      c.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
      c.email.toLowerCase().includes(searchTerm.toLowerCase()) ||
      c.mobile.includes(searchTerm)
  );

  const handleCreate = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newCust.name || !newCust.email) return;
    const customer: Customer = {
      id: `cust-${Date.now()}`,
      type: newCust.type as any || 'Company',
      name: newCust.name || '',
      contactPerson: newCust.contactPerson || '',
      mobile: newCust.mobile || '',
      email: newCust.email || '',
      billingAddress: newCust.billingAddress || '',
      state: newCust.state || 'Maharashtra',
      gstin: newCust.gstin || '',
      createdAt: new Date().toISOString().split('T')[0],
    };
    onSaveCustomer(customer);
    setSelectedCustomer(customer);
    setShowModal(false);
    setNewCust({ type: 'Company', name: '', contactPerson: '', mobile: '', email: '', billingAddress: '', state: 'Maharashtra', gstin: '' });
  };

  // Calculate customer financials
  const custInvoices = selectedCustomer ? invoices.filter((i) => i.customerId === selectedCustomer.id) : [];
  const totalBilled = custInvoices.reduce((sum, i) => sum + i.grandTotal, 0);
  const totalOutstanding = custInvoices.reduce((sum, i) => sum + i.balanceDue, 0);
  const custEnquiries = selectedCustomer ? enquiries.filter((e) => e.customerId === selectedCustomer.id) : [];
  const custBookings = selectedCustomer ? bookings.filter((b) => b.customerId === selectedCustomer.id) : [];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-slate-900 tracking-tight">Customer Directory & 360° Ledger</h2>
          <p className="text-sm text-slate-600">Manage client profiles, enquiries, bookings, invoices, and outstanding balances.</p>
        </div>
        <button
          onClick={() => setShowModal(true)}
          className="bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold px-4 py-2.5 rounded-lg shadow transition flex items-center space-x-2"
        >
          <Plus className="w-4 h-4" />
          <span>Add New Customer</span>
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Customer List Sidebar */}
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-4 space-y-4">
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
            <input
              type="text"
              placeholder="Search customers by name, email..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="w-full pl-9 pr-4 py-2 text-xs border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>

          <div className="space-y-2 max-h-[600px] overflow-y-auto pr-1">
            {filteredCustomers.map((c) => {
              const isSelected = selectedCustomer?.id === c.id;
              const cInvs = invoices.filter((i) => i.customerId === c.id);
              const outBal = cInvs.reduce((sum, i) => sum + i.balanceDue, 0);
              return (
                <div
                  key={c.id}
                  onClick={() => setSelectedCustomer(c)}
                  className={`p-3 rounded-lg border cursor-pointer transition ${
                    isSelected
                      ? 'bg-indigo-50 border-indigo-300 shadow-sm'
                      : 'bg-white border-slate-100 hover:bg-slate-50'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-xs text-slate-900">{c.name}</span>
                    <span className="text-[10px] bg-slate-200 text-slate-700 px-2 py-0.5 rounded-full font-medium">
                      {c.type}
                    </span>
                  </div>
                  <p className="text-xs text-slate-500 mt-1">{c.contactPerson || c.email}</p>
                  <div className="flex items-center justify-between mt-2 pt-2 border-t border-slate-100 text-[11px]">
                    <span className="text-slate-600">Outstanding:</span>
                    <span className={`font-bold ${outBal > 0 ? 'text-rose-600' : 'text-emerald-600'}`}>
                      ₹{outBal.toLocaleString('en-IN')}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Customer 360 Detail View */}
        <div className="lg:col-span-2 bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-6">
          {selectedCustomer ? (
            <>
              <div className="flex items-start justify-between border-b border-slate-200 pb-4">
                <div>
                  <div className="flex items-center space-x-3">
                    <h3 className="text-lg font-bold text-slate-900">{selectedCustomer.name}</h3>
                    <span className="bg-indigo-100 text-indigo-800 text-xs font-semibold px-2.5 py-0.5 rounded-full">
                      {selectedCustomer.type}
                    </span>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2 mt-3 text-xs text-slate-600">
                    <div className="flex items-center space-x-2">
                      <Users className="w-4 h-4 text-slate-400" />
                      <span>Contact: {selectedCustomer.contactPerson || 'N/A'}</span>
                    </div>
                    <div className="flex items-center space-x-2">
                      <Phone className="w-4 h-4 text-slate-400" />
                      <span>{selectedCustomer.mobile}</span>
                    </div>
                    <div className="flex items-center space-x-2">
                      <Mail className="w-4 h-4 text-slate-400" />
                      <span>{selectedCustomer.email}</span>
                    </div>
                    <div className="flex items-center space-x-2">
                      <MapPin className="w-4 h-4 text-slate-400" />
                      <span>{selectedCustomer.billingAddress}, {selectedCustomer.state}</span>
                    </div>
                  </div>
                  {selectedCustomer.gstin && (
                    <p className="text-xs font-medium text-slate-700 mt-2">GSTIN: {selectedCustomer.gstin}</p>
                  )}
                </div>

                <div className="bg-slate-50 p-4 rounded-xl border border-slate-200 text-right">
                  <p className="text-xs text-slate-500">Total Outstanding Balance</p>
                  <p className="text-xl font-bold text-rose-600 mt-1">₹{totalOutstanding.toLocaleString('en-IN')}</p>
                  <p className="text-[10px] text-slate-400 mt-0.5">Total Billed: ₹{totalBilled.toLocaleString('en-IN')}</p>
                </div>
              </div>

              {/* Tabs for Customer Enquiries, Bookings, Invoices */}
              <div className="space-y-4">
                <h4 className="font-bold text-sm text-slate-900">Enquiries & Pipeline ({custEnquiries.length})</h4>
                {custEnquiries.length === 0 ? (
                  <p className="text-xs text-slate-500 italic">No enquiries recorded for this customer.</p>
                ) : (
                  <div className="space-y-2">
                    {custEnquiries.map((enq) => (
                      <div key={enq.id} className="flex items-center justify-between p-3 bg-slate-50 rounded-lg border text-xs">
                        <div>
                          <span className="font-semibold text-slate-900">{enq.enquiryNumber}</span> - {enq.destination} ({enq.serviceType})
                          <p className="text-slate-500 mt-0.5">Dates: {enq.travelStartDate} to {enq.travelEndDate} | Budget: ₹{enq.budget.toLocaleString('en-IN')}</p>
                        </div>
                        <span className="bg-indigo-100 text-indigo-800 px-2 py-0.5 rounded font-bold">{enq.stage}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="space-y-4 pt-4 border-t border-slate-200">
                <h4 className="font-bold text-sm text-slate-900">Invoices & Outstanding ({custInvoices.length})</h4>
                {custInvoices.length === 0 ? (
                  <p className="text-xs text-slate-500 italic">No invoices issued for this customer.</p>
                ) : (
                  <div className="space-y-2">
                    {custInvoices.map((inv) => (
                      <div key={inv.id} className="flex items-center justify-between p-3 bg-slate-50 rounded-lg border text-xs">
                        <div>
                          <span className="font-semibold text-slate-900">{inv.invoiceNumber}</span> (Booking: {inv.bookingId})
                          <p className="text-slate-500 mt-0.5">Date: {inv.invoiceDate} | Due: {inv.dueDate}</p>
                        </div>
                        <div className="text-right">
                          <p className="font-bold text-slate-900">₹{inv.grandTotal.toLocaleString('en-IN')}</p>
                          <p className="text-rose-600 font-semibold text-[11px]">Due: ₹{inv.balanceDue.toLocaleString('en-IN')}</p>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          ) : (
            <div className="text-center py-20 text-slate-400">Select a customer from the left directory.</div>
          )}
        </div>
      </div>

      {/* Add Customer Modal */}
      {showModal && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-2xl max-w-lg w-full p-6 space-y-4">
            <h3 className="text-lg font-bold text-slate-900">Add New Customer</h3>
            <form onSubmit={handleCreate} className="space-y-4">
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Customer Type</label>
                  <select
                    value={newCust.type}
                    onChange={(e) => setNewCust({ ...newCust, type: e.target.value as any })}
                    className="w-full text-xs border border-slate-200 rounded-lg p-2.5 focus:ring-2 focus:ring-indigo-500"
                  >
                    <option value="Company">Company / Corporate</option>
                    <option value="Individual">Individual</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Company / Full Name</label>
                  <input
                    type="text"
                    required
                    value={newCust.name || ''}
                    onChange={(e) => setNewCust({ ...newCust, name: e.target.value })}
                    className="w-full text-xs border border-slate-200 rounded-lg p-2.5 focus:ring-2 focus:ring-indigo-500"
                    placeholder="Enter customer name"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Contact Person</label>
                  <input
                    type="text"
                    value={newCust.contactPerson || ''}
                    onChange={(e) => setNewCust({ ...newCust, contactPerson: e.target.value })}
                    className="w-full text-xs border border-slate-200 rounded-lg p-2.5"
                    placeholder="Name of contact"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Mobile</label>
                  <input
                    type="text"
                    required
                    value={newCust.mobile || ''}
                    onChange={(e) => setNewCust({ ...newCust, mobile: e.target.value })}
                    className="w-full text-xs border border-slate-200 rounded-lg p-2.5"
                    placeholder="+91 ..."
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Email</label>
                <input
                  type="email"
                  required
                  value={newCust.email || ''}
                  onChange={(e) => setNewCust({ ...newCust, email: e.target.value })}
                  className="w-full text-xs border border-slate-200 rounded-lg p-2.5"
                  placeholder="client@example.com"
                />
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Billing Address</label>
                  <input
                    type="text"
                    value={newCust.billingAddress || ''}
                    onChange={(e) => setNewCust({ ...newCust, billingAddress: e.target.value })}
                    className="w-full text-xs border border-slate-200 rounded-lg p-2.5"
                    placeholder="Street address"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">State</label>
                  <input
                    type="text"
                    value={newCust.state || ''}
                    onChange={(e) => setNewCust({ ...newCust, state: e.target.value })}
                    className="w-full text-xs border border-slate-200 rounded-lg p-2.5"
                    placeholder="State"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">GSTIN (Optional)</label>
                <input
                  type="text"
                  value={newCust.gstin || ''}
                  onChange={(e) => setNewCust({ ...newCust, gstin: e.target.value })}
                  className="w-full text-xs border border-slate-200 rounded-lg p-2.5"
                  placeholder="27AAACC..."
                />
              </div>

              <div className="flex justify-end space-x-3 pt-4 border-t">
                <button
                  type="button"
                  onClick={() => setShowModal(false)}
                  className="px-4 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100 rounded-lg"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 text-xs font-semibold text-white bg-indigo-600 hover:bg-indigo-700 rounded-lg shadow"
                >
                  Save Customer
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
