import React from 'react';
import {
  LayoutDashboard,
  Users,
  Compass,
  FileText,
  Briefcase,
  Receipt,
  Truck,
  CreditCard,
  PieChart,
  FileSpreadsheet,
  History,
  Image,
  Star,
  Award,
  X,
} from 'lucide-react';

export type ActiveTab =
  | 'dashboard'
  | 'calendar'
  | 'itineraries'
  | 'pictorial'
  | 'customers'
  | 'enquiries'
  | 'quotations'
  | 'bookings'
  | 'invoices'
  | 'vendors'
  | 'bills'
  | 'payments'
  | 'accounting'
  | 'feedback'
  | 'kra'
  | 'audit';

interface SidebarProps {
  activeTab: ActiveTab;
  onTabChange: (tab: ActiveTab) => void;
  pendingBillsCount: number;
  pendingPaymentCount: number;
  isOpen: boolean;
  onClose: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({
  activeTab,
  onTabChange,
  pendingBillsCount,
  pendingPaymentCount,
  isOpen,
  onClose,
}) => {
  const menuItems = [
    { id: 'dashboard' as ActiveTab, label: 'Dashboard', icon: LayoutDashboard },
    { id: 'calendar' as ActiveTab, label: 'Tour Calendar', icon: Compass },
    { id: 'itineraries' as ActiveTab, label: 'Itinerary Builder', icon: FileText },
    { id: 'pictorial' as ActiveTab, label: 'Pictorial Brochure', icon: Image },
    { id: 'customers' as ActiveTab, label: 'Customers', icon: Users },
    { id: 'enquiries' as ActiveTab, label: 'Enquiries Pipeline', icon: Compass },
    { id: 'quotations' as ActiveTab, label: 'Quotations', icon: FileText },
    { id: 'bookings' as ActiveTab, label: 'Bookings & Services', icon: Briefcase },
    { id: 'invoices' as ActiveTab, label: 'Invoices & Receipts', icon: Receipt },
    { id: 'vendors' as ActiveTab, label: 'Vendor Masters', icon: Truck },
    {
      id: 'bills' as ActiveTab,
      label: 'Vendor Bills & Inbox',
      icon: FileSpreadsheet,
      badge: pendingBillsCount > 0 ? pendingBillsCount : undefined,
    },
    {
      id: 'payments' as ActiveTab,
      label: 'Payment Queue',
      icon: CreditCard,
      badge: pendingPaymentCount > 0 ? pendingPaymentCount : undefined,
    },
    { id: 'accounting' as ActiveTab, label: 'Accounts & Reports', icon: PieChart },
    { id: 'feedback' as ActiveTab, label: 'Customer Feedback', icon: Star },
    { id: 'kra' as ActiveTab, label: 'Employee KRA Scorecard', icon: Award },
    { id: 'audit' as ActiveTab, label: 'Audit Trail', icon: History },
  ];

  return (
    <>
      {/* Backdrop for mobile */}
      {isOpen && (
        <div
          onClick={onClose}
          className="fixed inset-0 bg-slate-950/60 backdrop-blur-xs z-40 md:hidden"
        />
      )}

      <aside
        className={`fixed md:relative inset-y-0 left-0 z-50 w-64 bg-slate-900 border-r border-slate-800 min-h-[calc(100vh-4rem)] p-4 flex flex-col justify-between transform transition-transform duration-200 ease-in-out ${
          isOpen ? 'translate-x-0' : '-translate-x-full md:translate-x-0'
        }`}
      >
        <div className="flex items-center justify-between pb-3 mb-2 border-b border-slate-800 md:hidden">
          <span className="font-bold text-xs text-slate-300 uppercase">Navigation Menu</span>
          <button onClick={onClose} className="p-1 text-slate-400 hover:text-white">
            <X className="w-5 h-5" />
          </button>
        </div>

        <nav className="space-y-1 overflow-y-auto flex-1 pr-1">
          {menuItems.map((item) => {
            const Icon = item.icon;
            const isActive = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => {
                  onTabChange(item.id);
                  onClose();
                }}
                className={`w-full flex items-center justify-between px-3 py-2.5 rounded-lg text-xs sm:text-sm font-medium transition ${
                  isActive
                    ? 'bg-indigo-600 text-white shadow-md'
                    : 'text-slate-400 hover:bg-slate-800 hover:text-white'
                }`}
              >
                <div className="flex items-center space-x-3">
                  <Icon className={`w-4 h-4 sm:w-5 sm:h-5 ${isActive ? 'text-white' : 'text-slate-400'}`} />
                  <span>{item.label}</span>
                </div>
                {item.badge !== undefined && (
                  <span className="bg-amber-500 text-slate-950 font-bold text-xs px-2 py-0.5 rounded-full">
                    {item.badge}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        <div className="pt-4 border-t border-slate-800 text-[11px] text-slate-500 text-center mt-2">
          <p>Travel Doc CRM v2.6</p>
          <p className="mt-0.5">Asia/Kolkata Timezone</p>
        </div>
      </aside>
    </>
  );
};
