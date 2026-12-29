import React, { useMemo, useState } from 'react';
import {
  Check,
  CheckCheck,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  FileSignature,
  Search,
} from 'lucide-react';
import type {
  Engagement,
  Outcome,
  ReviewStatus,
  Staff,
  TimeEntry,
} from '../types';
import {
  ALL_OUTCOMES,
  ALL_REVIEW_STATUSES,
  formatDateShort,
  formatHours,
  formatINR,
  formatINRCompact,
} from '../utils/format';
import { OutcomePill, ReviewStatusPill } from '../components/StatusPill';
import { ActionLetterModal } from '../components/ActionLetterModal';
import {
  type ActionLetterType,
  getNextBestAction,
} from '../utils/letterTemplates';

interface ReviewQueueViewProps {
  entries: TimeEntry[];
  engagements: Engagement[];
  staffMap: Map<string, Staff>;
  engagementMap: Map<string, Engagement>;
  initialOutcomeFilter: Outcome | 'All';
  onClearInitialFilter: () => void;
  onUpdateEntry: (
    entryId: string,
    patch: Partial<Pick<TimeEntry, 'outcome' | 'review_status' | 'reviewer_note'>>
  ) => void;
  onApproveAll: (entryIds: string[]) => void;
  onOpenEngagementClause: (engagementId: string, clause: string, quote: string) => void;
  onNotify: (message: string, tone?: 'success' | 'info') => void;
}

