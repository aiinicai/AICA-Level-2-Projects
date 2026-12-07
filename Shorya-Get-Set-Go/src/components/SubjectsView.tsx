import React, { useState } from 'react';
import { BookOpen, Check, Download, Edit3, FileSpreadsheet, Plus, Sliders, X } from 'lucide-react';
import { StudentSubject, SubjectStream } from '../types/study';
import { generateUUID } from '../utils/scoreEngine';
import {
  downloadCSVSubjectTemplate,
  downloadExcelSubjectTemplate,
  parseSubjectsFromSpreadsheet,
} from '../utils/exportReports';

interface SubjectsViewProps {
  subjects: StudentSubject[];
  academicSession: string;
  onToggleSubjectActive: (code: string) => void;
  onUpdateSubject: (code: string, updates: Partial<StudentSubject>) => void;
  onAddSubject: (subject: StudentSubject) => void;
  onImportSubjects: (imported: StudentSubject[]) => void;
  onOpenSubjectWizard: () => void;
  onOpenSubjectChapters: (code: string) => void;
}

export const SubjectsView: React.FC<SubjectsViewProps> = ({
  subjects,
  academicSession,
  onToggleSubjectActive,
  onUpdateSubject,
  onAddSubject,
  onImportSubjects,
  onOpenSubjectWizard,
  onOpenSubjectChapters,
}) => {
  const [streamFilter, setStreamFilter] = useState<'ALL' | SubjectStream>('ALL');
  const [editingCode, setEditingCode] = useState<string | null>(null);
  const [editName, setEditName] = useState('');
  const [editTextbook, setEditTextbook] = useState('');

  const [showAddModal, setShowAddModal] = useState(false);
  const [showImportModal, setShowImportModal] = useState(false);
  const [importFeedback, setImportFeedback] = useState<string | null>(null);

  const [newCode, setNewCode] = useState('');
  const [newName, setNewName] = useState('');
  const [newStream, setNewStream] = useState<SubjectStream>(SubjectStream.OTHER);
  const [newTextbook, setNewTextbook] = useState('');
  const [newColor, setNewColor] = useState('#6278D8');

  const activeSubjects = subjects.filter((s) => s.isActive);
  const filteredCatalog =
    streamFilter === 'ALL' ? subjects : subjects.filter((s) => s.stream === streamFilter);

  const startEdit = (sub: StudentSubject) => {
    setEditingCode(sub.code);
    setEditName(sub.name);
    setEditTextbook(sub.textbookName);
  };

  const saveEdit = (code: string) => {
    onUpdateSubject(code, {
      name: editName.trim() || code,
      textbookName: editTextbook.trim(),
    });
    setEditingCode(null);
  };

  const handleAddSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const cleanCode = newCode.trim().toUpperCase().replace(/[^A-Z0-9]/g, '');
    if (!cleanCode || !newName.trim()) return;
    if (subjects.some((s) => s.code === cleanCode)) return;

    onAddSubject({
      id: generateUUID(),
      code: cleanCode,
      name: newName.trim(),
      stream: newStream,
      textbookName: newTextbook.trim() || `NCERT ${newName.trim()} (Class XI)`,
      colorHex: newColor,
      isActive: true,
      isSystem: false,
      academicSession,
    });
    setNewCode('');
    setNewName('');
    setNewTextbook('');
    setShowAddModal(false);
  };

  const handleSpreadsheetUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const buffer = reader.result as ArrayBuffer;
      const parsed = parseSubjectsFromSpreadsheet(buffer, academicSession);
      if (parsed.length === 0) {
        setImportFeedback('No valid subject rows found. Check the Excel or CSV template format.');
        return;
      }
      onImportSubjects(parsed);
      setImportFeedback(`Imported and updated ${parsed.length} subjects with unique IDs.`);
    };
    reader.readAsArrayBuffer(file);
  };

  const inputCls =
    'w-full min-h-[40px] rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-3 py-2 text-sm text-[#343746] dark:text-[#F1F3FA] focus:outline-none focus:ring-2 focus:ring-[#6278D8] dark:focus:ring-[#9BB2FF]';

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-extrabold text-[#343746] dark:text-[#F1F3FA]">
            My Subjects
          </h1>
          <p className="text-sm text-[#62667A] dark:text-[#B7C0D3] mt-0.5">
            Select only the CBSE Class 11 subjects in your school combination ({activeSubjects.length} active · Session {academicSession})
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => {
              setImportFeedback(null);
              setShowImportModal(true);
            }}
            className="min-h-[42px] px-3.5 py-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF]/60 dark:hover:bg-[#303B52] flex items-center gap-1.5 cursor-pointer transition-colors"
          >
            <FileSpreadsheet className="w-3.5 h-3.5" />
            <span>Import Excel / CSV</span>
          </button>
          <button
            type="button"
            onClick={onOpenSubjectWizard}
            className="min-h-[42px] px-3.5 py-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF]/60 dark:hover:bg-[#303B52] flex items-center gap-1.5 cursor-pointer transition-colors"
          >
            <Sliders className="w-3.5 h-3.5" />
            <span>Subject Selection Wizard</span>
          </button>
          <button
            type="button"
            onClick={() => setShowAddModal(true)}
            className="min-h-[42px] px-4 py-2 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-xs font-semibold text-[#FAF9F6] dark:text-[#202638] hover:opacity-90 flex items-center gap-1.5 cursor-pointer transition-opacity"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>Add Custom Subject</span>
          </button>
        </div>
      </div>

      {/* Active Enrolled Subjects */}
      <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 theme-surface">
        <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA] mb-3">
          Active Study Combination ({activeSubjects.length})
        </h2>
        {activeSubjects.length === 0 ? (
          <div className="rounded-xl border border-dashed border-[var(--border-strong)] bg-[var(--bg-secondary)] p-6 text-center space-y-3 theme-surface">
            <div className="text-sm font-semibold text-[#343746] dark:text-[#F1F3FA]">
              No active subjects selected yet
            </div>
            <p className="text-xs text-[#62667A] dark:text-[#B7C0D3]">
              Activate your CBSE Class 11 subjects from the catalog below, use the Subject Selection
              Wizard, or import your subject list via Excel/CSV.
            </p>
            <button
              type="button"
              onClick={onOpenSubjectWizard}
              className="min-h-[40px] px-4 py-2 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638] text-xs font-semibold hover:opacity-90 cursor-pointer"
            >
              Open Subject Selection Wizard
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3.5">
            {activeSubjects.map((sub) => {
              const isEditing = editingCode === sub.code;
              return (
                <div
                  key={sub.id}
                  className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-4 flex flex-col justify-between gap-3 theme-surface"
                >
                  {isEditing ? (
                    <div className="space-y-2.5">
                      <input
                        type="text"
                        value={editName}
                        onChange={(e) => setEditName(e.target.value)}
                        className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-2.5 py-1.5 text-sm font-semibold text-[#343746] dark:text-[#F1F3FA]"
                        aria-label="Subject name"
                      />
                      <input
                        type="text"
                        value={editTextbook}
                        onChange={(e) => setEditTextbook(e.target.value)}
                        className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-2.5 py-1.5 text-xs text-[#343746] dark:text-[#F1F3FA]"
                        aria-label="Textbook name"
                      />
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => saveEdit(sub.code)}
                          className="px-3 py-1.5 rounded-lg bg-[#DDF4E9] dark:bg-[#A9E5C8] text-[#166534] dark:text-[#202638] border border-[#A7DFC3] dark:border-transparent text-xs font-semibold flex items-center gap-1 cursor-pointer"
                        >
                          <Check className="w-3.5 h-3.5" /> Save
                        </button>
                        <button
                          type="button"
                          onClick={() => setEditingCode(null)}
                          className="px-3 py-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] text-[#343746] dark:text-[#F1F3FA] text-xs font-semibold cursor-pointer"
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  ) : (
                    <>
                      <div>
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3]">
                            {sub.code} · {sub.stream}
                          </span>
                          <span
                            className="h-2.5 w-2.5 rounded-full shrink-0"
                            style={{ backgroundColor: sub.colorHex }}
                            aria-hidden="true"
                          />
                        </div>
                        <h3 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA] mt-1">
                          {sub.name}
                        </h3>
                        <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] mt-1">
                          {sub.textbookName}
                        </p>
                      </div>

                      <div className="flex items-center justify-between gap-2 pt-2 border-t border-[var(--border-subtle)]">
                        <button
                          type="button"
                          onClick={() => onOpenSubjectChapters(sub.code)}
                          className="text-xs font-semibold text-[#6278D8] dark:text-[#9BB2FF] hover:underline flex items-center gap-1 cursor-pointer"
                        >
                          <BookOpen className="w-3.5 h-3.5" />
                          <span>Chapters</span>
                        </button>

                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => startEdit(sub)}
                            className="min-h-[34px] px-2.5 py-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] text-xs font-medium text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF]/70 dark:hover:bg-[#36435E] flex items-center gap-1 cursor-pointer"
                          >
                            <Edit3 className="w-3 h-3" /> Edit
                          </button>
                          <button
                            type="button"
                            onClick={() => onToggleSubjectActive(sub.code)}
                            className="min-h-[34px] px-2.5 py-1 rounded-lg border border-[#F7C6AB] dark:border-[#F6B99E]/40 bg-[#FFE7D9]/70 dark:bg-[#F6B99E]/15 text-xs font-medium text-[#9A4223] dark:text-[#F6B99E] hover:opacity-90 cursor-pointer"
                          >
                            Deactivate
                          </button>
                        </div>
                      </div>
                    </>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Full CBSE Subject Catalog */}
      <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 theme-surface">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
          <div>
            <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
              CBSE Class 11 Subject Catalog
            </h2>
            <p className="text-xs text-[#62667A] dark:text-[#B7C0D3]">
              Activate or deactivate any Science, Language, Commerce, or Optional subject
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-1 p-1 rounded-lg bg-[var(--bg-secondary)]">
            {(
              [
                'ALL',
                SubjectStream.SCIENCE,
                SubjectStream.LANGUAGES,
                SubjectStream.COMMERCE,
                SubjectStream.OTHER,
              ] as const
            ).map((st) => (
              <button
                key={st}
                type="button"
                onClick={() => setStreamFilter(st)}
                className={`px-3 py-1.5 rounded-md text-xs font-semibold transition-colors cursor-pointer ${
                  streamFilter === st
                    ? 'bg-[var(--bg-card)] text-[#343746] dark:text-[#F1F3FA] shadow-xs'
                    : 'text-[#62667A] dark:text-[#B7C0D3] hover:text-[#343746] dark:hover:text-[#F1F3FA]'
                }`}
              >
                {st === 'ALL' ? 'All Streams' : st}
              </button>
            ))}
          </div>
        </div>

        <div className="divide-y divide-[var(--border-subtle)]">
          {filteredCatalog.map((sub) => (
            <div
              key={sub.id}
              className="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
            >
              <div className="min-w-0">
                <div className="flex items-center gap-2 text-sm font-semibold text-[#343746] dark:text-[#F1F3FA]">
                  <span className="font-mono text-xs text-[#62667A] dark:text-[#B7C0D3]">
                    {sub.code}
                  </span>
                  <span>{sub.name}</span>
                </div>
                <div className="text-xs text-[#62667A] dark:text-[#B7C0D3] mt-0.5">
                  {sub.stream} · {sub.textbookName}
                </div>
              </div>

              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={() => onToggleSubjectActive(sub.code)}
                  className={`min-h-[38px] px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-colors cursor-pointer ${
                    sub.isActive
                      ? 'bg-[#DDF4E9] dark:bg-[#A9E5C8]/15 border border-[#A7DFC3] dark:border-[#A9E5C8]/40 text-[#166534] dark:text-[#A9E5C8] hover:opacity-90'
                      : 'bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638] hover:opacity-90'
                  }`}
                >
                  {sub.isActive ? 'Active (Click to Deactivate)' : 'Activate Subject'}
                </button>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Add Custom Subject Modal */}
      {showAddModal && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#202638]/60 dark:bg-[#131824]/75 backdrop-blur-xs p-4"
          role="dialog"
          aria-modal="true"
        >
          <form
            onSubmit={handleAddSubmit}
            className="w-full max-w-md rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-6 space-y-4 shadow-xl theme-surface"
          >
            <div className="flex items-center justify-between">
              <h3 className="font-display text-lg font-bold text-[#343746] dark:text-[#F1F3FA]">
                Add Custom Subject
              </h3>
              <button
                type="button"
                onClick={() => setShowAddModal(false)}
                className="p-1.5 rounded-lg text-[#62667A] dark:text-[#B7C0D3] hover:bg-[var(--bg-secondary)] cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                  Subject Code
                </label>
                <input
                  type="text"
                  required
                  maxLength={6}
                  placeholder="e.g. PSY"
                  value={newCode}
                  onChange={(e) => setNewCode(e.target.value.toUpperCase())}
                  className={`${inputCls} font-mono uppercase`}
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                  Stream
                </label>
                <select
                  value={newStream}
                  onChange={(e) => setNewStream(e.target.value as SubjectStream)}
                  className={inputCls}
                >
                  <option value={SubjectStream.SCIENCE}>Science</option>
                  <option value={SubjectStream.LANGUAGES}>Languages</option>
                  <option value={SubjectStream.COMMERCE}>Commerce</option>
                  <option value={SubjectStream.OTHER}>Other</option>
                </select>
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                Subject Name
              </label>
              <input
                type="text"
                required
                placeholder="e.g. Psychology"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                className={inputCls}
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                Textbook Name
              </label>
              <input
                type="text"
                placeholder="e.g. NCERT Psychology (Class XI)"
                value={newTextbook}
                onChange={(e) => setNewTextbook(e.target.value)}
                className={inputCls}
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                Accent Color
              </label>
              <input
                type="color"
                value={newColor}
                onChange={(e) => setNewColor(e.target.value)}
                className="h-10 w-20 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] p-1 cursor-pointer"
              />
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowAddModal(false)}
                className="min-h-[40px] px-4 py-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="min-h-[40px] px-4 py-2 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-xs font-semibold text-[#FAF9F6] dark:text-[#202638] cursor-pointer"
              >
                Add Subject
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Excel / CSV Subjects Import Modal */}
      {showImportModal && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#202638]/60 dark:bg-[#131824]/75 backdrop-blur-xs p-4"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-6 space-y-4 shadow-xl theme-surface">
            <div className="flex items-center justify-between">
              <h3 className="font-display text-lg font-bold text-[#343746] dark:text-[#F1F3FA]">
                Import Subjects (Excel / CSV)
              </h3>
              <button
                type="button"
                onClick={() => setShowImportModal(false)}
                className="p-1.5 rounded-lg text-[#62667A] dark:text-[#B7C0D3] hover:bg-[var(--bg-secondary)] cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] leading-relaxed">
              Upload an Excel (<code className="font-mono">.xlsx</code> / <code className="font-mono">.xls</code>) or CSV file
              to add or activate subjects for session <strong>{academicSession}</strong>.
            </p>

            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={downloadExcelSubjectTemplate}
                className="min-h-[40px] rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-3 py-2 text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF]/70 dark:hover:bg-[#36435E] flex items-center justify-center gap-1.5 cursor-pointer"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Excel Template</span>
              </button>
              <button
                type="button"
                onClick={downloadCSVSubjectTemplate}
                className="min-h-[40px] rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-3 py-2 text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF]/70 dark:hover:bg-[#36435E] flex items-center justify-center gap-1.5 cursor-pointer"
              >
                <Download className="w-3.5 h-3.5" />
                <span>CSV Template</span>
              </button>
            </div>

            <label className="block">
              <span className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1.5">
                Select Excel or CSV File
              </span>
              <input
                type="file"
                accept=".xlsx,.xls,.csv,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                onChange={handleSpreadsheetUpload}
                className="block w-full text-xs text-[#62667A] dark:text-[#B7C0D3] file:mr-3 file:py-2 file:px-3 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-[#6278D8] dark:file:bg-[#9BB2FF] file:text-[#FAF9F6] dark:file:text-[#202638] hover:file:opacity-90 cursor-pointer"
              />
            </label>

            {importFeedback && (
              <div className="rounded-lg border border-[#A7DFC3] dark:border-[#A9E5C8]/40 bg-[#DDF4E9] dark:bg-[#A9E5C8]/15 px-3 py-2 text-xs text-[#166534] dark:text-[#A9E5C8]">
                {importFeedback}
              </div>
            )}

            <div className="flex justify-end pt-2">
              <button
                type="button"
                onClick={() => setShowImportModal(false)}
                className="min-h-[40px] px-4 py-2 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638] text-xs font-semibold cursor-pointer"
              >
                Done
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
