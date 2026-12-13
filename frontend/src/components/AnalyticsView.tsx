import React, { useEffect, useState } from 'react';
import { BarChart3, Calculator, Info } from 'lucide-react';
import { api } from '../api';
import { useLocale } from '../context/LocaleContext';
import { formatINR } from '../i18n/translations';
import type { DescriptiveAnalytics } from '../types';
import { ChartContainer, HorizontalBarChart, TrendAreaChart } from './ui/Charts';
import { KpiCard } from './ui/KpiCard';
import { PageHeader } from './ui/PageHeader';

interface AnalyticsViewProps {
  analytics: DescriptiveAnalytics | null;
}

export const AnalyticsView: React.FC<AnalyticsViewProps> = ({ analytics }) => {
  const { strings } = useLocale();
  const [forecastInfo, setForecastInfo] = useState<Record<string, unknown> | null>(null);
  const [roiIn, setRoiIn] = useState({
    orders_per_day: 120,
    manual_minutes_per_order: 8.5,
    assisted_minutes_per_order: 2.0,
    working_days_per_year: 300,
  });
  const [roiOut, setRoiOut] = useState<Awaited<ReturnType<typeof api.analyticsRoi>> | null>(null);

  useEffect(() => {
    void api.analyticsForecastReadiness().then(setForecastInfo).catch(() => {});
    void api.analyticsRoi(roiIn).then(setRoiOut).catch(() => {});
  }, []);

  const recalcRoi = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await api.analyticsRoi(roiIn);
    setRoiOut(res);
  };

  return (
    <div className="space-y-5">
      <PageHeader
        breadcrumbs={[strings.groups.intelligence, strings.nav.analytics]}
        title={strings.nav.analytics}
        subtitle="Measured operational analytics separated clearly from illustrative estimates and chronological forecasting baselines."
        freshness={analytics?.generated_at ? `Snapshot ${analytics.generated_at.slice(0, 19)}` : 'Measured DB'}
      />

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
        <KpiCard
          label="Partial Fulfilment Rate"
          value={`${analytics?.kpis.partial_fulfilment_rate_pct ?? 0}%`}
          sublabel="Orders with partial allocation"
        />
        <KpiCard
          label="Clarification Rate"
          value={`${analytics?.kpis.order_correction_rate_pct ?? 0}%`}
          sublabel="Ambiguity / missing info"
        />
        <KpiCard
          label="Avg Approval Latency"
          value={analytics?.kpis.avg_approval_hours != null ? `${analytics.kpis.avg_approval_hours} h` : 'N/A'}
          sublabel="Measured creation → sign-off"
        />
        <KpiCard
          label="Authorized GMV"
          value={analytics ? formatINR(analytics.kpis.total_order_value_inr) : '—'}
          tone="success"
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <ChartContainer title="Order Value Trend" subtitle="Measured daily order value (INR)" sourceMeta="orders_per_day">
          <TrendAreaChart data={analytics?.orders_per_day || []} metricMode="value" />
        </ChartContainer>

        <ChartContainer title="Regional Order Volume" subtitle="Distribution across configured Indian states" sourceMeta="orders_by_state">
          <HorizontalBarChart
            items={(analytics?.orders_by_state || []).map((s) => ({
              key: s.state_code,
              label: s.state_code,
              count: s.order_count,
              valueInr: s.order_value_inr,
            }))}
          />
        </ChartContainer>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-white rounded-lg border border-slate-200 p-4 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <BarChart3 className="w-4 h-4 text-cyan-600" />
            <span>SKU Demand & Backorder Distribution (Measured)</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                <tr>
                  <th className="py-2 px-3">SKU</th>
                  <th className="py-2 px-3">Requested</th>
                  <th className="py-2 px-3">Allocated</th>
                  <th className="py-2 px-3">Backorder</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(analytics?.sku_demand || []).map((s) => (
                  <tr key={s.sku}>
                    <td className="py-2 px-3">
                      <div className="font-medium text-slate-900">{s.product_name}</div>
                      <div className="font-mono text-[10px] text-slate-500">{s.sku}</div>
                    </td>
                    <td className="py-2 px-3 font-mono">{s.requested_qty}</td>
                    <td className="py-2 px-3 font-mono text-emerald-700">{s.allocated_qty}</td>
                    <td className="py-2 px-3 font-mono text-amber-700">{s.backorder_qty}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="bg-white rounded-lg border border-slate-200 p-4 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <Info className="w-4 h-4 text-cyan-600" />
            <span>Demand Forecasting Readiness (Experimental Baseline Gate)</span>
          </div>
          {forecastInfo ? (
            <div className="space-y-2 text-xs">
              <div className="p-3 rounded-md bg-slate-50 border border-slate-200 space-y-1">
                <div className="font-mono font-semibold text-slate-800">Status: {String(forecastInfo.status)}</div>
                <div className="text-slate-600">{String(forecastInfo.message || forecastInfo.disclaimer || '')}</div>
              </div>
              {Array.isArray(forecastInfo.candidate_features) && (
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {(forecastInfo.candidate_features as string[]).map((f) => (
                    <span key={f} className="px-2 py-0.5 rounded bg-cyan-50 text-cyan-900 font-mono text-[11px] border border-cyan-200">
                      {f}
                    </span>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <p className="text-xs text-slate-400">Loading forecasting readiness...</p>
          )}

          <div className="pt-3 border-t border-slate-100 space-y-2.5">
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <Calculator className="w-4 h-4 text-cyan-600" />
              <span>Illustrative Order-Desk Planning Estimate (Not Measured)</span>
            </div>
            <form onSubmit={(e) => void recalcRoi(e)} className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs items-end">
              <div>
                <label className="block text-[10px] text-slate-500 mb-1">Orders / day</label>
                <input type="number" value={roiIn.orders_per_day} onChange={(e) => setRoiIn({ ...roiIn, orders_per_day: Number(e.target.value) })} className="w-full px-2 py-1.5 border border-slate-300 rounded font-mono" />
              </div>
              <div>
                <label className="block text-[10px] text-slate-500 mb-1">Manual min / order</label>
                <input type="number" step="0.1" value={roiIn.manual_minutes_per_order} onChange={(e) => setRoiIn({ ...roiIn, manual_minutes_per_order: Number(e.target.value) })} className="w-full px-2 py-1.5 border border-slate-300 rounded font-mono" />
              </div>
              <div>
                <label className="block text-[10px] text-slate-500 mb-1">Assisted min / order</label>
                <input type="number" step="0.1" value={roiIn.assisted_minutes_per_order} onChange={(e) => setRoiIn({ ...roiIn, assisted_minutes_per_order: Number(e.target.value) })} className="w-full px-2 py-1.5 border border-slate-300 rounded font-mono" />
              </div>
              <button type="submit" className="px-3 py-1.5 rounded bg-[#0b1426] text-white font-medium h-[30px]">Recalculate</button>
            </form>
            {roiOut && (
              <div className="text-xs text-slate-700 bg-amber-50/60 p-2.5 rounded border border-amber-200">
                <div>
                  Illustrative annual hours saved:{' '}
                  <span className="font-mono font-semibold">{roiOut.estimated_hours_saved} hrs ({roiOut.estimated_time_savings_percent}%)</span>
                </div>
                <div className="text-[10px] text-amber-800 mt-1">{roiOut.disclaimer}</div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
