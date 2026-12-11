import React, {useRef, useState} from 'react';
import {
  Upload,
  Download,
  Plus,
  Trash2,
  Search,
  CheckCircle2,
  AlertTriangle,
} from 'lucide-react';
import {
  ACCOUNT_GROUPS,
  AccountGroup,
  BudgetPnLMap,
  CurrencyMode,
  TrialBalanceRow,
} from '../types/finance';
import {SAMPLE_DATASETS} from '../data/sampleDatasets';
import {formatMoney} from '../utils/accountingEngine';
import {
  downloadMonthlyTBWithBudgetExcel,
  downloadTrialBalanceExcel,
  parseTrialBalanceFile,
} from '../utils/excelParser';

interface TrialBalanceViewProps {
  rows: TrialBalanceRow[];
  budget: BudgetPnLMap;
  currency: CurrencyMode;
  activeDatasetId: string;
  onSelectSample: (datasetId: string) => void;
  onUploadRows: (
    rows: TrialBalanceRow[],
    filename: string,
    hasMonthly: boolean,
    parsedBudget?: BudgetPnLMap
  ) => void;
  onUpdateRowGroup: (id: string, group: AccountGroup) => void;
  onUpdateRowAmount: (id: string, field: 'debit' | 'credit', val: number) => void;
  onAddRow: (row: TrialBalanceRow) => void;
  onDeleteRow: (id: string) => void;
}

