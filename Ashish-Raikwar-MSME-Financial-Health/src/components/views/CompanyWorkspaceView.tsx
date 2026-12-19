import React, { useState } from 'react';
import { CompanyProfile, CompanyWorkspace } from '../../types/financial';
import { formatDateIN, sanitizeText } from '../../utils/formatters';
import { ConfirmModal, SectionHeader } from '../shared/RiskBadge';

const CONSTITUTIONS = [
  'Private Limited Company',
  'Public Limited Company',
  'Limited Liability Partnership (LLP)',
  'Partnership Firm',
  'Sole Proprietorship',
  'One Person Company (OPC)',
];

const INDIAN_STATES = [
  'Andhra Pradesh', 'Assam', 'Bihar', 'Chhattisgarh', 'Delhi', 'Goa', 'Gujarat',
  'Haryana', 'Himachal Pradesh', 'Jharkhand', 'Karnataka', 'Kerala',
  'Madhya Pradesh', 'Maharashtra', 'Odisha', 'Punjab', 'Rajasthan',
  'Tamil Nadu', 'Telangana', 'Uttar Pradesh', 'Uttarakhand', 'West Bengal',
];

const emptyForm = (): Omit<CompanyProfile, 'id' | 'updatedAt'> => ({
  name: '',
  industry: '',
  constitution: 'Private Limited Company',
  financialYear: 'FY 2025-26',
  state: 'Maharashtra',
  description: '',
  analysisDate: new Date().toISOString().slice(0, 10),
  isDemo: false,
});

