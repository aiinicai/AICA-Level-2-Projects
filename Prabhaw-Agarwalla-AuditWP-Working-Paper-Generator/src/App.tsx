import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  FileDown,
  RotateCcw,
  Users,
} from 'lucide-react';
import { ChecklistWorkspace, StatusFilter } from './components/ChecklistWorkspace';
import { PartAForm } from './components/PartAForm';
import { PartCForm } from './components/PartCForm';
import { WordPreview } from './components/WordPreview';
import {
  AUDIT_GROUPS,
  createInitialProcedures,
  DEFAULT_CONCLUSION_INFO,
  DEFAULT_ENTITY_INFO,
} from './data/auditProcedures';
import {
  AuditGroupId,
  AuditProcedureItem,
  ConclusionInfo,
  EntityInfo,
  ProcedureStatus,
} from './types/audit';
import { generateWorkingPaperDocx } from './utils/generateWorkingPaperDocx';

type ActiveTab = 'checklist' | 'entity' | 'conclusion' | 'preview';

const STORAGE_KEY = 'auditwp_working_paper_v1';

interface PersistedState {
  teamMembersInput: string;
  entity: EntityInfo;
  procedures: AuditProcedureItem[];
  conclusion: ConclusionInfo;
}

function parseTeamMembers(input: string): string[] {
  const seen = new Set<string>();
  const result: string[] = [];
  for (const part of input.split(',')) {
    const trimmed = part.trim();
    if (trimmed && !seen.has(trimmed)) {
      seen.add(trimmed);
      result.push(trimmed);
    }
  }
  return result;
}

