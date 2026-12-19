import React, { useState } from 'react';
import { User, VaultItem } from '../types';
import { getStoredVault, saveStoredVault, getStoredClients } from '../services/store';
import { encryptData, decryptData } from '../services/crypto';
import { Key, Plus, ShieldAlert, Eye, EyeOff, Lock, Copy } from 'lucide-react';

interface VaultViewProps {
  currentUser: User;
}

export const VaultView: React.FC<VaultViewProps> = ({ currentUser }) => {
  const [vaultItems, setVaultItems] = useState<VaultItem[]>(getStoredVault());
  const [clients] = useState(getStoredClients());

  const [showAddModal, setShowAddModal] = useState(false);
  const [title, setTitle] = useState('');
  const [clientName, setClientName] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [masterKey, setMasterKey] = useState('');

  // Decrypted passwords cache
  const [decryptedPasswords, setDecryptedPasswords] = useState<{ [id: string]: string }>({});
  const [showKeyModal, setShowKeyModal] = useState<VaultItem | null>(null);

  const handleAddItem = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title || !username || !password || !masterKey) {
      alert('Please fill in all fields including the master encryption key.');
      return;
    }

    const { encrypted, iv } = await encryptData(password, masterKey);

    const newItem: VaultItem = {
      id: 'vault_' + Date.now(),
      title,
      clientName: clientName || 'General',
      username,
      encryptedPassword: encrypted,
      iv,
      authorizedUserIds: [currentUser.id],
      createdAt: new Date().toISOString()
    };

    const updated = [newItem, ...vaultItems];
    setVaultItems(updated);
    saveStoredVault(updated);

    setShowAddModal(false);
    setTitle('');
    setUsername('');
    setPassword('');
    setMasterKey('');
    alert('Client portal credential encrypted and saved securely in browser.');
  };

  const revealPassword = async (item: VaultItem) => {
    if (!masterKey) {
      setShowKeyModal(item);
      return;
    }
    const plain = await decryptData(item.encryptedPassword, item.iv, masterKey);
    setDecryptedPasswords(prev => ({ ...prev, [item.id]: plain }));
  };

  const handleKeySubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!showKeyModal || !masterKey) return;
    const plain = await decryptData(showKeyModal.encryptedPassword, showKeyModal.iv, masterKey);
    setDecryptedPasswords(prev => ({ ...prev, [showKeyModal.id]: plain }));
    setShowKeyModal(null);
  };

  return (
    <div className="max-w-7xl mx-auto px-4 py-8 space-y-8 text-white">
      
      {/* Banner & Warning */}
      <div className="bg-slate-900 border border-slate-800 p-6 rounded-2xl shadow-xl flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold tracking-tight">Client Portal Password Vault</h2>
          <p className="text-xs text-slate-400 mt-1">Encrypted and decrypted entirely in browser using AES-GCM. Google Sheet & server never see readable keys or passwords.</p>
        </div>
        <button
          onClick={() => setShowAddModal(true)}
          className="bg-blue-600 hover:bg-blue-500 text-white font-medium px-4 py-2.5 rounded-xl text-xs flex items-center gap-2 shadow-lg"
        >
          <Plus className="w-4 h-4" /> Add Portal Credential
        </button>
      </div>

      <div className="bg-amber-500/10 border border-amber-500/30 text-amber-300 p-4 rounded-xl text-xs flex items-center gap-3">
        <ShieldAlert className="w-6 h-6 shrink-0 text-amber-400" />
        <span>Warning: Data is unrecoverable if all holders lose their master encryption passwords. The server has zero knowledge of your plaintext passwords.</span>
      </div>

      {/* Vault Cards Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {vaultItems.map(item => {
          const decrypted = decryptedPasswords[item.id];

          return (
            <div key={item.id} className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4 flex flex-col justify-between">
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs bg-blue-500/20 text-blue-400 px-2.5 py-1 rounded-full font-semibold">{item.clientName}</span>
                  <Lock className="w-4 h-4 text-emerald-400" />
                </div>
                <div>
                  <h3 className="text-lg font-bold text-white">{item.title}</h3>
                  <p className="text-xs text-slate-400 mt-0.5">Username: <span className="font-mono text-slate-200">{item.username}</span></p>
                </div>

                <div className="bg-slate-800 p-3 rounded-xl border border-slate-700 flex items-center justify-between">
                  <span className="text-xs text-slate-400">Password:</span>
                  <span className="font-mono text-xs text-emerald-400">
                    {decrypted ? decrypted : '••••••••••••'}
                  </span>
                </div>
              </div>

              <div className="pt-3 border-t border-slate-800 flex items-center gap-2">
                <button
                  onClick={() => revealPassword(item)}
                  className="flex-1 bg-slate-800 hover:bg-slate-700 text-slate-200 py-2 rounded-xl text-xs font-medium flex items-center justify-center gap-1 border border-slate-700 transition"
                >
                  <Eye className="w-3.5 h-3.5" /> {decrypted ? 'Hide' : 'Reveal Password'}
                </button>
                {decrypted && (
                  <button
                    onClick={() => {
                      navigator.clipboard.writeText(decrypted);
                      alert('Password copied to clipboard!');
                    }}
                    className="bg-blue-600 hover:bg-blue-500 text-white px-3 py-2 rounded-xl text-xs font-medium flex items-center gap-1 transition"
                  >
                    <Copy className="w-3.5 h-3.5" /> Copy
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {/* Add Credential Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 backdrop-blur-sm p-4">
          <div className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl p-6 text-white space-y-4">
            <h3 className="text-lg font-bold border-b border-slate-800 pb-3">Add Encrypted Credential</h3>
            <form onSubmit={handleAddItem} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Portal Title</label>
                <input
                  type="text"
                  value={title}
                  onChange={e => setTitle(e.target.value)}
                  placeholder="e.g. Income Tax e-Filing Portal"
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white"
                  required
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Client Name</label>
                <select
                  value={clientName}
                  onChange={e => setClientName(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white"
                >
                  <option value="General">General / Firm</option>
                  {clients.map(c => <option key={c.id} value={c.name}>{c.name}</option>)}
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Portal Username / PAN</label>
                <input
                  type="text"
                  value={username}
                  onChange={e => setUsername(e.target.value)}
                  placeholder="Username or PAN"
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white"
                  required
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Plaintext Password</label>
                <input
                  type="password"
                  value={password}
                  onChange={e => setPassword(e.target.value)}
                  placeholder="Secret Portal Password"
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white"
                  required
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Master Encryption Passphrase</label>
                <input
                  type="password"
                  value={masterKey}
                  onChange={e => setMasterKey(e.target.value)}
                  placeholder="Secret passphrase known only to staff"
                  className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white"
                  required
                />
              </div>
              <button type="submit" className="w-full bg-blue-600 hover:bg-blue-500 py-2.5 rounded-xl text-sm shadow-lg font-medium">Encrypt & Save</button>
            </form>
          </div>
        </div>
      )}

      {/* Master Key Prompt Modal */}
      {showKeyModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 backdrop-blur-sm p-4">
          <div className="w-full max-w-sm bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl p-6 text-white space-y-4">
            <h3 className="text-lg font-bold">Enter Master Passphrase</h3>
            <p className="text-xs text-slate-400">Enter your browser decryption passphrase to reveal this credential.</p>
            <form onSubmit={handleKeySubmit} className="space-y-4">
              <input
                type="password"
                value={masterKey}
                onChange={e => setMasterKey(e.target.value)}
                placeholder="Passphrase"
                className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white"
                required
              />
              <button type="submit" className="w-full bg-blue-600 py-2.5 rounded-xl text-sm font-medium">Decrypt</button>
            </form>
          </div>
        </div>
      )}

    </div>
  );
};
