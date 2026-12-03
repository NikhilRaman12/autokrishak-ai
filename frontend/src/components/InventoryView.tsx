import React from 'react';
import type { InventoryItem } from '../types';

export const InventoryView: React.FC<{ inventory: InventoryItem[] }> = ({ inventory }) => {
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Warehouse Inventory & Stock Reservation (Synthetic)</h1>
        <p className="text-sm text-slate-600 mt-1">
          Real-time on-hand, reserved, and available quantities across regional agri-input depots.
        </p>
      </div>

      <div className="bg-white border border-stone-200 rounded-xl shadow-xs overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-stone-50 border-b border-stone-200 text-left text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3 font-medium">SKU</th>
                <th className="px-4 py-3 font-medium">Product</th>
                <th className="px-4 py-3 font-medium">Depot</th>
                <th className="px-4 py-3 font-medium text-right">On Hand</th>
                <th className="px-4 py-3 font-medium text-right">Reserved</th>
                <th className="px-4 py-3 font-medium text-right">Available</th>
                <th className="px-4 py-3 font-medium">Health</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-stone-100">
              {inventory.map((inv) => (
                <tr key={inv.sku} className="hover:bg-stone-50/60">
                  <td className="px-4 py-3.5 font-mono text-xs font-semibold text-[#14532d]">{inv.sku}</td>
                  <td className="px-4 py-3.5">
                    <div className="font-medium text-slate-900">{inv.product_name}</div>
                    <div className="text-xs text-slate-500">{inv.category}</div>
                  </td>
                  <td className="px-4 py-3.5 text-xs text-slate-600">
                    <div className="font-medium text-slate-800">{inv.warehouse_name}</div>
                    <div className="font-mono text-slate-400">{inv.warehouse_code}</div>
                  </td>
                  <td className="px-4 py-3.5 text-right font-mono text-xs">
                    {inv.on_hand_qty} {inv.unit}
                  </td>
                  <td className="px-4 py-3.5 text-right font-mono text-xs text-amber-700">
                    {inv.reserved_qty} {inv.unit}
                  </td>
                  <td className="px-4 py-3.5 text-right font-mono text-xs font-semibold text-slate-900">
                    {inv.available_qty} {inv.unit}
                  </td>
                  <td className="px-4 py-3.5">
                    <span
                      className={`inline-flex px-2.5 py-0.5 rounded-full text-xs font-medium ${
                        inv.low_stock
                          ? 'bg-amber-50 text-amber-800 border border-amber-200'
                          : 'bg-emerald-50 text-[#14532d] border border-emerald-200'
                      }`}
                    >
                      {inv.low_stock ? 'Low Stock' : 'Healthy'}
                    </span>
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
