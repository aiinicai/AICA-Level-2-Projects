import React from 'react';
import { EntityInfo } from '../types/audit';

interface PartAFormProps {
  entity: EntityInfo;
  teamMembers: string[];
  onChange: (updated: EntityInfo) => void;
}

interface FieldProps {
  label: string;
  value: string;
  placeholder?: string;
  onChange: (val: string) => void;
  type?: string;
}

function FormField({
  label,
  value,
  placeholder,
  onChange,
  type = 'text',
}: FieldProps) {
  return (
    <label className="block">
      <span className="block text-xs font-medium text-slate-600 mb-1.5">
        {label}
      </span>
      <input
        type={type}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-navy-900 focus:outline-none focus:ring-2 focus:ring-navy-900/15"
      />
    </label>
  );
}

export const PartAForm: React.FC<PartAFormProps> = ({
  entity,
  teamMembers,
  onChange,
}) => {
  const update = (key: keyof EntityInfo) => (val: string) => {
    onChange({ ...entity, [key]: val });
  };

  return (
    <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
      <div className="bg-navy-900 px-6 py-4 text-white">
        <h2 className="text-base font-semibold tracking-tight">
          Part A — Entity Information
        </h2>
        <p className="text-xs text-slate-200 mt-0.5">
          Engagement particulars, statutory identifiers, key dates, materiality benchmarks, and review sign-offs included at the front of the Word working paper.
        </p>
      </div>

      <div className="divide-y divide-slate-200">
        {/* 1. Engagement Details */}
        <section className="p-6">
          <h3 className="text-sm font-semibold text-navy-900 mb-4">
            1. Engagement Details
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            <FormField
              label="Name of Entity"
              value={entity.entityName}
              placeholder="e.g., Horizon Manufacturing Pvt Ltd"
              onChange={update('entityName')}
            />
            <label className="block">
              <span className="block text-xs font-medium text-slate-600 mb-1.5">
                Type of Entity
              </span>
              <select
                value={entity.entityType}
                onChange={(e) => update('entityType')(e.target.value)}
                className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-navy-900 focus:outline-none focus:ring-2 focus:ring-navy-900/15"
              >
                <option value="Pvt Ltd">Private Limited (Pvt Ltd)</option>
                <option value="Public Ltd">Public Limited</option>
                <option value="LLP">LLP</option>
                <option value="Partnership Firm">Partnership Firm</option>
                <option value="Trust / NGO">Trust / NGO / Section 8</option>
                <option value="Proprietorship">Proprietorship</option>
              </select>
            </label>
            <FormField
              label="Financial Year Under Audit"
              value={entity.financialYear}
              placeholder="e.g., FY 2025-26"
              onChange={update('financialYear')}
            />
            <FormField
              label="PAN / TAN"
              value={entity.panTan}
              placeholder="e.g., AABCH1234F"
              onChange={update('panTan')}
            />
            <FormField
              label="CIN / LLPIN / Registration No."
              value={entity.cinLlpin}
              placeholder="e.g., U28999MH2018PTC304512"
              onChange={update('cinLlpin')}
            />
            <FormField
              label="Engagement Partner"
              value={entity.engagementPartner}
              placeholder="e.g., CA Rajesh Verma"
              onChange={update('engagementPartner')}
            />
            <FormField
              label="Audit Firm Name"
              value={entity.auditFirmName}
              placeholder="e.g., ABC & Associates — Chartered Accountants"
              onChange={update('auditFirmName')}
            />
            <FormField
              label="Firm Office Locations"
              value={entity.firmLocations}
              placeholder="e.g., Guwahati | Mumbai | Delhi | Pune"
              onChange={update('firmLocations')}
            />
            <label className="block">
              <span className="block text-xs font-medium text-slate-600 mb-1.5">
                Type of Audit
              </span>
              <select
                value={entity.auditType}
                onChange={(e) => update('auditType')(e.target.value)}
                className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-navy-900 focus:outline-none focus:ring-2 focus:ring-navy-900/15"
              >
                <option value="Statutory">Statutory Audit</option>
                <option value="Tax">Tax Audit</option>
                <option value="Internal">Internal Audit</option>
                <option value="Other">Other</option>
              </select>
            </label>
            <label className="block">
              <span className="block text-xs font-medium text-slate-600 mb-1.5">
                Applicable Reporting Framework
              </span>
              <select
                value={entity.reportingFramework}
                onChange={(e) => update('reportingFramework')(e.target.value)}
                className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-navy-900 focus:outline-none focus:ring-2 focus:ring-navy-900/15"
              >
                <option value="Ind AS">Ind AS</option>
                <option value="AS / IGAAP">AS / IGAAP</option>
                <option value="Other">Other</option>
              </select>
            </label>
            <div className="md:col-span-2">
              <FormField
                label="Registered Address"
                value={entity.registeredAddress}
                placeholder="Full registered office address"
                onChange={update('registeredAddress')}
              />
            </div>
          </div>
          <div className="mt-4 pt-3 border-t border-slate-100 text-xs text-slate-600">
            <span className="font-medium text-slate-700">
              Team Members (Staff Assigned):{' '}
            </span>
            {teamMembers.length > 0 ? (
              <span>{teamMembers.join(', ')}</span>
            ) : (
              <span className="text-slate-400">
                Synced automatically from the Audit Team Members box above.
              </span>
            )}
          </div>
        </section>

        {/* 2. Key Dates */}
        <section className="p-6">
          <h3 className="text-sm font-semibold text-navy-900 mb-4">
            2. Key Dates
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            <FormField
              label="Date of Appointment Letter"
              type="date"
              value={entity.appointmentLetterDate}
              onChange={update('appointmentLetterDate')}
            />
            <FormField
              label="Date of Audit Commencement"
              type="date"
              value={entity.commencementDate}
              onChange={update('commencementDate')}
            />
            <FormField
              label="Target Report Date"
              type="date"
              value={entity.targetReportDate}
              onChange={update('targetReportDate')}
            />
            <FormField
              label="Actual Report Date"
              type="date"
              value={entity.actualReportDate}
              onChange={update('actualReportDate')}
            />
            <FormField
              label="Board Meeting Date (Approval of FS)"
              type="date"
              value={entity.boardMeetingDate}
              onChange={update('boardMeetingDate')}
            />
            <FormField
              label="AGM / Signing Date"
              type="date"
              value={entity.agmSigningDate}
              onChange={update('agmSigningDate')}
            />
          </div>
        </section>

        {/* 3. Financial Highlights */}
        <section className="p-6">
          <h3 className="text-sm font-semibold text-navy-900 mb-4">
            3. Financial Highlights (Current Year)
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            <FormField
              label="Total Revenue / Turnover"
              value={entity.totalRevenue}
              placeholder="e.g., ₹ 48,50,00,000"
              onChange={update('totalRevenue')}
            />
            <FormField
              label="Net Profit / (Loss)"
              value={entity.netProfitLoss}
              placeholder="e.g., ₹ 4,20,00,000"
              onChange={update('netProfitLoss')}
            />
            <FormField
              label="Total Assets"
              value={entity.totalAssets}
              placeholder="e.g., ₹ 62,10,00,000"
              onChange={update('totalAssets')}
            />
            <FormField
              label="Net Worth"
              value={entity.netWorth}
              placeholder="e.g., ₹ 28,40,00,000"
              onChange={update('netWorth')}
            />
            <FormField
              label="Overall Materiality"
              value={entity.overallMateriality}
              placeholder="e.g., ₹ 48,50,000"
              onChange={update('overallMateriality')}
            />
            <FormField
              label="Performance Materiality"
              value={entity.performanceMateriality}
              placeholder="e.g., ₹ 36,37,500"
              onChange={update('performanceMateriality')}
            />
            <FormField
              label="Clearly Trivial Threshold"
              value={entity.clearlyTrivialThreshold}
              placeholder="e.g., ₹ 2,42,500"
              onChange={update('clearlyTrivialThreshold')}
            />
            <label className="block">
              <span className="block text-xs font-medium text-slate-600 mb-1.5">
                Prior Year Comparatives Available?
              </span>
              <select
                value={entity.priorYearComparatives}
                onChange={(e) => update('priorYearComparatives')(e.target.value)}
                className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-navy-900 focus:outline-none focus:ring-2 focus:ring-navy-900/15"
              >
                <option value="Yes">Yes</option>
                <option value="No">No</option>
              </select>
            </label>
          </div>
        </section>

        {/* 4. Sign-Off & Review */}
        <section className="p-6">
          <h3 className="text-sm font-semibold text-navy-900 mb-4">
            4. Sign-Off & Review
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            <FormField
              label="Prepared By"
              value={entity.preparedBy}
              placeholder="Full name"
              onChange={update('preparedBy')}
            />
            <FormField
              label="Date of Preparation"
              type="date"
              value={entity.dateOfPreparation}
              onChange={update('dateOfPreparation')}
            />
            <div className="hidden lg:block" />
            <FormField
              label="Reviewed By (Senior / Manager)"
              value={entity.reviewedBy}
              placeholder="Full name"
              onChange={update('reviewedBy')}
            />
            <FormField
              label="Date of Review"
              type="date"
              value={entity.dateOfReview}
              onChange={update('dateOfReview')}
            />
            <div className="hidden lg:block" />
            <FormField
              label="Approved By (Partner)"
              value={entity.approvedBy}
              placeholder="Partner full name"
              onChange={update('approvedBy')}
            />
            <FormField
              label="Date of Approval"
              type="date"
              value={entity.dateOfApproval}
              onChange={update('dateOfApproval')}
            />
            <div className="md:col-span-2 lg:col-span-3">
              <label className="block">
                <span className="block text-xs font-medium text-slate-600 mb-1.5">
                  Remarks / Special Notes
                </span>
                <textarea
                  rows={2}
                  value={entity.specialNotes}
                  onChange={(e) => update('specialNotes')(e.target.value)}
                  placeholder="Any engagement-specific scope notes or special instructions"
                  className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-navy-900 focus:outline-none focus:ring-2 focus:ring-navy-900/15"
                />
              </label>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
};
