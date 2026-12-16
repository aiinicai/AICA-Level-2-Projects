import React, { useState } from 'react';
import { Vendor, VendorBill } from '../../types';
import { Truck, Plus, Mail, Phone, MapPin, Building, Shield, Users } from 'lucide-react';

interface VendorViewProps {
  vendors: Vendor[];
  vendorBills: VendorBill[];
  onSaveVendor: (vendor: Vendor) => void;
}

export const VendorView: React.FC<VendorViewProps> = ({ vendors, vendorBills, onSaveVendor }) => {
  const [selectedVendor, setSelectedVendor] = useState<Vendor>(vendors[0] || null);
  const [showModal, setShowModal] = useState(false);
  const [newVend, setNewVend] = useState<Partial<Vendor>>({
    type: 'Airline',
    name: '',
    contactPerson: '',
    mobile: '',
    email: '',
    address: '',
    state: 'Maharashtra',
    gstin: '',
    paymentTerms: '15 Days',
    bankDetails: {
      bankName: '',
      accountNumber: '',
      ifsc: '',
      beneficiaryName: '',
    },
  });

  const handleCreate = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newVend.name || !newVend.email) return;
    const vendor: Vendor = {
      id: `vend-${Date.now()}`,
      type: newVend.type as any || 'Airline',
      name: newVend.name || '',
      contactPerson: newVend.contactPerson || '',
      mobile: newVend.mobile || '',
      email: newVend.email || '',
      address: newVend.address || '',
      state: newVend.state || 'Maharashtra',
      gstin: newVend.gstin || '',
      paymentTerms: newVend.paymentTerms || '15 Days',
      bankDetails: newVend.bankDetails || { bankName: '', accountNumber: '', ifsc: '', beneficiaryName: '' },
      createdAt: new Date().toISOString().split('T')[0],
    };
    onSaveVendor(vendor);
    setSelectedVendor(vendor);
    setShowModal(false);
  };

  const vBills = selectedVendor ? vendorBills.filter((b) => b.vendorId === selectedVendor.id) : [];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-slate-900 tracking-tight">Vendor Masters</h2>
          <p className="text-sm text-slate-600">Airlines, hotels, DMCs, transporters, payment terms, and secure bank details.</p>
        </div>
        <button
          onClick={() => setShowModal(true)}
          className="bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold px-4 py-2.5 rounded-lg shadow transition flex items-center space-x-2"
        >
          <Plus className="w-4 h-4" />
          <span>Add Vendor</span>
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Vendor Sidebar List */}
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-4 space-y-2 max-h-[650px] overflow-y-auto">
          {vendors.map((v) => {
            const isSelected = selectedVendor?.id === v.id;
            const vUnpaid = vendorBills.filter((b) => b.vendorId === v.id).reduce((sum, b) => sum + b.balanceAmount, 0);
            return (
              <div
                key={v.id}
                onClick={() => setSelectedVendor(v)}
                className={`p-3 rounded-lg border cursor-pointer transition ${
                  isSelected ? 'bg-indigo-50 border-indigo-300 shadow-sm' : 'bg-white border-slate-100 hover:bg-slate-50'
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-bold text-xs text-slate-900">{v.name}</span>
                  <span className="text-[10px] bg-slate-200 text-slate-700 px-2 py-0.5 rounded font-medium">
                    {v.type}
                  </span>
                </div>
                <p className="text-xs text-slate-500 mt-1">{v.contactPerson} ({v.mobile})</p>
                <div className="flex items-center justify-between mt-2 pt-2 border-t border-slate-100 text-[11px]">
                  <span className="text-slate-600">Payable Balance:</span>
                  <span className="font-bold text-rose-600">₹{vUnpaid.toLocaleString('en-IN')}</span>
                </div>
              </div>
            );
          })}
        </div>

        {/* Selected Vendor Detail & Bank Details */}
        <div className="lg:col-span-2 bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-6">
          {selectedVendor ? (
            <>
              <div className="flex items-start justify-between border-b border-slate-200 pb-4">
                <div>
                  <div className="flex items-center space-x-3">
                    <h3 className="text-lg font-bold text-slate-900">{selectedVendor.name}</h3>
                    <span className="bg-indigo-100 text-indigo-800 text-xs font-semibold px-2.5 py-0.5 rounded-full">
                      {selectedVendor.type}
                    </span>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2 mt-3 text-xs text-slate-600">
                    <div className="flex items-center space-x-2">
                      <Users className="w-4 h-4 text-slate-400" />
                      <span>Contact: {selectedVendor.contactPerson}</span>
                    </div>
                    <div className="flex items-center space-x-2">
                      <Phone className="w-4 h-4 text-slate-400" />
                      <span>{selectedVendor.mobile}</span>
                    </div>
                    <div className="flex items-center space-x-2">
                      <Mail className="w-4 h-4 text-slate-400" />
                      <span>{selectedVendor.email}</span>
                    </div>
                    <div className="flex items-center space-x-2">
                      <MapPin className="w-4 h-4 text-slate-400" />
                      <span>{selectedVendor.address}, {selectedVendor.state}</span>
                    </div>
                  </div>
                  {selectedVendor.gstin && (
                    <p className="text-xs font-medium text-slate-700 mt-2">GSTIN: {selectedVendor.gstin}</p>
                  )}
                </div>
              </div>

              {/* Secure Bank Details Box */}
              <div className="bg-slate-50 p-4 rounded-xl border border-slate-200 space-y-2">
                <div className="flex items-center space-x-2 text-slate-900 font-bold text-xs">
                  <Shield className="w-4 h-4 text-indigo-600" />
                  <span>Restricted-Access Bank Details (Payment Operator View)</span>
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-xs pt-2">
                  <div>
                    <span className="text-slate-500 block">Bank Name</span>
                    <strong className="text-slate-800">{selectedVendor.bankDetails.bankName || 'N/A'}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block">Account Number</span>
                    <strong className="text-slate-800">{selectedVendor.bankDetails.accountNumber || 'N/A'}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block">IFSC Code</span>
                    <strong className="text-slate-800">{selectedVendor.bankDetails.ifsc || 'N/A'}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block">Beneficiary Name</span>
                    <strong className="text-slate-800">{selectedVendor.bankDetails.beneficiaryName || 'N/A'}</strong>
                  </div>
                </div>
              </div>

              {/* Vendor Bills History */}
              <div className="space-y-3">
                <h4 className="font-bold text-sm text-slate-900">Vendor Bills & Ledger ({vBills.length})</h4>
                {vBills.length === 0 ? (
                  <p className="text-xs text-slate-500 italic">No bills submitted for this vendor.</p>
                ) : (
                  <div className="space-y-2">
                    {vBills.map((b) => (
                      <div key={b.id} className="p-3 bg-slate-50 rounded-lg border flex items-center justify-between text-xs">
                        <div>
                          <span className="font-bold text-slate-900">{b.systemBillId} (Inv: {b.billNumber})</span>
                          <p className="text-slate-500 mt-0.5">Due: {b.dueDate} | Status: <strong className="text-slate-800">{b.status}</strong></p>
                        </div>
                        <div className="text-right">
                          <p className="font-bold text-slate-900">₹{b.grandTotal.toLocaleString('en-IN')}</p>
                          <p className="text-rose-600 font-semibold text-[11px]">Balance: ₹{b.balanceAmount.toLocaleString('en-IN')}</p>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          ) : (
            <div className="text-center py-20 text-slate-400">Select a vendor from the left list.</div>
          )}
        </div>
      </div>

      {/* Add Vendor Modal */}
      {showModal && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-2xl max-w-lg w-full p-6 space-y-4 max-h-[90vh] overflow-y-auto">
            <h3 className="text-lg font-bold text-slate-900">Add New Vendor Master</h3>
            <form onSubmit={handleCreate} className="space-y-4">
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Vendor Type</label>
                  <select
                    value={newVend.type}
                    onChange={(e) => setNewVend({ ...newVend, type: e.target.value as any })}
                    className="w-full text-xs border rounded-lg p-2.5"
                  >
                    <option value="Airline">Airline</option>
                    <option value="Hotel">Hotel</option>
                    <option value="DMC">DMC</option>
                    <option value="Transporter">Transporter</option>
                    <option value="Consolidator">Consolidator</option>
                    <option value="Other">Other</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Vendor Name</label>
                  <input
                    type="text"
                    required
                    value={newVend.name || ''}
                    onChange={(e) => setNewVend({ ...newVend, name: e.target.value })}
                    className="w-full text-xs border rounded-lg p-2.5"
                    placeholder="Company name"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Contact Person</label>
                  <input
                    type="text"
                    value={newVend.contactPerson || ''}
                    onChange={(e) => setNewVend({ ...newVend, contactPerson: e.target.value })}
                    className="w-full text-xs border rounded-lg p-2.5"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Mobile</label>
                  <input
                    type="text"
                    value={newVend.mobile || ''}
                    onChange={(e) => setNewVend({ ...newVend, mobile: e.target.value })}
                    className="w-full text-xs border rounded-lg p-2.5"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Email</label>
                <input
                  type="email"
                  required
                  value={newVend.email || ''}
                  onChange={(e) => setNewVend({ ...newVend, email: e.target.value })}
                  className="w-full text-xs border rounded-lg p-2.5"
                />
              </div>

              <div className="border-t pt-3 space-y-3">
                <h4 className="font-bold text-xs text-slate-900">Bank Details for Disbursal</h4>
                <div className="grid grid-cols-2 gap-4">
                  <input
                    type="text"
                    placeholder="Bank Name"
                    value={newVend.bankDetails?.bankName || ''}
                    onChange={(e) => setNewVend({ ...newVend, bankDetails: { ...newVend.bankDetails!, bankName: e.target.value } })}
                    className="text-xs border rounded-lg p-2"
                  />
                  <input
                    type="text"
                    placeholder="Account Number"
                    value={newVend.bankDetails?.accountNumber || ''}
                    onChange={(e) => setNewVend({ ...newVend, bankDetails: { ...newVend.bankDetails!, accountNumber: e.target.value } })}
                    className="text-xs border rounded-lg p-2"
                  />
                  <input
                    type="text"
                    placeholder="IFSC Code"
                    value={newVend.bankDetails?.ifsc || ''}
                    onChange={(e) => setNewVend({ ...newVend, bankDetails: { ...newVend.bankDetails!, ifsc: e.target.value } })}
                    className="text-xs border rounded-lg p-2"
                  />
                  <input
                    type="text"
                    placeholder="Beneficiary Name"
                    value={newVend.bankDetails?.beneficiaryName || ''}
                    onChange={(e) => setNewVend({ ...newVend, bankDetails: { ...newVend.bankDetails!, beneficiaryName: e.target.value } })}
                    className="text-xs border rounded-lg p-2"
                  />
                </div>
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
                  Save Vendor
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