export const ReviewQueueView: React.FC<ReviewQueueViewProps> = ({
  entries,
  engagements,
  staffMap,
  engagementMap,
  initialOutcomeFilter,
  onClearInitialFilter,
  onUpdateEntry,
  onApproveAll,
  onOpenEngagementClause,
  onNotify,
}) => {
  const [outcomeFilter, setOutcomeFilter] = useState<Outcome | 'All'>(
    initialOutcomeFilter
  );
  const [statusFilter, setStatusFilter] = useState<ReviewStatus | 'All'>('All');
  const [engagementFilter, setEngagementFilter] = useState<string>('All');
  const [searchQuery, setSearchQuery] = useState('');
  const [expandedId, setExpandedId] = useState<string | null>(
    () => entries.find((e) => e.review_status === 'Pending')?.entry_id ?? null
  );
  const [draftNotes, setDraftNotes] = useState<Record<string, string>>({});
  const [letterModal, setLetterModal] = useState<{
    entryId: string;
    type: ActionLetterType;
  } | null>(null);
  const [sentLetters, setSentLetters] = useState<
    Record<string, ActionLetterType>
  >({});

  // Sync if user jumped from Week overview outcome bar
  React.useEffect(() => {
    if (initialOutcomeFilter !== 'All') {
      setOutcomeFilter(initialOutcomeFilter);
      setStatusFilter('All');
      onClearInitialFilter();
    }
  }, [initialOutcomeFilter, onClearInitialFilter]);

  const filteredEntries = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return entries.filter((e) => {
      if (outcomeFilter !== 'All' && e.outcome !== outcomeFilter) return false;
      if (statusFilter !== 'All' && e.review_status !== statusFilter) return false;
      if (engagementFilter !== 'All' && e.engagement_id !== engagementFilter)
        return false;
      if (q) {
        const eng = engagementMap.get(e.engagement_id);
        const st = staffMap.get(e.employee_id);
        const hay = `${e.description} ${e.clause} ${e.quote} ${e.reason} ${
          eng?.client_name ?? ''
        } ${st?.name ?? ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [
    entries,
    outcomeFilter,
    statusFilter,
    engagementFilter,
    searchQuery,
    engagementMap,
    staffMap,
  ]);

  const statusCounts = useMemo(() => {
    const counts: Record<string, number> = { All: entries.length };
    for (const s of ALL_REVIEW_STATUSES) counts[s] = 0;
    for (const e of entries) counts[e.review_status] += 1;
    return counts;
  }, [entries]);

  const outcomeCounts = useMemo(() => {
    const counts: Record<string, number> = { All: entries.length };
    for (const o of ALL_OUTCOMES) counts[o] = 0;
    for (const e of entries) counts[e.outcome] += 1;
    return counts;
  }, [entries]);

  const filteredValue = useMemo(
    () =>
      filteredEntries.reduce((sum, e) => {
        const rate = staffMap.get(e.employee_id)?.rate_inr_per_hour ?? 0;
        return sum + e.hours * rate;
      }, 0),
    [filteredEntries, staffMap]
  );

  const unapprovedFilteredIds = useMemo(
    () =>
      filteredEntries
        .filter((e) => e.review_status !== 'Approved')
        .map((e) => e.entry_id),
    [filteredEntries]
  );

  const resetFilters = () => {
    setOutcomeFilter('All');
    setStatusFilter('All');
    setEngagementFilter('All');
    setSearchQuery('');
  };

  const activeModalEntry = useMemo(
    () =>
      letterModal
        ? entries.find((e) => e.entry_id === letterModal.entryId) ?? null
        : null,
    [entries, letterModal]
  );
  const activeModalEngagement = activeModalEntry
    ? engagementMap.get(activeModalEntry.engagement_id)
    : undefined;
  const activeModalStaff = activeModalEntry
    ? staffMap.get(activeModalEntry.employee_id)
    : undefined;
  const activeModalPartner = activeModalEngagement
    ? staffMap.get(activeModalEngagement.partner_id)
    : undefined;

  const handleMarkLetterSent = (
    entryId: string,
    letterType: ActionLetterType
  ) => {
    setSentLetters((prev) => ({ ...prev, [entryId]: letterType }));
    const label =
      letterType === 'scope_amendment'
        ? 'Client scope amendment letter'
        : letterType === 'staff_notice'
          ? 'Staff Sec 144 advisory letter'
          : 'Clarification request letter';
    onNotify(`${label} for ${entryId} marked as sent on firm letterhead.`, 'success');
  };

  const getLetterButtonClasses = (type: ActionLetterType) =>
    type === 'staff_notice'
      ? 'bg-[#DC2626] hover:bg-[#B91C1C] text-white'
      : type === 'clarification'
        ? 'bg-[#7C3AED] hover:bg-[#6D28D9] text-white'
        : 'bg-[#0E1A3A] hover:bg-[#162650] text-white';

  const getSentLabel = (type: ActionLetterType) =>
    type === 'scope_amendment'
      ? 'Amendment sent'
      : type === 'staff_notice'
        ? 'Staff letter sent'
        : 'Details requested';

  return (
    <div className="space-y-5">
      {/* Filter Toolbar */}
      <section className="rounded-2xl bg-white border border-slate-200 p-5 space-y-4">
        {/* Search + Engagement + Summary */}
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3 flex-1">
            <div className="relative flex-1 max-w-md">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search client, staff, clause, or description..."
                className="w-full pl-9 pr-3 py-2 text-xs rounded-lg border border-slate-200 bg-slate-50 focus:bg-white focus:border-[#0E1A3A] focus:outline-none text-[#0E1A3A]"
              />
            </div>
            <select
              value={engagementFilter}
              onChange={(e) => setEngagementFilter(e.target.value)}
              aria-label="Filter by engagement"
              className="px-3 py-2 text-xs font-medium rounded-lg border border-slate-200 bg-slate-50 text-[#0E1A3A] focus:bg-white focus:border-[#0E1A3A] focus:outline-none"
            >
              <option value="All">All engagements ({engagements.length})</option>
              {engagements.map((eng) => (
                <option key={eng.engagement_id} value={eng.engagement_id}>
                  {eng.client_name}
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-wrap items-center justify-between lg:justify-end gap-3 shrink-0">
            <div className="text-xs text-slate-500 tabular-nums whitespace-nowrap">
              Showing <strong className="text-[#0E1A3A]">{filteredEntries.length}</strong> entries ·{' '}
              <strong className="text-[#0E1A3A]">{formatINRCompact(filteredValue)}</strong> total value
            </div>
            <button
              type="button"
              onClick={() => onApproveAll(unapprovedFilteredIds)}
              disabled={unapprovedFilteredIds.length === 0}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#14A39A] hover:bg-[#118C84] disabled:bg-slate-200 disabled:text-slate-400 disabled:cursor-not-allowed text-white text-xs font-semibold transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              <CheckCheck className="w-3.5 h-3.5 shrink-0" />
              <span>Approve All</span>
            </button>
          </div>
        </div>

        {/* Status Filter Buttons */}
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-[11px] font-semibold text-slate-400 mr-1">
            Status
          </span>
          {(['All', ...ALL_REVIEW_STATUSES] as const).map((status) => {
            const active = statusFilter === status;
            return (
              <button
                key={status}
                type="button"
                onClick={() => setStatusFilter(status)}
                className={`px-2.5 py-1.5 rounded-lg text-xs font-semibold transition-colors whitespace-nowrap cursor-pointer tabular-nums ${
                  active
                    ? 'bg-[#0E1A3A] text-white'
                    : 'bg-slate-100 text-slate-600 hover:bg-slate-200 hover:text-[#0E1A3A]'
                }`}
              >
                {status} ({statusCounts[status] ?? 0})
              </button>
            );
          })}
        </div>

        {/* Outcome Filter Buttons */}
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-[11px] font-semibold text-slate-400 mr-1">
            Outcome
          </span>
          {(['All', ...ALL_OUTCOMES] as const).map((outcome) => {
            const active = outcomeFilter === outcome;
            return (
              <button
                key={outcome}
                type="button"
                onClick={() => setOutcomeFilter(outcome)}
                className={`px-2.5 py-1.5 rounded-lg text-xs font-semibold transition-colors whitespace-nowrap cursor-pointer tabular-nums ${
                  active
                    ? 'bg-[#14A39A] text-white'
                    : 'bg-slate-100 text-slate-600 hover:bg-slate-200 hover:text-[#0E1A3A]'
                }`}
              >
                {outcome} ({outcomeCounts[outcome] ?? 0})
              </button>
            );
          })}
        </div>
      </section>

      {/* Queue List */}
      {filteredEntries.length === 0 ? (
        <div className="rounded-2xl bg-white border border-slate-200 p-12 text-center">
          <h3 className="font-display text-lg font-bold text-[#0E1A3A]">
            No entries match these filters
          </h3>
          <p className="text-xs text-slate-500 mt-1.5 max-w-md mx-auto">
            Try clearing the status, outcome, or search filter to review all weekly audit timesheet entries.
          </p>
          <button
            type="button"
            onClick={resetFilters}
            className="mt-4 px-4 py-2 text-xs font-semibold text-white bg-[#0E1A3A] hover:bg-[#162650] rounded-lg cursor-pointer"
          >
            Reset filters
          </button>
        </div>
      ) : (
        <div className="space-y-3">
          {filteredEntries.map((entry) => {
            const isExpanded = expandedId === entry.entry_id;
            const staff = staffMap.get(entry.employee_id);
            const eng = engagementMap.get(entry.engagement_id);
            const cost = entry.hours * (staff?.rate_inr_per_hour ?? 0);
            const noteValue =
              draftNotes[entry.entry_id] ?? entry.reviewer_note;
            const noteDirty =
              draftNotes[entry.entry_id] !== undefined &&
              draftNotes[entry.entry_id] !== entry.reviewer_note;
            const nextAction = getNextBestAction(entry);
            const sentType = sentLetters[entry.entry_id];

            return (
              <article
                key={entry.entry_id}
                className={`rounded-2xl bg-white border transition-colors ${
                  isExpanded
                    ? 'border-[#0E1A3A]/45 shadow-sm'
                    : 'border-slate-200 hover:border-slate-300'
                }`}
              >
                {/* Collapsed Header Row */}
                <div className="p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
                  <button
                    type="button"
                    onClick={() =>
                      setExpandedId(isExpanded ? null : entry.entry_id)
                    }
                    className="min-w-0 flex-1 text-left cursor-pointer"
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <OutcomePill outcome={entry.outcome} />
                      <ReviewStatusPill status={entry.review_status} />
                      {sentType && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-[#E3F7F5] border border-[#14A39A]/35 px-2.5 py-0.5 text-[11px] font-semibold text-[#0B6E68] whitespace-nowrap">
                          <Check className="w-3 h-3" />
                          {getSentLabel(sentType)}
                        </span>
                      )}
                      <span className="text-[11px] font-semibold text-slate-500 tabular-nums">
                        Clause {entry.clause}
                      </span>
                      <span className="text-[11px] text-slate-400">·</span>
                      <span className="text-[11px] text-slate-500 tabular-nums">
                        {formatDateShort(entry.date)}
                      </span>
                      {entry.batch_id && (
                        <>
                          <span className="text-[11px] text-slate-400">·</span>
                          <span className="text-[11px] font-semibold text-[#0B6E68]">
                            Imported batch
                          </span>
                        </>
                      )}
                    </div>

                    <h3 className="font-display text-base font-bold text-[#0E1A3A] mt-2 leading-snug">
                      {eng?.client_name ?? entry.engagement_id}
                    </h3>
                    <p className="text-xs text-slate-600 mt-0.5 leading-relaxed">
                      {entry.description}
                    </p>
                    <div className="text-[11px] text-slate-500 mt-1.5">
                      {staff?.name ?? entry.employee_id} · {staff?.role} ·{' '}
                      <span className="tabular-nums">
                        {formatINR(staff?.rate_inr_per_hour ?? 0)}/hr
                      </span>
                    </div>
                  </button>

                  <div className="flex flex-wrap items-center justify-between lg:justify-end gap-3 sm:gap-4 shrink-0 pt-2 lg:pt-0 border-t lg:border-t-0 border-slate-100">
                    {nextAction && (
                      <button
                        type="button"
                        onClick={() =>
                          setLetterModal({
                            entryId: entry.entry_id,
                            type: nextAction.type,
                          })
                        }
                        title={nextAction.description}
                        className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-[11px] font-semibold transition-colors cursor-pointer whitespace-nowrap shadow-xs ${getLetterButtonClasses(
                          nextAction.type
                        )}`}
                      >
                        <FileSignature className="w-3.5 h-3.5 shrink-0" />
                        <span>{nextAction.shortLabel}</span>
                      </button>
                    )}

                    <button
                      type="button"
                      onClick={() =>
                        setExpandedId(isExpanded ? null : entry.entry_id)
                      }
                      aria-label={isExpanded ? 'Collapse entry' : 'Expand entry'}
                      className="flex items-center gap-4 cursor-pointer"
                    >
                      <div className="text-left lg:text-right">
                        <div className="font-display text-xl font-bold text-[#0E1A3A] tabular-nums leading-none">
                          {formatINR(cost)}
                        </div>
                        <div className="text-[11px] text-slate-500 mt-1 tabular-nums">
                          {formatHours(entry.hours)} impact
                        </div>
                      </div>
                      <span className="p-1.5 rounded-lg bg-slate-100 text-slate-600">
                        {isExpanded ? (
                          <ChevronUp className="w-4 h-4" />
                        ) : (
                          <ChevronDown className="w-4 h-4" />
                        )}
                      </span>
                    </button>
                  </div>
                </div>

                {/* Expanded Inspector */}
                {isExpanded && (
                  <div className="px-5 pb-5 pt-4 border-t border-slate-100 space-y-4">
                    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                      {/* Clause & Verbatim Quote */}
                      <div className="rounded-xl bg-[#F4F7FB] border border-slate-200/80 p-4 flex flex-col justify-between">
                        <div>
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-[11px] font-bold text-[#0E1A3A]">
                              Verbatim engagement letter quote · Clause {entry.clause}
                            </span>
                            <button
                              type="button"
                              onClick={() =>
                                onOpenEngagementClause(
                                  entry.engagement_id,
                                  entry.clause,
                                  entry.quote
                                )
                              }
                              className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#0B6E68] hover:underline whitespace-nowrap cursor-pointer"
                            >
                              Open letter
                              <ExternalLink className="w-3 h-3" />
                            </button>
                          </div>
                          <blockquote className="mt-2.5 text-xs text-slate-700 leading-relaxed italic">
                            “{entry.quote}”
                          </blockquote>
                        </div>
                        <div className="mt-3 pt-3 border-t border-slate-200/80">
                          <div className="text-[11px] font-semibold text-slate-500">
                            Reason for classification
                          </div>
                          <p className="text-xs text-[#0E1A3A] mt-0.5 leading-relaxed">
                            {entry.reason}
                          </p>
                        </div>
                      </div>

                      {/* Reviewer Controls */}
                      <div className="space-y-3">
                        <div>
                          <label
                            htmlFor={`outcome-${entry.entry_id}`}
                            className="block text-[11px] font-semibold text-slate-600 mb-1"
                          >
                            Reclassify outcome
                          </label>
                          <select
                            id={`outcome-${entry.entry_id}`}
                            value={entry.outcome}
                            onChange={(e) =>
                              onUpdateEntry(entry.entry_id, {
                                outcome: e.target.value as Outcome,
                              })
                            }
                            className="w-full px-3 py-2 text-xs font-medium rounded-lg border border-slate-200 bg-white text-[#0E1A3A] focus:border-[#0E1A3A] focus:outline-none"
                          >
                            {ALL_OUTCOMES.map((o) => (
                              <option key={o} value={o}>
                                {o}
                              </option>
                            ))}
                          </select>
                        </div>

                        <div>
                          <label
                            htmlFor={`note-${entry.entry_id}`}
                            className="block text-[11px] font-semibold text-slate-600 mb-1"
                          >
                            Reviewer note
                          </label>
                          <textarea
                            id={`note-${entry.entry_id}`}
                            rows={2}
                            value={noteValue}
                            onChange={(e) =>
                              setDraftNotes((prev) => ({
                                ...prev,
                                [entry.entry_id]: e.target.value,
                              }))
                            }
                            placeholder="Add partner guidance, addendum reference, or follow-up action..."
                            className="w-full px-3 py-2 text-xs rounded-lg border border-slate-200 bg-white text-[#0E1A3A] focus:border-[#0E1A3A] focus:outline-none resize-none"
                          />
                          {noteDirty && (
                            <div className="mt-1.5 flex justify-end">
                              <button
                                type="button"
                                onClick={() => {
                                  onUpdateEntry(entry.entry_id, {
                                    reviewer_note: noteValue,
                                  });
                                  setDraftNotes((prev) => {
                                    const next = { ...prev };
                                    delete next[entry.entry_id];
                                    return next;
                                  });
                                }}
                                className="px-3 py-1 text-[11px] font-semibold text-white bg-[#0E1A3A] hover:bg-[#162650] rounded-md cursor-pointer"
                              >
                                Save note
                              </button>
                            </div>
                          )}
                        </div>

                        <div className="flex flex-wrap items-center gap-2 pt-1">
                          <button
                            type="button"
                            onClick={() =>
                              onUpdateEntry(entry.entry_id, {
                                review_status: 'Approved',
                                reviewer_note: noteValue,
                              })
                            }
                            className={`px-3.5 py-2 rounded-lg text-xs font-semibold transition-colors cursor-pointer whitespace-nowrap ${
                              entry.review_status === 'Approved'
                                ? 'bg-[#14A39A] text-white'
                                : 'bg-[#E3F7F5] text-[#0B6E68] hover:bg-[#14A39A] hover:text-white'
                            }`}
                          >
                            Approve
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              onUpdateEntry(entry.entry_id, {
                                review_status: 'Needs info',
                                reviewer_note: noteValue,
                              })
                            }
                            className={`px-3.5 py-2 rounded-lg text-xs font-semibold transition-colors cursor-pointer whitespace-nowrap ${
                              entry.review_status === 'Needs info'
                                ? 'bg-[#2563EB] text-white'
                                : 'bg-[#E8F0FE] text-[#1D4ED8] hover:bg-[#2563EB] hover:text-white'
                            }`}
                          >
                            Needs info
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              onUpdateEntry(entry.entry_id, {
                                review_status: 'Escalated',
                                reviewer_note: noteValue,
                              })
                            }
                            className={`px-3.5 py-2 rounded-lg text-xs font-semibold transition-colors cursor-pointer whitespace-nowrap ${
                              entry.review_status === 'Escalated'
                                ? 'bg-[#DC2626] text-white'
                                : 'bg-[#FEECEC] text-[#B91C1C] hover:bg-[#DC2626] hover:text-white'
                            }`}
                          >
                            Escalate
                          </button>

                          {nextAction && (
                            <button
                              type="button"
                              onClick={() =>
                                setLetterModal({
                                  entryId: entry.entry_id,
                                  type: nextAction.type,
                                })
                              }
                              title={nextAction.description}
                              className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-bold transition-colors cursor-pointer whitespace-nowrap shadow-sm ${getLetterButtonClasses(
                                nextAction.type
                              )}`}
                            >
                              <FileSignature className="w-3.5 h-3.5 shrink-0" />
                              <span>Next Best Action: {nextAction.label}</span>
                            </button>
                          )}
                        </div>
                        {nextAction && (
                          <p className="text-[11px] text-slate-500 leading-snug">
                            {nextAction.description}.
                          </p>
                        )}
                      </div>
                    </div>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}

      <ActionLetterModal
        open={Boolean(letterModal && activeModalEntry)}
        initialType={letterModal?.type ?? 'scope_amendment'}
        entry={activeModalEntry}
        engagement={activeModalEngagement}
        staff={activeModalStaff}
        partner={activeModalPartner}
        onClose={() => setLetterModal(null)}
        onMarkSent={handleMarkLetterSent}
        onNotify={onNotify}
      />
    </div>
  );
};
