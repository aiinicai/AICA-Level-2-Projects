import React, { useState } from 'react';
import { Enquiry, Customer, EnquiryStage, ServiceType } from '../../types';
import { Compass, Plus, Calendar, User, Clock, ArrowRight, CheckCircle, AlertTriangle } from 'lucide-react';

interface EnquiryPipelineProps {
  enquiries: Enquiry[];
  customers: Customer[];
  onSaveEnquiry: (enquiry: Enquiry) => void;
  onConvertToBooking: (enquiry: Enquiry) => void;
}

const stages: EnquiryStage[] = ['New', 'In Progress', 'Quoted', 'Confirmed', 'Lost', 'Cancelled'];

export const EnquiryPipeline: React.FC<EnquiryPipelineProps> = ({
  enquiries,
  customers,
  onSaveEnquiry,
  onConvertToBooking,
}) => {
  const [showModal, setShowModal] = useState(false);
  const [newEnq, setNewEnq] = useState<Partial<Enquiry>>({
    serviceType: 'Holiday Package',
    destination: '',
    travelStartDate: '2026-06-01',
    travelEndDate: '2026-06-07',
    travellerCount: 2,
    budget: 350000,
    source: 'Website',
    assignedExecutive: 'Demo Executive A',
    stage: 'New',
    nextFollowUpDate: new Date().toISOString().split('T')[0],
    notes: '',
  });
  const [selectedCustomerId, setSelectedCustomerId] = useState(customers[0]?.id || '');

  const handleCreate = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newEnq.destination || !selectedCustomerId) return;
    const enquiry: Enquiry = {
      id: `enq-${Date.now()}`,
      enquiryNumber: `ENQ-2026-${Math.floor(100 + Math.random() * 900)}`,
      customerId: selectedCustomerId,
      serviceType: newEnq.serviceType as ServiceType || 'Holiday Package',
      destination: newEnq.destination || '',
      travelStartDate: newEnq.travelStartDate || '',
      travelEndDate: newEnq.travelEndDate || '',
      travellerCount: Number(newEnq.travellerCount) || 1,
      budget: Number(newEnq.budget) || 0,
      source: newEnq.source || 'Website',
      assignedExecutive: newEnq.assignedExecutive || 'Demo Executive A',
      stage: newEnq.stage as EnquiryStage || 'New',
      nextFollowUpDate: newEnq.nextFollowUpDate || new Date().toISOString().split('T')[0],
      notes: newEnq.notes || '',
      createdAt: new Date().toISOString().split('T')[0],
    };
    onSaveEnquiry(enquiry);
    setShowModal(false);
  };

  const handleStageChange = (enq: Enquiry, stage: EnquiryStage) => {
    onSaveEnquiry({ ...enq, stage });
  };

  const today = new Date().toISOString().split('T')[0];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-slate-900 tracking-tight">Enquiry Pipeline</h2>
          <p className="text-sm text-slate-600">Track flight, hotel, and holiday package leads from initial contact to booking conversion.</p>
        </div>
        <button
          onClick={() => setShowModal(true)}
          className="bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold px-4 py-2.5 rounded-lg shadow transition flex items-center space-x-2"
        >
          <Plus className="w-4 h-4" />
          <span>New Enquiry</span>
        </button>
      </div>

      {/* Kanban Stages Grid */}
      <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-6 gap-4">
        {stages.map((stage) => {
          const stageEnquiries = enquiries.filter((e) => e.stage === stage);
          return (
            <div key={stage} className="bg-slate-50 rounded-xl border border-slate-200 p-3 flex flex-col min-h-[500px]">
              <div className="flex items-center justify-between pb-3 mb-3 border-b border-slate-200">
                <span className="font-bold text-xs text-slate-900">{stage}</span>
                <span className="bg-slate-200 text-slate-800 text-[10px] font-bold px-2 py-0.5 rounded-full">
                  {stageEnquiries.length}
                </span>
              </div>

              <div className="space-y-3 flex-1 overflow-y-auto">
                {stageEnquiries.map((enq) => {
                  const cust = customers.find((c) => c.id === enq.customerId);
                  const isOverdue = enq.nextFollowUpDate < today && stage !== 'Confirmed' && stage !== 'Lost' && stage !== 'Cancelled';
                  return (
                    <div
                      key={enq.id}
                      className={`bg-white p-3 rounded-lg border shadow-sm space-y-2 relative transition ${
                        isOverdue ? 'border-rose-300 bg-rose-50/30' : 'border-slate-200 hover:border-indigo-300'
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-xs text-slate-900">{enq.enquiryNumber}</span>
                        <span className="text-[10px] bg-indigo-50 text-indigo-700 px-2 py-0.5 rounded font-medium">
                          {enq.serviceType}
                        </span>
                      </div>

                      <div>
                        <p className="text-xs font-semibold text-slate-800">{cust?.name || 'Customer'}</p>
                        <p className="text-xs text-indigo-600 font-medium">{enq.destination}</p>
                      </div>

                      <div className="text-[11px] text-slate-500 space-y-0.5 pt-1 border-t border-slate-100">
                        <div className="flex items-center justify-between">
                          <span>Budget:</span>
                          <span className="font-bold text-slate-800">₹{enq.budget.toLocaleString('en-IN')}</span>
                        </div>
                        <div className="flex items-center justify-between">
                          <span>Pax:</span>
                          <span>{enq.travellerCount} travellers</span>
                        </div>
                        <div className="flex items-center justify-between">
                          <span>Executive:</span>
                          <span className="truncate max-w-[100px]">{enq.assignedExecutive}</span>
                        </div>
                      </div>

                      {isOverdue && (
                        <div className="flex items-center text-[10px] text-rose-600 font-semibold bg-rose-100 px-2 py-1 rounded">
                          <AlertTriangle className="w-3 h-3 mr-1" />
                          <span>Follow-up overdue: {enq.nextFollowUpDate}</span>
                        </div>
                      )}

                      <div className="pt-2 border-t border-slate-100 flex items-center justify-between text-[11px]">
                        <select
                          value={enq.stage}
                          onChange={(e) => handleStageChange(enq, e.target.value as EnquiryStage)}
                          className="bg-slate-100 border border-slate-200 rounded px-1.5 py-1 text-[10px] text-slate-700 font-medium"
                        >
                          {stages.map((s) => (
                            <option key={s} value={s}>{s}</option>
                          ))}
                        </select>

                        {enq.stage === 'Quoted' && (
                          <button
                            onClick={() => onConvertToBooking(enq)}
                            className="bg-emerald-600 hover:bg-emerald-700 text-white font-bold px-2 py-1 rounded text-[10px] flex items-center shadow"
                          >
                            <span>Convert</span>
                            <ArrowRight className="w-3 h-3 ml-1" />
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>

      {/* New Enquiry Modal */}
      {showModal && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-2xl max-w-lg w-full p-6 space-y-4">
            <h3 className="text-lg font-bold text-slate-900">Create Travel Enquiry</h3>
            <form onSubmit={handleCreate} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Customer</label>
                <select
                  value={selectedCustomerId}
                  onChange={(e) => setSelectedCustomerId(e.target.value)}
                  className="w-full text-xs border border-slate-200 rounded-lg p-2.5 focus:ring-2 focus:ring-indigo-500"
                >
                  {customers.map((c) => (
                    <option key={c.id} value={c.id}>{c.name} ({c.email})</option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Service Type</label>
                  <select
                    value={newEnq.serviceType}
                    onChange={(e) => setNewEnq({ ...newEnq, serviceType: e.target.value as ServiceType })}
                    className="w-full text-xs border border-slate-200 rounded-lg p-2.5"
                  >
                    <option value="Holiday Package">Holiday Package</option>
                    <option value="Flight">Flight</option>
                    <option value="Hotel">Hotel</option>
                    <option value="Visa">Visa</option>
                    <option value="Transfer">Transfer</option>
                    <option value="Insurance">Insurance</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Destination</label>
                  <input
                    type="text"
                    required
                    value={newEnq.destination || ''}
                    onChange={(e) => setNewEnq({ ...newEnq, destination: e.target.value })}
                    className="w-full text-xs border border-slate-200 rounded-lg p-2.5"
                    placeholder="e.g. Dubai, Switzerland"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Travel Start Date</label>
                  <input
                    type="date"
                    required
                    value={newEnq.travelStartDate || ''}
                    onChange={(e) => setNewEnq({ ...newEnq, travelStartDate: e.target.value })}
                    className="w-full text-xs border border-slate-200 rounded-lg p-2.5"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Travel End Date</label>
                  <input
                    type="date"
                    required
                    value={newEnq.travelEndDate || ''}
                    onChange={(e) => setNewEnq({ ...newEnq, travelEndDate: e.target.value })}
                    className="w-full text-xs border border-slate-200 rounded-lg p-2.5"
                  />
                </div>
              </div>

              <div className="grid grid-cols-3 gap-4">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Travellers (Pax)</label>
                  <input
                    type="number"
                    min="1"
                    value={newEnq.travellerCount || 1}
                    onChange={(e) => setNewEnq({ ...newEnq, travellerCount: Number(e.target.value) })}
                    className="w-full text-xs border border-slate-200 rounded-lg p-2.5"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Budget (₹)</label>
                  <input
                    type="number"
                    value={newEnq.budget || 0}
                    onChange={(e) => setNewEnq({ ...newEnq, budget: Number(e.target.value) })}
                    className="w-full text-xs border border-slate-200 rounded-lg p-2.5"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Next Follow-up</label>
                  <input
                    type="date"
                    value={newEnq.nextFollowUpDate || ''}
                    onChange={(e) => setNewEnq({ ...newEnq, nextFollowUpDate: e.target.value })}
                    className="w-full text-xs border border-slate-200 rounded-lg p-2.5"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Source</label>
                  <input
                    type="text"
                    value={newEnq.source || ''}
                    onChange={(e) => setNewEnq({ ...newEnq, source: e.target.value })}
                    className="w-full text-xs border border-slate-200 rounded-lg p-2.5"
                    placeholder="Website, Referral..."
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Assigned Executive</label>
                  <input
                    type="text"
                    value={newEnq.assignedExecutive || ''}
                    onChange={(e) => setNewEnq({ ...newEnq, assignedExecutive: e.target.value })}
                    className="w-full text-xs border border-slate-200 rounded-lg p-2.5"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Notes / Requirements</label>
                <textarea
                  rows={3}
                  value={newEnq.notes || ''}
                  onChange={(e) => setNewEnq({ ...newEnq, notes: e.target.value })}
                  className="w-full text-xs border border-slate-200 rounded-lg p-2.5"
                  placeholder="Hotel preferences, flight class..."
                ></textarea>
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
                  Save Enquiry
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
