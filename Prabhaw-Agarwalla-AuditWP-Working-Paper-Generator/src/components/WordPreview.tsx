import React from 'react';
import {
  AUDIT_GROUPS,
  formatDoneRemark,
} from '../data/auditProcedures';
import {
  AuditProcedureItem,
  ConclusionInfo,
  EntityInfo,
} from '../types/audit';

interface WordPreviewProps {
  entity: EntityInfo;
  teamMembers: string[];
  procedures: AuditProcedureItem[];
  conclusion: ConclusionInfo;
}

export const WordPreview: React.FC<WordPreviewProps> = ({
  entity,
  teamMembers,
  procedures,
  conclusion,
}) => {
  const totalCount = procedures.length;
  const doneCount = procedures.filter((p) => p.status === 'Done').length;
  const naCount = procedures.filter((p) => p.status === 'NA').length;
  const pendingCount = totalCount - doneCount - naCount;

  return (
    <div className="bg-slate-200/70 p-4 md:p-8 rounded-lg border border-slate-200">
      <div className="max-w-4xl mx-auto bg-white shadow-sm border border-slate-300 p-8 md:p-12 space-y-8 text-slate-900">
        {/* Simulated Running Header */}
        <div className="flex items-center justify-between border-b-2 border-navy-900 pb-2 text-xs">
          <div>
            <span className="font-bold text-navy-900 uppercase">
              {entity.auditFirmName || 'ABC & ASSOCIATES'}
            </span>{' '}
            <span className="text-slate-500">AUDIT WORKING PAPER</span>
          </div>
          <span className="font-bold text-amber-700 tracking-wide">
            CONFIDENTIAL
          </span>
        </div>

        {/* Cover Block */}
        <div className="text-center space-y-1.5 py-4">
          <h2 className="text-2xl font-bold text-navy-900 tracking-tight">
            AUDIT WORKING PAPER
          </h2>
          <p className="text-sm font-semibold text-navy-800">
            {entity.auditFirmName || 'ABC & Associates — Chartered Accountants'}
          </p>
          {entity.firmLocations && (
            <p className="text-xs italic text-slate-500">
              {entity.firmLocations}
            </p>
          )}
          <p className="text-xs italic text-slate-500 pt-2">
            Covers: Companies (Ind AS & AS/IGAAP) | LLP / Partnership | Trust / NGO / Section 8
          </p>
          <p className="text-xs italic text-slate-500">
            Prepared as per ICAI Guidance | AICA Best Practices | SAs 300–720
          </p>
        </div>

        {/* Summary Table */}
        <table className="w-full border-collapse text-xs">
          <thead>
            <tr>
              <th
                colSpan={4}
                className="bg-navy-900 text-white font-semibold py-2 px-3 text-center border border-slate-300"
              >
                ENGAGEMENT & WORKING PAPER SUMMARY
              </th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td className="bg-slate-50 font-semibold p-2 border border-slate-300 w-1/4">
                Client / Entity
              </td>
              <td className="p-2 border border-slate-300 w-1/4">
                {entity.entityName || 'Not Specified'}
              </td>
              <td className="bg-slate-50 font-semibold p-2 border border-slate-300 w-1/4">
                Financial Year
              </td>
              <td className="p-2 border border-slate-300 w-1/4">
                {entity.financialYear || 'Not Specified'}
              </td>
            </tr>
            <tr>
              <td className="bg-slate-50 font-semibold p-2 border border-slate-300">
                Total Procedures
              </td>
              <td className="p-2 border border-slate-300 font-mono tabular-nums">
                {totalCount}
              </td>
              <td className="bg-slate-50 font-semibold p-2 border border-slate-300">
                Marked Done / NA / Pending
              </td>
              <td className="p-2 border border-slate-300 font-mono tabular-nums">
                {doneCount} / {naCount} / {pendingCount}
              </td>
            </tr>
            <tr>
              <td className="bg-slate-50 font-semibold p-2 border border-slate-300">
                Audit Team Members
              </td>
              <td colSpan={3} className="p-2 border border-slate-300">
                {teamMembers.length > 0 ? teamMembers.join(', ') : 'None specified'}
              </td>
            </tr>
          </tbody>
        </table>

        {/* Part B Preview by Group */}
        <div className="space-y-8">
          {AUDIT_GROUPS.map((group) => {
            const groupItems = procedures.filter((p) => p.group === group.id);
            const subMap = new Map<string, AuditProcedureItem[]>();
            for (const item of groupItems) {
              if (!subMap.has(item.subsection)) {
                subMap.set(item.subsection, []);
              }
              subMap.get(item.subsection)!.push(item);
            }

            return (
              <div key={group.id} className="space-y-2">
                <h3 className="text-sm font-bold text-navy-900 uppercase border-b border-slate-200 pb-1">
                  PART B — {group.label}
                </h3>
                <table className="w-full border-collapse text-xs">
                  <thead>
                    <tr className="bg-navy-900 text-white">
                      <th className="p-2 border border-slate-300 text-center w-[7%]">
                        S.No
                      </th>
                      <th className="p-2 border border-slate-300 text-left w-[35%]">
                        Audit Procedure
                      </th>
                      <th className="p-2 border border-slate-300 text-center w-[9%]">
                        Status
                      </th>
                      <th className="p-2 border border-slate-300 text-left w-[17%]">
                        Performed By
                      </th>
                      <th className="p-2 border border-slate-300 text-left w-[32%]">
                        Remarks
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {Array.from(subMap.entries()).map(([sub, rows]) => (
                      <React.Fragment key={sub}>
                        <tr>
                          <td
                            colSpan={5}
                            className="bg-navy-100 text-navy-900 font-semibold px-2.5 py-1.5 border border-slate-300"
                          >
                            {sub}
                          </td>
                        </tr>
                        {rows.map((item, idx) => {
                          const remark =
                            item.status === 'Done'
                              ? item.performedBy
                                ? formatDoneRemark(item.performedBy, item.text)
                                : 'Missing team member selection'
                              : item.status === 'NA'
                                ? item.customNote.trim()
                                  ? `Not Applicable — ${item.customNote.trim()}`
                                  : 'Not Applicable to this entity / engagement.'
                                : '—';

                          return (
                            <tr
                              key={item.id}
                              className={idx % 2 === 1 ? 'bg-slate-50' : 'bg-white'}
                            >
                              <td className="p-2 border border-slate-300 text-center font-mono tabular-nums">
                                {idx + 1}
                              </td>
                              <td className="p-2 border border-slate-300">
                                {item.text}
                              </td>
                              <td
                                className={`p-2 border border-slate-300 text-center font-semibold ${
                                  item.status === 'Done'
                                    ? 'text-emerald-700'
                                    : item.status === 'NA'
                                      ? 'text-slate-500'
                                      : 'text-slate-400'
                                }`}
                              >
                                {item.status || 'Pending'}
                              </td>
                              <td className="p-2 border border-slate-300 font-medium">
                                {item.status === 'Done'
                                  ? item.performedBy || (
                                      <span className="text-red-600">
                                        Unassigned
                                      </span>
                                    )
                                  : '—'}
                              </td>
                              <td
                                className={`p-2 border border-slate-300 ${
                                  item.status === 'Done' && !item.performedBy
                                    ? 'text-red-600 font-medium'
                                    : item.status === 'NA'
                                      ? 'text-slate-500'
                                      : 'text-slate-700'
                                }`}
                              >
                                {remark}
                              </td>
                            </tr>
                          );
                        })}
                      </React.Fragment>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          })}
        </div>

        {/* Part C Summary Preview */}
        <table className="w-full border-collapse text-xs">
          <thead>
            <tr>
              <th
                colSpan={2}
                className="bg-navy-900 text-white font-semibold py-2 px-3 text-center border border-slate-300"
              >
                PART C — OVERALL CONCLUSION & SIGN-OFF
              </th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td className="bg-slate-50 font-semibold p-2 border border-slate-300 w-1/3">
                Overall Audit Conclusion
              </td>
              <td className="p-2 border border-slate-300">
                {conclusion.overallConclusion === 'unmodified' &&
                  'Nothing adverse observed — Financial Statements give True & Fair view'}
                {conclusion.overallConclusion === 'modified' &&
                  `Modified Opinion — Refer Audit Report para no. ${conclusion.auditReportParaNo || '______'}`}
                {conclusion.overallConclusion === 'qualified_adverse_disclaimer' &&
                  `Qualified / Adverse / Disclaimer — Refer Audit Memo AQM No. ${conclusion.aqmNo || '______'}`}
              </td>
            </tr>
            <tr>
              <td className="bg-slate-50 font-semibold p-2 border border-slate-300">
                Prepared / Reviewed / Approved By
              </td>
              <td className="p-2 border border-slate-300">
                {[
                  conclusion.preparedBy || '—',
                  conclusion.reviewedBy || '—',
                  conclusion.approvedByPartner || '—',
                ].join('  ·  ')}
              </td>
            </tr>
          </tbody>
        </table>

        {/* Simulated Running Footer */}
        <div className="flex items-center justify-between border-t border-slate-200 pt-2 text-xs text-slate-500">
          <span className="italic">
            For Internal Audit Use Only — Do Not Circulate
          </span>
          <span>A4 Formatted Word (.docx) Export</span>
        </div>
      </div>
    </div>
  );
};
