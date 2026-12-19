import React, { useState } from 'react';
import { APPS_SCRIPT_CODE, APPSSCRIPT_JSON } from '../services/appsScriptCode';
import { getStoredConfig, saveStoredConfig } from '../services/store';
import { Settings, Copy, Check, ExternalLink, Terminal, Shield } from 'lucide-react';

interface SetupGuideModalProps {
  onClose: () => void;
}

export const SetupGuideModal: React.FC<SetupGuideModalProps> = ({ onClose }) => {
  const [config, setConfig] = useState(getStoredConfig());
  const [copiedCode, setCopiedCode] = useState(false);
  const [copiedJson, setCopiedJson] = useState(false);
  const [savedUrl, setSavedUrl] = useState(config.googleAppsScriptUrl);

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    const updated = { ...config, googleAppsScriptUrl: savedUrl };
    saveStoredConfig(updated);
    alert('Google Apps Script Web App URL updated successfully.');
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 backdrop-blur-sm p-4 overflow-y-auto">
      <div className="w-full max-w-3xl bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl p-6 text-white space-y-6 my-8 max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between border-b border-slate-800 pb-4">
          <div className="flex items-center gap-3">
            <div className="bg-blue-600 p-2 rounded-xl text-white">
              <Settings className="w-6 h-6" />
            </div>
            <div>
              <h3 className="text-xl font-bold">Google Apps Script & Drive Setup Guide</h3>
              <p className="text-xs text-slate-400">Step-by-step instructions for non-programmers to connect CA Office to your Google Sheet.</p>
            </div>
          </div>
          <button onClick={onClose} className="text-slate-400 hover:text-white font-bold text-lg">✕</button>
        </div>

        {/* Step-by-Step Instructions */}
        <div className="space-y-4 text-sm text-slate-300">
          <div className="bg-slate-800/60 p-4 rounded-xl border border-slate-700 space-y-2">
            <h4 className="font-bold text-white flex items-center gap-2">
              <span className="w-6 h-6 rounded-full bg-blue-600 text-white flex items-center justify-center text-xs">1</span>
              Create a Google Sheet in Admin Drive
            </h4>
            <p className="text-xs text-slate-300">
              Go to <a href="https://sheets.new" target="_blank" rel="noreferrer" className="text-blue-400 underline inline-flex items-center gap-1">sheets.new <ExternalLink className="w-3 h-3" /></a> to create a new Google Sheet named <strong>CA Office Database</strong>.
            </p>
          </div>

          <div className="bg-slate-800/60 p-4 rounded-xl border border-slate-700 space-y-2">
            <h4 className="font-bold text-white flex items-center gap-2">
              <span className="w-6 h-6 rounded-full bg-blue-600 text-white flex items-center justify-center text-xs">2</span>
              Open Apps Script Editor
            </h4>
            <p className="text-xs text-slate-300">
              In your Google Sheet, click on <strong>Extensions &gt; Apps Script</strong>. Delete any code in Code.gs.
            </p>
          </div>

          <div className="bg-slate-800/60 p-4 rounded-xl border border-slate-700 space-y-3">
            <h4 className="font-bold text-white flex items-center gap-2">
              <span className="w-6 h-6 rounded-full bg-blue-600 text-white flex items-center justify-center text-xs">3</span>
              Copy & Paste Code.gs
            </h4>
            <div className="relative">
              <pre className="bg-slate-950 p-3 rounded-lg text-xs font-mono text-slate-300 overflow-x-auto max-h-40">{APPS_SCRIPT_CODE}</pre>
              <button
                onClick={() => {
                  navigator.clipboard.writeText(APPS_SCRIPT_CODE);
                  setCopiedCode(true);
                  setTimeout(() => setCopiedCode(false), 2000);
                }}
                className="absolute top-2 right-2 bg-blue-600 hover:bg-blue-500 text-white px-3 py-1 rounded text-xs flex items-center gap-1 shadow"
              >
                {copiedCode ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                {copiedCode ? 'Copied' : 'Copy Code.gs'}
              </button>
            </div>
          </div>

          <div className="bg-slate-800/60 p-4 rounded-xl border border-slate-700 space-y-2">
            <h4 className="font-bold text-white flex items-center gap-2">
              <span className="w-6 h-6 rounded-full bg-blue-600 text-white flex items-center justify-center text-xs">4</span>
              Deploy as Web App
            </h4>
            <p className="text-xs text-slate-300">
              Click <strong>Deploy &gt; New deployment</strong>. Select type <strong>Web app</strong>.<br />
              • Execute as: <strong>Me</strong><br />
              • Who has access: <strong>Anyone</strong><br />
              Copy the resulting Web App URL and paste it below.
            </p>
          </div>
        </div>

        {/* Config Form */}
        <form onSubmit={handleSave} className="space-y-4 pt-4 border-t border-slate-800">
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Google Apps Script Web App URL</label>
            <input
              type="url"
              value={savedUrl}
              onChange={e => setSavedUrl(e.target.value)}
              placeholder="https://script.google.com/macros/s/.../exec"
              className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white"
            />
          </div>
          <button
            type="submit"
            className="w-full bg-blue-600 hover:bg-blue-500 text-white font-medium py-3 rounded-xl text-sm shadow-lg"
          >
            Save Apps Script Integration URL
          </button>
        </form>
      </div>
    </div>
  );
};