export function CompanyWorkspaceView({
  companies,
  activeCompanyId,
  onSelectCompany,
  onCreateCompany,
  onUpdateCompany,
  onDeleteCompany,
  onLoadDemoData,
}: {
  companies: CompanyWorkspace[];
  activeCompanyId: string;
  onSelectCompany: (id: string) => void;
  onCreateCompany: (profile: CompanyProfile) => void;
  onUpdateCompany: (profile: CompanyProfile) => void;
  onDeleteCompany: (id: string) => void;
  onLoadDemoData: () => void;
}) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState<Omit<CompanyProfile, 'id' | 'updatedAt'>>(emptyForm());
  const [formError, setFormError] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<CompanyProfile | null>(null);

  const openCreate = () => {
    setEditingId(null);
    setForm(emptyForm());
    setFormError(null);
    setFormOpen(true);
  };

  const openEdit = (profile: CompanyProfile) => {
    setEditingId(profile.id);
    setForm({
      name: profile.name,
      industry: profile.industry,
      constitution: profile.constitution,
      financialYear: profile.financialYear,
      state: profile.state,
      description: profile.description,
      analysisDate: profile.analysisDate,
      isDemo: profile.isDemo,
    });
    setFormError(null);
    setFormOpen(true);
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const name = sanitizeText(form.name, 160);
    const industry = sanitizeText(form.industry, 140);
    if (!name || !industry || !form.financialYear.trim()) {
      setFormError('Company Name, Industry, and Financial Year are required.');
      return;
    }

    const now = new Date().toISOString();
    if (editingId) {
      onUpdateCompany({
        id: editingId,
        name,
        industry,
        constitution: form.constitution,
        financialYear: sanitizeText(form.financialYear, 30),
        state: form.state,
        description: sanitizeText(form.description, 800),
        analysisDate: form.analysisDate,
        isDemo: form.isDemo,
        updatedAt: now,
      });
    } else {
      onCreateCompany({
        id: `co-${Date.now()}`,
        name,
        industry,
        constitution: form.constitution,
        financialYear: sanitizeText(form.financialYear, 30),
        state: form.state,
        description: sanitizeText(form.description, 800),
        analysisDate: form.analysisDate,
        isDemo: false,
        updatedAt: now,
      });
    }
    setFormOpen(false);
    setEditingId(null);
    setFormError(null);
  };

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Company Workspace"
        subtitle="Manage isolated company profiles and switch between separate multi-year financial records."
        action={
          <>
            <button
              type="button"
              onClick={onLoadDemoData}
              className="px-3.5 py-2 text-xs font-medium text-slate-800 bg-white border border-slate-300 rounded-md hover:bg-slate-50 transition-colors cursor-pointer whitespace-nowrap"
            >
              Load Demo Data
            </button>
            <button
              type="button"
              onClick={openCreate}
              className="px-4 py-2 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] transition-colors cursor-pointer whitespace-nowrap"
            >
              Create Company
            </button>
          </>
        }
      />

      {formOpen && (
        <form
          onSubmit={handleSubmit}
          className="bg-white border border-slate-200 rounded-lg p-5 sm:p-6 space-y-4"
        >
          <div className="flex items-center justify-between border-b border-slate-200 pb-3">
            <h2 className="text-base font-semibold text-slate-900">
              {editingId ? 'Edit Company Details' : 'Create New Company Profile'}
            </h2>
            <button
              type="button"
              onClick={() => setFormOpen(false)}
              className="text-xs text-slate-500 hover:text-slate-900 cursor-pointer"
            >
              Cancel
            </button>
          </div>

          {formError && (
            <div className="text-sm text-[#B91C1C] bg-[#FEF2F2] border border-[#FECACA] rounded-md px-3 py-2">
              {formError}
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Company Name *</label>
              <input
                type="text"
                value={form.name}
                onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
                placeholder="e.g., Sahyadri Polymers Pvt. Ltd."
                className="w-full text-sm px-3 py-2 border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-[#0F766E]"
                required
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Industry *</label>
              <input
                type="text"
                value={form.industry}
                onChange={(e) => setForm((f) => ({ ...f, industry: e.target.value }))}
                placeholder="e.g., Precision Engineering"
                className="w-full text-sm px-3 py-2 border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-[#0F766E]"
                required
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Business Constitution</label>
              <select
                value={form.constitution}
                onChange={(e) => setForm((f) => ({ ...f, constitution: e.target.value }))}
                className="w-full text-sm px-3 py-2 border border-slate-300 rounded-md bg-white focus:outline-none focus:ring-2 focus:ring-[#0F766E]"
              >
                {CONSTITUTIONS.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Primary Financial Year *</label>
              <input
                type="text"
                value={form.financialYear}
                onChange={(e) => setForm((f) => ({ ...f, financialYear: e.target.value }))}
                placeholder="FY 2025-26"
                className="w-full text-sm px-3 py-2 border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-[#0F766E]"
                required
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">State</label>
              <select
                value={form.state}
                onChange={(e) => setForm((f) => ({ ...f, state: e.target.value }))}
                className="w-full text-sm px-3 py-2 border border-slate-300 rounded-md bg-white focus:outline-none focus:ring-2 focus:ring-[#0F766E]"
              >
                {INDIAN_STATES.map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Analysis Date</label>
              <input
                type="date"
                value={form.analysisDate}
                onChange={(e) => setForm((f) => ({ ...f, analysisDate: e.target.value }))}
                className="w-full text-sm px-3 py-2 border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-[#0F766E]"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Business Description</label>
            <textarea
              rows={3}
              value={form.description}
              onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
              placeholder="Products, key customers, manufacturing capacity, and credit context..."
              className="w-full text-sm px-3 py-2 border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-[#0F766E]"
            />
          </div>

          <div className="flex items-center justify-end gap-3 pt-2">
            <button
              type="button"
              onClick={() => setFormOpen(false)}
              className="px-4 py-2 text-sm font-medium text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="px-4 py-2 text-sm font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] cursor-pointer"
            >
              {editingId ? 'Save Changes' : 'Create Company'}
            </button>
          </div>
        </form>
      )}

      {companies.length === 0 ? (
        <div className="bg-white border border-slate-200 rounded-lg p-10 text-center">
          <p className="text-sm text-slate-600">No companies in workspace yet.</p>
          <div className="mt-4 flex items-center justify-center gap-3">
            <button
              type="button"
              onClick={openCreate}
              className="px-4 py-2 text-sm font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] cursor-pointer"
            >
              Create First Company
            </button>
            <button
              type="button"
              onClick={onLoadDemoData}
              className="px-4 py-2 text-sm font-medium text-slate-800 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer"
            >
              Load Demo Data
            </button>
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {companies.map((c) => {
            const isActive = c.profile.id === activeCompanyId;
            return (
              <div
                key={c.profile.id}
                className={`bg-white border rounded-lg p-5 flex flex-col justify-between gap-4 ${
                  isActive ? 'border-[#0F766E]' : 'border-slate-200'
                }`}
              >
                <div>
                  <div className="flex items-start justify-between gap-3">
                    <h3 className="text-base font-semibold text-slate-900">{c.profile.name}</h3>
                    {isActive && (
                      <span className="text-[11px] font-semibold text-[#0F766E] whitespace-nowrap shrink-0">
                        Active
                      </span>
                    )}
                  </div>
                  <p className="mt-1 text-xs text-slate-500">
                    {c.profile.industry} · {c.profile.constitution} · {c.profile.state}
                  </p>
                  {c.profile.description && (
                    <p className="mt-3 text-sm text-slate-600 leading-relaxed">
                      {c.profile.description}
                    </p>
                  )}
                  <div className="mt-3 text-xs text-slate-500 flex flex-wrap gap-x-3 gap-y-1">
                    <span>FY: {c.profile.financialYear}</span>
                    <span>·</span>
                    <span>Statements: {c.statements.length} yr(s)</span>
                    <span>·</span>
                    <span>Analysis Date: {formatDateIN(c.profile.analysisDate)}</span>
                    {c.profile.isDemo && (
                      <>
                        <span>·</span>
                        <span>Fictional Demo Data</span>
                      </>
                    )}
                  </div>
                </div>

                <div className="pt-3 border-t border-slate-100 flex items-center justify-between gap-2 flex-wrap">
                  <button
                    type="button"
                    onClick={() => onSelectCompany(c.profile.id)}
                    className={`px-3.5 py-1.5 text-xs font-medium rounded-md transition-colors cursor-pointer ${
                      isActive
                        ? 'bg-slate-900 text-white'
                        : 'bg-[#0F766E] text-white hover:bg-[#115E59]'
                    }`}
                  >
                    {isActive ? 'Selected' : 'Switch to Company'}
                  </button>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => openEdit(c.profile)}
                      className="px-3 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer"
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      onClick={() => setDeleteTarget(c.profile)}
                      className="px-3 py-1.5 text-xs font-medium text-[#B91C1C] bg-white border border-[#FECACA] rounded-md hover:bg-[#FEF2F2] cursor-pointer"
                    >
                      Delete
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      <ConfirmModal
        open={Boolean(deleteTarget)}
        title="Delete Company Workspace?"
        message={`This permanently removes "${deleteTarget?.name ?? ''}" and all its financial statements, debtor/creditor invoices, and cash flow forecasts from local browser storage.`}
        confirmLabel="Delete Company"
        destructive
        onCancel={() => setDeleteTarget(null)}
        onConfirm={() => {
          if (deleteTarget) onDeleteCompany(deleteTarget.id);
          setDeleteTarget(null);
        }}
      />
    </div>
  );
}