export default function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>('checklist');
  const [activeGroup, setActiveGroup] = useState<AuditGroupId | 'all'>('all');
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all');
  const [searchQuery, setSearchQuery] = useState('');

  const [teamMembersInput, setTeamMembersInput] = useState<string>(() => {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as PersistedState;
        if (typeof parsed.teamMembersInput === 'string') {
          return parsed.teamMembersInput;
        }
      }
    } catch {
      // ignore storage errors
    }
    return '';
  });

  const [entity, setEntity] = useState<EntityInfo>(() => {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as PersistedState;
        if (parsed.entity) return parsed.entity;
      }
    } catch {
      // ignore
    }
    return DEFAULT_ENTITY_INFO;
  });

  const [procedures, setProcedures] = useState<AuditProcedureItem[]>(() => {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as PersistedState;
        if (Array.isArray(parsed.procedures) && parsed.procedures.length > 0) {
          return parsed.procedures;
        }
      }
    } catch {
      // ignore
    }
    return createInitialProcedures();
  });

  const [conclusion, setConclusion] = useState<ConclusionInfo>(() => {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as PersistedState;
        if (parsed.conclusion) return parsed.conclusion;
      }
    } catch {
      // ignore
    }
    return DEFAULT_CONCLUSION_INFO;
  });

  const [showValidationErrors, setShowValidationErrors] = useState(false);
  const [validationMessage, setValidationMessage] = useState<string | null>(
    null,
  );
  const [exportSuccessMessage, setExportSuccessMessage] = useState<
    string | null
  >(null);
  const [isExporting, setIsExporting] = useState(false);

  const teamMembers = useMemo(
    () => parseTeamMembers(teamMembersInput),
    [teamMembersInput],
  );

  // Persist to localStorage
  useEffect(() => {
    try {
      const state: PersistedState = {
        teamMembersInput,
        entity,
        procedures,
        conclusion,
      };
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
    } catch {
      // ignore quota errors
    }
  }, [teamMembersInput, entity, procedures, conclusion]);

  const missingPerformerItems = useMemo(
    () =>
      procedures.filter(
        (p) =>
          p.status === 'Done' &&
          (!p.performedBy || !teamMembers.includes(p.performedBy)),
      ),
    [procedures, teamMembers],
  );

  // Automatically clear validation alert once all Done procedures have a valid team member
  useEffect(() => {
    if (showValidationErrors && missingPerformerItems.length === 0) {
      setShowValidationErrors(false);
      setValidationMessage(null);
    }
  }, [showValidationErrors, missingPerformerItems.length]);

  const stats = useMemo(() => {
    const total = procedures.length;
    const done = procedures.filter((p) => p.status === 'Done').length;
    const na = procedures.filter((p) => p.status === 'NA').length;
    const pending = total - done - na;
    return { total, done, na, pending };
  }, [procedures]);

  const handleUpdateStatus = (id: string, status: ProcedureStatus) => {
    setExportSuccessMessage(null);
    setProcedures((prev) =>
      prev.map((item) => {
        if (item.id !== id) return item;
        return {
          ...item,
          status,
          performedBy: status === 'Done' ? item.performedBy : '',
        };
      }),
    );
  };

  const handleUpdatePerformer = (id: string, performer: string) => {
    setExportSuccessMessage(null);
    setProcedures((prev) =>
      prev.map((item) =>
        item.id === id ? { ...item, performedBy: performer } : item,
      ),
    );
  };

  const handleUpdateCustomNote = (id: string, note: string) => {
    setProcedures((prev) =>
      prev.map((item) =>
        item.id === id ? { ...item, customNote: note } : item,
      ),
    );
  };

  const handleBulkSubsectionStatus = (
    group: AuditGroupId,
    subsection: string,
    status: ProcedureStatus,
  ) => {
    setExportSuccessMessage(null);
    setProcedures((prev) =>
      prev.map((item) => {
        if (item.group === group && item.subsection === subsection) {
          return {
            ...item,
            status,
            performedBy: status === 'Done' ? item.performedBy : '',
          };
        }
        return item;
      }),
    );
  };

  const handleBulkSubsectionPerformer = (
    group: AuditGroupId,
    subsection: string,
    performer: string,
  ) => {
    setExportSuccessMessage(null);
    setProcedures((prev) =>
      prev.map((item) => {
        if (
          item.group === group &&
          item.subsection === subsection &&
          item.status === 'Done'
        ) {
          return { ...item, performedBy: performer };
        }
        return item;
      }),
    );
  };

  const handleAddCustomProcedure = (
    group: AuditGroupId,
    partTitle: string,
    subsection: string,
    text: string,
  ) => {
    const newId = `custom-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    setProcedures((prev) => {
      let lastIdx = -1;
      prev.forEach((p, idx) => {
        if (p.group === group && p.subsection === subsection) {
          lastIdx = idx;
        }
      });
      const newItem: AuditProcedureItem = {
        id: newId,
        sNo: 0,
        group,
        partTitle,
        subsection,
        text,
        status: '',
        performedBy: '',
        customNote: '',
        isCustom: true,
      };
      if (lastIdx === -1) return [...prev, newItem];
      const next = [...prev];
      next.splice(lastIdx + 1, 0, newItem);
      return next;
    });
  };

  const handleLoadSample = () => {
    const sampleTeam = 'Mr Amit Sharma, Ms Riya Gupta, CA Neha Das';
    setTeamMembersInput(sampleTeam);
    setEntity({
      ...DEFAULT_ENTITY_INFO,
      entityName: 'Apex Precision Components Pvt Ltd',
      entityType: 'Pvt Ltd',
      registeredAddress: 'Plot 42, MIDC Chakan, Pune, Maharashtra - 410501',
      panTan: 'AABCA4821K / PNEA10293B',
      cinLlpin: 'U29100PN2019PTC184210',
      financialYear: 'FY 2025-26',
      engagementPartner: 'CA Rajesh Verma',
      auditType: 'Statutory',
      reportingFramework: 'Ind AS',
      totalRevenue: '₹ 48,50,00,000',
      netProfitLoss: '₹ 4,20,00,000',
      totalAssets: '₹ 62,10,00,000',
      netWorth: '₹ 28,40,00,000',
      overallMateriality: '₹ 48,50,000',
      performanceMateriality: '₹ 36,37,500',
      clearlyTrivialThreshold: '₹ 2,42,500',
      preparedBy: 'Mr Amit Sharma',
      reviewedBy: 'CA Neha Das',
      approvedBy: 'CA Rajesh Verma',
    });

    const sampleMembers = parseTeamMembers(sampleTeam);
    setProcedures((prev) =>
      prev.map((item, idx) => {
        if (item.subsection === 'Property, Plant & Equipment (PPE)') {
          return {
            ...item,
            status: 'Done',
            performedBy: sampleMembers[idx % 2],
          };
        }
        if (item.subsection === 'Capital Work-In-Progress (CWIP)') {
          return {
            ...item,
            status: 'NA',
            performedBy: '',
            customNote: 'No capital work-in-progress during FY 2025-26',
          };
        }
        if (item.subsection === 'Revenue from Operations') {
          return {
            ...item,
            status: 'Done',
            performedBy: sampleMembers[1],
          };
        }
        if (item.subsection === 'CARO 2020 Reporting (Companies only)') {
          return {
            ...item,
            status: 'Done',
            performedBy: sampleMembers[2],
          };
        }
        if (item.subsection === 'Going Concern Assessment') {
          return {
            ...item,
            status: 'Done',
            performedBy: sampleMembers[2],
          };
        }
        return item;
      }),
    );
    setConclusion({
      ...DEFAULT_CONCLUSION_INFO,
      overallConclusion: 'unmodified',
      keyObservations: 'Nil — No adverse findings observed during audit.',
      outstandingItems: 'Nil',
      mrlObtained: 'Yes',
      preparedBy: 'Mr Amit Sharma',
      reviewedBy: 'CA Neha Das',
      approvedByPartner: 'CA Rajesh Verma',
    });
    setShowValidationErrors(false);
    setValidationMessage(null);
    setExportSuccessMessage(null);
  };

  const handleResetAll = () => {
    setTeamMembersInput('');
    setEntity(DEFAULT_ENTITY_INFO);
    setProcedures(createInitialProcedures());
    setConclusion(DEFAULT_CONCLUSION_INFO);
    setShowValidationErrors(false);
    setValidationMessage(null);
    setExportSuccessMessage(null);
    setStatusFilter('all');
    setActiveGroup('all');
    setSearchQuery('');
  };

  const handleExportWord = async () => {
    setExportSuccessMessage(null);

    if (missingPerformerItems.length > 0) {
      setShowValidationErrors(true);
      setValidationMessage(
        `Please select the person who performed the work for every procedure marked as Done before generating the Word file (${missingPerformerItems.length} ${
          missingPerformerItems.length === 1 ? 'procedure needs' : 'procedures need'
        } a team member).`,
      );
      return;
    }

    setShowValidationErrors(false);
    setValidationMessage(null);
    setIsExporting(true);

    try {
      const blob = await generateWorkingPaperDocx({
        entity,
        teamMembers,
        procedures,
        conclusion,
      });

      const safeEntityName = (entity.entityName || 'Client_Engagement')
        .trim()
        .replace(/[^a-zA-Z0-9_-]+/g, '_');
      const safeFy = (entity.financialYear || 'FY')
        .trim()
        .replace(/[^a-zA-Z0-9_-]+/g, '_');
      const fileName = `Audit_Working_Paper_${safeEntityName}_${safeFy}.docx`;

      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = fileName;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);

      setExportSuccessMessage(`Word file downloaded: ${fileName}`);
    } catch (err) {
      console.error('Failed to generate Word document:', err);
      setValidationMessage(
        'Could not generate the Word document. Please check your entries and try again.',
      );
    } finally {
      setIsExporting(false);
    }
  };

  const handleJumpToMissing = () => {
    setActiveTab('checklist');
    setActiveGroup('all');
    setSearchQuery('');
    setStatusFilter('missing');
    if (missingPerformerItems.length > 0) {
      const firstId = missingPerformerItems[0].id;
      setTimeout(() => {
        const el = document.getElementById(`row-${firstId}`);
        el?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }, 60);
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-900">
      {/* Strict 3-Zone Top Bar Contract */}
      <header className="sticky top-0 z-30 bg-white border-b border-slate-200 px-6 py-3.5 flex items-center justify-between gap-8">
        <a
          href="#top"
          onClick={(e) => {
            e.preventDefault();
            setActiveTab('checklist');
          }}
          className="text-lg font-bold tracking-tight text-navy-900 font-display whitespace-nowrap shrink-0"
        >
          AuditWP
        </a>

        <nav
          aria-label="Primary sections"
          className="hidden md:flex items-center gap-6 text-sm font-medium text-slate-600"
        >
          {(
            [
              { id: 'checklist', label: 'Checklist' },
              { id: 'entity', label: 'Entity Info' },
              { id: 'conclusion', label: 'Conclusion' },
              { id: 'preview', label: 'Word Preview' },
            ] as const
          ).map((nav) => {
            const active = activeTab === nav.id;
            return (
              <button
                key={nav.id}
                type="button"
                onClick={() => setActiveTab(nav.id)}
                className={`py-1 border-b-2 transition-colors whitespace-nowrap shrink-0 ${
                  active
                    ? 'border-navy-900 text-navy-900 font-semibold'
                    : 'border-transparent hover:text-slate-900 hover:border-slate-300'
                }`}
              >
                {nav.label}
              </button>
            );
          })}
        </nav>

        <div className="flex items-center shrink-0">
          <button
            type="button"
            onClick={handleExportWord}
            disabled={isExporting}
            className="inline-flex items-center gap-2 px-4 py-2 text-xs font-semibold text-white bg-navy-900 rounded-md hover:bg-navy-800 disabled:opacity-60 transition-colors whitespace-nowrap shrink-0"
          >
            <FileDown className="w-4 h-4" aria-hidden="true" />
            {isExporting ? 'Generating Word...' : 'Download Word (.docx)'}
          </button>
        </div>
      </header>

      {/* Mobile Nav Strip (below header on small screens) */}
      <div className="md:hidden bg-white border-b border-slate-200 px-4 py-2 flex items-center gap-3 overflow-x-auto">
        {(
          [
            { id: 'checklist', label: 'Checklist' },
            { id: 'entity', label: 'Entity Info' },
            { id: 'conclusion', label: 'Conclusion' },
            { id: 'preview', label: 'Word Preview' },
          ] as const
        ).map((nav) => (
          <button
            key={nav.id}
            type="button"
            onClick={() => setActiveTab(nav.id)}
            className={`px-3 py-1.5 text-xs font-medium rounded-md whitespace-nowrap shrink-0 ${
              activeTab === nav.id
                ? 'bg-navy-900 text-white'
                : 'text-slate-600 bg-slate-100'
            }`}
          >
            {nav.label}
          </button>
        ))}
      </div>

      {/* Main Workspace Container */}
      <div className="flex-1 max-w-[1440px] w-full mx-auto px-4 sm:px-6 py-6 flex flex-col lg:flex-row gap-6">
        {/* Left Navigation Sidebar */}
        <aside className="lg:w-64 shrink-0 space-y-5">
          <div className="bg-white border border-slate-200 rounded-lg p-4 space-y-4 lg:sticky lg:top-20">
            <div>
              <h2 className="text-xs font-semibold text-slate-500">
                Working Paper Sections
              </h2>
              <div className="mt-2.5 space-y-1">
                <button
                  type="button"
                  onClick={() => setActiveTab('entity')}
                  className={`w-full flex items-center justify-between px-2.5 py-2 text-xs font-medium rounded-md transition-colors ${
                    activeTab === 'entity'
                      ? 'bg-navy-50 text-navy-900 font-semibold'
                      : 'text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  <span className="truncate">Part A: Entity Information</span>
                </button>

                <div className="pt-2 pb-1 px-2.5 text-xs font-semibold text-slate-500">
                  Part B: Audit Procedures
                </div>

                {AUDIT_GROUPS.map((group) => {
                  const groupProcs = procedures.filter(
                    (p) => p.group === group.id,
                  );
                  const doneCount = groupProcs.filter(
                    (p) => p.status === 'Done',
                  ).length;
                  const naCount = groupProcs.filter(
                    (p) => p.status === 'NA',
                  ).length;
                  const completed = doneCount + naCount;
                  const isActive =
                    activeTab === 'checklist' && activeGroup === group.id;

                  return (
                    <button
                      key={group.id}
                      type="button"
                      onClick={() => {
                        setActiveTab('checklist');
                        setActiveGroup(group.id);
                      }}
                      className={`w-full flex items-center justify-between px-2.5 py-2 text-xs rounded-md transition-colors ${
                        isActive
                          ? 'bg-navy-900 text-white font-semibold'
                          : 'text-slate-700 hover:bg-slate-100 font-medium'
                      }`}
                    >
                      <span className="truncate">{group.label}</span>
                      <span
                        className={`font-mono tabular-nums text-[11px] shrink-0 ml-2 ${
                          isActive ? 'text-slate-200' : 'text-slate-500'
                        }`}
                      >
                        {completed}/{groupProcs.length}
                      </span>
                    </button>
                  );
                })}

                <button
                  type="button"
                  onClick={() => setActiveTab('conclusion')}
                  className={`w-full flex items-center justify-between px-2.5 py-2 text-xs font-medium rounded-md transition-colors mt-1 ${
                    activeTab === 'conclusion'
                      ? 'bg-navy-50 text-navy-900 font-semibold'
                      : 'text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  <span className="truncate">Part C: Overall Conclusion</span>
                </button>
              </div>
            </div>

            {/* Progress Summary (Unboxed clean typography) */}
            <div className="pt-4 border-t border-slate-200 space-y-2 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-slate-500">Total Procedures</span>
                <span className="font-mono tabular-nums font-semibold text-slate-900">
                  {stats.total}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-emerald-700 font-medium">Marked Done</span>
                <span className="font-mono tabular-nums font-semibold text-emerald-700">
                  {stats.done}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-slate-600">Marked NA</span>
                <span className="font-mono tabular-nums font-semibold text-slate-700">
                  {stats.na}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-slate-500">Pending</span>
                <span className="font-mono tabular-nums text-slate-600">
                  {stats.pending}
                </span>
              </div>
            </div>

            {/* Quick Workspace Utilities */}
            <div className="pt-4 border-t border-slate-200 flex flex-col gap-2">
              <button
                type="button"
                onClick={handleLoadSample}
                className="w-full py-1.5 px-3 text-xs font-medium text-navy-900 bg-navy-50 hover:bg-navy-100 rounded-md transition-colors text-center"
              >
                Load Sample Engagement
              </button>
              <button
                type="button"
                onClick={handleResetAll}
                className="w-full inline-flex items-center justify-center gap-1.5 py-1.5 px-3 text-xs font-medium text-slate-600 hover:text-slate-900 hover:bg-slate-100 rounded-md transition-colors"
              >
                <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" />
                Reset Working Paper
              </button>
            </div>
          </div>
        </aside>

        {/* Main Content Viewport */}
        <main className="flex-1 min-w-0 space-y-5">
          {/* Top Workspace Setup Card: Team Members Input + Entity Summary */}
          <section className="bg-white border border-slate-200 rounded-lg p-5 space-y-4">
            <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
              <div className="flex-1">
                <label
                  htmlFor="team-members-input"
                  className="flex items-center gap-2 text-sm font-semibold text-navy-900 mb-1.5"
                >
                  <Users className="w-4 h-4 text-navy-900" aria-hidden="true" />
                  Audit Team Members (comma-separated)
                </label>
                <input
                  id="team-members-input"
                  type="text"
                  value={teamMembersInput}
                  onChange={(e) => {
                    setTeamMembersInput(e.target.value);
                    setExportSuccessMessage(null);
                  }}
                  placeholder="Mr Amit Sharma, Ms Riya Gupta, CA Neha Das"
                  className="w-full rounded-md border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-navy-900 focus:outline-none focus:ring-2 focus:ring-navy-900/15"
                />
              </div>

              <div className="md:w-72">
                <label
                  htmlFor="quick-entity-input"
                  className="block text-xs font-medium text-slate-600 mb-1.5"
                >
                  Client / Entity Name
                </label>
                <input
                  id="quick-entity-input"
                  type="text"
                  value={entity.entityName}
                  onChange={(e) =>
                    setEntity((prev) => ({
                      ...prev,
                      entityName: e.target.value,
                    }))
                  }
                  placeholder="e.g., Horizon Manufacturing Pvt Ltd"
                  className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-navy-900 focus:outline-none focus:ring-2 focus:ring-navy-900/15"
                />
              </div>
            </div>

            {/* Unboxed Team Roster & Quick Stats */}
            <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-100 text-xs text-slate-600">
              <div>
                <span className="font-medium text-slate-700">
                  Team Roster ({teamMembers.length}):{' '}
                </span>
                {teamMembers.length > 0 ? (
                  <span className="text-slate-800">
                    {teamMembers.join('  ·  ')}
                  </span>
                ) : (
                  <span className="text-slate-400">
                    Enter team member names separated by commas to enable assignment dropdowns on Done procedures.
                  </span>
                )}
              </div>

              <div className="font-mono tabular-nums text-slate-500">
                {stats.done} Done · {stats.na} NA · {stats.pending} Pending
              </div>
            </div>
          </section>

          {/* Validation Error Banner (blocks Word generation when Done rows lack a team member) */}
          {validationMessage && (
            <div
              role="alert"
              className="bg-red-50 border border-red-300 rounded-lg px-4 py-3.5 flex flex-wrap items-center justify-between gap-3"
            >
              <div className="flex items-start gap-2.5">
                <AlertTriangle
                  className="w-5 h-5 text-red-600 shrink-0 mt-0.5"
                  aria-hidden="true"
                />
                <div>
                  <p className="text-sm font-semibold text-red-900">
                    Word Document Not Generated
                  </p>
                  <p className="text-xs text-red-800 mt-0.5">
                    {validationMessage}
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-2">
                {missingPerformerItems.length > 0 && (
                  <button
                    type="button"
                    onClick={handleJumpToMissing}
                    className="px-3 py-1.5 text-xs font-semibold rounded-md bg-red-600 text-white hover:bg-red-700 transition-colors whitespace-nowrap shrink-0"
                  >
                    Show Missing ({missingPerformerItems.length})
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => setValidationMessage(null)}
                  className="px-2.5 py-1.5 text-xs font-medium text-red-800 hover:bg-red-100 rounded-md transition-colors whitespace-nowrap shrink-0"
                >
                  Dismiss
                </button>
              </div>
            </div>
          )}

          {/* Export Confirmation Banner */}
          {exportSuccessMessage && (
            <div
              role="status"
              className="bg-emerald-50 border border-emerald-300 rounded-lg px-4 py-3 flex items-center justify-between gap-3"
            >
              <div className="flex items-center gap-2.5">
                <CheckCircle2
                  className="w-4 h-4 text-emerald-700 shrink-0"
                  aria-hidden="true"
                />
                <span className="text-xs font-medium text-emerald-900">
                  {exportSuccessMessage}
                </span>
              </div>
              <button
                type="button"
                onClick={() => setExportSuccessMessage(null)}
                className="text-xs font-medium text-emerald-800 hover:underline"
              >
                Dismiss
              </button>
            </div>
          )}

          {/* Active Workspace View */}
          {activeTab === 'checklist' && (
            <ChecklistWorkspace
              procedures={procedures}
              teamMembers={teamMembers}
              activeGroup={activeGroup}
              onSelectGroup={setActiveGroup}
              statusFilter={statusFilter}
              onStatusFilterChange={setStatusFilter}
              searchQuery={searchQuery}
              onSearchQueryChange={setSearchQuery}
              showValidationErrors={showValidationErrors}
              onUpdateStatus={handleUpdateStatus}
              onUpdatePerformer={handleUpdatePerformer}
              onUpdateCustomNote={handleUpdateCustomNote}
              onBulkSubsectionStatus={handleBulkSubsectionStatus}
              onBulkSubsectionPerformer={handleBulkSubsectionPerformer}
              onAddCustomProcedure={handleAddCustomProcedure}
            />
          )}

          {activeTab === 'entity' && (
            <PartAForm
              entity={entity}
              teamMembers={teamMembers}
              onChange={setEntity}
            />
          )}

          {activeTab === 'conclusion' && (
            <PartCForm conclusion={conclusion} onChange={setConclusion} />
          )}

          {activeTab === 'preview' && (
            <WordPreview
              entity={entity}
              teamMembers={teamMembers}
              procedures={procedures}
              conclusion={conclusion}
            />
          )}
        </main>
      </div>
    </div>
  );
}
