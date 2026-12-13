import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  Filter,
  IndianRupee,
  PackageX,
  RotateCcw,
  ShoppingCart,
  Truck,
  Users,
} from 'lucide-react';
import { api } from '../api';
import { useLocale } from '../context/LocaleContext';
import { formatINR, formatLocaleDate } from '../i18n/translations';
import type {
  AnalyticsFilters,
  DescriptiveAnalytics,
  NavTab,
  OrderRecord,
  StateConfig,
  UserProfile,
} from '../types';
import {
  ChartContainer,
  HorizontalBarChart,
  StatusDonutChart,
  TrendAreaChart,
} from './ui/Charts';
import { DataTable, type DataTableColumn } from './ui/DataTable';
import { KpiCard } from './ui/KpiCard';
import { PageHeader } from './ui/PageHeader';
import { EmptyState, ErrorAlert } from './ui/StateBoxes';
import { StatusBadge } from './ui/StatusBadge';

interface CommandCentreViewProps {
  analytics: DescriptiveAnalytics | null;
  orders: OrderRecord[];
  states: StateConfig[];
  districts: Array<{ id: string; state_code: string; name: string }>;
  warehouses: Array<{ warehouse_code: string; name: string; state_code: string }>;
  distributors: Array<{ id: string; code: string; name: string }>;
  user: UserProfile;
  loading: boolean;
  onNavigate: (tab: NavTab) => void;
  onSelectOrder: (order: OrderRecord) => void;
  onAnalyticsFiltered: (next: DescriptiveAnalytics) => void;
}

