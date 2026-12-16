import React, { useState } from 'react';
import { Quotation, Customer, Enquiry, CompanySettings, QuotationItem } from '../../types';
import { generateQuotationPDF } from '../../lib/pdfGenerator';
import { FileText, Download, Plus, CheckCircle, RefreshCw, Printer } from 'lucide-react';

interface QuotationViewProps {
  quotations: Quotation[];
  customers: Customer[];
  enquiries: Enquiry[];
  settings: CompanySettings;
  onSaveQuotation: (quotation: Quotation) => void;
}

export const QuotationView: React.FC<QuotationViewProps> = ({
  quotations,
  customers,
  enquiries,
  settings,
  onSaveQuotation,
}) => {
  const [showModal, setShowModal] = useState(false);
  const [selectedEnquiryId, setSelectedEnquiryId] = useState(enquiries[0]?.id || '');
  const [itinerary, setItinerary] = useState('Day 1: Arrival & Hotel check-in. Day 2: City sightseeing. Day 3: Departure.');
  const [items, setItems] = useState<QuotationItem[]>([
    { id: 'qi-1', serviceType: 'Holiday Package', description: 'Complete Tour Package (Flights + Hotels)', quantity: 2, unitRate: 150000, taxRate: 18, amount: 300000 }
  ]);

  const handleAddItem = () => {
    setItems([
      ...items,
      { id: `qi-${Date.now()}`, serviceType: 'Hotel', description: 'Additional Service / Hotel Night', quantity: 1, unitRate: 25000, taxRate: 18, amount: 25000 }
    ]);
  };

  const handleUpdateItem = (index: number, field: string, val: any) => {
    const updated = [...items];
    updated[index] = { ...updated[index], [field]: val };
    if (field === 'quantity' || field === 'unitRate' || field === 'taxRate') {
      const item = updated[index];
      item.amount = item.quantity * item.unitRate;
    }
    setItems(updated);
  };

  const subtotal = items.reduce((sum, item) => sum + item.amount, 0);
  const taxTotal = items.reduce((sum, item) => sum + (item.amount * item.taxRate) / 100, 0);
  const grandTotal = subtotal + taxTotal;

  const handleCreate = (e: React.FormEvent) => {
    e.preventDefault();
    const enquiry = enquiries.find((enq) => enq.id === selectedEnquiryId);
    const quotation: Quotation = {
      id: `qt-${Date.now()}`,
      quotationNumber: `QT-2026-${Math.floor(100 + Math.random() * 900)}`,
      enquiryId: selectedEnquiryId,
      version: 1,
      validUntil: new Date(Date.now() + 15 * 86400000).toISOString().split('T')[0],
      itinerary,
      inclusions: ['Return airfares', '4-Star accommodation', 'Daily breakfast', 'Airport transfers'],
      exclusions: ['Personal expenses', 'Visa fees', 'Lunches & dinners'],
      paymentTerms: '50% advance on confirmation, 50% balance 15 days prior to travel.',
      cancellationTerms: 'Non-refundable air tickets; standard hotel retention applies.',
      items,
      subtotal,
      taxTotal,
      discount: 0,
      grandTotal,
      status: 'Sent',
      createdAt: new Date().toISOString().split('T')[0],
    };
    onSaveQuotation(quotation);
    setShowModal(false);
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-slate-900 tracking-tight">Quotations & Proposals</h2>
          <p className="text-sm text-slate-600">Create itemised travel proposals, save version revisions, and export branded PDFs.</p>
        </div>
        <button
          onClick={() => setShowModal(true)}
          className="bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold px-4 py-2.5 rounded-lg shadow transition flex items-center space-x-2"
        >
          <Plus className="w-4 h-4" />
          <span>Create Quotation</span>
        </button>
      </div>

      <div className="grid grid-cols-1 gap-4">
        {quotations.map((qt) => {
          const enq = enquiries.find((e) => e.id === qt.enquiryId);
          const cust = customers.find((c) => c.id === enq?.customerId);
          return (
            <div key={qt.id} className="bg-white rounded-xl border border-slate-200 shadow-sm p-5 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
              <div>
                <div className="flex items-center space-x-3">
                  <h3 className="font-bold text-sm text-slate-900">{qt.quotationNumber}</h3>
                  <span className="text-xs bg-slate-100 text-slate-700 font-medium px-2 py-0.5 rounded">
                    Rev {qt.version}
                  </span>
                  <span className={`text-[10px] font-bold px-2.5 py-1 rounded-full ${
                    qt.status === 'Accepted' ? 'bg-emerald-100 text-emerald-800' :
                    qt.status === 'Rejected' ? 'bg-rose-100 text-rose-800' : 'bg-blue-100 text-blue-800'
                  }`}>
                    {qt.status}
                  </span>
                </div>
                <p className="text-xs text-slate-600 mt-1">
                  Customer: <span className="font-semibold">{cust?.name || 'Client'}</span> | Enquiry: {enq?.enquiryNumber || 'N/A'} ({enq?.destination})
                </p>
                <p className="text-xs text-slate-500 mt-0.5">Valid Until: {qt.validUntil} | Items: {qt.items.length}</p>
              </div>

              <div className="flex items-center space-x-4 w-full sm:w-auto justify-between sm:justify-end border-t sm:border-t-0 pt-3 sm:pt-0 border-slate-100">
                <div className="text-right">
                  <p className="text-xs text-slate-500">Grand Total</p>
                  <p className="text-lg font-bold text-slate-900">₹{qt.grandTotal.toLocaleString('en-IN')}</p>
                </div>
                <button
                  onClick={() => {
                    const c = customers.find((cust) => cust.id === enq?.customerId) || customers[0];
                    generateQuotationPDF(qt, c, settings);
                  }}
                  className="bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold px-4 py-2.5 rounded-lg shadow transition flex items-center space-x-2"
                >
                  <Download className="w-4 h-4" />
                  <span>Download PDF</span>
                </button>
              </div>
            </div>
          );
        })}
      </div>

      {/* Create Modal */}
      {showModal && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-2xl max-w-2xl w-full p-6 space-y-4 max-h-[90vh] overflow-y-auto">
            <h3 className="text-lg font-bold text-slate-900">Create Itemised Quotation</h3>
            <form onSubmit={handleCreate} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Select Enquiry</label>
                <select
                  value={selectedEnquiryId}
                  onChange={(e) => setSelectedEnquiryId(e.target.value)}
                  className="w-full text-xs border border-slate-200 rounded-lg p-2.5"
                >
                  {enquiries.map((enq) => {
                    const c = customers.find((cust) => cust.id === enq.customerId);
                    return (
                      <option key={enq.id} value={enq.id}>
                        {enq.enquiryNumber} - {c?.name} ({enq.destination})
                      </option>
                    );
                  })}
                </select>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Itinerary Summary</label>
                <textarea
                  rows={2}
                  value={itinerary}
                  onChange={(e) => setItinerary(e.target.value)}
                  className="w-full text-xs border border-slate-200 rounded-lg p-2.5"
                ></textarea>
              </div>

              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <label className="text-xs font-bold text-slate-900">Quotation Line Items</label>
                  <button
                    type="button"
                    onClick={handleAddItem}
                    className="text-xs text-indigo-600 hover:text-indigo-800 font-semibold"
                  >
                    + Add Item
                  </button>
                </div>

                {items.map((item, idx) => (
                  <div key={item.id} className="grid grid-cols-12 gap-2 bg-slate-50 p-3 rounded-lg border text-xs items-center">
                    <div className="col-span-4">
                      <input
                        type="text"
                        placeholder="Description"
                        value={item.description}
                        onChange={(e) => handleUpdateItem(idx, 'description', e.target.value)}
                        className="w-full border rounded p-1.5"
                      />
                    </div>
                    <div className="col-span-2">
                      <input
                        type="number"
                        placeholder="Qty"
                        value={item.quantity}
                        onChange={(e) => handleUpdateItem(idx, 'quantity', Number(e.target.value))}
                        className="w-full border rounded p-1.5"
                      />
                    </div>
                    <div className="col-span-3">
                      <input
                        type="number"
                        placeholder="Rate (₹)"
                        value={item.unitRate}
                        onChange={(e) => handleUpdateItem(idx, 'unitRate', Number(e.target.value))}
                        className="w-full border rounded p-1.5"
                      />
                    </div>
                    <div className="col-span-2 font-bold text-slate-800">
                      ₹{item.amount.toLocaleString('en-IN')}
                    </div>
                    <div className="col-span-1 text-right">
                      <button
                        type="button"
                        onClick={() => setItems(items.filter((_, i) => i !== idx))}
                        className="text-rose-600 font-bold"
                      >
                        ×
                      </button>
                    </div>
                  </div>
                ))}
              </div>

              <div className="bg-slate-50 p-4 rounded-xl border text-right space-y-1">
                <p className="text-xs text-slate-600">Subtotal: ₹{subtotal.toLocaleString('en-IN')}</p>
                <p className="text-xs text-slate-600">Tax (GST 18%): ₹{taxTotal.toLocaleString('en-IN')}</p>
                <p className="text-sm font-bold text-slate-900">Grand Total: ₹{grandTotal.toLocaleString('en-IN')}</p>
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
                  Save & Send Quotation
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
