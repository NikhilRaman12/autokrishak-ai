import React from 'react';
import type { AuditLog } from '../types';

export const AuditView: React.FC<{ logs: AuditLog[] }> = ({ logs }) => {
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Transaction Audit History</h1>
        <p className="text-sm text-slate-600 mt-1">
          Immutable log of deterministic validation previews, explicit confirmations, duplicate preventions, and stock reservations.
        </p>
      </div>

      <div className="bg-white border border-stone-200 rounded-xl shadow-xs overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-stone-50 border-b border-stone-200 text-left text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3 font-medium">Timestamp</th>
                <th className="px-4 py-3 font-medium">Event ID</th>
                <th className="px-4 py-3 font-medium">Action</th>
                <th className="px-4 py-3 font-medium">Entity</th>
                <th className="px-4 py-3 font-medium">Idempotency Key</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-stone-100 text-xs">
              {logs.map((log) => (
                <tr key={log.id} className="hover:bg-stone-50/60 align-top">
                  <td className="px-4 py-3 font-mono text-slate-500 whitespace-nowrap">{log.timestamp}</td>
                  <td className="px-4 py-3 font-mono text-slate-700">{log.event_id}</td>
                  <td className="px-4 py-3 font-medium text-slate-900">{log.action}</td>
                  <td className="px-4 py-3 font-mono text-slate-700">
                    {log.entity_type}: {log.entity_id}
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-500">{log.idempotency_key || '—'}</td>
                  <td className="px-4 py-3">
                    <span className="px-2 py-0.5 rounded bg-emerald-50 text-[#14532d] border border-emerald-200 font-medium">
                      {log.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-mono text-[11px] text-slate-600 max-w-xs break-all">
                    {JSON.stringify(log.details)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
