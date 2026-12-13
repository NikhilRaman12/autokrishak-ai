import React from 'react';
import { Briefcase, IndianRupee, ShieldCheck, TrendingUp } from 'lucide-react';
import { useLocale } from '../context/LocaleContext';
import { formatINR } from '../i18n/translations';
import type { DescriptiveAnalytics, NavTab, OrderRecord } from '../types';
import { ChartContainer, HorizontalBarChart } from './ui/Charts';
import { KpiCard } from './ui/KpiCard';
import { PageHeader } from './ui/PageHeader';

interface BusinessOverviewViewProps {
  analytics: DescriptiveAnalytics | null;
  orders: OrderRecord[];
  onNavigate: (tab: NavTab) => void;
}

export const BusinessOverviewView: React.FC<BusinessOverviewViewProps> = ({
  analytics,
  orders,
  onNavigate,
}) => {
  const { strings } = useLocale();
  const k = analytics?.kpis;

  const avgOrderValue =
    k && k.total_orders > 0 ? Number(k.total_order_value_inr) / k.total_orders : 0;

  return (
    <div className="space-y-5">
      <PageHeader
        breadcrumbs={[strings.groups.overview, strings.nav['business-overview']]}
        title={strings.nav['business-overview']}
        subtitle="Executive commercial summary across dealer tiers, state footprint, and fulfilment execution."
        freshness={analytics?.generated_at ? `Updated ${analytics.generated_at.slice(0, 16)}` : undefined}
      />

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
        <KpiCard
          label="Authorized GMV"
          value={k ? formatINR(k.total_order_value_inr) : '—'}
          tone="success"
          icon={<IndianRupee className="w-4 h-4" />}
        />
        <KpiCard
          label="Average Order Value"
          value={formatINR(avgOrderValue)}
          sublabel={`Across ${k?.total_orders ?? 0} orders`}
          icon={<Briefcase className="w-4 h-4" />}
        />
        <KpiCard
          label="Clarification / Correction Rate"
          value={`${k?.order_correction_rate_pct ?? 0}%`}
          sublabel="Ambiguous or incomplete turns"
          tone="info"
          icon={<TrendingUp className="w-4 h-4" />}
        />
        <KpiCard
          label="Avg Approval Latency"
          value={k?.avg_approval_hours != null ? `${k.avg_approval_hours} h` : 'N/A'}
          sublabel="Creation to manager sign-off"
          icon={<ShieldCheck className="w-4 h-4" />}
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <ChartContainer
          title="Top Dealer Commercial Activity"
          subtitle="Ranked by total order value in INR"
          sourceMeta="dealer_activity"
        >
          <HorizontalBarChart
            items={(analytics?.dealer_activity || []).map((d) => ({
              key: d.dealer_code,
              label: `${d.dealer_name} (${d.dealer_code})`,
              count: d.order_count,
              valueInr: d.total_value_inr,
            }))}
            onSelect={() => onNavigate('dealers')}
          />
        </ChartContainer>

        <ChartContainer
          title="SKU Demand Leaders"
          subtitle="Requested quantities across confirmed & staged orders"
          sourceMeta="sku_demand"
        >
          <HorizontalBarChart
            items={(analytics?.sku_demand || []).slice(0, 6).map((s) => ({
              key: s.sku,
              label: `${s.product_name} (${s.sku})`,
              count: s.requested_qty,
            }))}
            unitLabel="units"
            onSelect={() => onNavigate('catalogue')}
          />
        </ChartContainer>
      </div>

      <div className="bg-white rounded-lg border border-slate-200 p-4 text-xs text-slate-600 flex flex-wrap items-center justify-between gap-2">
        <span>Total persisted orders in current tenant scope: <strong className="font-mono text-slate-900">{orders.length}</strong></span>
        <button
          type="button"
          onClick={() => onNavigate('analytics')}
          className="text-cyan-700 font-medium hover:underline"
        >
          Open Detailed Analytics & Forecasting Readiness →
        </button>
      </div>
    </div>
  );
};
