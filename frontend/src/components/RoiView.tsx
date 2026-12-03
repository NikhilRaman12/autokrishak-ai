import React, { useEffect, useState } from 'react';
import { Info } from 'lucide-react';
import { api } from '../api';
import type { RoiInput, RoiOutput } from '../types';

export const RoiView: React.FC = () => {
  const [input, setInput] = useState<RoiInput>({
    orders_per_day: 120,
    manual_minutes_per_order: 8.5,
    assisted_minutes_per_order: 2.0,
    working_days_per_year: 300,
  });
  const [output, setOutput] = useState<RoiOutput | null>(null);

  useEffect(() => {
    let active = true;
    void api.calculateRoi(input).then((res) => {
      if (active) setOutput(res);
    });
    return () => {
      active = false;
    };
  }, [input]);

  const updateNum = (field: keyof RoiInput, val: string) => {
    const parsed = Number(val);
    if (!Number.isFinite(parsed) || parsed < 0) return;
    setInput((prev) => ({ ...prev, [field]: parsed }));
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Unit Economics & Operational Time-Savings Estimator</h1>
        <p className="text-sm text-slate-600 mt-1">
          Interactive planning model comparing manual phone/WhatsApp order entry against voice-driven deterministic workflow execution.
        </p>
      </div>

      <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 flex items-start gap-3 text-sm text-amber-900">
        <Info className="w-5 h-5 shrink-0 text-amber-700 mt-0.5" />
        <div>
          <span className="font-semibold">Illustrative Estimates Only:</span> All inputs and calculated outputs below are illustrative operational planning estimates, not measured customer outcomes.
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white border border-stone-200 rounded-xl p-6 shadow-xs space-y-4">
          <h2 className="text-base font-semibold text-slate-900">Planning Inputs (Editable)</h2>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">
              Orders Processed per Day (Illustrative)
            </label>
            <input
              type="number"
              min={1}
              max={50000}
              value={input.orders_per_day}
              onChange={(e) => updateNum('orders_per_day', e.target.value)}
              className="w-full px-3 py-2 border border-stone-300 rounded-lg text-sm focus:ring-2 focus:ring-[#166534] focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">
              Manual Processing Time per Order (Minutes)
            </label>
            <input
              type="number"
              min={0.5}
              step={0.5}
              max={120}
              value={input.manual_minutes_per_order}
              onChange={(e) => updateNum('manual_minutes_per_order', e.target.value)}
              className="w-full px-3 py-2 border border-stone-300 rounded-lg text-sm focus:ring-2 focus:ring-[#166534] focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">
              Assisted Processing Time per Order (Minutes)
            </label>
            <input
              type="number"
              min={0.2}
              step={0.2}
              max={120}
              value={input.assisted_minutes_per_order}
              onChange={(e) => updateNum('assisted_minutes_per_order', e.target.value)}
              className="w-full px-3 py-2 border border-stone-300 rounded-lg text-sm focus:ring-2 focus:ring-[#166534] focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">
              Working Days per Year
            </label>
            <input
              type="number"
              min={1}
              max={366}
              value={input.working_days_per_year}
              onChange={(e) => updateNum('working_days_per_year', e.target.value)}
              className="w-full px-3 py-2 border border-stone-300 rounded-lg text-sm focus:ring-2 focus:ring-[#166534] focus:outline-none"
            />
          </div>
        </div>

        <div className="bg-white border border-stone-200 rounded-xl p-6 shadow-xs space-y-5">
          <h2 className="text-base font-semibold text-slate-900">Illustrative Output Summary</h2>
          <div className="grid grid-cols-2 gap-4">
            <div className="p-4 rounded-lg bg-stone-50 border border-stone-200">
              <div className="text-xs text-slate-500">Annual Manual Processing Hours</div>
              <div className="text-2xl font-semibold text-slate-900 mt-1">
                {output ? output.annual_manual_hours.toLocaleString('en-IN') : '—'} hrs
              </div>
              <div className="text-[11px] text-slate-400 mt-1">Illustrative baseline</div>
            </div>
            <div className="p-4 rounded-lg bg-stone-50 border border-stone-200">
              <div className="text-xs text-slate-500">Annual Assisted Processing Hours</div>
              <div className="text-2xl font-semibold text-[#14532d] mt-1">
                {output ? output.annual_assisted_hours.toLocaleString('en-IN') : '—'} hrs
              </div>
              <div className="text-[11px] text-slate-400 mt-1">Illustrative assisted</div>
            </div>
            <div className="p-4 rounded-lg bg-emerald-50 border border-emerald-200">
              <div className="text-xs text-[#14532d] font-medium">Estimated Hours Saved / Year</div>
              <div className="text-2xl font-semibold text-[#14532d] mt-1">
                {output ? output.estimated_hours_saved.toLocaleString('en-IN') : '—'} hrs
              </div>
              <div className="text-[11px] text-emerald-700 mt-1">
                Across {output ? output.annual_orders.toLocaleString('en-IN') : '—'} annual orders
              </div>
            </div>
            <div className="p-4 rounded-lg bg-emerald-50 border border-emerald-200">
              <div className="text-xs text-[#14532d] font-medium">Estimated Time Savings %</div>
              <div className="text-2xl font-semibold text-[#14532d] mt-1">
                {output ? `${output.estimated_time_savings_percent}%` : '—'}
              </div>
              <div className="text-[11px] text-emerald-700 mt-1">Illustrative efficiency ratio</div>
            </div>
          </div>
          {output && (
            <p className="text-xs text-slate-500 border-t border-stone-100 pt-3">{output.disclaimer}</p>
          )}
        </div>
      </div>
    </div>
  );
};
