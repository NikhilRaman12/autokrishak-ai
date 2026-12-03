import React from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Mic,
  Package,
  Truck,
  Users,
  IndianRupee,
} from 'lucide-react';
import type { AuditLog, InventoryItem, NavTab, OrderRecord } from '../types';

interface DashboardViewProps {
  kpis: {
    total_dealers: number;
    active_dealers: number;
    total_skus: number;
    low_stock_count: number;
    total_orders: number;
    pending_dispatches: number;
    order_value_inr: number;
  } | null;
  lowStock: InventoryItem[];
  recentOrders: OrderRecord[];
  recentAudits: AuditLog[];
  onNavigate: (tab: NavTab) => void;
}

export const DashboardView: React.FC<DashboardViewProps> = ({
  kpis,
  lowStock,
  recentOrders,
  recentAudits,
  onNavigate,
}) => {
  const cards = [
    {
      label: 'Active Dealers',
      value: kpis ? `${kpis.active_dealers} / ${kpis.total_dealers}` : '—',
      sub: 'Verified network partners',
      icon: Users,
      tone: 'text-[#14532d] bg-emerald-50 border-emerald-200',
    },
    {
      label: 'Tracked Agri SKUs',
      value: kpis ? String(kpis.total_skus) : '—',
      sub: `${kpis?.low_stock_count ?? 0} below reorder threshold`,
      icon: Package,
      tone: 'text-amber-800 bg-amber-50 border-amber-200',
    },
    {
      label: 'Orders & Dispatches',
      value: kpis ? `${kpis.total_orders} (${kpis.pending_dispatches} active)` : '—',
      sub: 'Scheduled / in-transit loads',
      icon: Truck,
      tone: 'text-[#14532d] bg-emerald-50 border-emerald-200',
    },
    {
      label: 'Synthetic Order Value',
      value: kpis ? `₹${kpis.order_value_inr.toLocaleString('en-IN')}` : '—',
      sub: 'Includes GST & tier discounts',
      icon: IndianRupee,
      tone: 'text-slate-800 bg-stone-100 border-stone-200',
    },
  ];

  return (
    <div className="space-y-6">
      <div className="bg-white border border-stone-200 rounded-xl p-6 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 shadow-xs">
        <div>
          <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-full bg-emerald-50 border border-emerald-200 text-[#14532d] text-xs font-medium mb-2">
            <CheckCircle2 className="w-3.5 h-3.5" />
            Deterministic Order Execution + Explicit Confirmation Gate
          </div>
          <h1 className="text-2xl font-semibold text-slate-900 tracking-tight">
            Agricultural Input Distribution Operations
          </h1>
          <p className="text-sm text-slate-600 mt-1 max-w-2xl">
            Receive, validate, confirm, reserve inventory, and schedule dealer dispatches through Gemini Live native voice or deterministic workflow execution.
          </p>
        </div>
        <button
          onClick={() => onNavigate('voice')}
          className="inline-flex items-center gap-2 px-5 py-3 rounded-lg bg-[#14532d] hover:bg-[#166534] text-white font-medium text-sm shadow-xs transition-colors shrink-0"
        >
          <Mic className="w-4 h-4" />
          <span>Open Live Voice Order Desk</span>
          <ArrowRight className="w-4 h-4" />
        </button>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {cards.map((c) => {
          const Icon = c.icon;
          return (
            <div key={c.label} className="bg-white border border-stone-200 rounded-xl p-5 shadow-xs">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium uppercase tracking-wider text-slate-500">{c.label}</span>
                <div className={`w-8 h-8 rounded-lg border flex items-center justify-center ${c.tone}`}>
                  <Icon className="w-4 h-4" />
                </div>
              </div>
              <div className="mt-3 text-2xl font-semibold text-slate-900">{c.value}</div>
              <div className="mt-1 text-xs text-slate-500">{c.sub}</div>
            </div>
          );
        })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-white border border-stone-200 rounded-xl p-5 shadow-xs">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-semibold text-slate-900">Recent Dealer Orders & Dispatches</h2>
            <button
              onClick={() => onNavigate('orders')}
              className="text-xs font-medium text-[#14532d] hover:underline"
            >
              View all orders →
            </button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-stone-200 text-left text-xs uppercase text-slate-500">
                  <th className="pb-2.5 font-medium">Order ID</th>
                  <th className="pb-2.5 font-medium">Dealer</th>
                  <th className="pb-2.5 font-medium">Delivery Date</th>
                  <th className="pb-2.5 font-medium text-right">Total (INR)</th>
                  <th className="pb-2.5 font-medium">Dispatch</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {recentOrders.map((ord) => (
                  <tr key={ord.order_id} className="hover:bg-stone-50/70">
                    <td className="py-3 font-mono text-xs font-medium text-slate-800">{ord.order_id}</td>
                    <td className="py-3">
                      <div className="font-medium text-slate-900">{ord.dealer_name}</div>
                      <div className="text-xs text-slate-500">{ord.dealer_code}</div>
                    </td>
                    <td className="py-3 text-slate-600 text-xs">{ord.delivery_date}</td>
                    <td className="py-3 text-right font-medium text-slate-900">
                      ₹{ord.grand_total_inr.toLocaleString('en-IN', { minimumFractionDigits: 2 })}
                    </td>
                    <td className="py-3">
                      <span className="inline-flex px-2 py-0.5 rounded text-xs font-medium bg-emerald-50 text-[#14532d] border border-emerald-200">
                        {ord.dispatch_status || ord.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="space-y-6">
          <div className="bg-white border border-stone-200 rounded-xl p-5 shadow-xs">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 text-amber-600" />
                Low-Stock Watchlist
              </h2>
              <button
                onClick={() => onNavigate('inventory')}
                className="text-xs font-medium text-[#14532d] hover:underline"
              >
                Inventory →
              </button>
            </div>
            {lowStock.length === 0 ? (
              <p className="text-sm text-slate-500">All SKUs are above reorder thresholds.</p>
            ) : (
              <div className="space-y-2.5">
                {lowStock.map((item) => (
                  <div
                    key={item.sku}
                    className="p-3 rounded-lg bg-amber-50/70 border border-amber-200 flex items-center justify-between"
                  >
                    <div>
                      <div className="text-xs font-mono font-semibold text-amber-900">{item.sku}</div>
                      <div className="text-xs text-slate-700">{item.product_name}</div>
                    </div>
                    <div className="text-right">
                      <div className="text-sm font-semibold text-amber-900">
                        {item.available_qty} {item.unit}
                      </div>
                      <div className="text-[11px] text-amber-700">Reorder ≤ {item.reorder_level}</div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="bg-white border border-stone-200 rounded-xl p-5 shadow-xs">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-base font-semibold text-slate-900">Latest Audit Events</h2>
              <button
                onClick={() => onNavigate('audit')}
                className="text-xs font-medium text-[#14532d] hover:underline"
              >
                Audit log →
              </button>
            </div>
            <div className="space-y-2">
              {recentAudits.map((aud) => (
                <div key={aud.id} className="text-xs border-b border-stone-100 pb-2 last:border-0 last:pb-0">
                  <div className="flex items-center justify-between font-medium text-slate-800">
                    <span>{aud.action}</span>
                    <span className="font-mono text-[11px] text-[#14532d]">{aud.status}</span>
                  </div>
                  <div className="text-slate-500 font-mono text-[11px] mt-0.5">
                    {aud.entity_type}: {aud.entity_id}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
