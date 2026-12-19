import React, { useState } from 'react';
import { User, Client, ComplianceItem, DSCItem, UDINItem, ArticleshipItem, WorkType } from '../types';
import { 
  getStoredClients, saveStoredClients, 
  getStoredCompliance, saveStoredCompliance, 
  getStoredDSC, saveStoredDSC, 
  getStoredUDIN, saveStoredUDIN, 
  getStoredArticleship, saveStoredArticleship,
  getStoredUsers, saveStoredUsers,
  syncWithAppsScript 
} from '../services/store';
import { Briefcase, Calendar, Key, FileText, Award, DollarSign, Users, Plus, AlertCircle, CheckCircle2 } from 'lucide-react';

interface OfficeViewProps {
  currentUser: User;
}

export const OfficeView: React.FC<OfficeViewProps> = ({ currentUser }) => {
  const [subTab, setSubTab] = useState<'clients' | 'compliance' | 'dsc' | 'udin' | 'articleship' | 'staff'>('clients');

  const [clients, setClients] = useState<Client[]>(getStoredClients());
  const [compliance, setCompliance] = useState<ComplianceItem[]>(getStoredCompliance());
  const [dsc, setDsc] = useState<DSCItem[]>(getStoredDSC());
  const [udin, setUdin] = useState<UDINItem[]>(getStoredUDIN());
  const [articleship, setArticleship] = useState<ArticleshipItem[]>(getStoredArticleship());
  const [users, setUsers] = useState<User[]>(getStoredUsers());

  // New Client Modal
  const [showClientModal, setShowClientModal] = useState(false);
  const [clientName, setClientName] = useState('');
  const [clientPan, setClientPan] = useState('');
  const [clientGstin, setClientGstin] = useState('');
  const [contactPerson, setContactPerson] = useState('');
  const [phone, setPhone] = useState('');
  const [email, setEmail] = useState('');
  const [personId, setPersonId] = useState(users[0]?.id || '');

  // New Staff Modal
  const [showStaffModal, setShowStaffModal] = useState(false);
  const [staffEmail, setStaffEmail] = useState('');
  const [staffName, setStaffName] = useState('');
  const [joinCode, setJoinCode] = useState('');

  const handleCreateClient = (e: React.FormEvent) => {
    e.preventDefault();
    if (!clientName || !clientPan) return;

    const respUser = users.find(u => u.id === personId);

    const newClient: Client = {
      id: 'cli_' + Date.now(),
      name: clientName,
      pan: clientPan.toUpperCase(),
      gstin: clientGstin.toUpperCase(),
      contactPerson,
      phone,
      email,
      personResponsibleId: personId,
      personResponsibleName: respUser ? respUser.name : 'Unknown',
      outstandingFees: 0,
      createdAt: new Date().toISOString()
    };

    const updated = [newClient, ...clients];
    setClients(updated);
    saveStoredClients(updated);
    syncWithAppsScript('Clients', newClient);

    setShowClientModal(false);
    setClientName('');
    setClientPan('');
    setClientGstin('');
  };

  const handleCreateStaff = (e: React.FormEvent) => {
    e.preventDefault();
    if (!staffEmail || !staffName || !joinCode) return;

    const newStaff: User = {
      id: 'user_' + Date.now(),
      email: staffEmail.toLowerCase(),
      name: staffName,
      role: 'employee',
      joinCode,
      active: true,
      createdAt: new Date().toISOString()
    };

    const updated = [...users, newStaff];
    setUsers(updated);
    saveStoredUsers(updated);
    setShowStaffModal(false);
    setStaffEmail('');
    setStaffName('');
    setJoinCode('');
    alert(`Employee added with join code: ${joinCode}`);
  };

  return (
    <div className="max-w-7xl mx-auto px-4 py-8 space-y-8 text-white">
      
      {/* Sub Tabs Bar */}
      <div className="flex flex-wrap items-center gap-2 bg-slate-900 border border-slate-800 p-3 rounded-2xl shadow-xl">
        {[
          { id: 'clients', label: 'Client Master', icon: Briefcase },
          { id: 'compliance', label: 'Compliance Calendar', icon: Calendar },
          { id: 'dsc', label: 'DSC Register', icon: Key },
          { id: 'udin', label: 'UDIN Register', icon: FileText },
          { id: 'articleship', label: 'Articleship Records', icon: Award },
          { id: 'staff', label: 'Staff & Roles', icon: Users },
        ].map(tab => {
          const Icon = tab.icon;
          const isActive = subTab === tab.id;
          return (
            <button
              key={tab.id}
              onClick={() => setSubTab(tab.id as any)}
              className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold transition ${
                isActive ? 'bg-blue-600 text-white shadow-md' : 'text-slate-300 hover:bg-slate-800'
              }`}
            >
              <Icon className="w-4 h-4" />
              {tab.label}
            </button>
          );
        })}
      </div>

      {/* 1. Client Master Tab */}
      {subTab === 'clients' && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-6">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-xl font-bold">Client Master & Fee Follow-up</h3>
              <p className="text-xs text-slate-400 mt-1">Manage PAN, GSTIN, contacts, person responsible, and outstanding fees.</p>
            </div>
            {currentUser.role === 'admin' && (
              <button
                onClick={() => setShowClientModal(true)}
                className="bg-blue-600 hover:bg-blue-500 text-white font-medium px-4 py-2 rounded-xl text-xs flex items-center gap-2 shadow-lg"
              >
                <Plus className="w-4 h-4" /> Add Client
              </button>
            )}
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-800 text-slate-400 uppercase text-[11px] tracking-wider">
                <tr>
                  <th className="px-6 py-3">Client Name</th>
                  <th className="px-6 py-3">PAN / GSTIN</th>
                  <th className="px-6 py-3">Contact Person</th>
                  <th className="px-6 py-3">Person Responsible</th>
                  <th className="px-6 py-3">Outstanding Fees</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {clients.map(c => (
                  <tr key={c.id} className="hover:bg-slate-800/50">
                    <td className="px-6 py-4 font-medium text-white">{c.name}</td>
                    <td className="px-6 py-4 text-xs text-slate-300">
                      <p>PAN: {c.pan}</p>
                      <p className="text-blue-400">GSTIN: {c.gstin}</p>
                    </td>
                    <td className="px-6 py-4 text-xs text-slate-300">{c.contactPerson} • {c.phone}</td>
                    <td className="px-6 py-4 text-xs text-slate-300">{c.personResponsibleName}</td>
                    <td className="px-6 py-4 text-xs font-semibold text-amber-400">₹{c.outstandingFees.toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* 2. Compliance Calendar Tab */}
      {subTab === 'compliance' && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-6">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-xl font-bold">Statutory Compliance Calendar</h3>
              <p className="text-xs text-amber-400 flex items-center gap-1 mt-1">
                <AlertCircle className="w-4 h-4" /> Verify due dates against current official GSTN / Income Tax notifications.
              </p>
            </div>
          </div>

          <div className="space-y-3">
            {compliance.map(item => (
              <div key={item.id} className="bg-slate-800/60 border border-slate-700 p-4 rounded-xl flex items-center justify-between">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-white">{item.title}</span>
                    <span className="text-xs bg-blue-500/20 text-blue-400 px-2 py-0.5 rounded-full">{item.workType}</span>
                    <span className="text-xs bg-purple-500/20 text-purple-400 px-2 py-0.5 rounded-full">{item.act}</span>
                  </div>
                  <p className="text-xs text-slate-300 mt-1">Client: {item.clientName} • Due Date: {item.dueDate}</p>
                </div>
                <div className="text-right">
                  <span className="text-xs text-emerald-400 font-semibold flex items-center gap-1">
                    <CheckCircle2 className="w-4 h-4" /> Auto Task Created
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 3. DSC Register Tab */}
      {subTab === 'dsc' && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-6">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-xl font-bold">Digital Signature Certificate (DSC) Register</h3>
              <p className="text-xs text-slate-400 mt-1">Track holder tokens, serial numbers, and expiry alerts.</p>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-800 text-slate-400 uppercase text-[11px] tracking-wider">
                <tr>
                  <th className="px-6 py-3">Holder Name</th>
                  <th className="px-6 py-3">Client / Firm</th>
                  <th className="px-6 py-3">Serial Number</th>
                  <th className="px-6 py-3">Expiry Date</th>
                  <th className="px-6 py-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {dsc.map(d => (
                  <tr key={d.id} className="hover:bg-slate-800/50">
                    <td className="px-6 py-4 font-medium text-white">{d.holderName}</td>
                    <td className="px-6 py-4 text-xs text-slate-300">{d.clientName}</td>
                    <td className="px-6 py-4 text-xs font-mono text-blue-400">{d.serialNumber}</td>
                    <td className="px-6 py-4 text-xs text-slate-300">{d.expiryDate}</td>
                    <td className="px-6 py-4">
                      <span className={`px-2.5 py-1 rounded-full text-xs font-semibold ${
                        d.status === 'Active' ? 'bg-emerald-500/10 text-emerald-400' : 'bg-amber-500/10 text-amber-400'
                      }`}>
                        {d.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* 4. UDIN Register Tab */}
      {subTab === 'udin' && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-6">
          <h3 className="text-xl font-bold">UDIN Register (ICAI Compliance)</h3>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-800 text-slate-400 uppercase text-[11px] tracking-wider">
                <tr>
                  <th className="px-6 py-3">UDIN Number</th>
                  <th className="px-6 py-3">Client</th>
                  <th className="px-6 py-3">Document Type</th>
                  <th className="px-6 py-3">Date Generated</th>
                  <th className="px-6 py-3">Amount</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {udin.map(u => (
                  <tr key={u.id} className="hover:bg-slate-800/50">
                    <td className="px-6 py-4 font-mono text-xs font-bold text-blue-400">{u.udinNumber}</td>
                    <td className="px-6 py-4 text-xs text-slate-300">{u.clientName}</td>
                    <td className="px-6 py-4 text-xs text-slate-300">{u.documentType}</td>
                    <td className="px-6 py-4 text-xs text-slate-300">{u.dateGenerated}</td>
                    <td className="px-6 py-4 text-xs font-semibold text-emerald-400">₹{u.amount.toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* 5. Articleship Records Tab */}
      {subTab === 'articleship' && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-6">
          <h3 className="text-xl font-bold">Articleship Training & Work Diary</h3>
          <div className="space-y-4">
            {articleship.map(art => (
              <div key={art.id} className="bg-slate-800/60 border border-slate-700 p-5 rounded-xl space-y-3">
                <div className="flex justify-between">
                  <h4 className="font-bold text-white text-base">{art.articleName}</h4>
                  <span className="text-xs bg-blue-500/20 text-blue-400 px-2.5 py-1 rounded-full font-semibold">Stipend: ₹{art.stipend}/mo</span>
                </div>
                <div className="grid grid-cols-2 md:grid-cols-3 gap-4 text-xs text-slate-300">
                  <div>Training Period: {art.startDate} to {art.endDate}</div>
                  <div>Study Leave Taken: {art.studyLeaveDaysTaken} days</div>
                </div>
                <div className="bg-slate-900 p-3 rounded-lg border border-slate-800">
                  <p className="text-xs text-slate-400 uppercase font-semibold mb-1">Work Diary Summary:</p>
                  <p className="text-xs text-slate-200">{art.workDiarySummary}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 6. Staff & Roles Tab */}
      {subTab === 'staff' && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-6">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-xl font-bold">Staff & Access Control</h3>
              <p className="text-xs text-slate-400 mt-1">Admin can add staff members with unique join codes.</p>
            </div>
            {currentUser.role === 'admin' && (
              <button
                onClick={() => setShowStaffModal(true)}
                className="bg-blue-600 hover:bg-blue-500 text-white font-medium px-4 py-2 rounded-xl text-xs flex items-center gap-2 shadow-lg"
              >
                <Plus className="w-4 h-4" /> Add Staff Member
              </button>
            )}
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-800 text-slate-400 uppercase text-[11px] tracking-wider">
                <tr>
                  <th className="px-6 py-3">Name</th>
                  <th className="px-6 py-3">Email</th>
                  <th className="px-6 py-3">Role</th>
                  <th className="px-6 py-3">Join Code</th>
                  <th className="px-6 py-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {users.map(u => (
                  <tr key={u.id} className="hover:bg-slate-800/50">
                    <td className="px-6 py-4 font-medium text-white">{u.name}</td>
                    <td className="px-6 py-4 text-xs text-slate-300">{u.email}</td>
                    <td className="px-6 py-4">
                      <span className={`px-2.5 py-1 rounded-full text-xs font-semibold ${
                        u.role === 'admin' ? 'bg-indigo-500/20 text-indigo-400' : 'bg-slate-800 text-slate-300'
                      }`}>
                        {u.role}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-xs font-mono text-blue-400">{u.joinCode || 'N/A (Admin)'}</td>
                    <td className="px-6 py-4 text-xs text-emerald-400">Active</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Add Client Modal */}
      {showClientModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 backdrop-blur-sm p-4">
          <div className="w-full max-w-lg bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl p-6 text-white space-y-4">
            <h3 className="text-lg font-bold border-b border-slate-800 pb-3">Add Client Master</h3>
            <form onSubmit={handleCreateClient} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Client / Company Name</label>
                <input
                  type="text"
                  value={clientName}
                  onChange={e => setClientName(e.target.value)}
                  placeholder="M/s Apex Enterprises"
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white"
                  required
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">PAN</label>
                  <input
                    type="text"
                    value={clientPan}
                    onChange={e => setClientPan(e.target.value)}
                    placeholder="AABCA1234F"
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white uppercase"
                    required
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">GSTIN</label>
                  <input
                    type="text"
                    value={clientGstin}
                    onChange={e => setClientGstin(e.target.value)}
                    placeholder="07AABCA1234F1Z8"
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white uppercase"
                  />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Contact Person</label>
                  <input
                    type="text"
                    value={contactPerson}
                    onChange={e => setContactPerson(e.target.value)}
                    placeholder="Mr. Ramesh"
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1">Phone</label>
                  <input
                    type="text"
                    value={phone}
                    onChange={e => setPhone(e.target.value)}
                    placeholder="+91 98765 43210"
                    className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Person Responsible (Staff)</label>
                <select
                  value={personId}
                  onChange={e => setPersonId(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white"
                >
                  {users.map(u => <option key={u.id} value={u.id}>{u.name}</option>)}
                </select>
              </div>
              <div className="flex gap-3 pt-2">
                <button type="button" onClick={() => setShowClientModal(false)} className="flex-1 bg-slate-800 py-2.5 rounded-xl text-sm">Cancel</button>
                <button type="submit" className="flex-1 bg-blue-600 hover:bg-blue-500 py-2.5 rounded-xl text-sm shadow-lg">Save Client</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Add Staff Modal */}
      {showStaffModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 backdrop-blur-sm p-4">
          <div className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl p-6 text-white space-y-4">
            <h3 className="text-lg font-bold border-b border-slate-800 pb-3">Add Staff Member</h3>
            <form onSubmit={handleCreateStaff} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Full Name</label>
                <input
                  type="text"
                  value={staffName}
                  onChange={e => setStaffName(e.target.value)}
                  placeholder="Priya Verma"
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white"
                  required
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Email Address</label>
                <input
                  type="email"
                  value={staffEmail}
                  onChange={e => setStaffEmail(e.target.value)}
                  placeholder="priya@caoffice.com"
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white"
                  required
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">One-Time Join Code</label>
                <input
                  type="text"
                  value={joinCode}
                  onChange={e => setJoinCode(e.target.value)}
                  placeholder="e.g. JOIN789"
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white"
                  required
                />
              </div>
              <button type="submit" className="w-full bg-blue-600 hover:bg-blue-500 py-2.5 rounded-xl text-sm shadow-lg">Generate & Add Staff</button>
            </form>
          </div>
        </div>
      )}

    </div>
  );
};
