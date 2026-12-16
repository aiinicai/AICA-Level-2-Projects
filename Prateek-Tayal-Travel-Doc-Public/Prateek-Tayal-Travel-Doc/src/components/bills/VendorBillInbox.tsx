import React, { useState } from 'react';
import { VendorBill, Vendor, Booking, UserProfile, VendorBillStatus } from '../../types';
import { FileSpreadsheet, Plus, CheckCircle, XCircle, RotateCcw, AlertTriangle, ShieldAlert } from 'lucide-react';

interface VendorBillInboxProps {
  vendorBills: VendorBill[];
  vendors: Vendor[];
  bookings: Booking[];
  currentUser: UserProfile;
  onSaveBill: (bill: VendorBill) => void;
}

export const VendorBillInbox: React.FC<VendorBillInboxProps> = ({
  vendorBills,
  vendors,
  bookings,
  currentUser,
  onSaveBill,
}) => {
  const [showModal, setShowModal] = useState(false);
  const [reviewModalBill, setReviewModalBill] = useState<VendorBill | null>(null);
  const [reviewAction, setReviewAction] = useState<'Approve' | 'Return' | 'Reject'>('Approve');
  const [reviewComment, setReviewComment] = useState('');

  const [newBill, setNewBill] = useState<Partial<VendorBill>>({
    vendorId: vendors[0]?.id || '',
    billNumber: '',
    billDate: new Date().toISOString().split('T')[0],
    dueDate: new Date(Date.now() + 15 * 86400000).toISOString().split('T')[0],
    serviceStartDate: new Date().toISOString().split('T')[0],
    serviceEndDate: new Date().toISOString().split('T')[0],
    items: [{ id: 'vbi-1', description: 'Flight Tickets / Hotel Service', taxableValue: 50000, taxRate: 18, taxAmount: 9000, total: 59000 }],
    isOverhead: false,
    attachmentName: 'Invoice_Attachment.pdf',
  });

  const handleCreate = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newBill.billNumber || !newBill.vendorId) return;

    const taxable = newBill.items![0].taxableValue;
    const tax = newBill.items![0].taxAmount;
    const total = taxable + tax;

    // Check duplicate
    const isDuplicate = vendorBills.some(
      (b) => b.vendorId === newBill.vendorId && b.billNumber.toLowerCase() === newBill.billNumber?.toLowerCase()
    );

    const bill: VendorBill = {
      id: `vb-${Date.now()}`,
      billNumber: newBill.billNumber || '',
      systemBillId: `VB-2026-${Math.floor(100 + Math.random() * 900)}`,
      vendorId: newBill.vendorId || '',
      billDate: newBill.billDate || '',
      dueDate: newBill.dueDate || '',
      serviceStartDate: newBill.serviceStartDate || '',
      serviceEndDate: newBill.serviceEndDate || '',
      items: [
        {
          id: `vbi-${Date.now()}`,
          description: newBill.items![0].description,
          taxableValue: taxable,
          taxRate: newBill.items![0].taxRate,
          taxAmount: tax,
          total,
          bookingId: bookings[0]?.id,
        },
      ],
      subtotal: taxable,
      taxTotal: tax,
      grandTotal: total,
      paidAmount: 0,
      balanceAmount: total,
      status: 'Submitted',
      attachmentName: newBill.attachmentName || 'supporting_doc.pdf',
      isOverhead: newBill.isOverhead || false,
      duplicateFlag: isDuplicate,
      submittedBy: currentUser.name,
      holdPayment: false,
      createdAt: new Date().toISOString().split('T')[0],
      history: [
        {
          timestamp: new Date().toISOString().replace('T', ' ').substring(0, 16),
          user: currentUser.name,
          action: 'Created & Submitted',
        },
      ],
    };

    onSaveBill(bill);
    setShowModal(false);
  };

  const handleReviewSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!reviewModalBill) return;

    // Prevent self-approval check
    if (reviewAction === 'Approve' && reviewModalBill.submittedBy === currentUser.name && currentUser.role !== 'Admin') {
      alert('Self-approval restriction: You cannot approve a bill that you submitted yourself.');
      return;
    }

    if ((reviewAction === 'Return' || reviewAction === 'Reject') && !reviewComment) {
      alert('Please provide a mandatory reason for returning or rejecting the bill.');
      return;
    }

    let newStatus: VendorBillStatus = reviewModalBill.status;
    if (reviewAction === 'Approve') newStatus = 'Approved';
    if (reviewAction === 'Return') newStatus = 'Returned for Correction';
    if (reviewAction === 'Reject') newStatus = 'Rejected';

    const updated: VendorBill = {
      ...reviewModalBill,
      status: newStatus,
      financeReviewer: currentUser.name,
      reviewComments: reviewComment,
      returnReason: reviewAction === 'Return' ? reviewComment : reviewModalBill.returnReason,
      history: [
        {
          timestamp: new Date().toISOString().replace('T', ' ').substring(0, 16),
          user: currentUser.name,
          action: `${reviewAction}d`,
          comment: reviewComment,
        },
        ...reviewModalBill.history,
      ],
    };

    onSaveBill(updated);
    setReviewModalBill(null);
    setReviewComment('');
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-slate-900 tracking-tight">Vendor Bills Inbox & Finance Approval</h2>
          <p className="text-sm text-slate-600">Submit vendor invoices, review duplicate flags, enforce approvals, and track audit history.</p>
        </div>
        <button
          onClick={() => setShowModal(true)}
          className="bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold px-4 py-2.5 rounded-lg shadow transition flex items-center space-x-2"
        >
          <Plus className="w-4 h-4" />
          <span>Enter Vendor Bill</span>
        </button>
      </div>

      <div className="grid grid-cols-1 gap-4">
        {vendorBills.map((bill) => {
          const vend = vendors.find((v) => v.id === bill.vendorId);
          return (
            <div key={bill.id} className="bg-white rounded-xl border border-slate-200 shadow-sm p-5 flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
              <div className="space-y-1">
                <div className="flex items-center space-x-3">
                  <span className="font-bold text-sm text-slate-900">{bill.systemBillId}</span>
                  <span className="text-xs text-slate-500">Vendor Inv: <strong>{bill.billNumber}</strong></span>
                  <span className={`text-[10px] font-bold px-2.5 py-1 rounded-full ${
                    bill.status === 'Approved' ? 'bg-emerald-100 text-emerald-800' :
                    bill.status === 'Submitted' ? 'bg-amber-100 text-amber-800' :
                    bill.status === 'Part Paid' ? 'bg-indigo-100 text-indigo-800' :
                    bill.status === 'Paid' ? 'bg-blue-100 text-blue-800' : 'bg-rose-100 text-rose-800'
                  }`}>
                    {bill.status}
                  </span>
                  {bill.duplicateFlag && (
                    <span className="bg-rose-100 text-rose-800 text-[10px] font-bold px-2 py-0.5 rounded flex items-center">
                      <AlertTriangle className="w-3 h-3 mr-1" /> Duplicate Flag
                    </span>
                  )}
                </div>
                <p className="text-xs text-slate-700 font-medium">Vendor: {vend?.name} | Submitted By: {bill.submittedBy}</p>
                <p className="text-xs text-slate-500">Attachment: {bill.attachmentName} | Due: {bill.dueDate}</p>
              </div>

              <div className="flex items-center space-x-4 w-full md:w-auto justify-between md:justify-end border-t md:border-t-0 pt-3 md:pt-0">
                <div className="text-right">
                  <p className="text-xs text-slate-500">Grand Total</p>
                  <p className="text-lg font-bold text-slate-900">₹{bill.grandTotal.toLocaleString('en-IN')}</p>
                </div>
                {(currentUser.role === 'Finance Reviewer' || currentUser.role === 'Admin') && (
                  <button
                    onClick={() => setReviewModalBill(bill)}
                    className="bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold px-4 py-2 rounded-lg shadow transition"
                  >
                    Review / Approve
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {/* Enter Bill Modal */}
      {showModal && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-2xl max-w-lg w-full p-6 space-y-4 max-h-[90vh] overflow-y-auto">
            <h3 className="text-lg font-bold text-slate-900">Enter Vendor Bill</h3>
            <form onSubmit={handleCreate} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Vendor</label>
                <select
                  value={newBill.vendorId}
                  onChange={(e) => setNewBill({ ...newBill, vendorId: e.target.value })}
                  className="w-full text-xs border rounded-lg p-2.5"
                >
                  {vendors.map((v) => (
                    <option key={v.id} value={v.id}>{v.name}</option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Vendor Bill/Invoice Number</label>
                  <input
                    type="text"
                    required
                    value={newBill.billNumber || ''}
                    onChange={(e) => setNewBill({ ...newBill, billNumber: e.target.value })}
                    className="w-full text-xs border rounded-lg p-2.5"
                    placeholder="e.g. INV-9921"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Link to Booking</label>
                  <select
                    value={newBill.items?.[0]?.bookingId || ''}
                    onChange={(e) => {
                      const updated = [...newBill.items!];
                      updated[0].bookingId = e.target.value;
                      setNewBill({ ...newBill, items: updated });
                    }}
                    className="w-full text-xs border rounded-lg p-2.5"
                  >
                    <option value="">Office Overhead (No Booking)</option>
                    {bookings.map((b) => (
                      <option key={b.id} value={b.id}>{b.bookingReference} - {b.destination}</option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Bill Date</label>
                  <input
                    type="date"
                    value={newBill.billDate || ''}
                    onChange={(e) => setNewBill({ ...newBill, billDate: e.target.value })}
                    className="w-full text-xs border rounded-lg p-2.5"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Due Date</label>
                  <input
                    type="date"
                    value={newBill.dueDate || ''}
                    onChange={(e) => setNewBill({ ...newBill, dueDate: e.target.value })}
                    className="w-full text-xs border rounded-lg p-2.5"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Taxable Value (₹)</label>
                  <input
                    type="number"
                    required
                    value={newBill.items?.[0]?.taxableValue || 0}
                    onChange={(e) => {
                      const val = Number(e.target.value);
                      const updated = [...newBill.items!];
                      updated[0].taxableValue = val;
                      updated[0].taxAmount = (val * updated[0].taxRate) / 100;
                      setNewBill({ ...newBill, items: updated });
                    }}
                    className="w-full text-xs border rounded-lg p-2.5"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Tax Amount (GST ₹)</label>
                  <input
                    type="number"
                    value={newBill.items?.[0]?.taxAmount || 0}
                    onChange={(e) => {
                      const tax = Number(e.target.value);
                      const updated = [...newBill.items!];
                      updated[0].taxAmount = tax;
                      setNewBill({ ...newBill, items: updated });
                    }}
                    className="w-full text-xs border rounded-lg p-2.5"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Supporting PDF/Image Attachment</label>
                <input
                  type="text"
                  value={newBill.attachmentName || ''}
                  onChange={(e) => setNewBill({ ...newBill, attachmentName: e.target.value })}
                  className="w-full text-xs border rounded-lg p-2.5"
                  placeholder="invoice_scan.pdf"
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
                  Submit for Finance Review
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Finance Review Modal */}
      {reviewModalBill && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-2xl max-w-md w-full p-6 space-y-4">
            <h3 className="text-lg font-bold text-slate-900">Finance Review: {reviewModalBill.systemBillId}</h3>
            <form onSubmit={handleReviewSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Review Action</label>
                <select
                  value={reviewAction}
                  onChange={(e) => setReviewAction(e.target.value as any)}
                  className="w-full text-xs border rounded-lg p-2.5 font-bold"
                >
                  <option value="Approve">Approve Bill</option>
                  <option value="Return">Return for Correction</option>
                  <option value="Reject">Reject Bill</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Review Comment / Return Reason {reviewAction !== 'Approve' && <span className="text-rose-600">*Required</span>}
                </label>
                <textarea
                  rows={3}
                  required={reviewAction !== 'Approve'}
                  value={reviewComment}
                  onChange={(e) => setReviewComment(e.target.value)}
                  className="w-full text-xs border rounded-lg p-2.5"
                  placeholder="Enter reasons or verification notes..."
                ></textarea>
              </div>

              <div className="flex justify-end space-x-3 pt-4 border-t">
                <button
                  type="button"
                  onClick={() => setReviewModalBill(null)}
                  className="px-4 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100 rounded-lg"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className={`px-4 py-2 text-xs font-semibold text-white rounded-lg shadow ${
                    reviewAction === 'Approve' ? 'bg-emerald-600 hover:bg-emerald-700' : 'bg-rose-600 hover:bg-rose-700'
                  }`}
                >
                  Confirm {reviewAction}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