export const TrialBalanceView: React.FC<TrialBalanceViewProps> = ({
  rows,
  budget,
  currency,
  activeDatasetId,
  onSelectSample,
  onUploadRows,
  onUpdateRowGroup,
  onUpdateRowAmount,
  onAddRow,
  onDeleteRow,
}) => {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [search, setSearch] = useState('');
  const [groupFilter, setGroupFilter] = useState<string>('ALL');
  const [uploadStatus, setUploadStatus] = useState<{
    type: 'success' | 'error' | 'warning';
    message: string;
  } | null>(null);
  const [isDragging, setIsDragging] = useState(false);

  // Quick Add Row State
  const [showAddForm, setShowAddForm] = useState(false);
  const [newCode, setNewCode] = useState('5299');
  const [newName, setNewName] = useState('');
  const [newGroup, setNewGroup] = useState<AccountGroup>(
    'Operating & Admin Expenses'
  );
  const [newDebit, setNewDebit] = useState('0');
  const [newCredit, setNewCredit] = useState('0');

  const totalDebit = rows.reduce((s, r) => s + r.debit, 0);
  const totalCredit = rows.reduce((s, r) => s + r.credit, 0);
  const diff = Math.round(totalDebit - totalCredit);
  const isBalanced = Math.abs(diff) <= 5;

  const filteredRows = rows.filter((r) => {
    const matchesSearch =
      r.ledgerName.toLowerCase().includes(search.toLowerCase()) ||
      r.code.toLowerCase().includes(search.toLowerCase());
    const matchesGroup = groupFilter === 'ALL' || r.group === groupFilter;
    return matchesSearch && matchesGroup;
  });

  const handleFile = async (file: File) => {
    try {
      const parsed = await parseTrialBalanceFile(file);
      onUploadRows(
        parsed.rows,
        file.name,
        parsed.hasMonthlyColumns,
        parsed.parsedBudget
      );
      if (parsed.warnings.length > 0) {
        setUploadStatus({
          type: 'warning',
          message: `Imported ${parsed.rows.length} ledgers from "${file.name}". ${parsed.warnings[0]}`,
        });
      } else {
        setUploadStatus({
          type: 'success',
          message: `Imported ${parsed.rows.length} balanced ledgers from "${file.name}"${
            parsed.hasMonthlyColumns
              ? ' with 12-month Actual columns'
              : ' (annual figures distributed across Apr–Mar)'
          }${
            parsed.hasBudgetColumns
              ? ' and Monthly Budget comparison numbers.'
              : '.'
          }`,
        });
      }
    } catch (err) {
      setUploadStatus({
        type: 'error',
        message:
          err instanceof Error
            ? err.message
            : 'Unable to parse the uploaded Trial Balance file.',
      });
    }
  };

  const handleAddSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    onAddRow({
      id: `manual-${Date.now()}`,
      code: newCode.trim() || '9999',
      ledgerName: newName.trim(),
      group: newGroup,
      debit: Math.max(0, Number(newDebit) || 0),
      credit: Math.max(0, Number(newCredit) || 0),
    });
    setNewName('');
    setNewDebit('0');
    setNewCredit('0');
    setShowAddForm(false);
  };

  return (
    <div className="space-y-5">
      {/* Upload & Sample Switcher Bar */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setIsDragging(false);
            const f = e.dataTransfer.files?.[0];
            if (f) handleFile(f);
          }}
          className={`lg:col-span-7 bg-white border-2 border-dashed rounded-xl p-5 transition-colors flex flex-col justify-between ${
            isDragging
              ? 'border-[#0f766e] bg-[#ecfdf5]'
              : 'border-[#b9d9ce] hover:border-[#0f766e]'
          }`}
        >
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <h3 className="text-base font-semibold text-[#0f2926]">
                Upload Annual or Monthly Trial Balance + Budget (.xlsx, .xls, .csv)
              </h3>
              <p className="text-xs text-slate-600 mt-1 max-w-xl leading-relaxed">
                Supports standard Tally/Zoho Trial Balances (
                <span className="font-medium text-[#0f2926]">
                  Account Code, Ledger Name, Group, Debit, Credit
                </span>
                ) AND monthly comparison columns (
                <span className="font-medium text-[#0369a1]">
                  Apr Actual..Mar Actual + Apr Budget..Mar Budget
                </span>{' '}
                or a second <span className="font-medium">Budget</span> sheet).
              </p>
            </div>
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="inline-flex items-center gap-2 px-4 py-2 text-xs font-semibold text-white bg-[#0f766e] hover:bg-[#0d655e] rounded-lg transition-colors whitespace-nowrap shrink-0"
            >
              <Upload className="w-3.5 h-3.5" />
              <span>Choose Excel / CSV</span>
            </button>
            <input
              ref={fileInputRef}
              type="file"
              accept=".xlsx,.xls,.csv"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) handleFile(file);
                e.target.value = '';
              }}
            />
          </div>

          <div className="mt-4 pt-3 border-t border-[#e6f1ed] flex flex-wrap items-center justify-between gap-3">
            <span className="text-xs text-slate-500">
              Download templates to test or fill your own Monthly TB + Budget:
            </span>
            <div className="flex flex-wrap items-center gap-4">
              <button
                type="button"
                onClick={() =>
                  downloadTrialBalanceExcel(rows, 'ICAI_Sample_Trial_Balance.xlsx')
                }
                className="inline-flex items-center gap-1.5 text-xs font-medium text-[#0f766e] hover:underline whitespace-nowrap shrink-0"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Standard TB (.xlsx)</span>
              </button>
              <button
                type="button"
                onClick={() =>
                  downloadMonthlyTBWithBudgetExcel(
                    rows,
                    budget,
                    'Monthly_Trial_Balance_With_Budget.xlsx'
                  )
                }
                className="inline-flex items-center gap-1.5 text-xs font-medium text-[#0369a1] hover:underline whitespace-nowrap shrink-0"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Monthly TB + Budget (.xlsx)</span>
              </button>
            </div>
          </div>
        </div>

        {/* Sample Datasets & Reconciliation Status */}
        <div className="lg:col-span-5 bg-[#f4fbf8] border border-[#d5e7e1] rounded-xl p-5 flex flex-col justify-between">
          <div>
            <h3 className="text-sm font-semibold text-[#0f2926]">
              Sample Case Entities
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Switch pre-loaded ICAI case studies or test your own file
            </p>
            <div className="mt-3 flex flex-col gap-2">
              {SAMPLE_DATASETS.map((ds) => {
                const active = activeDatasetId === ds.id;
                return (
                  <button
                    key={ds.id}
                    type="button"
                    onClick={() => {
                      setUploadStatus(null);
                      onSelectSample(ds.id);
                    }}
                    className={`text-left px-3.5 py-2.5 rounded-lg border transition-colors ${
                      active
                        ? 'bg-white border-[#0f766e] text-[#0f2926]'
                        : 'bg-[#eef7f3] border-[#d5e7e1] text-slate-700 hover:bg-white'
                    }`}
                  >
                    <div className="text-xs font-semibold">{ds.name}</div>
                    <div className="text-[11px] text-slate-500 mt-0.5">
                      {ds.industry} · {ds.financialYear}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="mt-4 pt-3 border-t border-[#d5e7e1] flex items-center justify-between text-xs">
            <span className="text-slate-600 font-medium">
              Trial Balance Parity
            </span>
            <span
              className={`inline-flex items-center gap-1.5 font-semibold ${
                isBalanced ? 'text-emerald-700' : 'text-red-600'
              }`}
            >
              {isBalanced ? (
                <>
                  <CheckCircle2 className="w-4 h-4" />
                  <span>Balanced (Dr = Cr)</span>
                </>
              ) : (
                <>
                  <AlertTriangle className="w-4 h-4" />
                  <span>Diff: {formatMoney(diff, currency)}</span>
                </>
              )}
            </span>
          </div>
        </div>
      </div>

      {uploadStatus && (
        <div
          className={`px-4 py-3 rounded-lg border text-xs font-medium ${
            uploadStatus.type === 'success'
              ? 'bg-[#ecfdf5] border-emerald-200 text-emerald-800'
              : uploadStatus.type === 'warning'
                ? 'bg-amber-50 border-amber-200 text-amber-800'
                : 'bg-red-50 border-red-200 text-red-700'
          }`}
        >
          {uploadStatus.message}
        </div>
      )}

      {/* Ledger Table & Mapping Controls */}
      <div className="bg-white border border-[#d5e7e1] rounded-xl p-5">
        <div className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-[#e6f1ed]">
          <div>
            <h3 className="text-base font-semibold text-[#0f2926]">
              Trial Balance Ledger Register ({filteredRows.length} accounts)
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Reclassify any ledger head to Schedule III groups or adjust exact INR Debit/Credit balances
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search code or ledger..."
                className="pl-8 pr-3 py-1.5 text-xs bg-[#f7fbf9] border border-[#d5e7e1] rounded-lg focus:outline-none focus:border-[#0f766e] w-48"
              />
            </div>

            <select
              value={groupFilter}
              onChange={(e) => setGroupFilter(e.target.value)}
              className="px-3 py-1.5 text-xs bg-[#f7fbf9] border border-[#d5e7e1] rounded-lg focus:outline-none focus:border-[#0f766e]"
            >
              <option value="ALL">All Schedule III Groups</option>
              {ACCOUNT_GROUPS.map((g) => (
                <option key={g} value={g}>
                  {g}
                </option>
              ))}
            </select>

            <button
              type="button"
              onClick={() => setShowAddForm((v) => !v)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-[#0f766e] bg-[#eef7f3] hover:bg-[#e1f2ea] border border-[#cde3db] rounded-lg transition-colors whitespace-nowrap shrink-0"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Add Ledger</span>
            </button>
          </div>
        </div>

        {showAddForm && (
          <form
            onSubmit={handleAddSubmit}
            className="mt-4 p-4 bg-[#f3f8ff] border border-[#cde0f5] rounded-lg grid grid-cols-1 sm:grid-cols-6 gap-3 items-end"
          >
            <div>
              <label className="block text-[11px] font-medium text-slate-600 mb-1">
                Code
              </label>
              <input
                type="text"
                value={newCode}
                onChange={(e) => setNewCode(e.target.value)}
                className="w-full px-2.5 py-1.5 text-xs bg-white border border-[#cde0f5] rounded-md"
              />
            </div>
            <div className="sm:col-span-2">
              <label className="block text-[11px] font-medium text-slate-600 mb-1">
                Ledger Name
              </label>
              <input
                type="text"
                required
                placeholder="e.g. Consulting Revenue"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                className="w-full px-2.5 py-1.5 text-xs bg-white border border-[#cde0f5] rounded-md"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-slate-600 mb-1">
                Schedule III Group
              </label>
              <select
                value={newGroup}
                onChange={(e) => setNewGroup(e.target.value as AccountGroup)}
                className="w-full px-2 py-1.5 text-xs bg-white border border-[#cde0f5] rounded-md"
              >
                {ACCOUNT_GROUPS.map((g) => (
                  <option key={g} value={g}>
                    {g}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-medium text-slate-600 mb-1">
                Debit (INR)
              </label>
              <input
                type="number"
                min="0"
                value={newDebit}
                onChange={(e) => setNewDebit(e.target.value)}
                className="w-full px-2.5 py-1.5 text-xs font-numeric bg-white border border-[#cde0f5] rounded-md"
              />
            </div>
            <div className="flex items-end gap-2">
              <div className="flex-1">
                <label className="block text-[11px] font-medium text-slate-600 mb-1">
                  Credit (INR)
                </label>
                <input
                  type="number"
                  min="0"
                  value={newCredit}
                  onChange={(e) => setNewCredit(e.target.value)}
                  className="w-full px-2.5 py-1.5 text-xs font-numeric bg-white border border-[#cde0f5] rounded-md"
                />
              </div>
              <button
                type="submit"
                className="px-3 py-1.5 text-xs font-semibold text-white bg-[#0f766e] hover:bg-[#0d655e] rounded-md whitespace-nowrap"
              >
                Save
              </button>
            </div>
          </form>
        )}

        <div className="overflow-x-auto mt-3">
          <table className="w-full text-xs">
            <thead>
              <tr className="bg-[#f4fbf8] text-slate-600 border-b border-[#d5e7e1]">
                <th className="text-left py-2.5 px-3 font-semibold">Code</th>
                <th className="text-left py-2.5 px-3 font-semibold">
                  Ledger Particulars
                </th>
                <th className="text-left py-2.5 px-3 font-semibold">
                  Schedule III Classification
                </th>
                <th className="text-right py-2.5 px-3 font-semibold">
                  Debit (INR ₹)
                </th>
                <th className="text-right py-2.5 px-3 font-semibold">
                  Credit (INR ₹)
                </th>
                <th className="text-center py-2.5 px-2 font-semibold">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#eff6f3]">
              {filteredRows.map((row) => (
                <tr key={row.id} className="hover:bg-[#f8fcfa]">
                  <td className="py-2 px-3 font-numeric text-slate-500">
                    {row.code}
                  </td>
                  <td className="py-2 px-3 font-medium text-[#0f2926]">
                    {row.ledgerName}
                  </td>
                  <td className="py-2 px-3">
                    <select
                      value={row.group}
                      onChange={(e) =>
                        onUpdateRowGroup(row.id, e.target.value as AccountGroup)
                      }
                      className="px-2 py-1 text-xs bg-[#f7fbf9] border border-[#d5e7e1] rounded-md text-slate-700 focus:outline-none focus:border-[#0f766e]"
                    >
                      {ACCOUNT_GROUPS.map((g) => (
                        <option key={g} value={g}>
                          {g}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td className="py-2 px-3 text-right">
                    <input
                      type="number"
                      min="0"
                      value={row.debit}
                      onChange={(e) =>
                        onUpdateRowAmount(
                          row.id,
                          'debit',
                          Math.max(0, Number(e.target.value) || 0)
                        )
                      }
                      className="w-32 text-right px-2 py-1 text-xs font-numeric bg-transparent hover:bg-[#f4fbf8] focus:bg-white border border-transparent focus:border-[#0f766e] rounded-md"
                    />
                  </td>
                  <td className="py-2 px-3 text-right">
                    <input
                      type="number"
                      min="0"
                      value={row.credit}
                      onChange={(e) =>
                        onUpdateRowAmount(
                          row.id,
                          'credit',
                          Math.max(0, Number(e.target.value) || 0)
                        )
                      }
                      className="w-32 text-right px-2 py-1 text-xs font-numeric bg-transparent hover:bg-[#f4fbf8] focus:bg-white border border-transparent focus:border-[#0f766e] rounded-md"
                    />
                  </td>
                  <td className="py-2 px-2 text-center">
                    <button
                      type="button"
                      onClick={() => onDeleteRow(row.id)}
                      title="Remove ledger row"
                      className="p-1 text-slate-400 hover:text-red-600 rounded transition-colors"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="bg-[#e8f7ef] font-semibold text-[#0f2926] border-t border-[#b9d9ce]">
                <td colSpan={3} className="py-3 px-3">
                  Total Trial Balance ({rows.length} ledgers)
                </td>
                <td className="py-3 px-3 text-right font-numeric">
                  ₹ {totalDebit.toLocaleString('en-IN')}
                </td>
                <td className="py-3 px-3 text-right font-numeric">
                  ₹ {totalCredit.toLocaleString('en-IN')}
                </td>
                <td className="py-3 px-2 text-center text-[11px]">
                  {isBalanced ? (
                    <span className="text-emerald-700">Balanced</span>
                  ) : (
                    <span className="text-red-600">Out</span>
                  )}
                </td>
              </tr>
            </tfoot>
          </table>
        </div>
      </div>
    </div>
  );
};
