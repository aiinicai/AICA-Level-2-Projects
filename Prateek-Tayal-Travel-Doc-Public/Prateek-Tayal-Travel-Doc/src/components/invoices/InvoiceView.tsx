import React, { useState } from 'react';
import { Invoice, Receipt, Customer, CompanySettings } from '../../types';
import { generateInvoicePDF } from '../../lib/pdfGenerator';
import { Receipt as ReceiptIcon, FileText, Download, Plus, CheckCircle } from 'lucide-react';

interface InvoiceViewProps {
  invoices: Invoice[];
  receipts: Receipt[];
  customers: Customer[];
  settings: CompanySettings;
  onSaveReceipt: (receipt: Receipt) => void;
}

export const InvoiceView: React.FC<InvoiceViewProps> = ({
  invoices,
  receipts,
  customers,
  settings,
  onSaveReceipt,
}) => {
  const [showReceiptModal, setShowReceiptModal] = useState(false);
  const [selectedCustomerId, setSelectedCustomerId] = useState(customers[0]?.id || '');
  const [receiptAmount, setReceiptAmount] = useState(50000);
  const [paymentMode, setPaymentMode] = useState<'Bank Transfer' | 'UPI' | 'Credit Card' | 'Cheque' | 'Cash'>('Bank Transfer');
  const [utr, setUtr] = useState('DEMO-UTR-004');

  const customerUnpaidInvoices = invoices.filter((i) => i.customerId === selectedCustomerId && i.balanceDue > 0);

  const handleCreateReceipt = (e: React.FormEvent) => {
    e.preventDefault();
    if (receiptAmount <= 0) return;

    let remaining = receiptAmount;
    const allocations = customerUnpaidInvoices.map((inv) => {
      const allocate = Math.min(remaining, inv.balanceDue);
      remaining -= allocate;
      return { invoiceId: inv.id, allocatedAmount: allocate };
    }).filter(a => a.allocatedAmount > 0);

    const receipt: Receipt = {
      id: `rct-${Date.now()}`,
      receiptNumber: `RCT-2026-${Math.floor(100 + Math.random() * 900)}`,
      customerId: selectedCustomerId,
      receiptDate: new Date().toISOString().split('T')[0],
      amount: receiptAmount,
      paymentMode,
      bankAccount: settings.bankName,
      transactionReference: utr,
      allocations,
      unappliedAmount: remaining,
      notes: 'Customer receipt recorded against open invoices.',
      createdAt: new Date().toISOString().split('T')[0],
    };

    onSaveReceipt(receipt);
    setShowReceiptModal(false);
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-slate-900 tracking-tight">Customer Invoices & Receipts</h2>
          <p className="text-sm text-slate-600">Issue numbered tax invoices, record partial or full receipts, and allocate across receivables.</p>
        </div>
        <button
          onClick={() => setShowReceiptModal(true)}
          className="bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold px-4 py-2.5 rounded-lg shadow transition flex items-center space-x-2"
        >
          <Plus className="w-4 h-4" />
          <span>Record Customer Receipt</span>
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Invoices List */}
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-5 space-y-4">
          <h3 className="font-bold text-sm text-slate-900">Invoices Issued ({invoices.length})</h3>
          <div className="space-y-3 max-h-[500px] overflow-y-auto pr-1">
            {invoices.map((inv) => {
              const cust = customers.find((c) => c.id === inv.customerId);
              return (
                <div key={inv.id} className="p-4 bg-slate-50 rounded-xl border flex items-center justify-between text-xs">
                  <div>
                    <div className="flex items-center space-x-2">
                      <span className="font-bold text-slate-900">{inv.invoiceNumber}</span>
                      <span className={`px-2 py-0.5 rounded font-bold text-[10px] ${
                        inv.status === 'Paid' ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'
                      }`}>
                        {inv.status}
                      </span>
                    </div>
                    <p className="text-slate-600 mt-1 font-semibold">{cust?.name}</p>
                    <p className="text-slate-400 mt-0.5">Issued: {inv.invoiceDate} | Due: {inv.dueDate}</p>
                  </div>
                  <div className="text-right flex flex-col items-end space-y-2">
                    <div>
                      <p className="font-bold text-slate-900">₹{inv.grandTotal.toLocaleString('en-IN')}</p>
                      <p className="text-rose-600 font-semibold text-[11px]">Due: ₹{inv.balanceDue.toLocaleString('en-IN')}</p>
                    </div>
                    <button
                      onClick={() => generateInvoicePDF(inv, cust || customers[0], settings)}
                      className="bg-slate-900 hover:bg-slate-800 text-white px-3 py-1.5 rounded text-[11px] font-semibold flex items-center shadow"
                    >
                      <Download className="w-3.5 h-3.5 mr-1" />
                      <span>PDF</span>
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Receipts List */}
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-5 space-y-4">
          <h3 className="font-bold text-sm text-slate-900">Customer Receipts ({receipts.length})</h3>
          <div className="space-y-3 max-h-[500px] overflow-y-auto pr-1">
            {receipts.map((rct) => {
              const cust = customers.find((c) => c.id === rct.customerId);
              return (
                <div key={rct.id} className="p-4 bg-slate-50 rounded-xl border flex items-center justify-between text-xs">
                  <div>
                    <div className="flex items-center space-x-2">
                      <span className="font-bold text-slate-900">{rct.receiptNumber}</span>
                      <span className="bg-emerald-100 text-emerald-800 px-2 py-0.5 rounded font-bold text-[10px]">
                        {rct.paymentMode}
                      </span>
                    </div>
                    <p className="text-slate-600 mt-1 font-semibold">{cust?.name}</p>
                    <p className="text-slate-400 mt-0.5">Ref: {rct.transactionReference} | Date: {rct.receiptDate}</p>
                  </div>
                  <div className="text-right">
                    <p className="text-lg font-bold text-emerald-600">₹{rct.amount.toLocaleString('en-IN')}</p>
                    {rct.unappliedAmount > 0 && (
                      <p className="text-amber-600 font-semibold text-[11px]">Unapplied: ₹{rct.unappliedAmount.toLocaleString('en-IN')}</p>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Record Receipt Modal */}
      {showReceiptModal && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-2xl max-w-md w-full p-6 space-y-4">
            <h3 className="text-lg font-bold text-slate-900">Record Customer Receipt</h3>
            <form onSubmit={handleCreateReceipt} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Customer</label>
                <select
                  value={selectedCustomerId}
                  onChange={(e) => setSelectedCustomerId(e.target.value)}
                  className="w-full text-xs border border-slate-200 rounded-lg p-2.5"
                >
                  {customers.map((c) => (
                    <option key={c.id} value={c.id}>{c.name}</option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Receipt Amount (₹)</label>
                <input
                  type="number"
                  required
                  value={receiptAmount}
                  onChange={(e) => setReceiptAmount(Number(e.target.value))}
                  className="w-full text-xs border border-slate-200 rounded-lg p-2.5"
                />
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Payment Mode</label>
                  <select
                    value={paymentMode}
                    onChange={(e) => setPaymentMode(e.target.value as any)}
                    className="w-full text-xs border border-slate-200 rounded-lg p-2.5"
                  >
                    <option value="Bank Transfer">Bank Transfer</option>
                    <option value="UPI">UPI</option>
                    <option value="Credit Card">Credit Card</option>
                    <option value="Cheque">Cheque</option>
                    <option value="Cash">Cash</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">UTR / Ref Number</label>
                  <input
                    type="text"
                    required
                    value={utr}
                    onChange={(e) => setUtr(e.target.value)}
                    className="w-full text-xs border border-slate-200 rounded-lg p-2.5"
                  />
                </div>
              </div>

              <div className="bg-slate-50 p-3 rounded-lg border text-xs space-y-1">
                <p className="font-semibold text-slate-700">Open Invoices for Allocation:</p>
                {customerUnpaidInvoices.length === 0 ? (
                  <p className="text-slate-500 italic">No unpaid invoices. Amount will be recorded as advance.</p>
                ) : (
                  customerUnpaidInvoices.map((inv) => (
                    <div key={inv.id} className="flex justify-between">
                      <span>{inv.invoiceNumber}:</span>
                      <span className="font-bold text-rose-600">Due ₹{inv.balanceDue.toLocaleString('en-IN')}</span>
                    </div>
                  ))
                )}
              </div>

              <div className="flex justify-end space-x-3 pt-4 border-t">
                <button
                  type="button"
                  onClick={() => setShowReceiptModal(false)}
                  className="px-4 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100 rounded-lg"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 text-xs font-semibold text-white bg-indigo-600 hover:bg-indigo-700 rounded-lg shadow"
                >
                  Save Receipt & Allocate
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
