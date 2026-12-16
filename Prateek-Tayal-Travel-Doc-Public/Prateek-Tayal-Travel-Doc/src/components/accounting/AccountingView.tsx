import React, { useState } from 'react';
import { Account, JournalEntry } from '../../types';
import { PieChart, BookOpen, Scale, FileSpreadsheet, Plus } from 'lucide-react';

interface AccountingViewProps {
  accounts: Account[];
  journalEntries: JournalEntry[];
}

export const AccountingView: React.FC<AccountingViewProps> = ({ accounts, journalEntries }) => {
  const [activeTab, setActiveTab] = useState<'chart' | 'journal' | 'trial' | 'pnl' | 'bs' | 'gst'>('pnl');

  const totalAssets = accounts.filter((a) => a.type === 'Asset').reduce((s, a) => s + a.balance, 0);
  const totalLiabilities = accounts.filter((a) => a.type === 'Liability').reduce((s, a) => s + a.balance, 0);
  const totalRevenue = accounts.filter((a) => a.type === 'Revenue').reduce((s, a) => s + a.balance, 0);
  const totalExpenses = accounts.filter((a) => a.type === 'Direct Expense' || a.type === 'Indirect Expense').reduce((s, a) => s + a.balance, 0);
  const netProfit = totalRevenue - totalExpenses;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-slate-900 tracking-tight">Double-Entry Accounting & Financial Reports</h2>
          <p className="text-sm text-slate-600">Chart of accounts, day book journal entries, trial balance, P&L statement, and balance sheet.</p>
        </div>
      </div>

      {/* Subtabs */}
      <div className="flex space-x-2 border-b border-slate-200 pb-3">
        {[
          { id: 'pnl', label: 'Profit & Loss Statement', icon: PieChart },
          { id: 'bs', label: 'Balance Sheet', icon: Scale },
          { id: 'trial', label: 'Trial Balance', icon: FileSpreadsheet },
          { id: 'chart', label: 'Chart of Accounts', icon: BookOpen },
          { id: 'journal', label: 'Day Book & Journal', icon: FileSpreadsheet },
          { id: 'gst', label: 'Monthly GST Return (JSON)', icon: FileSpreadsheet },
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

      {/* P&L Statement */}
      {activeTab === 'pnl' && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-6 max-w-3xl">
          <div className="border-b pb-4">
            <h3 className="text-lg font-bold text-slate-900">Profit & Loss Statement</h3>
            <p className="text-xs text-slate-500">For the period ended March 2026 | Travel Doc Demo Agency</p>
          </div>

          <div className="space-y-4 text-xs">
            <div>
              <h4 className="font-bold text-slate-700 uppercase tracking-wider mb-2">Operating Revenues</h4>
              {accounts.filter((a) => a.type === 'Revenue').map((acc) => (
                <div key={acc.id} className="flex justify-between py-1.5 border-b border-slate-100">
                  <span>{acc.code} - {acc.name}</span>
                  <span className="font-bold text-slate-900">₹{acc.balance.toLocaleString('en-IN')}</span>
                </div>
              ))}
              <div className="flex justify-between py-2 font-bold text-slate-900 border-t mt-1">
                <span>Total Revenue</span>
                <span>₹{totalRevenue.toLocaleString('en-IN')}</span>
              </div>
            </div>

            <div className="pt-4">
              <h4 className="font-bold text-slate-700 uppercase tracking-wider mb-2">Operating & Direct Expenses</h4>
              {accounts.filter((a) => a.type === 'Direct Expense' || a.type === 'Indirect Expense').map((acc) => (
                <div key={acc.id} className="flex justify-between py-1.5 border-b border-slate-100">
                  <span>{acc.code} - {acc.name}</span>
                  <span className="font-bold text-slate-900">₹{acc.balance.toLocaleString('en-IN')}</span>
                </div>
              ))}
              <div className="flex justify-between py-2 font-bold text-slate-900 border-t mt-1">
                <span>Total Expenses</span>
                <span>₹{totalExpenses.toLocaleString('en-IN')}</span>
              </div>
            </div>

            <div className="bg-indigo-50 p-4 rounded-xl border border-indigo-100 flex justify-between items-center text-sm font-bold text-indigo-900 pt-3">
              <span>Net Operating Profit</span>
              <span className="text-emerald-700 text-lg">₹{netProfit.toLocaleString('en-IN')}</span>
            </div>
          </div>
        </div>
      )}

      {/* Balance Sheet */}
      {activeTab === 'bs' && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-6 max-w-3xl">
          <div className="border-b pb-4">
            <h3 className="text-lg font-bold text-slate-900">Balance Sheet</h3>
            <p className="text-xs text-slate-500">As of March 2026 | Travel Doc Demo Agency</p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-6 text-xs">
            <div className="space-y-4">
              <h4 className="font-bold text-slate-700 uppercase tracking-wider">Assets</h4>
              {accounts.filter((a) => a.type === 'Asset').map((acc) => (
                <div key={acc.id} className="flex justify-between py-1.5 border-b border-slate-100">
                  <span>{acc.name}</span>
                  <span className="font-bold">₹{acc.balance.toLocaleString('en-IN')}</span>
                </div>
              ))}
              <div className="flex justify-between py-2 font-bold border-t">
                <span>Total Assets</span>
                <span>₹{totalAssets.toLocaleString('en-IN')}</span>
              </div>
            </div>

            <div className="space-y-4">
              <h4 className="font-bold text-slate-700 uppercase tracking-wider">Liabilities & Equity</h4>
              {accounts.filter((a) => a.type === 'Liability' || a.type === 'Equity').map((acc) => (
                <div key={acc.id} className="flex justify-between py-1.5 border-b border-slate-100">
                  <span>{acc.name}</span>
                  <span className="font-bold">₹{acc.balance.toLocaleString('en-IN')}</span>
                </div>
              ))}
              <div className="flex justify-between py-2 font-bold border-t">
                <span>Total Liabilities & Equity</span>
                <span>₹{(totalLiabilities + 5000000 + netProfit).toLocaleString('en-IN')}</span>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Trial Balance */}
      {activeTab === 'trial' && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4 max-w-4xl">
          <h3 className="text-lg font-bold text-slate-900">Trial Balance</h3>
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 text-slate-700 uppercase">
                <tr>
                  <th className="p-3">Code</th>
                  <th className="p-3">Account Name</th>
                  <th className="p-3">Type</th>
                  <th className="p-3 text-right">Debit (₹)</th>
                  <th className="p-3 text-right">Credit (₹)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {accounts.map((acc) => {
                  const isDebit = acc.type === 'Asset' || acc.type === 'Direct Expense' || acc.type === 'Indirect Expense';
                  return (
                    <tr key={acc.id} className="hover:bg-slate-50">
                      <td className="p-3 font-semibold">{acc.code}</td>
                      <td className="p-3 font-medium text-slate-900">{acc.name}</td>
                      <td className="p-3 text-slate-500">{acc.type}</td>
                      <td className="p-3 text-right font-bold">{isDebit ? `₹${acc.balance.toLocaleString('en-IN')}` : '-'}</td>
                      <td className="p-3 text-right font-bold">{!isDebit ? `₹${acc.balance.toLocaleString('en-IN')}` : '-'}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Chart of Accounts */}
      {activeTab === 'chart' && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4 max-w-4xl">
          <h3 className="text-lg font-bold text-slate-900">Configurable Chart of Accounts</h3>
          <div className="space-y-2">
            {accounts.map((acc) => (
              <div key={acc.id} className="p-3 bg-slate-50 rounded-lg border flex items-center justify-between text-xs">
                <div>
                  <span className="font-bold text-slate-900">{acc.code} - {acc.name}</span>
                  <p className="text-slate-500 mt-0.5">Type: {acc.type}</p>
                </div>
                <span className="font-bold text-slate-800">₹{acc.balance.toLocaleString('en-IN')}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Day Book */}
      {activeTab === 'journal' && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4 max-w-4xl">
          <h3 className="text-lg font-bold text-slate-900">Day Book & Journal Entries</h3>
          <div className="space-y-3">
            {journalEntries.map((je) => (
              <div key={je.id} className="p-4 bg-slate-50 rounded-xl border space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-slate-900">{je.entryNumber} ({je.referenceType})</span>
                  <span className="text-slate-500">{je.date}</span>
                </div>
                <p className="text-slate-700">{je.description}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Monthly GST Return JSON Export */}
      {activeTab === 'gst' && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-6 max-w-2xl">
          <div className="border-b pb-4">
            <h3 className="text-lg font-bold text-slate-900">Monthly GST Return (GSTR-1 / GSTR-3B JSON)</h3>
            <p className="text-xs text-slate-500">Generate an illustrative GST JSON export (demo only; not a filing-ready return).</p>
          </div>

          <div className="space-y-4 text-xs">
            <div className="bg-slate-50 p-4 rounded-xl border space-y-2">
              <p>Company GSTIN: <strong className="text-slate-900">DEMO-GSTIN</strong></p>
              <p>Return Period: <strong className="text-slate-900">March 2026</strong></p>
              <p>Total Outward Taxable Supplies: <strong className="text-indigo-600">₹12,40,000</strong></p>
              <p>Total GST Collected (Output Tax): <strong className="text-indigo-600">₹2,23,200</strong></p>
            </div>

            <button
              onClick={() => {
                const gstData = {
                  gstin: 'DEMO-GSTIN',
                  returnPeriod: '03-2026',
                  filingType: 'GSTR-1',
                  outwardSuppliesSummary: {
                    totalTaxableValue: 1240000,
                    totalTaxCollected: 223200,
                    invoiceCount: 1,
                  },
                  b2bInvoices: [
                    {
                      invoiceNumber: 'INV-2026-001',
                      date: '2026-03-04',
                      customerGstin: 'DEMO-GSTIN-A',
                      taxableValue: 1240000,
                      gstRate: 18,
                      taxAmount: 223200,
                      total: 1463200,
                    },
                  ],
                };
                const blob = new Blob([JSON.stringify(gstData, null, 2)], { type: 'application/json' });
                const url = URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = 'GSTR1_March_2026.json';
                a.click();
              }}
              className="w-full bg-indigo-600 hover:bg-indigo-700 text-white font-semibold py-3 rounded-xl shadow transition flex items-center justify-center space-x-2"
            >
              <span>Download Monthly GST Return JSON</span>
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
