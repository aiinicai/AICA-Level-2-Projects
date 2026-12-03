import React from 'react';
import { ConclusionInfo, OverallConclusionType } from '../types/audit';

interface PartCFormProps {
  conclusion: ConclusionInfo;
  onChange: (updated: ConclusionInfo) => void;
}

export const PartCForm: React.FC<PartCFormProps> = ({
  conclusion,
  onChange,
}) => {
  const update = <K extends keyof ConclusionInfo>(
    key: K,
    val: ConclusionInfo[K],
  ) => {
    onChange({ ...conclusion, [key]: val });
  };

  const options: {
    value: OverallConclusionType;
    label: string;
    detail?: 'para' | 'aqm';
  }[] = [
    {
      value: 'unmodified',
      label:
        'Nothing adverse observed — Financial Statements give True & Fair view',
    },
    {
      value: 'modified',
      label: 'Modified Opinion — Refer Audit Report para no.',
      detail: 'para',
    },
    {
      value: 'qualified_adverse_disclaimer',
      label: 'Qualified / Adverse / Disclaimer — Refer Audit Memo AQM No.',
      detail: 'aqm',
    },
  ];

  return (
    <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
      <div className="bg-navy-900 px-6 py-4 text-white">
        <h2 className="text-base font-semibold tracking-tight">
          Part C — Overall Conclusion & Sign-Off
        </h2>
        <p className="text-xs text-slate-200 mt-0.5">
          Final audit opinion summary, management representation details, and engagement sign-off recorded at the end of the Word document.
        </p>
      </div>

      <div className="p-6 space-y-6">
        <div>
          <span className="block text-xs font-semibold text-slate-700 mb-3">
            Overall Audit Conclusion
          </span>
          <div className="space-y-2.5">
            {options.map((opt) => {
              const selected = conclusion.overallConclusion === opt.value;
              return (
                <div
                  key={opt.value}
                  className={`flex flex-wrap items-center gap-3 rounded-md border px-4 py-3 transition-colors ${
                    selected
                      ? 'border-navy-900 bg-navy-50'
                      : 'border-slate-200 bg-white hover:bg-slate-50'
                  }`}
                >
                  <label className="flex items-center gap-3 cursor-pointer flex-1 min-w-[260px]">
                    <input
                      type="radio"
                      name="overallConclusion"
                      checked={selected}
                      onChange={() => update('overallConclusion', opt.value)}
                      className="h-4 w-4 accent-navy-900"
                    />
                    <span className="text-sm font-medium text-slate-900">
                      {opt.label}
                    </span>
                  </label>

                  {opt.detail === 'para' && (
                    <input
                      type="text"
                      value={conclusion.auditReportParaNo}
                      onChange={(e) =>
                        update('auditReportParaNo', e.target.value)
                      }
                      placeholder="Para No."
                      disabled={!selected}
                      className="w-36 rounded border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 disabled:bg-slate-100 disabled:text-slate-400"
                    />
                  )}
                  {opt.detail === 'aqm' && (
                    <input
                      type="text"
                      value={conclusion.aqmNo}
                      onChange={(e) => update('aqmNo', e.target.value)}
                      placeholder="AQM No."
                      disabled={!selected}
                      className="w-36 rounded border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 disabled:bg-slate-100 disabled:text-slate-400"
                    />
                  )}
                </div>
              );
            })}
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2 border-t border-slate-200">
          <label className="block">
            <span className="block text-xs font-medium text-slate-600 mb-1.5">
              Key Observations / Audit Memos Raised
            </span>
            <textarea
              rows={3}
              value={conclusion.keyObservations}
              onChange={(e) => update('keyObservations', e.target.value)}
              placeholder="None, or list key audit observations / AQM references"
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-navy-900 focus:outline-none focus:ring-2 focus:ring-navy-900/15"
            />
          </label>
          <label className="block">
            <span className="block text-xs font-medium text-slate-600 mb-1.5">
              Outstanding Items / Pending Documents
            </span>
            <textarea
              rows={3}
              value={conclusion.outstandingItems}
              onChange={(e) => update('outstandingItems', e.target.value)}
              placeholder="Nil, or specify pending confirmations / documents"
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-navy-900 focus:outline-none focus:ring-2 focus:ring-navy-900/15"
            />
          </label>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 pt-2 border-t border-slate-200">
          <div>
            <span className="block text-xs font-medium text-slate-600 mb-1.5">
              Management Representation Letter Obtained?
            </span>
            <div className="flex items-center gap-2">
              {(['Yes', 'No'] as const).map((choice) => (
                <button
                  key={choice}
                  type="button"
                  onClick={() => update('mrlObtained', choice)}
                  className={`flex-1 py-2 px-3 rounded-md border text-sm font-medium transition-colors whitespace-nowrap ${
                    conclusion.mrlObtained === choice
                      ? 'border-navy-900 bg-navy-900 text-white'
                      : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  {choice}
                </button>
              ))}
            </div>
          </div>

          <label className="block">
            <span className="block text-xs font-medium text-slate-600 mb-1.5">
              MRL Date
            </span>
            <input
              type="date"
              value={conclusion.mrlDate}
              onChange={(e) => update('mrlDate', e.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-navy-900 focus:outline-none focus:ring-2 focus:ring-navy-900/15"
            />
          </label>

          <label className="block">
            <span className="block text-xs font-medium text-slate-600 mb-1.5">
              Prepared By (Full Name)
            </span>
            <input
              type="text"
              value={conclusion.preparedBy}
              onChange={(e) => update('preparedBy', e.target.value)}
              placeholder="Audit Senior / Assistant"
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-navy-900 focus:outline-none focus:ring-2 focus:ring-navy-900/15"
            />
          </label>

          <label className="block">
            <span className="block text-xs font-medium text-slate-600 mb-1.5">
              Reviewed By (Full Name)
            </span>
            <input
              type="text"
              value={conclusion.reviewedBy}
              onChange={(e) => update('reviewedBy', e.target.value)}
              placeholder="Manager / Senior"
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-navy-900 focus:outline-none focus:ring-2 focus:ring-navy-900/15"
            />
          </label>

          <label className="block md:col-span-2">
            <span className="block text-xs font-medium text-slate-600 mb-1.5">
              Approved By — Partner (Full Name)
            </span>
            <input
              type="text"
              value={conclusion.approvedByPartner}
              onChange={(e) => update('approvedByPartner', e.target.value)}
              placeholder="Engagement Partner"
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-navy-900 focus:outline-none focus:ring-2 focus:ring-navy-900/15"
            />
          </label>

          <label className="block md:col-span-2">
            <span className="block text-xs font-medium text-slate-600 mb-1.5">
              Date of Final Sign-Off
            </span>
            <input
              type="date"
              value={conclusion.dateOfFinalSignOff}
              onChange={(e) => update('dateOfFinalSignOff', e.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-navy-900 focus:outline-none focus:ring-2 focus:ring-navy-900/15"
            />
          </label>
        </div>
      </div>
    </div>
  );
};
