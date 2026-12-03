import React from 'react';
import type { Dealer } from '../types';

export const DealersView: React.FC<{ dealers: Dealer[] }> = ({ dealers }) => {
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Agricultural Dealer Network (Synthetic)</h1>
        <p className="text-sm text-slate-600 mt-1">
          Registered agro-input dealers, credit utilization, delivery hubs, and order eligibility status.
        </p>
      </div>

      <div className="bg-white border border-stone-200 rounded-xl shadow-xs overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-stone-50 border-b border-stone-200 text-left text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3 font-medium">Code</th>
                <th className="px-4 py-3 font-medium">Business & Owner</th>
                <th className="px-4 py-3 font-medium">Region / Hub</th>
                <th className="px-4 py-3 font-medium">Tier</th>
                <th className="px-4 py-3 font-medium">Credit Utilization</th>
                <th className="px-4 py-3 font-medium">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-stone-100">
              {dealers.map((d) => {
                const pct = Math.min(100, Math.round((d.credit_used_inr / d.credit_limit_inr) * 100));
                const avail = d.credit_limit_inr - d.credit_used_inr;
                return (
                  <tr key={d.dealer_code} className="hover:bg-stone-50/60">
                    <td className="px-4 py-3.5 font-mono text-xs font-semibold text-[#14532d]">{d.dealer_code}</td>
                    <td className="px-4 py-3.5">
                      <div className="font-medium text-slate-900">{d.business_name}</div>
                      <div className="text-xs text-slate-500">
                        {d.owner_name} • {d.phone}
                      </div>
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="text-slate-800 text-xs font-medium">
                        {d.district}, {d.state}
                      </div>
                      <div className="text-xs text-slate-500">{d.delivery_hub}</div>
                    </td>
                    <td className="px-4 py-3.5">
                      <span className="px-2 py-0.5 rounded text-xs font-medium bg-stone-100 text-slate-700">
                        {d.tier}
                      </span>
                    </td>
                    <td className="px-4 py-3.5 min-w-[200px]">
                      <div className="flex justify-between text-xs mb-1">
                        <span className="text-slate-600">
                          Avail: ₹{avail.toLocaleString('en-IN')}
                        </span>
                        <span className="text-slate-500">{pct}% used</span>
                      </div>
                      <div className="w-full h-2 bg-stone-100 rounded-full overflow-hidden">
                        <div
                          className={`h-full rounded-full ${pct > 90 ? 'bg-red-500' : 'bg-[#166534]'}`}
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </td>
                    <td className="px-4 py-3.5">
                      <span
                        className={`inline-flex px-2.5 py-0.5 rounded-full text-xs font-medium ${
                          d.status === 'ACTIVE'
                            ? 'bg-emerald-50 text-[#14532d] border border-emerald-200'
                            : 'bg-red-50 text-red-700 border border-red-200'
                        }`}
                      >
                        {d.status}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
