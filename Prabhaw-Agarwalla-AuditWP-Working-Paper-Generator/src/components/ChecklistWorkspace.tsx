import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  Check,
  ChevronDown,
  ChevronRight,
  Minus,
  Plus,
  Search,
} from 'lucide-react';
import {
  AUDIT_GROUPS,
  formatDoneRemark,
} from '../data/auditProcedures';
import {
  AuditGroupId,
  AuditProcedureItem,
  ProcedureStatus,
} from '../types/audit';

export type StatusFilter = 'all' | 'Done' | 'NA' | 'pending' | 'missing';

interface ChecklistWorkspaceProps {
  procedures: AuditProcedureItem[];
  teamMembers: string[];
  activeGroup: AuditGroupId | 'all';
  onSelectGroup: (group: AuditGroupId | 'all') => void;
  statusFilter: StatusFilter;
  onStatusFilterChange: (filter: StatusFilter) => void;
  searchQuery: string;
  onSearchQueryChange: (q: string) => void;
  showValidationErrors: boolean;
  onUpdateStatus: (id: string, status: ProcedureStatus) => void;
  onUpdatePerformer: (id: string, performer: string) => void;
  onUpdateCustomNote: (id: string, note: string) => void;
  onBulkSubsectionStatus: (
    group: AuditGroupId,
    subsection: string,
    status: ProcedureStatus,
  ) => void;
  onBulkSubsectionPerformer: (
    group: AuditGroupId,
    subsection: string,
    performer: string,
  ) => void;
  onAddCustomProcedure: (
    group: AuditGroupId,
    partTitle: string,
    subsection: string,
    text: string,
  ) => void;
}