export const CommandCentreView: React.FC<CommandCentreViewProps> = ({
  analytics,
  orders,
  states,
  districts,
  warehouses,
  distributors,
  user,
  loading,
  onNavigate,
  onSelectOrder,
  onAnalyticsFiltered,
}) => {
  const { language, strings } = useLocale();
  const [filters, setFilters] = useState<AnalyticsFilters>({});
  const [appliedFilters, setAppliedFilters] = useState<AnalyticsFilters>({});
  const [trendMode, setTrendMode] = useState<'value' | 'count'>('value');
  const [filtering, setFiltering] = useState(false);
  const [filterError, setFilterError] = useState<string | null>(null);

  const applyFilters = async (override?: AnalyticsFilters) => {
    const active = override ?? filters;
    setFiltering(true);
    setFilterError(null);
    try {
      const next = await api.analyticsDescriptive(active);
      setAppliedFilters(active);
      onAnalyticsFiltered(next);
    } catch (err) {
      setFilterError(err instanceof Error ? err.message : 'Failed to apply filters');
    } finally {
      setFiltering(false);
    }
  };

  const resetFilters = () => {
    const empty: AnalyticsFilters = {};
    setFilters(empty);
    void applyFilters(empty);
  };

  const k = analytics?.kpis;
  const activeFilterSummary = useMemo(() => {
    const parts = Object.entries(appliedFilters)
      .filter(([, v]) => v && v !== 'ALL')
      .map(([kName, val]) => `${kName}=${val}`);
    return parts.length > 0 ? parts.join(' • ') : 'All active scope';
  }, [appliedFilters]);

  const filteredOrders = useMemo(() => {
    const warehouseState = appliedFilters.warehouse_code
      ? warehouses.find((w) => w.warehouse_code === appliedFilters.warehouse_code)?.state_code
      : undefined;
    return orders.filter((o) => {
      if (appliedFilters.state_code && o.state_code !== appliedFilters.state_code) return false;
      if (warehouseState && o.state_code !== warehouseState) return false;
      if (appliedFilters.district && o.district !== appliedFilters.district) return false;
      if (appliedFilters.distributor_id && o.distributor_id !== appliedFilters.distributor_id) return false;
      if (appliedFilters.crop_code && o.crop_code !== appliedFilters.crop_code) return false;
      if (appliedFilters.order_status && o.status !== appliedFilters.order_status) return false;
      if (appliedFilters.category && !o.items.some((it) => it.category === appliedFilters.category)) return false;
      const createdDay = o.created_at.slice(0, 10);
      if (appliedFilters.date_from && createdDay < appliedFilters.date_from) return false;
      if (appliedFilters.date_to && createdDay > appliedFilters.date_to) return false;
      return true;
    });
  }, [orders, appliedFilters, warehouses]);

  const orderColumns: DataTableColumn<OrderRecord>[] = [
    {
      key: 'order_ref',
      header: 'Order ID',
      sortable: true,
      sortValue: (r) => r.order_ref,
      render: (r) => (
        <div>
          <div className="font-mono font-semibold text-slate-900">{r.order_ref}</div>
          <div className="font-mono text-[10px] text-slate-500">{r.source_language}</div>
        </div>
      ),
    },
    {
      key: 'retailer',
      header: 'Retailer',
      sortable: true,
      sortValue: (r) => r.dealer_name,
      render: (r) => (
        <div>
          <div className="font-medium text-slate-900">{r.dealer_name}</div>
          <div className="text-[11px] font-mono text-slate-500">{r.dealer_code}</div>
        </div>
      ),
    },
    {
      key: 'region',
      header: 'Region',
      sortable: true,
      sortValue: (r) => r.state_code,
      render: (r) => (
        <span className="text-xs text-slate-700">
          {r.district}, <span className="font-mono font-semibold">{r.state_code}</span>
        </span>
      ),
    },
    {
      key: 'products',
      header: 'Product Summary',
      render: (r) => (
        <span className="text-xs text-slate-700 line-clamp-1">
          {r.items.length > 0
            ? r.items.map((it) => `${it.product_name.split(' ').slice(0, 2).join(' ')}`).join(', ')
            : 'Clarification Pending'}
        </span>
      ),
    },
    {
      key: 'qty',
      header: 'Qty',
      align: 'right',
      sortable: true,
      sortValue: (r) => r.items.reduce((a, b) => a + b.requested_qty, 0),
      render: (r) => (
        <span className="font-mono text-slate-800">
          {r.items.reduce((a, b) => a + b.requested_qty, 0)}
        </span>
      ),
    },
    {
      key: 'value',
      header: 'Order Value',
      align: 'right',
      sortable: true,
      sortValue: (r) => Number(r.grand_total_inr),
      render: (r) => <span className="font-mono font-semibold text-slate-900">{formatINR(r.grand_total_inr)}</span>,
    },
    {
      key: 'created_at',
      header: 'Created',
      sortable: true,
      sortValue: (r) => r.created_at,
      render: (r) => <span className="text-xs text-slate-600">{formatLocaleDate(r.created_at, language)}</span>,
    },
    {
      key: 'status',
      header: 'Status',
      sortable: true,
      sortValue: (r) => r.status,
      render: (r) => <StatusBadge status={r.status} label={strings.statuses[r.status] || r.status} />,
    },
    {
      key: 'operator',
      header: 'Assigned Operator',
      defaultHidden: true,
      render: (r) => <span className="font-mono text-[11px] text-slate-600">{r.created_by_user_id || 'SYSTEM'}</span>,
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (r) => (
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            onSelectOrder(r);
          }}
          className="px-2 py-1 rounded border border-slate-300 bg-white hover:bg-slate-100 text-[11px] font-medium text-slate-700"
        >
          Inspect
        </button>
      ),
    },
  ];

  const cropBars = (analytics?.orders_by_crop || [])
    .filter((c) => c.crop_code !== 'UNSPECIFIED')
    .map((c) => ({
      key: c.crop_code,
      label: c.crop_code,
      count: c.order_count,
      valueInr: c.order_value_inr,
    }));

  const stateBars = (analytics?.orders_by_state || []).map((s) => ({
    key: s.state_code,
    label: states.find((st) => st.code === s.state_code)?.name || s.state_code,
    count: s.order_count,
    valueInr: s.order_value_inr,
  }));

  const fulfilmentBars = Object.entries(analytics?.fulfilment_status_counts || {}).map(([st, cnt]) => ({
    key: st,
    label: st.replace(/_/g, ' '),
    count: cnt,
  }));

  return (
    <div className="space-y-5">
      <PageHeader
        breadcrumbs={[strings.groups.overview, strings.nav['command-centre']]}
        title={strings.commandCentre.title}
        subtitle={strings.commandCentre.subtitle}
        freshness={analytics?.generated_at ? `Snapshot ${analytics.generated_at.slice(11, 19)} UTC` : 'Live DB'}
        actions={
          <button
            type="button"
            onClick={() => onNavigate('voice')}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-md bg-cyan-600 hover:bg-cyan-700 text-white text-xs font-medium shadow-xs"
          >
            <span>{strings.nav.voice}</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        }
      />

      {/* Multi-dimension Command Centre Filter Bar */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void applyFilters();
        }}
        className="bg-white rounded-lg border border-slate-200 p-3 shadow-xs space-y-2.5"
      >
        <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
          <Filter className="w-3.5 h-3.5 text-cyan-600" />
          <span>{strings.applyFilters} • {strings.groups.operations}</span>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2 text-xs">
          <input
            type="date"
            value={filters.date_from || ''}
            onChange={(e) => setFilters({ ...filters, date_from: e.target.value })}
            aria-label="Date from"
            className="px-2 py-1.5 border border-slate-300 rounded-md bg-white font-mono"
          />
          <input
            type="date"
            value={filters.date_to || ''}
            onChange={(e) => setFilters({ ...filters, date_to: e.target.value })}
            aria-label="Date to"
            className="px-2 py-1.5 border border-slate-300 rounded-md bg-white font-mono"
          />
          <select
            value={filters.state_code || 'ALL'}
            onChange={(e) => setFilters({ ...filters, state_code: e.target.value === 'ALL' ? undefined : e.target.value })}
            aria-label="Filter by state"
            className="px-2 py-1.5 border border-slate-300 rounded-md bg-white"
          >
            <option value="ALL">All States</option>
            {states.map((s) => (
              <option key={s.code} value={s.code}>{s.name} ({s.code})</option>
            ))}
          </select>
          <select
            value={filters.district || 'ALL'}
            onChange={(e) => setFilters({ ...filters, district: e.target.value === 'ALL' ? undefined : e.target.value })}
            aria-label="Filter by district"
            className="px-2 py-1.5 border border-slate-300 rounded-md bg-white"
          >
            <option value="ALL">All Districts</option>
            {districts.map((d) => (
              <option key={d.id} value={d.name}>{d.name} ({d.state_code})</option>
            ))}
          </select>
          <select
            value={filters.warehouse_code || 'ALL'}
            onChange={(e) => setFilters({ ...filters, warehouse_code: e.target.value === 'ALL' ? undefined : e.target.value })}
            aria-label="Filter by warehouse"
            className="px-2 py-1.5 border border-slate-300 rounded-md bg-white"
          >
            <option value="ALL">All Warehouses</option>
            {warehouses.map((w) => (
              <option key={w.warehouse_code} value={w.warehouse_code}>{w.warehouse_code}</option>
            ))}
          </select>
          <select
            value={filters.crop_code || 'ALL'}
            onChange={(e) => setFilters({ ...filters, crop_code: e.target.value === 'ALL' ? undefined : e.target.value })}
            aria-label="Filter by crop"
            className="px-2 py-1.5 border border-slate-300 rounded-md bg-white"
          >
            <option value="ALL">All Crops</option>
            {['RICE', 'WHEAT', 'COTTON', 'CHILLI', 'BANANA'].map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
          <select
            value={filters.category || 'ALL'}
            onChange={(e) => setFilters({ ...filters, category: e.target.value === 'ALL' ? undefined : e.target.value })}
            aria-label="Filter by category"
            className="px-2 py-1.5 border border-slate-300 rounded-md bg-white"
          >
            <option value="ALL">All Categories</option>
            {['Fertilizer', 'Seed', 'Crop Protection', 'Micronutrient', 'Other'].map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
          <select
            value={filters.order_status || 'ALL'}
            onChange={(e) => setFilters({ ...filters, order_status: e.target.value === 'ALL' ? undefined : e.target.value })}
            aria-label="Filter by order status"
            className="px-2 py-1.5 border border-slate-300 rounded-md bg-white"
          >
            <option value="ALL">All Statuses</option>
            {['PENDING_APPROVAL', 'NEEDS_CLARIFICATION', 'CONFIRMED', 'PARTIALLY_FULFILLED', 'FULFILLED', 'CANCELLED'].map((st) => (
              <option key={st} value={st}>{st}</option>
            ))}
          </select>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
          {user.role_code === 'PLATFORM_ADMIN' && (
            <select
              value={filters.distributor_id || 'ALL'}
              onChange={(e) => setFilters({ ...filters, distributor_id: e.target.value === 'ALL' ? undefined : e.target.value })}
              aria-label="Filter by distributor"
              className="px-2 py-1 border border-slate-300 rounded-md bg-white text-xs"
            >
              <option value="ALL">Default Distributor</option>
              {distributors.map((d) => (
                <option key={d.id} value={d.id}>{d.name}</option>
              ))}
            </select>
          )}
          <div className="flex items-center gap-2 ml-auto">
            <button
              type="button"
              onClick={resetFilters}
              className="inline-flex items-center gap-1 px-3 py-1 rounded-md border border-slate-300 bg-white hover:bg-slate-50 text-xs font-medium text-slate-700"
            >
              <RotateCcw className="w-3 h-3" />
              <span>{strings.resetFilters}</span>
            </button>
            <button
              type="submit"
              disabled={filtering}
              className="px-3.5 py-1 rounded-md bg-[#0b1426] hover:bg-slate-800 text-white text-xs font-medium disabled:opacity-50"
            >
              {filtering ? 'Applying...' : strings.applyFilters}
            </button>
          </div>
        </div>
      </form>

      {filterError && <ErrorAlert message={filterError} onRetry={() => void applyFilters()} />}

      {/* 8-Card KPI Strip */}
      <div className="grid grid-cols-2 sm:grid-cols-4 2xl:grid-cols-8 gap-3">
        <KpiCard
          loading={loading}
          label={strings.commandCentre.totalOrders}
          value={k?.total_orders ?? '—'}
          sublabel={`${k?.orders_today ?? 0} today`}
          icon={<ShoppingCart className="w-4 h-4" />}
          onClick={() => onNavigate('orders')}
        />
        <KpiCard
          loading={loading}
          label={strings.commandCentre.awaitingApproval}
          value={k?.pending_approvals ?? '—'}
          sublabel="Approval gate"
          tone={k && k.pending_approvals > 0 ? 'warning' : 'neutral'}
          icon={<Clock className="w-4 h-4" />}
          onClick={() => onNavigate('approvals')}
        />
        <KpiCard
          loading={loading}
          label={strings.commandCentre.confirmedOrders}
          value={k?.confirmed_orders ?? '—'}
          sublabel="Reserved & committed"
          tone="info"
          icon={<CheckCircle2 className="w-4 h-4" />}
          onClick={() => onNavigate('orders')}
        />
        <KpiCard
          loading={loading}
          label={strings.commandCentre.pendingFulfilment}
          value={k?.pending_fulfilment ?? '—'}
          sublabel="Dispatch queue"
          icon={<Truck className="w-4 h-4" />}
          onClick={() => onNavigate('fulfilment')}
        />
        <KpiCard
          loading={loading}
          label={strings.commandCentre.inventoryAtRisk}
          value={k?.inventory_exceptions_count ?? '—'}
          sublabel="Below threshold"
          tone={k && k.inventory_exceptions_count > 0 ? 'warning' : 'success'}
          icon={<AlertTriangle className="w-4 h-4" />}
          onClick={() => onNavigate('inventory')}
        />
        <KpiCard
          loading={loading}
          label={strings.commandCentre.stockOutProducts}
          value={k?.stock_out_count ?? 0}
          sublabel="0 available"
          tone={k && (k.stock_out_count ?? 0) > 0 ? 'critical' : 'success'}
          icon={<PackageX className="w-4 h-4" />}
          onClick={() => onNavigate('inventory')}
        />
        <KpiCard
          loading={loading}
          label={strings.commandCentre.activeRetailers}
          value={k?.active_retailers ?? '—'}
          sublabel={`${k?.hold_retailers ?? 0} on HOLD`}
          icon={<Users className="w-4 h-4" />}
          onClick={() => onNavigate('dealers')}
        />
        <KpiCard
          loading={loading}
          label={strings.commandCentre.orderValue}
          value={k ? formatINR(k.total_order_value_inr) : '—'}
          sublabel="Non-cancelled GMV"
          tone="success"
          icon={<IndianRupee className="w-4 h-4" />}
          onClick={() => onNavigate('analytics')}
        />
      </div>

      {/* Main Analytical Area + Operational Exception Feed */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-8 grid grid-cols-1 md:grid-cols-2 gap-4">
          <ChartContainer
            title={strings.commandCentre.orderTrend}
            subtitle="Daily aggregation from persisted orders"
            sourceMeta={`orders_per_day • ${activeFilterSummary}`}
            loading={loading}
            actions={
              <div className="flex rounded-md border border-slate-200 overflow-hidden text-[11px]">
                <button
                  type="button"
                  onClick={() => setTrendMode('value')}
                  className={`px-2 py-0.5 ${trendMode === 'value' ? 'bg-slate-900 text-white' : 'bg-white text-slate-600'}`}
                >
                  INR
                </button>
                <button
                  type="button"
                  onClick={() => setTrendMode('count')}
                  className={`px-2 py-0.5 ${trendMode === 'count' ? 'bg-slate-900 text-white' : 'bg-white text-slate-600'}`}
                >
                  Count
                </button>
              </div>
            }
          >
            <TrendAreaChart data={analytics?.orders_per_day || []} metricMode={trendMode} />
          </ChartContainer>

          <ChartContainer
            title={strings.commandCentre.statusDist}
            subtitle="Lifecycle distribution across state machine"
            sourceMeta={`order_status_counts • ${activeFilterSummary}`}
            loading={loading}
          >
            <StatusDonutChart
              counts={analytics?.order_status_counts || {}}
              labels={strings.statuses}
              onSelectStatus={(st) => {
                const next = { ...filters, order_status: st };
                setFilters(next);
                void applyFilters(next);
              }}
            />
          </ChartContainer>

          <ChartContainer
            title={strings.commandCentre.regionalPerf}
            subtitle="Click a state bar to drill down"
            sourceMeta={`orders_by_state • ${activeFilterSummary}`}
            loading={loading}
          >
            <HorizontalBarChart
              items={stateBars}
              onSelect={(stCode) => {
                const next = { ...filters, state_code: stCode };
                setFilters(next);
                void applyFilters(next);
              }}
            />
          </ChartContainer>

          <ChartContainer
            title={strings.commandCentre.cropDist}
            subtitle="Actual recorded orders associated with crops"
            sourceMeta={`orders_by_crop • ${activeFilterSummary}`}
            loading={loading}
          >
            <HorizontalBarChart items={cropBars} />
          </ChartContainer>

          <ChartContainer
            title={strings.commandCentre.inventoryRisk}
            subtitle="Available vs reorder threshold across depot batches"
            sourceMeta={`inventory_risk_matrix • ${activeFilterSummary}`}
            loading={loading}
          >
            <div className="space-y-1.5 max-h-48 overflow-y-auto text-xs">
              {(analytics?.inventory_risk_matrix || []).slice(0, 8).map((r) => (
                <div
                  key={`${r.warehouse_code}-${r.sku}`}
                  className="flex items-center justify-between gap-2 px-2.5 py-1.5 rounded border border-slate-200 bg-slate-50/70"
                >
                  <div className="min-w-0">
                    <div className="font-medium text-slate-900 truncate">{r.product_name}</div>
                    <div className="font-mono text-[10px] text-slate-500">
                      {r.warehouse_code} • Avail {r.available_qty} / Res {r.reserved_qty} / Min {r.reorder_threshold}
                    </div>
                  </div>
                  <StatusBadge status={r.risk_level} />
                </div>
              ))}
              {(!analytics?.inventory_risk_matrix || analytics.inventory_risk_matrix.length === 0) && (
                <EmptyState title="No inventory records" subtitle="No warehouse stock matches the active filter." />
              )}
            </div>
          </ChartContainer>

          <ChartContainer
            title={strings.commandCentre.fulfilmentPerf}
            subtitle="Warehouse picking, dispatch and delivery breakdown"
            sourceMeta={`fulfilment_status_counts • ${activeFilterSummary}`}
            loading={loading}
          >
            <HorizontalBarChart items={fulfilmentBars} unitLabel="shipments" />
          </ChartContainer>
        </div>

        {/* Operational Exception Panel */}
        <aside className="lg:col-span-4 bg-white rounded-lg border border-slate-200 p-4 shadow-xs flex flex-col gap-3">
          <div className="flex items-center justify-between border-b border-slate-100 pb-2.5">
            <div>
              <h2 className="text-[15px] font-semibold text-slate-900">{strings.commandCentre.exceptionsTitle}</h2>
              <p className="text-[11px] text-slate-500">Live action queue from DB records</p>
            </div>
            <span className="px-2 py-0.5 rounded-full bg-slate-100 font-mono text-[11px] text-slate-700">
              {analytics?.exceptions?.length ?? 0}
            </span>
          </div>

          <div className="space-y-2 flex-1 max-h-[540px] overflow-y-auto pr-0.5">
            {(analytics?.exceptions || []).map((ex) => (
              <button
                key={ex.id}
                type="button"
                onClick={() => onNavigate(ex.target_tab)}
                className="w-full text-left p-2.5 rounded-lg border border-slate-200 hover:border-cyan-500 hover:bg-cyan-50/30 transition-colors space-y-1"
              >
                <div className="flex items-center justify-between gap-2">
                  <StatusBadge status={ex.severity} label={ex.type.replace(/_/g, ' ')} />
                  <span className="font-mono text-[10px] text-cyan-700">Open →</span>
                </div>
                <div className="text-xs font-medium text-slate-900">{ex.title}</div>
                <div className="text-[11px] text-slate-500">{ex.subtitle}</div>
              </button>
            ))}
            {(!analytics?.exceptions || analytics.exceptions.length === 0) && (
              <EmptyState title="Zero operational exceptions" subtitle="All orders, stock, and dealers are clear." />
            )}
          </div>
        </aside>
      </div>

      {/* Recent Activity Table */}
      <div className="space-y-2">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-[16px] font-semibold text-slate-900">{strings.commandCentre.recentOrdersTitle}</h2>
          <span className="font-mono text-[11px] text-slate-500">
            {filteredOrders.length} / {orders.length} orders • {activeFilterSummary}
          </span>
        </div>
        <DataTable
          rows={filteredOrders}
          columns={orderColumns}
          rowKey={(r) => r.order_id}
          loading={loading}
          searchPlaceholder="Search recent orders by ref, dealer, state..."
          searchPredicate={(r, q) =>
            r.order_ref.toLowerCase().includes(q) ||
            r.dealer_name.toLowerCase().includes(q) ||
            r.dealer_code.toLowerCase().includes(q) ||
            r.state_code.toLowerCase().includes(q)
          }
          onRowClick={onSelectOrder}
          pageSizeDefault={10}
        />
      </div>
    </div>
  );
};
