import React, { useState } from 'react';
import { Search } from 'lucide-react';
import type { ProductSKU } from '../types';

export const CatalogueView: React.FC<{ products: ProductSKU[] }> = ({ products }) => {
  const [category, setCategory] = useState<string>('All');
  const [query, setQuery] = useState('');

  const filtered = products.filter((p) => {
    const matchCat = category === 'All' || p.category === category;
    const q = query.trim().toLowerCase();
    const matchSearch =
      !q ||
      p.sku.toLowerCase().includes(q) ||
      p.name.toLowerCase().includes(q) ||
      p.active_ingredient.toLowerCase().includes(q);
    return matchCat && matchSearch;
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Agricultural Input Catalogue (Synthetic)</h1>
          <p className="text-sm text-slate-600 mt-1">
            Fertilizers, hybrid seeds, and crop protection SKUs with pack rules and GST rates.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search SKU or active ingredient..."
              className="pl-9 pr-3 py-2 text-sm bg-white border border-stone-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#166534]"
            />
          </div>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        {['All', 'Fertilizer', 'Seed', 'Crop Protection'].map((cat) => (
          <button
            key={cat}
            onClick={() => setCategory(cat)}
            className={`px-3.5 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
              category === cat
                ? 'bg-[#14532d] text-white border-[#14532d]'
                : 'bg-white text-slate-700 border-stone-200 hover:bg-stone-50'
            }`}
          >
            {cat}
          </button>
        ))}
      </div>

      <div className="bg-white border border-stone-200 rounded-xl shadow-xs overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-stone-50 border-b border-stone-200 text-left text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3 font-medium">SKU</th>
                <th className="px-4 py-3 font-medium">Product & Active Ingredient</th>
                <th className="px-4 py-3 font-medium">Category</th>
                <th className="px-4 py-3 font-medium">Unit & Limits</th>
                <th className="px-4 py-3 font-medium text-right">Price (INR)</th>
                <th className="px-4 py-3 font-medium text-right">GST</th>
                <th className="px-4 py-3 font-medium text-right">Available</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-stone-100">
              {filtered.map((p) => (
                <tr key={p.sku} className="hover:bg-stone-50/60">
                  <td className="px-4 py-3.5 font-mono text-xs font-semibold text-[#14532d]">{p.sku}</td>
                  <td className="px-4 py-3.5">
                    <div className="font-medium text-slate-900">{p.name}</div>
                    <div className="text-xs text-slate-500">{p.active_ingredient}</div>
                  </td>
                  <td className="px-4 py-3.5">
                    <span className="px-2 py-0.5 rounded text-xs font-medium bg-stone-100 text-slate-700">
                      {p.category}
                    </span>
                  </td>
                  <td className="px-4 py-3.5 text-xs text-slate-600">
                    <div>Unit: {p.unit}</div>
                    <div className="text-slate-400">
                      Min {p.min_order_qty} / Max {p.max_order_qty}
                    </div>
                  </td>
                  <td className="px-4 py-3.5 text-right font-medium text-slate-900">
                    ₹{p.unit_price_inr.toLocaleString('en-IN', { minimumFractionDigits: 2 })}
                  </td>
                  <td className="px-4 py-3.5 text-right text-slate-600 text-xs">{p.gst_percent}%</td>
                  <td className="px-4 py-3.5 text-right font-mono text-xs font-semibold text-slate-800">
                    {p.available_qty ?? '—'} {p.unit}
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