export const ChecklistWorkspace: React.FC<ChecklistWorkspaceProps> = ({
  procedures,
  teamMembers,
  activeGroup,
  onSelectGroup,
  statusFilter,
  onStatusFilterChange,
  searchQuery,
  onSearchQueryChange,
  showValidationErrors,
  onUpdateStatus,
  onUpdatePerformer,
  onUpdateCustomNote,
  onBulkSubsectionStatus,
  onBulkSubsectionPerformer,
  onAddCustomProcedure,
}) => {
  const [collapsedSubs, setCollapsedSubs] = useState<Record<string, boolean>>({});
  const [addingSubKey, setAddingSubKey] = useState<string | null>(null);
  const [newProcText, setNewProcText] = useState('');

  const toggleSub = (key: string) => {
    setCollapsedSubs((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const filteredProcedures = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return procedures.filter((item) => {
      if (activeGroup !== 'all' && item.group !== activeGroup) return false;
      if (statusFilter === 'Done' && item.status !== 'Done') return false;
      if (statusFilter === 'NA' && item.status !== 'NA') return false;
      if (statusFilter === 'pending' && item.status !== '') return false;
      if (
        statusFilter === 'missing' &&
        !(
          item.status === 'Done' &&
          (!item.performedBy || !teamMembers.includes(item.performedBy))
        )
      ) {
        return false;
      }
      if (q) {
        return (
          item.text.toLowerCase().includes(q) ||
          item.subsection.toLowerCase().includes(q) ||
          item.performedBy.toLowerCase().includes(q)
        );
      }
      return true;
    });
  }, [procedures, activeGroup, statusFilter, searchQuery, teamMembers]);

  // Group filtered items into Group -> PartTitle -> Subsection
  const groupedStructure = useMemo(() => {
    const groupsToRender =
      activeGroup === 'all'
        ? AUDIT_GROUPS
        : AUDIT_GROUPS.filter((g) => g.id === activeGroup);

    return groupsToRender
      .map((groupMeta) => {
        const items = filteredProcedures.filter((p) => p.group === groupMeta.id);
        const subMap = new Map<
          string,
          { partTitle: string; subsection: string; items: AuditProcedureItem[] }
        >();

        for (const item of items) {
          const key = `${item.partTitle}::${item.subsection}`;
          if (!subMap.has(key)) {
            subMap.set(key, {
              partTitle: item.partTitle,
              subsection: item.subsection,
              items: [],
            });
          }
          subMap.get(key)!.items.push(item);
        }

        return {
          meta: groupMeta,
          totalInGroup: procedures.filter((p) => p.group === groupMeta.id).length,
          doneInGroup: procedures.filter(
            (p) => p.group === groupMeta.id && p.status === 'Done',
          ).length,
          naInGroup: procedures.filter(
            (p) => p.group === groupMeta.id && p.status === 'NA',
          ).length,
          subsections: Array.from(subMap.entries()).map(([key, val]) => ({
            key,
            ...val,
          })),
        };
      })
      .filter((g) => g.subsections.length > 0);
  }, [filteredProcedures, activeGroup, procedures]);

  const missingCount = useMemo(
    () =>
      procedures.filter(
        (p) =>
          p.status === 'Done' &&
          (!p.performedBy || !teamMembers.includes(p.performedBy)),
      ).length,
    [procedures, teamMembers],
  );

  const handleSaveNewProc = (
    group: AuditGroupId,
    partTitle: string,
    subsection: string,
  ) => {
    const trimmed = newProcText.trim();
    if (!trimmed) return;
    onAddCustomProcedure(group, partTitle, subsection, trimmed);
    setNewProcText('');
    setAddingSubKey(null);
  };

  return (
    <div className="space-y-6">
      {/* Group Filter Tabs + Search + Status Filter */}
      <div className="bg-white border border-slate-200 rounded-lg p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          {/* Group Tabs */}
          <div
            role="tablist"
            aria-label="Audit Areas"
            className="flex flex-wrap items-center gap-1 p-1 bg-slate-100 rounded-lg"
          >
            <button
              type="button"
              role="tab"
              aria-selected={activeGroup === 'all'}
              onClick={() => onSelectGroup('all')}
              className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 ${
                activeGroup === 'all'
                  ? 'bg-white text-slate-900 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              All Areas ({procedures.length})
            </button>
            {AUDIT_GROUPS.map((g) => {
              const count = procedures.filter((p) => p.group === g.id).length;
              const isSelected = activeGroup === g.id;
              return (
                <button
                  key={g.id}
                  type="button"
                  role="tab"
                  aria-selected={isSelected}
                  onClick={() => onSelectGroup(g.id)}
                  className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 ${
                    isSelected
                      ? 'bg-white text-slate-900 shadow-xs'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {g.shortLabel} ({count})
                </button>
              );
            })}
          </div>

          {/* Search Input */}
          <div className="relative w-full sm:w-72">
            <Search
              className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
              aria-hidden="true"
            />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => onSearchQueryChange(e.target.value)}
              placeholder="Search audit procedures..."
              className="w-full rounded-md border border-slate-300 bg-white pl-9 pr-3 py-1.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-navy-900 focus:outline-none focus:ring-2 focus:ring-navy-900/15"
            />
          </div>
        </div>

        {/* Status Segmented Filter */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-100">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-xs font-medium text-slate-500 mr-1">
              Show:
            </span>
            {(
              [
                { id: 'all', label: 'All' },
                { id: 'Done', label: 'Done' },
                { id: 'NA', label: 'NA' },
                { id: 'pending', label: 'Pending' },
                {
                  id: 'missing',
                  label:
                    missingCount > 0
                      ? `Missing Performer (${missingCount})`
                      : 'Missing Performer',
                },
              ] as const
            ).map((f) => {
              const active = statusFilter === f.id;
              return (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => onStatusFilterChange(f.id)}
                  className={`px-2.5 py-1 text-xs font-medium rounded transition-colors whitespace-nowrap shrink-0 ${
                    active
                      ? f.id === 'missing' && missingCount > 0
                        ? 'bg-red-600 text-white'
                        : 'bg-navy-900 text-white'
                      : f.id === 'missing' && missingCount > 0
                        ? 'bg-red-50 text-red-700 hover:bg-red-100'
                        : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                  }`}
                >
                  {f.label}
                </button>
              );
            })}
          </div>

          <p className="text-xs text-slate-500 font-mono tabular-nums">
            Showing {filteredProcedures.length} of {procedures.length} procedures
          </p>
        </div>
      </div>

      {/* Empty Filter State */}
      {groupedStructure.length === 0 && (
        <div className="bg-white border border-slate-200 rounded-lg p-12 text-center">
          <p className="text-sm font-medium text-slate-900">
            No audit procedures match your current filter.
          </p>
          <p className="text-xs text-slate-500 mt-1">
            Clear your search query or switch the status filter back to All.
          </p>
          <button
            type="button"
            onClick={() => {
              onSelectGroup('all');
              onStatusFilterChange('all');
              onSearchQueryChange('');
            }}
            className="mt-4 px-4 py-2 text-xs font-medium rounded-md bg-navy-900 text-white hover:bg-navy-800 transition-colors"
          >
            Reset Filters
          </button>
        </div>
      )}

      {/* Render Each Audit Group */}
      {groupedStructure.map((group) => (
        <section
          key={group.meta.id}
          id={`group-${group.meta.id}`}
          className="space-y-4"
        >
          {/* Group Header */}
          <div className="flex flex-wrap items-baseline justify-between gap-2 px-1">
            <div>
              <h2 className="text-lg font-semibold text-navy-900 tracking-tight">
                {group.meta.label}
              </h2>
              <p className="text-xs text-slate-500">{group.meta.description}</p>
            </div>
            <div className="text-xs text-slate-600 font-mono tabular-nums">
              <span>{group.doneInGroup} Done</span>
              <span className="mx-1.5 text-slate-300" aria-hidden="true">
                ·
              </span>
              <span>{group.naInGroup} NA</span>
              <span className="mx-1.5 text-slate-300" aria-hidden="true">
                ·
              </span>
              <span>{group.totalInGroup} Total</span>
            </div>
          </div>

          {/* Subsections inside Group */}
          <div className="space-y-4">
            {group.subsections.map((sub) => {
              const isCollapsed = !!collapsedSubs[sub.key];
              const subDoneCount = sub.items.filter(
                (i) => i.status === 'Done',
              ).length;
              const subNaCount = sub.items.filter((i) => i.status === 'NA').length;
              const hasAnyDone = subDoneCount > 0;

              return (
                <div
                  key={sub.key}
                  id={`sub-${sub.key.replace(/[^a-zA-Z0-9]/g, '-')}`}
                  className="bg-white border border-slate-200 rounded-lg overflow-hidden"
                >
                  {/* Subsection Toolbar Header */}
                  <div className="bg-navy-50 border-b border-slate-200 px-4 py-2.5 flex flex-wrap items-center justify-between gap-3">
                    <button
                      type="button"
                      onClick={() => toggleSub(sub.key)}
                      className="flex items-center gap-2 text-left group min-w-0"
                    >
                      {isCollapsed ? (
                        <ChevronRight className="w-4 h-4 text-navy-900 shrink-0" />
                      ) : (
                        <ChevronDown className="w-4 h-4 text-navy-900 shrink-0" />
                      )}
                      <div className="min-w-0">
                        <div className="text-xs text-slate-500 font-medium">
                          {sub.partTitle}
                        </div>
                        <div className="text-sm font-semibold text-navy-900 truncate">
                          {sub.subsection}
                        </div>
                      </div>
                    </button>

                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs text-slate-600 font-mono tabular-nums mr-1">
                        {subDoneCount} Done · {subNaCount} NA · {sub.items.length}
                      </span>

                      <button
                        type="button"
                        onClick={() =>
                          onBulkSubsectionStatus(
                            group.meta.id,
                            sub.subsection,
                            'Done',
                          )
                        }
                        className="px-2.5 py-1 text-xs font-medium rounded border border-emerald-300 bg-white text-emerald-800 hover:bg-emerald-50 transition-colors whitespace-nowrap shrink-0"
                      >
                        Mark All Done
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          onBulkSubsectionStatus(
                            group.meta.id,
                            sub.subsection,
                            'NA',
                          )
                        }
                        className="px-2.5 py-1 text-xs font-medium rounded border border-slate-300 bg-white text-slate-700 hover:bg-slate-100 transition-colors whitespace-nowrap shrink-0"
                      >
                        Mark All NA
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          onBulkSubsectionStatus(
                            group.meta.id,
                            sub.subsection,
                            '',
                          )
                        }
                        className="px-2 py-1 text-xs font-medium rounded text-slate-500 hover:text-slate-800 hover:bg-slate-100 transition-colors whitespace-nowrap shrink-0"
                      >
                        Clear
                      </button>

                      {hasAnyDone && teamMembers.length > 0 && (
                        <select
                          aria-label={`Assign all Done procedures in ${sub.subsection}`}
                          value=""
                          onChange={(e) => {
                            if (e.target.value) {
                              onBulkSubsectionPerformer(
                                group.meta.id,
                                sub.subsection,
                                e.target.value,
                              );
                            }
                          }}
                          className="rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-700 focus:border-navy-900 focus:outline-none"
                        >
                          <option value="">Assign section Done to...</option>
                          {teamMembers.map((member) => (
                            <option key={member} value={member}>
                              {member}
                            </option>
                          ))}
                        </select>
                      )}
                    </div>
                  </div>

                  {/* Procedures Table */}
                  {!isCollapsed && (
                    <div className="overflow-x-auto">
                      <table className="w-full text-left border-collapse">
                        <thead>
                          <tr className="bg-slate-50 border-b border-slate-200 text-xs font-semibold text-slate-600">
                            <th className="py-2.5 px-3 w-14 text-center">
                              S.No
                            </th>
                            <th className="py-2.5 px-3 min-w-[260px]">
                              Audit Procedure
                            </th>
                            <th className="py-2.5 px-3 w-40">
                              Status
                            </th>
                            <th className="py-2.5 px-3 w-56">
                              Performed By
                            </th>
                            <th className="py-2.5 px-3 min-w-[240px]">
                              Remarks (Word Output)
                            </th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-200 text-sm">
                          {sub.items.map((item, idx) => {
                            const isDone = item.status === 'Done';
                            const isNA = item.status === 'NA';
                            const validPerformer =
                              isDone &&
                              item.performedBy &&
                              teamMembers.includes(item.performedBy);
                            const isMissingPerformer = isDone && !validPerformer;
                            const highlightError =
                              showValidationErrors && isMissingPerformer;

                            return (
                              <tr
                                key={item.id}
                                id={`row-${item.id}`}
                                className={`align-top transition-colors ${
                                  highlightError
                                    ? 'bg-red-50/70'
                                    : idx % 2 === 1
                                      ? 'bg-slate-50/50 hover:bg-slate-50'
                                      : 'bg-white hover:bg-slate-50'
                                }`}
                              >
                                <td className="py-3 px-3 text-center font-mono text-xs text-slate-500 tabular-nums">
                                  {idx + 1}
                                </td>
                                <td className="py-3 px-3 text-slate-900 leading-snug">
                                  {item.text}
                                </td>
                                <td className="py-2.5 px-3">
                                  <div
                                    className="inline-flex items-center rounded-md border border-slate-200 bg-slate-100 p-0.5"
                                    role="group"
                                    aria-label={`Status for ${item.text}`}
                                  >
                                    <button
                                      type="button"
                                      onClick={() =>
                                        onUpdateStatus(
                                          item.id,
                                          isDone ? '' : 'Done',
                                        )
                                      }
                                      className={`inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium rounded transition-colors whitespace-nowrap shrink-0 ${
                                        isDone
                                          ? 'bg-emerald-700 text-white shadow-xs'
                                          : 'text-slate-600 hover:text-slate-900'
                                      }`}
                                    >
                                      <Check className="w-3.5 h-3.5" aria-hidden="true" />
                                      Done
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() =>
                                        onUpdateStatus(
                                          item.id,
                                          isNA ? '' : 'NA',
                                        )
                                      }
                                      className={`inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium rounded transition-colors whitespace-nowrap shrink-0 ${
                                        isNA
                                          ? 'bg-slate-700 text-white shadow-xs'
                                          : 'text-slate-600 hover:text-slate-900'
                                      }`}
                                    >
                                      <Minus className="w-3.5 h-3.5" aria-hidden="true" />
                                      NA
                                    </button>
                                  </div>
                                </td>
                                <td className="py-2.5 px-3">
                                  {isDone ? (
                                    <div className="space-y-1">
                                      <select
                                        aria-label={`Select team member for ${item.text}`}
                                        value={
                                          validPerformer ? item.performedBy : ''
                                        }
                                        onChange={(e) =>
                                          onUpdatePerformer(
                                            item.id,
                                            e.target.value,
                                          )
                                        }
                                        className={`w-full rounded-md border px-2.5 py-1.5 text-xs font-medium focus:outline-none focus:ring-2 ${
                                          highlightError
                                            ? 'border-red-500 bg-white text-red-900 focus:border-red-600 focus:ring-red-500/20'
                                            : isMissingPerformer
                                              ? 'border-amber-400 bg-amber-50/40 text-slate-900 focus:border-navy-900 focus:ring-navy-900/15'
                                              : 'border-slate-300 bg-white text-slate-900 focus:border-navy-900 focus:ring-navy-900/15'
                                        }`}
                                      >
                                        <option value="">
                                          {teamMembers.length === 0
                                            ? 'Add team members above...'
                                            : 'Select team member...'}
                                        </option>
                                        {teamMembers.map((member) => (
                                          <option key={member} value={member}>
                                            {member}
                                          </option>
                                        ))}
                                      </select>
                                      {highlightError && (
                                        <div className="flex items-center gap-1 text-xs font-medium text-red-600">
                                          <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                                          <span>Select team member</span>
                                        </div>
                                      )}
                                    </div>
                                  ) : isNA ? (
                                    <span className="text-xs text-slate-500">
                                      Not required
                                    </span>
                                  ) : (
                                    <span className="text-xs text-slate-400">
                                      —
                                    </span>
                                  )}
                                </td>
                                <td className="py-2.5 px-3 text-xs leading-relaxed">
                                  {isDone ? (
                                    validPerformer ? (
                                      <span className="text-slate-700">
                                        {formatDoneRemark(
                                          item.performedBy,
                                          item.text,
                                        )}
                                      </span>
                                    ) : (
                                      <span className="text-amber-700">
                                        Select who performed the work to populate remarks.
                                      </span>
                                    )
                                  ) : isNA ? (
                                    <input
                                      type="text"
                                      value={item.customNote}
                                      onChange={(e) =>
                                        onUpdateCustomNote(
                                          item.id,
                                          e.target.value,
                                        )
                                      }
                                      placeholder="Optional NA reason (defaults to Not Applicable)"
                                      className="w-full rounded border border-slate-200 bg-white px-2 py-1 text-xs text-slate-700 placeholder:text-slate-400 focus:border-navy-900 focus:outline-none"
                                    />
                                  ) : (
                                    <span className="text-slate-400">—</span>
                                  )}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>

                      {/* Add Custom Procedure Row */}
                      <div className="border-t border-slate-200 bg-slate-50/40 px-4 py-2">
                        {addingSubKey === sub.key ? (
                          <div className="flex flex-wrap items-center gap-2">
                            <input
                              type="text"
                              value={newProcText}
                              onChange={(e) => setNewProcText(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === 'Enter') {
                                  handleSaveNewProc(
                                    group.meta.id,
                                    sub.partTitle,
                                    sub.subsection,
                                  );
                                }
                              }}
                              placeholder={`Add custom procedure under ${sub.subsection}...`}
                              className="flex-1 min-w-[240px] rounded border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-900 focus:border-navy-900 focus:outline-none"
                            />
                            <button
                              type="button"
                              onClick={() =>
                                handleSaveNewProc(
                                  group.meta.id,
                                  sub.partTitle,
                                  sub.subsection,
                                )
                              }
                              className="px-3 py-1.5 text-xs font-medium rounded bg-navy-900 text-white hover:bg-navy-800 transition-colors whitespace-nowrap"
                            >
                              Add Procedure
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setAddingSubKey(null);
                                setNewProcText('');
                              }}
                              className="px-2.5 py-1.5 text-xs font-medium rounded text-slate-600 hover:bg-slate-200 transition-colors whitespace-nowrap"
                            >
                              Cancel
                            </button>
                          </div>
                        ) : (
                          <button
                            type="button"
                            onClick={() => {
                              setAddingSubKey(sub.key);
                              setNewProcText('');
                            }}
                            className="inline-flex items-center gap-1.5 text-xs font-medium text-navy-900 hover:text-navy-800"
                          >
                            <Plus className="w-3.5 h-3.5" aria-hidden="true" />
                            Add custom procedure to {sub.subsection}
                          </button>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      ))}
    </div>
  );
};
