import React, { useState } from 'react';
import { Search, Sparkles } from 'lucide-react';
import { api } from '../api';
import { useLocale } from '../context/LocaleContext';
import { formatINR } from '../i18n/translations';
import type { LanguageCode, ProductSKU } from '../types';
import { PageHeader } from './ui/PageHeader';
import { StatusBadge } from './ui/StatusBadge';

interface CatalogueViewProps {
  products: ProductSKU[];
}

export const CatalogueView: React.FC<CatalogueViewProps> = ({ products }) => {
  const { language, strings } = useLocale();
  const [category, setCategory] = useState('All');
  const [search, setSearch] = useState('');
  const [resolveQuery, setResolveQuery] = useState('बुरशीनाशक');
  const [resolveLang, setResolveLang] = useState<LanguageCode>(language);
  const [resolveResult, setResolveResult] = useState<Awaited<ReturnType<typeof api.resolveProduct>> | null>(null);

  const filtered = products.filter((p) => {
    if (category !== 'All' && p.category !== category) return false;
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      p.sku.toLowerCase().includes(q) ||
      p.name.toLowerCase().includes(q) ||
      p.aliases.some((a) => a.alias_text.toLowerCase().includes(q))
    );
  });

  const runResolutionTest = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!resolveQuery.trim()) return;
    const res = await api.resolveProduct(resolveQuery, resolveLang);
    setResolveResult(res);
  };

  return (
    <div className="space-y-4">
      <PageHeader
        breadcrumbs={[strings.groups.operations, strings.nav.catalogue]}
        title={strings.nav.catalogue}
        subtitle="Canonical SKUs, regional aliases across 5 languages, packaging rules, and crop associations. No invented regulatory claims."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              aria-label="Filter category"
              className="px-2.5 py-1.5 text-xs border border-slate-300 rounded-md bg-white"
            >
              {['All', 'Fertilizer', 'Seed', 'Crop Protection', 'Micronutrient', 'Other'].map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search SKU or alias..."
                className="pl-8 pr-3 py-1.5 text-xs border border-slate-300 rounded-md bg-white"
              />
            </div>
          </div>
        }
      />

      <form onSubmit={(e) => void runResolutionTest(e)} className="bg-white rounded-lg border border-slate-200 p-4 space-y-2.5">
        <div className="flex items-center gap-2 text-xs font-semibold text-slate-800">
          <Sparkles className="w-4 h-4 text-cyan-600" />
          <span>Product Resolution & Ambiguity Inspector</span>
        </div>
        <div className="flex flex-wrap gap-2">
          <input
            type="text"
            value={resolveQuery}
            onChange={(e) => setResolveQuery(e.target.value)}
            placeholder="e.g. యూరియా, बुरशीनाशक, பூஞ்சாணக் கொல்லி..."
            className="flex-1 min-w-[220px] px-3 py-1.5 text-xs border border-slate-300 rounded-md"
          />
          <select
            value={resolveLang}
            onChange={(e) => setResolveLang(e.target.value as LanguageCode)}
            className="px-2.5 py-1.5 text-xs border border-slate-300 rounded-md bg-white"
          >
            <option value="en-IN">en-IN</option>
            <option value="hi-IN">hi-IN</option>
            <option value="te-IN">te-IN</option>
            <option value="ta-IN">ta-IN</option>
            <option value="mr-IN">mr-IN</option>
          </select>
          <button type="submit" className="px-4 py-1.5 rounded-md bg-[#0b1426] text-white text-xs font-medium">
            Inspect Resolution
          </button>
        </div>
        {resolveResult && (
          <div className="p-2.5 rounded-md bg-slate-50 border border-slate-200 text-xs flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <StatusBadge status={resolveResult.status} />
              <span>{resolveResult.message}</span>
            </div>
            <div className="font-mono text-[11px] text-slate-600">
              Confidence: {(resolveResult.confidence * 100).toFixed(0)}% • Review: {String(resolveResult.needs_human_review)}
            </div>
          </div>
        )}
      </form>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
        {filtered.map((p) => (
          <div key={p.sku} className="bg-white rounded-lg border border-slate-200 p-4 space-y-2.5">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="font-mono text-xs font-semibold text-cyan-800">{p.sku}</div>
                <div className="font-semibold text-sm text-slate-900">{p.name}</div>
                <div className="text-[11px] text-slate-500">
                  {p.manufacturer} • {p.category} • Pack: {p.pack_size} ({p.unit})
                </div>
              </div>
              <div className="text-right font-mono text-xs">
                <div className="font-semibold text-slate-900">
                  {p.unit_price_inr ? formatINR(p.unit_price_inr) : 'Unpriced'}
                </div>
                <div className="text-[10px] text-slate-500">GST {p.gst_percent}%</div>
              </div>
            </div>

            <div className="flex flex-wrap gap-1.5">
              {p.aliases.map((a, idx) => (
                <span key={idx} className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 text-[11px]">
                  <span className="font-mono text-[9px] text-slate-500 mr-1">{a.language_code.slice(0, 2)}</span>
                  {a.alias_text}
                </span>
              ))}
            </div>

            {p.crops.length > 0 && (
              <div className="text-[11px] text-slate-600 pt-1.5 border-t border-slate-100">
                Crops: {p.crops.map((c) => c.crop_name).join(', ')}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
};
