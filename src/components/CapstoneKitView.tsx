import React, {useState} from 'react';
import {
  FileDown,
  FolderArchive,
  ChevronLeft,
  ChevronRight,
  FileSpreadsheet,
  Check,
  Copy,
  Terminal,
} from 'lucide-react';
import {
  BalanceSheetResult,
  BudgetPnLMap,
  CapstoneProfile,
  CurrencyMode,
  FinancialRatios,
  MonthlyTrendPoint,
  TrialBalanceRow,
} from '../types/finance';
import {ComputedPnL, formatMoney} from '../utils/accountingEngine';
import {
  buildFinancialStatementsPDF,
  buildPresentationPDF,
  downloadCapstoneSubmissionZip,
} from '../utils/pdfExporter';
import {
  downloadBudgetExcel,
  downloadTrialBalanceExcel,
} from '../utils/excelParser';
import {generateReadmeMarkdown} from '../data/capstoneDocs';
import pythonAppPy from '../../python_offline/app.py?raw';
import pythonRequirementsTxt from '../../python_offline/requirements.txt?raw';

interface CapstoneKitViewProps {
  profile: CapstoneProfile;
  onUpdateProfile: (next: CapstoneProfile) => void;
  rows: TrialBalanceRow[];
  budget: BudgetPnLMap;
  pnl: ComputedPnL;
  bs: BalanceSheetResult;
  trends: MonthlyTrendPoint[];
  ratios: FinancialRatios;
  currency: CurrencyMode;
}

