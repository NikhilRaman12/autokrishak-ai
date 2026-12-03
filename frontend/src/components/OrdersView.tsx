import React from 'react';
import { Truck } from 'lucide-react';
import type { OrderRecord } from '../types';

export const OrdersView: React.FC<{ orders: OrderRecord[] }> = ({ orders }) => {
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Orders & Dispatch Tracking</h1>
        <p className="text-sm text-slate-600 mt-1">
          Confirmed agricultural input orders, reserved line items, and scheduled depot dispatches.
        </p>
      </div>

      <div className="space-y-4">
        {orders.map((ord) => (
          <div key={ord.order_id} className="bg-white border border-stone-200 rounded-xl p-5 shadow-xs space-y-4">
            <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-3 border-b border-stone-100 pb-3">
              <div>
                <div className="flex items-center gap-2.5">
                  <span className="font-mono text-sm font-semibold text-[#14532d]">{ord.order_id}</span>
                  <span className="px-2 py-0.5 rounded text-xs font-medium bg-emerald-50 text-[#14532d] border border-emerald-200">
                    {ord.status}
                  </span>
                  {ord.dispatch_id && (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-mono bg-amber-50 text-amber-800 border border-amber-200">
                      <Truck className="w-3 h-3" />
                      {ord.dispatch_id} ({ord.dispatch_status})
                    </span>
                  )}
                </div>
                <div className="text-sm font-medium text-slate-900 mt-1">
                  {ord.dealer_name} ({ord.dealer_code})
                </div>
                <div className="text-xs text-slate-500">
                  Delivery: {ord.delivery_location} • Target Date: {ord.delivery_date} • Priority: {ord.priority}
                </div>
              </div>
              <div className="text-left md:text-right">
                <div className="text-lg font-semibold text-slate-900">
                  ₹{ord.grand_total_inr.toLocaleString('en-IN', { minimumFractionDigits: 2 })}
                </div>
                <div className="text-xs text-slate-500 font-mono">
                  {ord.assigned_vehicle || 'Fleet assignment pending'}
                </div>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-slate-500 border-b border-stone-100">
                    <th className="pb-2 font-medium">SKU</th>
                    <th className="pb-2 font-medium">Product</th>
                    <th className="pb-2 font-medium text-right">Qty</th>
                    <th className="pb-2 font-medium text-right">Unit Price</th>
                    <th className="pb-2 font-medium text-right">GST</th>
                    <th className="pb-2 font-medium text-right">Line Total</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-50">
                  {ord.items.map((it) => (
                    <tr key={`${ord.order_id}-${it.sku}`}>
                      <td className="py-2 font-mono text-slate-700">{it.sku}</td>
                      <td className="py-2 font-medium text-slate-800">{it.product_name}</td>
                      <td className="py-2 text-right">
                        {it.quantity} {it.unit}
                      </td>
                      <td className="py-2 text-right">₹{it.unit_price_inr.toFixed(2)}</td>
                      <td className="py-2 text-right">{it.gst_percent}%</td>
                      <td className="py-2 text-right font-semibold">₹{it.line_total_inr.toLocaleString('en-IN', { minimumFractionDigits: 2 })}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500 pt-1">
              <span>Confirmation log: {ord.confirmation_utterance}</span>
              <span className="font-mono">Idempotency: {ord.idempotency_key}</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
