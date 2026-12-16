import React from 'react';
import { AuditLog } from '../../types';
import { History, Shield } from 'lucide-react';

interface AuditViewProps {
  auditLogs: AuditLog[];
}

export const AuditView: React.FC<AuditViewProps> = ({ auditLogs }) => {
  return (
    <div className="space-y-6 max-w-5xl">
      <div>
        <h2 className="text-2xl font-bold text-slate-900 tracking-tight">Timestamped Audit Trail</h2>
        <p className="text-sm text-slate-600">Complete traceability of every submission, approval, return, hold, payment, and reversal.</p>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4">
        <div className="space-y-3">
          {auditLogs.map((log) => (
            <div key={log.id} className="p-4 bg-slate-50 rounded-xl border border-slate-100 flex items-start justify-between text-xs">
              <div className="space-y-1">
                <div className="flex items-center space-x-2">
                  <span className="font-bold text-slate-900">{log.action}</span>
                  <span className="bg-indigo-100 text-indigo-800 px-2 py-0.5 rounded font-semibold text-[10px]">
                    {log.entityType} ({log.entityId})
                  </span>
                </div>
                <p className="text-slate-600">{log.details}</p>
                <p className="text-[11px] text-slate-400">User: <strong className="text-slate-700">{log.user}</strong> ({log.role})</p>
              </div>
              <span className="text-[11px] text-slate-500 font-mono bg-white px-2.5 py-1 rounded border">
                {log.timestamp}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