export const CapstoneKitView: React.FC<CapstoneKitViewProps> = ({
  profile,
  onUpdateProfile,
  rows,
  budget,
  pnl,
  bs,
  trends,
  ratios,
  currency,
}) => {
  const [slideIdx, setSlideIdx] = useState(0);
  const [zipBusy, setZipBusy] = useState(false);
  const [copiedReadme, setCopiedReadme] = useState(false);
  const [copiedPython, setCopiedPython] = useState(false);
  const [showPythonCode, setShowPythonCode] = useState(false);

  const downloadTextFile = (filename: string, content: string) => {
    const blob = new Blob([content], {type: 'text/plain;charset=utf-8'});
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  const handleCopyPython = () => {
    navigator.clipboard.writeText(pythonAppPy);
    setCopiedPython(true);
    setTimeout(() => setCopiedPython(false), 2000);
  };

  const handleExportPresentation = () => {
    const doc = buildPresentationPDF(
      profile,
      pnl,
      bs,
      trends,
      ratios,
      currency
    );
    doc.save('ICAI_AICA_Level2_MIS_Presentation.pdf');
  };

  const handleExportStatements = () => {
    const doc = buildFinancialStatementsPDF(
      profile,
      pnl,
      bs,
      ratios,
      currency
    );
    doc.save('Schedule_III_MIS_Financial_Statements.pdf');
  };

  const handleDownloadZip = async () => {
    setZipBusy(true);
    try {
      await downloadCapstoneSubmissionZip({
        profile,
        rows,
        budget,
        pnl,
        bs,
        trends,
        ratios,
        currency,
      });
    } finally {
      setZipBusy(false);
    }
  };

  const handleCopyReadme = () => {
    navigator.clipboard.writeText(generateReadmeMarkdown(profile));
    setCopiedReadme(true);
    setTimeout(() => setCopiedReadme(false), 2000);
  };

  const slides = [
    {
      title: 'Slide 1 · Capstone Cover',
      content: (
        <div className="h-full flex flex-col justify-between bg-gradient-to-br from-[#f2fbf6] via-white to-[#eff6ff] p-6 rounded-lg border border-[#d5e7e1]">
          <div>
            <div className="text-[11px] font-semibold text-[#0f766e] tracking-wide">
              INSTITUTE OF CHARTERED ACCOUNTANTS OF INDIA · AICA LEVEL-2 CAPSTONE
            </div>
            <h4 className="text-2xl font-bold text-[#0f2926] mt-2">
              FinLedger MIS Interactive Dashboard
            </h4>
            <p className="text-xs text-slate-600 mt-1.5 max-w-2xl">
              Automated Trial Balance Ingestion, Schedule III Financial
              Statements & Monthly Budget Variance Analytics
            </p>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mt-4">
            <div className="bg-white/90 border border-[#d5e7e1] rounded-lg p-3.5 text-xs space-y-1">
              <div className="font-semibold text-[#0f766e]">Candidate Details</div>
              <div>Name: {profile.studentName}</div>
              <div>ICAI Reg. No.: {profile.icaiRegNo}</div>
              <div>Batch: {profile.batchName}</div>
            </div>
            <div className="bg-white/90 border border-[#c7def8] rounded-lg p-3.5 text-xs space-y-1">
              <div className="font-semibold text-[#0369a1]">Entity Snapshot</div>
              <div>Entity: {profile.companyName}</div>
              <div>Period: {profile.financialYear}</div>
              <div>
                Revenue: {formatMoney(pnl.totals.revenueActual, currency)}
              </div>
            </div>
          </div>
        </div>
      ),
    },
    {
      title: 'Slide 2 · Architecture & Objectives',
      content: (
        <div className="h-full bg-white p-6 rounded-lg border border-[#d5e7e1] grid grid-cols-2 gap-3 text-xs">
          <div className="p-3.5 bg-[#f4fbf8] border border-[#d5e7e1] rounded-lg">
            <div className="font-semibold text-[#0f766e]">
              01. Trial Balance Ingestion
            </div>
            <p className="text-slate-600 mt-1">
              Parses .xlsx / .xls / .csv Trial Balances, checks Dr = Cr parity,
              and auto-maps ledgers into 21 Schedule III groups.
            </p>
          </div>
          <div className="p-3.5 bg-[#eff7ff] border border-[#c7def8] rounded-lg">
            <div className="font-semibold text-[#0369a1]">
              02. Schedule III Statements
            </div>
            <p className="text-slate-600 mt-1">
              Generates P&L and Balance Sheet simultaneously with Net Profit
              auto-linked into Reserves & Surplus.
            </p>
          </div>
          <div className="p-3.5 bg-[#f4fbf8] border border-[#d5e7e1] rounded-lg">
            <div className="font-semibold text-[#0f766e]">
              03. Editable Monthly Budget
            </div>
            <p className="text-slate-600 mt-1">
              Manual month-by-month (Apr–Mar) and annual Budgeted P&L editing
              with instant variance recalculation.
            </p>
          </div>
          <div className="p-3.5 bg-[#eff7ff] border border-[#c7def8] rounded-lg">
            <div className="font-semibold text-[#0369a1]">
              04. Executive PDF & G-Drive Pack
            </div>
            <p className="text-slate-600 mt-1">
              One-click export of 7-slide presentation PDF, statutory PDF
              statements, and ICAI submission archive.
            </p>
          </div>
        </div>
      ),
    },
    {
      title: 'Slide 3 · Executive KPIs & Ratios',
      content: (
        <div className="h-full bg-white p-6 rounded-lg border border-[#d5e7e1] flex flex-col justify-between text-xs">
          <div className="grid grid-cols-4 gap-3">
            <div className="p-3 bg-[#f4fbf8] border border-[#d5e7e1] rounded-lg">
              <div className="text-slate-500">Revenue</div>
              <div className="font-numeric text-sm font-bold text-[#0f2926] mt-1">
                {formatMoney(pnl.totals.revenueActual, currency)}
              </div>
            </div>
            <div className="p-3 bg-[#eff7ff] border border-[#c7def8] rounded-lg">
              <div className="text-slate-500">EBITDA</div>
              <div className="font-numeric text-sm font-bold text-[#0f2926] mt-1">
                {formatMoney(pnl.totals.ebitdaActual, currency)}
              </div>
            </div>
            <div className="p-3 bg-[#f4fbf8] border border-[#d5e7e1] rounded-lg">
              <div className="text-slate-500">Net Profit (PAT)</div>
              <div className="font-numeric text-sm font-bold text-[#0f766e] mt-1">
                {formatMoney(pnl.totals.netProfitActual, currency)}
              </div>
            </div>
            <div className="p-3 bg-[#eff7ff] border border-[#c7def8] rounded-lg">
              <div className="text-slate-500">Total Assets</div>
              <div className="font-numeric text-sm font-bold text-[#0369a1] mt-1">
                {formatMoney(bs.assets.total, currency)}
              </div>
            </div>
          </div>
          <div className="grid grid-cols-4 gap-3 mt-4 pt-3 border-t border-[#e6f1ed]">
            <div>
              <span className="text-slate-500">Gross Margin:</span>{' '}
              <strong className="font-numeric">
                {ratios.grossMarginPct.toFixed(1)}%
              </strong>
            </div>
            <div>
              <span className="text-slate-500">Current Ratio:</span>{' '}
              <strong className="font-numeric">
                {ratios.currentRatio.toFixed(2)}x
              </strong>
            </div>
            <div>
              <span className="text-slate-500">Debt / Equity:</span>{' '}
              <strong className="font-numeric">
                {ratios.debtToEquity.toFixed(2)}x
              </strong>
            </div>
            <div>
              <span className="text-slate-500">ROE:</span>{' '}
              <strong className="font-numeric">
                {ratios.returnOnEquityPct.toFixed(1)}%
              </strong>
            </div>
          </div>
        </div>
      ),
    },
    {
      title: 'Slide 4 · Profit & Loss Variance',
      content: (
        <div className="h-full bg-white p-5 rounded-lg border border-[#d5e7e1] overflow-auto">
          <table className="w-full text-[11px]">
            <thead>
              <tr className="border-b border-[#d5e7e1] text-slate-500">
                <th className="text-left py-1">Particulars</th>
                <th className="text-right py-1">Actual</th>
                <th className="text-right py-1">Budget</th>
                <th className="text-right py-1">Var %</th>
                <th className="text-right py-1">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#eff6f3]">
              {pnl.rows
                .filter((r) =>
                  [
                    'revenue',
                    'cogs',
                    'grossProfit',
                    'employee',
                    'opex',
                    'ebitda',
                    'netProfit',
                  ].includes(r.key)
                )
                .map((r) => (
                  <tr key={r.key}>
                    <td className="py-1.5 font-medium">{r.label}</td>
                    <td className="py-1.5 text-right font-numeric">
                      {formatMoney(r.actual, currency)}
                    </td>
                    <td className="py-1.5 text-right font-numeric text-slate-600">
                      {formatMoney(r.budget, currency)}
                    </td>
                    <td className="py-1.5 text-right font-numeric">
                      {r.variancePct >= 0 ? '+' : ''}
                      {r.variancePct.toFixed(1)}%
                    </td>
                    <td
                      className={`py-1.5 text-right font-semibold ${
                        r.status === 'Favorable'
                          ? 'text-emerald-700'
                          : 'text-red-600'
                      }`}
                    >
                      {r.status}
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      ),
    },
    {
      title: 'Slide 5 · Balance Sheet Position',
      content: (
        <div className="h-full bg-white p-5 rounded-lg border border-[#d5e7e1] grid grid-cols-2 gap-4 text-[11px]">
          <div>
            <div className="font-semibold text-[#0f766e] pb-1 border-b border-[#e6f1ed]">
              Equity & Liabilities
            </div>
            <div className="space-y-1.5 mt-2">
              <div className="flex justify-between">
                <span>Shareholders’ Funds</span>
                <span className="font-numeric font-medium">
                  {formatMoney(
                    bs.equityAndLiabilities.shareholdersFunds.total,
                    currency
                  )}
                </span>
              </div>
              <div className="flex justify-between">
                <span>Non-Current Liabilities</span>
                <span className="font-numeric font-medium">
                  {formatMoney(
                    bs.equityAndLiabilities.nonCurrentLiabilities.total,
                    currency
                  )}
                </span>
              </div>
              <div className="flex justify-between">
                <span>Current Liabilities</span>
                <span className="font-numeric font-medium">
                  {formatMoney(
                    bs.equityAndLiabilities.currentLiabilities.total,
                    currency
                  )}
                </span>
              </div>
              <div className="flex justify-between pt-2 border-t border-[#d5e7e1] font-bold">
                <span>Total</span>
                <span className="font-numeric">
                  {formatMoney(bs.equityAndLiabilities.total, currency)}
                </span>
              </div>
            </div>
          </div>
          <div>
            <div className="font-semibold text-[#0369a1] pb-1 border-b border-[#e6f1ed]">
              Assets
            </div>
            <div className="space-y-1.5 mt-2">
              <div className="flex justify-between">
                <span>Non-Current Assets</span>
                <span className="font-numeric font-medium">
                  {formatMoney(bs.assets.nonCurrentAssets.total, currency)}
                </span>
              </div>
              <div className="flex justify-between">
                <span>Current Assets</span>
                <span className="font-numeric font-medium">
                  {formatMoney(bs.assets.currentAssets.total, currency)}
                </span>
              </div>
              <div className="flex justify-between pt-2 border-t border-[#d5e7e1] font-bold">
                <span>Total</span>
                <span className="font-numeric">
                  {formatMoney(bs.assets.total, currency)}
                </span>
              </div>
            </div>
          </div>
        </div>
      ),
    },
    {
      title: 'Slide 6 · Monthly Trend Snapshot',
      content: (
        <div className="h-full bg-white p-5 rounded-lg border border-[#d5e7e1] flex flex-col justify-between text-xs">
          <div className="font-semibold text-[#0f2926]">
            12-Month Revenue Trajectory (Actual vs. Budget)
          </div>
          <div className="grid grid-cols-12 gap-1.5 items-end h-28 pt-2">
            {trends.map((t) => {
              const maxR = Math.max(
                1,
                ...trends.map((x) => Math.max(x.revenueActual, x.revenueBudget))
              );
              const hA = Math.max(10, Math.round((t.revenueActual / maxR) * 100));
              const hB = Math.max(10, Math.round((t.revenueBudget / maxR) * 100));
              return (
                <div
                  key={t.month}
                  className="flex flex-col items-center justify-end h-full gap-1"
                >
                  <div className="w-full flex items-end justify-center gap-0.5 h-20">
                    <div
                      style={{height: `${hA}%`}}
                      className="w-2 bg-[#0f766e] rounded-t-xs"
                    />
                    <div
                      style={{height: `${hB}%`}}
                      className="w-2 bg-[#60a5fa] rounded-t-xs"
                    />
                  </div>
                  <span className="text-[10px] text-slate-500">{t.month}</span>
                </div>
              );
            })}
          </div>
        </div>
      ),
    },
    {
      title: 'Slide 7 · Insights & Conclusion',
      content: (
        <div className="h-full bg-[#f4fbf8] p-6 rounded-lg border border-[#d5e7e1] flex flex-col justify-between text-xs">
          <div>
            <div className="font-semibold text-[#0f766e]">
              Automated Variance Takeaways
            </div>
            <ul className="mt-2 space-y-2 text-slate-700 list-disc pl-4">
              <li>
                Revenue closed at{' '}
                <strong>{formatMoney(pnl.totals.revenueActual, currency)}</strong>{' '}
                vs. budget{' '}
                <strong>{formatMoney(pnl.totals.revenueBudget, currency)}</strong>.
              </li>
              <li>
                EBITDA Margin achieved{' '}
                <strong>{ratios.ebitdaMarginPct.toFixed(1)}%</strong> and Net
                Profit Margin reached{' '}
                <strong>{ratios.netProfitMarginPct.toFixed(1)}%</strong>.
              </li>
              <li>
                Balance Sheet is{' '}
                <strong>
                  {bs.isBalanced ? '100% reconciled' : 'flagged for review'}
                </strong>{' '}
                with Current Ratio of{' '}
                <strong>{ratios.currentRatio.toFixed(2)}x</strong>.
              </li>
            </ul>
          </div>
          <div className="text-[11px] text-slate-500 border-t border-[#d5e7e1] pt-2">
            Export the full 7-slide PDF deck above for ICAI AICA Level-2
            Capstone presentation.
          </div>
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      {/* Submission Profile + One-Click Downloads */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 bg-white border border-[#d5e7e1] rounded-xl p-5">
          <h3 className="text-base font-semibold text-[#0f2926]">
            ICAI Candidate & Project Metadata
          </h3>
          <p className="text-xs text-slate-500 mt-0.5">
            Personalize your details — these populate your PDF Presentation,
            Financial Statements, README.md, and Capstone Report.
          </p>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5 mt-4 text-xs">
            <div>
              <label className="block font-medium text-slate-600 mb-1">
                Candidate Name
              </label>
              <input
                type="text"
                value={profile.studentName}
                onChange={(e) =>
                  onUpdateProfile({...profile, studentName: e.target.value})
                }
                className="w-full px-3 py-2 bg-[#f7fbf9] border border-[#d5e7e1] rounded-lg focus:outline-none focus:border-[#0f766e]"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-600 mb-1">
                ICAI Membership / Reg. No.
              </label>
              <input
                type="text"
                value={profile.icaiRegNo}
                onChange={(e) =>
                  onUpdateProfile({...profile, icaiRegNo: e.target.value})
                }
                className="w-full px-3 py-2 bg-[#f7fbf9] border border-[#d5e7e1] rounded-lg focus:outline-none focus:border-[#0f766e]"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-600 mb-1">
                AICA Level-2 Batch
              </label>
              <input
                type="text"
                value={profile.batchName}
                onChange={(e) =>
                  onUpdateProfile({...profile, batchName: e.target.value})
                }
                className="w-full px-3 py-2 bg-[#f7fbf9] border border-[#d5e7e1] rounded-lg focus:outline-none focus:border-[#0f766e]"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-600 mb-1">
                Entity / Case Company Name
              </label>
              <input
                type="text"
                value={profile.companyName}
                onChange={(e) =>
                  onUpdateProfile({...profile, companyName: e.target.value})
                }
                className="w-full px-3 py-2 bg-[#f7fbf9] border border-[#d5e7e1] rounded-lg focus:outline-none focus:border-[#0f766e]"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-600 mb-1">
                Financial Year
              </label>
              <input
                type="text"
                value={profile.financialYear}
                onChange={(e) =>
                  onUpdateProfile({...profile, financialYear: e.target.value})
                }
                className="w-full px-3 py-2 bg-[#f7fbf9] border border-[#d5e7e1] rounded-lg focus:outline-none focus:border-[#0f766e]"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-600 mb-1">
                Faculty / Mentor Name
              </label>
              <input
                type="text"
                value={profile.facultyMentor}
                onChange={(e) =>
                  onUpdateProfile({...profile, facultyMentor: e.target.value})
                }
                className="w-full px-3 py-2 bg-[#f7fbf9] border border-[#d5e7e1] rounded-lg focus:outline-none focus:border-[#0f766e]"
              />
            </div>
            <div className="sm:col-span-2">
              <label className="block font-medium text-slate-600 mb-1">
                GitHub Repository URL (Optional)
              </label>
              <input
                type="url"
                placeholder="https://github.com/username/icai-aica-mis-capstone"
                value={profile.githubRepoUrl}
                onChange={(e) =>
                  onUpdateProfile({...profile, githubRepoUrl: e.target.value})
                }
                className="w-full px-3 py-2 bg-[#f7fbf9] border border-[#d5e7e1] rounded-lg focus:outline-none focus:border-[#0f766e]"
              />
            </div>
          </div>
        </div>

        {/* Export Deliverables */}
        <div className="lg:col-span-5 bg-[#f4fbf8] border border-[#d5e7e1] rounded-xl p-5 flex flex-col justify-between">
          <div>
            <h3 className="text-base font-semibold text-[#0f2926]">
              Capstone Submission Deliverables
            </h3>
            <p className="text-xs text-slate-600 mt-0.5">
              Download ready-to-submit files for Google Drive & GitHub
            </p>

            <div className="mt-4 space-y-2.5">
              <button
                type="button"
                onClick={handleDownloadZip}
                disabled={zipBusy}
                className="w-full flex items-center justify-between px-4 py-3 text-xs font-semibold text-white bg-[#0f766e] hover:bg-[#0d655e] disabled:opacity-60 rounded-lg transition-colors"
              >
                <span className="inline-flex items-center gap-2">
                  <FolderArchive className="w-4 h-4" />
                  <span>
                    {zipBusy
                      ? 'Building Submission Bundle...'
                      : 'Download Complete ICAI Submission Pack (.zip)'}
                  </span>
                </span>
                <span>All 6 Folders</span>
              </button>

              <button
                type="button"
                onClick={handleExportPresentation}
                className="w-full flex items-center justify-between px-4 py-2.5 text-xs font-medium text-[#0f2926] bg-white hover:bg-[#eef7f3] border border-[#cde3db] rounded-lg transition-colors"
              >
                <span className="inline-flex items-center gap-2">
                  <FileDown className="w-4 h-4 text-[#0f766e]" />
                  <span>Download 7-Slide Presentation Deck (PDF)</span>
                </span>
                <span className="text-slate-400">16:9</span>
              </button>

              <button
                type="button"
                onClick={handleExportStatements}
                className="w-full flex items-center justify-between px-4 py-2.5 text-xs font-medium text-[#0f2926] bg-white hover:bg-[#eff7ff] border border-[#c7def8] rounded-lg transition-colors"
              >
                <span className="inline-flex items-center gap-2">
                  <FileDown className="w-4 h-4 text-[#0369a1]" />
                  <span>Download Schedule III Financial Report (PDF)</span>
                </span>
                <span className="text-slate-400">A4</span>
              </button>

              <button
                type="button"
                onClick={() => downloadTextFile('app.py', pythonAppPy)}
                className="w-full flex items-center justify-between px-4 py-2.5 text-xs font-medium text-[#0f2926] bg-white hover:bg-[#eef7f3] border border-[#cde3db] rounded-lg transition-colors"
              >
                <span className="inline-flex items-center gap-2">
                  <Terminal className="w-4 h-4 text-[#0f766e]" />
                  <span>Download Offline Python App (app.py)</span>
                </span>
                <span className="text-slate-400">Streamlit</span>
              </button>

              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() =>
                    downloadTrialBalanceExcel(rows, 'Sample_Trial_Balance.xlsx')
                  }
                  className="flex items-center justify-center gap-1.5 px-3 py-2 text-xs font-medium text-slate-700 bg-white hover:bg-slate-50 border border-[#d5e7e1] rounded-lg"
                >
                  <FileSpreadsheet className="w-3.5 h-3.5 text-[#0f766e]" />
                  <span>Trial Balance .xlsx</span>
                </button>
                <button
                  type="button"
                  onClick={() =>
                    downloadBudgetExcel(budget, 'Budget_PnL_Schedule.xlsx')
                  }
                  className="flex items-center justify-center gap-1.5 px-3 py-2 text-xs font-medium text-slate-700 bg-white hover:bg-slate-50 border border-[#d5e7e1] rounded-lg"
                >
                  <FileSpreadsheet className="w-3.5 h-3.5 text-[#0369a1]" />
                  <span>Budget P&L .xlsx</span>
                </button>
              </div>
            </div>
          </div>

          <div className="mt-4 pt-3 border-t border-[#d5e7e1] flex items-center justify-between text-xs">
            <span className="text-slate-500">GitHub README.md</span>
            <button
              type="button"
              onClick={handleCopyReadme}
              className="inline-flex items-center gap-1.5 font-medium text-[#0f766e] hover:underline"
            >
              {copiedReadme ? (
                <>
                  <Check className="w-3.5 h-3.5" />
                  <span>Copied README.md</span>
                </>
              ) : (
                <>
                  <Copy className="w-3.5 h-3.5" />
                  <span>Copy GitHub README</span>
                </>
              )}
            </button>
          </div>
        </div>
      </div>

      {/* Interactive Presentation Slide Previewer */}
      <div className="bg-white border border-[#d5e7e1] rounded-xl p-5">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-[#e6f1ed]">
          <div>
            <h3 className="text-base font-semibold text-[#0f2926]">
              Presentation Deck Preview ({slides[slideIdx].title})
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Live preview of the 7-slide PDF presentation generated for ICAI
              evaluators
            </p>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setSlideIdx((i) => Math.max(0, i - 1))}
              disabled={slideIdx === 0}
              className="p-1.5 rounded-lg border border-[#d5e7e1] text-slate-700 hover:bg-[#f4fbf8] disabled:opacity-40"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <span className="font-numeric text-xs text-slate-600 px-2">
              {slideIdx + 1} / {slides.length}
            </span>
            <button
              type="button"
              onClick={() =>
                setSlideIdx((i) => Math.min(slides.length - 1, i + 1))
              }
              disabled={slideIdx === slides.length - 1}
              className="p-1.5 rounded-lg border border-[#d5e7e1] text-slate-700 hover:bg-[#f4fbf8] disabled:opacity-40"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        </div>

        <div className="mt-4 min-h-[250px]">{slides[slideIdx].content}</div>

        <div className="mt-4 flex flex-wrap gap-1.5">
          {slides.map((s, idx) => (
            <button
              key={s.title}
              type="button"
              onClick={() => setSlideIdx(idx)}
              className={`px-2.5 py-1 text-[11px] font-medium rounded-md border transition-colors ${
                slideIdx === idx
                  ? 'bg-[#0f766e] text-white border-[#0f766e]'
                  : 'bg-[#f7fbf9] text-slate-600 border-[#d5e7e1] hover:bg-[#eef7f3]'
              }`}
            >
              {idx + 1}. {s.title.split('· ')[1]}
            </button>
          ))}
        </div>
      </div>

      {/* Offline Python Edition (Streamlit) */}
      <div className="bg-white border border-[#d5e7e1] rounded-xl p-5">
        <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-[#e6f1ed]">
          <div>
            <h3 className="text-base font-semibold text-[#0f2926]">
              Offline Python Code (Streamlit + Pandas + Plotly + FPDF2)
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Included in repository folder <span className="font-numeric">/python_offline/</span> and inside the Submission Pack (.zip) to run 100% offline
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() =>
                downloadTextFile('requirements.txt', pythonRequirementsTxt)
              }
              className="px-3 py-1.5 text-xs font-medium text-[#0369a1] bg-[#eff7ff] hover:bg-[#e2f0ff] border border-[#c7def8] rounded-lg transition-colors whitespace-nowrap shrink-0"
            >
              Download requirements.txt
            </button>
            <button
              type="button"
              onClick={() => downloadTextFile('app.py', pythonAppPy)}
              className="px-3 py-1.5 text-xs font-medium text-[#0f766e] bg-[#eef7f3] hover:bg-[#e1f2ea] border border-[#cde3db] rounded-lg transition-colors whitespace-nowrap shrink-0"
            >
              Download app.py
            </button>
            <button
              type="button"
              onClick={handleCopyPython}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-700 bg-white hover:bg-slate-50 border border-[#d5e7e1] rounded-lg transition-colors whitespace-nowrap shrink-0"
            >
              {copiedPython ? (
                <>
                  <Check className="w-3.5 h-3.5 text-emerald-700" />
                  <span>Copied app.py</span>
                </>
              ) : (
                <>
                  <Copy className="w-3.5 h-3.5" />
                  <span>Copy app.py</span>
                </>
              )}
            </button>
            <button
              type="button"
              onClick={() => setShowPythonCode((v) => !v)}
              className="px-3 py-1.5 text-xs font-semibold text-white bg-[#0f766e] hover:bg-[#0d655e] rounded-lg transition-colors whitespace-nowrap shrink-0"
            >
              {showPythonCode ? 'Hide Python Code' : 'View Python Code'}
            </button>
          </div>
        </div>

        <div className="mt-4 grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          <div className="p-3 bg-[#f4fbf8] border border-[#d5e7e1] rounded-lg">
            <div className="font-semibold text-[#0f766e]">1. Install Packages</div>
            <div className="font-numeric text-[11px] text-slate-700 mt-1">
              pip install -r requirements.txt
            </div>
          </div>
          <div className="p-3 bg-[#eff7ff] border border-[#c7def8] rounded-lg">
            <div className="font-semibold text-[#0369a1]">2. Run Locally Offline</div>
            <div className="font-numeric text-[11px] text-slate-700 mt-1">
              streamlit run app.py
            </div>
          </div>
          <div className="p-3 bg-[#f4fbf8] border border-[#d5e7e1] rounded-lg">
            <div className="font-semibold text-[#0f766e]">3. Dependencies</div>
            <div className="font-numeric text-[11px] text-slate-700 mt-1">
              streamlit, pandas, openpyxl, plotly, fpdf2
            </div>
          </div>
        </div>

        {showPythonCode && (
          <pre className="mt-4 p-4 bg-[#0f2926] text-[#e8f7ef] rounded-lg text-[11px] font-numeric overflow-x-auto max-h-[420px] leading-relaxed">
            <code>{pythonAppPy}</code>
          </pre>
        )}
      </div>
    </div>
  );
};
