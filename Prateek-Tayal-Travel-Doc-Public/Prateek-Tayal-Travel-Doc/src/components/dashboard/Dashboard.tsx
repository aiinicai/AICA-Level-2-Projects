import React from 'react';
import {
  Enquiry,
  Booking,
  Invoice,
  VendorBill,
  Customer,
  Vendor,
} from '../../types';
import {
  Compass,
  Briefcase,
  AlertCircle,
  FileSpreadsheet,
  CreditCard,
  TrendingUp,
  CheckCircle,
  Clock,
} from 'lucide-react';

interface DashboardProps {
  enquiries: Enquiry[];
  bookings: Booking[];
  invoices: Invoice[];
  vendorBills: VendorBill[];
  customers: Customer[];
  vendors: Vendor[];
  onNavigate: (tab: any) => void;
}

export const Dashboard: React.FC<DashboardProps> = ({
  enquiries,
  bookings,
  invoices,
  vendorBills,
  customers,
  vendors,
  onNavigate,
}) => {
  const openEnquiries = enquiries.filter((e) => e.stage !== 'Confirmed' && e.stage !== 'Lost' && e.stage !== 'Cancelled').length;
  const pendingFollowUps = enquiries.filter((e) => e.nextFollowUpDate <= new Date().toISOString().split('T')[0] && e.stage !== 'Confirmed').length;
  const totalReceivables = invoices.reduce((acc, inv) => acc + inv.balanceDue, 0);
  const pendingReviewBills = vendorBills.filter((b) => b.status === 'Submitted' || b.status === 'Under Finance Review');
  const approvedBillsDue = vendorBills.filter((b) => b.status === 'Approved' || b.status === 'Part Paid');
  const totalPayables = approvedBillsDue.reduce((acc, b) => acc + b.balanceAmount, 0);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-slate-900 tracking-tight">Executive Dashboard</h2>
          <p className="text-sm text-slate-600">Daily travel operations, financial pipeline, and approvals overview.</p>
        </div>
        <div className="flex space-x-3">
          <button
            onClick={() => onNavigate('enquiries')}
            className="bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold px-4 py-2 rounded-lg shadow transition"
          >
            + New Enquiry
          </button>
          <button
            onClick={() => onNavigate('bills')}
            className="bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold px-4 py-2 rounded-lg shadow transition"
          >
            Review Vendor Bills ({pendingReviewBills.length})
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div
          onClick={() => onNavigate('enquiries')}
          className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm hover:border-indigo-500 cursor-pointer transition"
        >
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs font-medium text-slate-500">Open Enquiries</p>
              <h3 className="text-2xl font-bold text-slate-900 mt-1">{openEnquiries}</h3>
            </div>
            <div className="bg-indigo-50 text-indigo-600 p-3 rounded-lg">
              <Compass className="w-6 h-6" />
            </div>
          </div>
          <div className="mt-3 flex items-center text-xs text-amber-600 font-medium">
            <Clock className="w-3.5 h-3.5 mr-1" />
            <span>{pendingFollowUps} follow-ups due today</span>
          </div>
        </div>

        <div
          onClick={() => onNavigate('bookings')}
          className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm hover:border-indigo-500 cursor-pointer transition"
        >
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs font-medium text-slate-500">Confirmed Bookings</p>
              <h3 className="text-2xl font-bold text-slate-900 mt-1">{bookings.length}</h3>
            </div>
            <div className="bg-emerald-50 text-emerald-600 p-3 rounded-lg">
              <Briefcase className="w-6 h-6" />
            </div>
          </div>
          <div className="mt-3 flex items-center text-xs text-emerald-600 font-medium">
            <CheckCircle className="w-3.5 h-3.5 mr-1" />
            <span>100% supplier confirmed</span>
          </div>
        </div>

        <div
          onClick={() => onNavigate('invoices')}
          className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm hover:border-indigo-500 cursor-pointer transition"
        >
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs font-medium text-slate-500">Customer Receivables</p>
              <h3 className="text-2xl font-bold text-slate-900 mt-1">₹{totalReceivables.toLocaleString('en-IN')}</h3>
            </div>
            <div className="bg-blue-50 text-blue-600 p-3 rounded-lg">
              <TrendingUp className="w-6 h-6" />
            </div>
          </div>
          <div className="mt-3 text-xs text-slate-500">
            <span>{invoices.filter((i) => i.balanceDue > 0).length} unpaid customer invoices</span>
          </div>
        </div>

        <div
          onClick={() => onNavigate('bills')}
          className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm hover:border-indigo-500 cursor-pointer transition"
        >
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs font-medium text-slate-500">Vendor Payables Due</p>
              <h3 className="text-2xl font-bold text-slate-900 mt-1">₹{totalPayables.toLocaleString('en-IN')}</h3>
            </div>
            <div className="bg-amber-50 text-amber-600 p-3 rounded-lg">
              <CreditCard className="w-6 h-6" />
            </div>
          </div>
          <div className="mt-3 flex items-center text-xs text-amber-700 font-medium">
            <AlertCircle className="w-3.5 h-3.5 mr-1" />
            <span>{approvedBillsDue.length} approved bills awaiting payment</span>
          </div>
        </div>
      </div>

      {/* Two Workflow Summaries */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Workflow 1: Enquiry to Invoice */}
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6">
          <div className="flex items-center justify-between mb-4">
            <h3 className="font-bold text-slate-900 flex items-center">
              <Compass className="w-5 h-5 text-indigo-600 mr-2" />
              Customer Workflow (Enquiry → Invoice)
            </h3>
            <button
              onClick={() => onNavigate('enquiries')}
              className="text-xs font-medium text-indigo-600 hover:text-indigo-800"
            >
              View All →
            </button>
          </div>
          <div className="space-y-3">
            {enquiries.slice(0, 4).map((enq) => {
              const cust = customers.find((c) => c.id === enq.customerId);
              return (
                <div key={enq.id} className="flex items-center justify-between p-3 bg-slate-50 rounded-lg border border-slate-100">
                  <div>
                    <div className="flex items-center space-x-2">
                      <span className="font-semibold text-xs text-slate-900">{enq.enquiryNumber}</span>
                      <span className="text-xs text-slate-500">• {cust?.name || 'Customer'}</span>
                    </div>
                    <p className="text-xs text-slate-600 mt-0.5">{enq.destination} ({enq.serviceType})</p>
                  </div>
                  <span className={`text-[10px] font-bold px-2.5 py-1 rounded-full ${
                    enq.stage === 'Confirmed' ? 'bg-emerald-100 text-emerald-800' :
                    enq.stage === 'Quoted' ? 'bg-blue-100 text-blue-800' : 'bg-amber-100 text-amber-800'
                  }`}>
                    {enq.stage}
                  </span>
                </div>
              );
            })}
          </div>
        </div>

        {/* Workflow 2: Vendor Bill to Payment */}
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6">
          <div className="flex items-center justify-between mb-4">
            <h3 className="font-bold text-slate-900 flex items-center">
              <FileSpreadsheet className="w-5 h-5 text-indigo-600 mr-2" />
              Vendor Workflow (Bill Entry → Finance Approval → Payment)
            </h3>
            <button
              onClick={() => onNavigate('bills')}
              className="text-xs font-medium text-indigo-600 hover:text-indigo-800"
            >
              View Inbox →
            </button>
          </div>
          <div className="space-y-3">
            {vendorBills.slice(0, 4).map((bill) => {
              const vend = vendors.find((v) => v.id === bill.vendorId);
              return (
                <div key={bill.id} className="flex items-center justify-between p-3 bg-slate-50 rounded-lg border border-slate-100">
                  <div>
                    <div className="flex items-center space-x-2">
                      <span className="font-semibold text-xs text-slate-900">{bill.systemBillId}</span>
                      <span className="text-xs text-slate-500">• {vend?.name || 'Vendor'}</span>
                    </div>
                    <p className="text-xs text-slate-600 mt-0.5">₹{bill.grandTotal.toLocaleString('en-IN')} (Due: {bill.dueDate})</p>
                  </div>
                  <span className={`text-[10px] font-bold px-2.5 py-1 rounded-full ${
                    bill.status === 'Paid' ? 'bg-emerald-100 text-emerald-800' :
                    bill.status === 'Approved' ? 'bg-blue-100 text-blue-800' :
                    bill.status === 'Part Paid' ? 'bg-indigo-100 text-indigo-800' : 'bg-amber-100 text-amber-800'
                  }`}>
                    {bill.status}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
};
