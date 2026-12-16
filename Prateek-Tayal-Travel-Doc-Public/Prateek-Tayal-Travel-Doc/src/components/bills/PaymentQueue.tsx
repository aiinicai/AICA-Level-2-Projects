import React, { useState } from 'react';
import { VendorBill, VendorPayment, Vendor, UserProfile, CompanySettings } from '../../types';
import { CreditCard, CheckCircle, Plus, ShieldCheck, AlertTriangle } from 'lucide-react';

interface PaymentQueueProps {
  vendorBills: VendorBill[];
  vendorPayments: VendorPayment[];
  vendors: Vendor[];
  currentUser: UserProfile;
  settings: CompanySettings;
  onSavePayment: (payment: VendorPayment, updatedBill: VendorBill) => void;
}

export const PaymentQueue: React.FC<PaymentQueueProps> = ({
  vendorBills,
  vendorPayments,
  vendors,
  currentUser,
  settings,
  onSavePayment,
}) => {
  const [selectedBill, setSelectedBill] = useState<VendorBill | null>(null);
  const [payAmount, setPayAmount] = useState(0);
  const [utr, setUtr] = useState('DEMO-UTR-003');

  const allPayableQueueBills = vendorBills.filter(
    (b) => b.status === 'Approved' || b.status === 'Part Paid' || b.status === 'Submitted' || b.status === 'Under Finance Review'
  );

  const handlePaySubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedBill || payAmount <= 0) return;

    if (selectedBill.status !== 'Approved' && selectedBill.status !== 'Part Paid') {
      alert('Payment blocked: This bill has not yet been approved by Finance.');
      return;
    }

    if (payAmount > selectedBill.balanceAmount) {
      alert(`Payment amount (₹${payAmount}) cannot exceed open balance (₹${selectedBill.balanceAmount}).`);
      return;
    }

    const newPaid = selectedBill.paidAmount + payAmount;
    const newBal = selectedBill.balanceAmount - payAmount;
    const newStatus = newBal === 0 ? 'Paid' : 'Part Paid';

    const updatedBill: VendorBill = {
      ...selectedBill,
      paidAmount: newPaid,
      balanceAmount: newBal,
      status: newStatus,
      history: [
        {
          timestamp: new Date().toISOString().replace('T', ' ').substring(0, 16),
          user: currentUser.name,
          action: `${newStatus} (₹${payAmount.toLocaleString('en-IN')})`,
        },
        ...selectedBill.history,
      ],
    };

    const payment: VendorPayment = {
      id: `pay-${Date.now()}`,
      paymentNumber: `PAY-2026-${Math.floor(100 + Math.random() * 900)}`,
      vendorId: selectedBill.vendorId,
      paymentDate: new Date().toISOString().split('T')[0],
      amount: payAmount,
      paymentMode: 'Bank Transfer',
      bankAccount: settings.bankName,
      transactionReference: utr,
      allocations: [{ vendorBillId: selectedBill.id, allocatedAmount: payAmount }],
      createdAt: new Date().toISOString().split('T')[0],
      createdBy: currentUser.name,
    };

    onSavePayment(payment, updatedBill);
    setSelectedBill(null);
    setPayAmount(0);
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-slate-900 tracking-tight">Payment Operator Queue & Register</h2>
          <p className="text-sm text-slate-600">All approved and pending vendor invoices/bills awaiting payment or finance review.</p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* All Approved & Pending Bills Queue */}
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-5 space-y-4">
          <h3 className="font-bold text-sm text-slate-900">Approved & Pending Bills Queue ({allPayableQueueBills.length})</h3>
          <div className="space-y-3 max-h-[500px] overflow-y-auto pr-1">
            {allPayableQueueBills.map((bill) => {
              const vend = vendors.find((v) => v.id === bill.vendorId);
              const isApproved = bill.status === 'Approved' || bill.status === 'Part Paid';
              return (
                <div key={bill.id} className="p-4 bg-slate-50 rounded-xl border flex items-center justify-between text-xs">
                  <div>
                    <div className="flex items-center space-x-2">
                      <span className="font-bold text-slate-900">{bill.systemBillId}</span>
                      <span className={`px-2 py-0.5 rounded font-bold text-[10px] ${
                        isApproved ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'
                      }`}>
                        {bill.status}
                      </span>
                    </div>
                    <p className="text-slate-700 font-semibold mt-1">{vend?.name} (Inv: {bill.billNumber})</p>
                    <p className="text-slate-400 mt-0.5">Due Date: {bill.dueDate}</p>
                  </div>
                  <div className="text-right flex flex-col items-end space-y-2">
                    <div>
                      <p className="font-bold text-slate-900">Total: ₹{bill.grandTotal.toLocaleString('en-IN')}</p>
                      <p className="text-rose-600 font-semibold text-[11px]">Balance: ₹{bill.balanceAmount.toLocaleString('en-IN')}</p>
                    </div>
                    {isApproved ? (
                      <button
                        onClick={() => {
                          setSelectedBill(bill);
                          setPayAmount(bill.balanceAmount);
                        }}
                        className="bg-indigo-600 hover:bg-indigo-700 text-white px-3 py-1.5 rounded text-[11px] font-semibold shadow"
                      >
                        Disburse Payment
                      </button>
                    ) : (
                      <span className="text-[10px] text-amber-700 font-medium italic flex items-center">
                        <AlertTriangle className="w-3 h-3 mr-1" /> Awaiting Finance Approval
                      </span>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Completed Payments Register */}
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-5 space-y-4">
          <h3 className="font-bold text-sm text-slate-900">Payment Register ({vendorPayments.length})</h3>
          <div className="space-y-3 max-h-[500px] overflow-y-auto pr-1">
            {vendorPayments.map((pay) => {
              const vend = vendors.find((v) => v.id === pay.vendorId);
              return (
                <div key={pay.id} className="p-4 bg-slate-50 rounded-xl border flex items-center justify-between text-xs">
                  <div>
                    <div className="flex items-center space-x-2">
                      <span className="font-bold text-slate-900">{pay.paymentNumber}</span>
                      <span className="bg-indigo-100 text-indigo-800 px-2 py-0.5 rounded font-bold text-[10px]">
                        {pay.paymentMode}
                      </span>
                    </div>
                    <p className="text-slate-700 font-semibold mt-1">{vend?.name}</p>
                    <p className="text-slate-400 mt-0.5">UTR: {pay.transactionReference} | Date: {pay.paymentDate}</p>
                  </div>
                  <div className="text-right">
                    <p className="text-lg font-bold text-emerald-600">₹{pay.amount.toLocaleString('en-IN')}</p>
                    <p className="text-[10px] text-slate-400">By {pay.createdBy}</p>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Disburse Payment Modal */}
      {selectedBill && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-2xl max-w-md w-full p-6 space-y-4">
            <h3 className="text-lg font-bold text-slate-900">Disburse Payment: {selectedBill.systemBillId}</h3>
            <form onSubmit={handlePaySubmit} className="space-y-4">
              <div className="bg-slate-50 p-3 rounded-lg border text-xs space-y-1">
                <p>Vendor: <strong className="text-slate-800">{vendors.find((v) => v.id === selectedBill.vendorId)?.name}</strong></p>
                <p>Open Balance: <strong className="text-rose-600">₹{selectedBill.balanceAmount.toLocaleString('en-IN')}</strong></p>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Payment Amount (₹)</label>
                <input
                  type="number"
                  required
                  max={selectedBill.balanceAmount}
                  value={payAmount}
                  onChange={(e) => setPayAmount(Number(e.target.value))}
                  className="w-full text-xs border rounded-lg p-2.5"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Bank UTR / Transaction Reference</label>
                <input
                  type="text"
                  required
                  value={utr}
                  onChange={(e) => setUtr(e.target.value)}
                  className="w-full text-xs border rounded-lg p-2.5"
                />
              </div>

              <div className="flex justify-end space-x-3 pt-4 border-t">
                <button
                  type="button"
                  onClick={() => setSelectedBill(null)}
                  className="px-4 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100 rounded-lg"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 text-xs font-semibold text-white bg-indigo-600 hover:bg-indigo-700 rounded-lg shadow"
                >
                  Confirm & Post Payment
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
