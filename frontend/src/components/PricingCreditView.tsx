import React, { useState } from 'react';
import { IndianRupee, ShieldAlert } from 'lucide-react';
import { api } from '../api';
import { useLocale } from '../context/LocaleContext';
import { useToast } from '../context/ToastContext';
import { formatINR, formatLocaleDate } from '../i18n/translations';
import type {
  Dealer,
  PriceHistoryRecord,
  ProductPriceRecord,
  UserProfile,
} from '../types';
import { DataTable, type DataTableColumn } from './ui/DataTable';
import { KpiCard } from './ui/KpiCard';
import { PageHeader } from './ui/PageHeader';
import { StatusBadge } from './ui/StatusBadge';

interface PricingCreditViewProps {
  prices: ProductPriceRecord[];
  history: PriceHistoryRecord[];
  dealers: Dealer[];
  user: UserProfile;
  loading?: boolean;
  onRefresh: () => void;
}

export const PricingCreditView: React.FC<PricingCreditViewProps> = ({
  prices,
  history,
  dealers,
  user,
  loading = false,
  onRefresh,
}) => {
  const { language, strings } = useLocale();
  const { notify } = useToast();
  const canWrite = user.permissions.includes('pricing:write');

  const [sku, setSku] = useState(prices[0]?.sku || 'FERT-UREA-45');
  const [unitPrice, setUnitPrice] = useState('266.50');
  const [discountPct, setDiscountPct] = useState('0.00');
  const [taxPct, setTaxPct] = useState('5.00');
  const [reason, setReason] = useState('Seasonal distributor revision');

  const handleUpdatePrice = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.updatePrice({
        sku,
        unit_price_inr: Number(unitPrice),
        discount_percent: Number(discountPct),
        tax_percent: Number(taxPct),
        reason,
      });
      notify('success', `Updated configured price for ${sku}`);
      onRefresh();
    } catch (err) {
      notify('error', err instanceof Error ? err.message : 'Price update failed');
    }
  };

  const holdDealers = dealers.filter((d) => d.status === 'HOLD').length;
  const totalCreditLimit = dealers.reduce((s, d) => s + Number(d.credit_limit_inr), 0);
  const totalCreditUsed = dealers.reduce((s, d) => s + Number(d.credit_used_inr), 0);
  const utilPct = totalCreditLimit > 0 ? Math.round((totalCreditUsed / totalCreditLimit) * 100) : 0;

  const priceCols: DataTableColumn<ProductPriceRecord>[] = [
    {
      key: 'sku',
      header: 'SKU',
      sortable: true,
      sortValue: (r) => r.sku,
      render: (r) => <span className="font-mono font-semibold text-cyan-800">{r.sku}</span>,
    },
    {
      key: 'product',
      header: 'Product',
      sortable: true,
      sortValue: (r) => r.product_name,
      render: (r) => <span className="font-medium text-slate-900">{r.product_name}</span>,
    },
    {
      key: 'price',
      header: 'Unit Price (INR)',
      align: 'right',
      sortable: true,
      sortValue: (r) => Number(r.unit_price_inr),
      render: (r) => <span className="font-mono font-semibold">{formatINR(r.unit_price_inr)}</span>,
    },
    {
      key: 'discount',
      header: 'SKU Disc %',
      align: 'right',
      render: (r) => <span className="font-mono">{r.discount_percent}%</span>,
    },
    {
      key: 'tax',
      header: 'GST %',
      align: 'right',
      render: (r) => <span className="font-mono">{r.tax_percent}%</span>,
    },
    {
      key: 'effective',
      header: 'Effective From',
      render: (r) => <span className="font-mono text-xs text-slate-600">{r.effective_from}</span>,
    },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        breadcrumbs={[strings.groups.operations, strings.nav['pricing-credit']]}
        title={strings.nav['pricing-credit']}
        subtitle="Distributor price lists, effective dates, Decimal pricing rules, and retailer credit exposure."
      />

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
        <KpiCard label="Configured SKU Prices" value={prices.length} icon={<IndianRupee className="w-4 h-4" />} />
        <KpiCard label="Total Credit Limit" value={formatINR(totalCreditLimit)} tone="info" />
        <KpiCard label="Credit Utilization" value={`${utilPct}%`} sublabel={`${formatINR(totalCreditUsed)} utilized`} />
        <KpiCard
          label="Credit Hold Accounts"
          value={holdDealers}
          tone={holdDealers > 0 ? 'critical' : 'success'}
          icon={<ShieldAlert className="w-4 h-4" />}
        />
      </div>

      {canWrite && (
        <form onSubmit={(e) => void handleUpdatePrice(e)} className="bg-white rounded-lg border border-slate-200 p-4 space-y-3 text-xs">
          <div className="font-semibold text-slate-900">Update Distributor Product Price (Decimal Precision)</div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5">
            <select value={sku} onChange={(e) => setSku(e.target.value)} className="px-2.5 py-1.5 border border-slate-300 rounded-md font-mono bg-white">
              {prices.map((p) => (
                <option key={p.sku} value={p.sku}>{p.sku}</option>
              ))}
            </select>
            <input type="number" step="0.01" value={unitPrice} onChange={(e) => setUnitPrice(e.target.value)} placeholder="Unit Price INR" className="px-2.5 py-1.5 border border-slate-300 rounded-md font-mono" />
            <input type="number" step="0.01" value={discountPct} onChange={(e) => setDiscountPct(e.target.value)} placeholder="Discount %" className="px-2.5 py-1.5 border border-slate-300 rounded-md font-mono" />
            <input type="number" step="0.01" value={taxPct} onChange={(e) => setTaxPct(e.target.value)} placeholder="GST %" className="px-2.5 py-1.5 border border-slate-300 rounded-md font-mono" />
            <input type="text" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Audit Reason" className="px-2.5 py-1.5 border border-slate-300 rounded-md" />
            <button type="submit" className="px-3 py-1.5 rounded-md bg-[#0b1426] hover:bg-slate-800 text-white font-medium">
              Save Price
            </button>
          </div>
        </form>
      )}

      <DataTable
        rows={prices}
        columns={priceCols}
        rowKey={(r) => `${r.price_list_id}-${r.sku}`}
        loading={loading}
        searchPlaceholder="Search SKU or product name..."
        searchPredicate={(r, q) => r.sku.toLowerCase().includes(q) || r.product_name.toLowerCase().includes(q)}
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-white rounded-lg border border-slate-200 p-4 space-y-3">
          <h2 className="text-sm font-semibold text-slate-900">Retailer Credit Utilization & Exceptions</h2>
          <div className="space-y-2.5 text-xs">
            {dealers.map((d) => {
              const limit = Number(d.credit_limit_inr);
              const used = Number(d.credit_used_inr);
              const pct = limit > 0 ? Math.min(100, Math.round((used / limit) * 100)) : 0;
              return (
                <div key={d.dealer_code} className="p-2.5 rounded-md border border-slate-200 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <div>
                      <span className="font-semibold text-slate-900">{d.business_name}</span>
                      <span className="font-mono text-[10px] text-slate-500 ml-2">{d.dealer_code} • {d.payment_terms}</span>
                    </div>
                    <StatusBadge status={d.status} />
                  </div>
                  <div className="flex justify-between font-mono text-[11px] text-slate-600">
                    <span>Used: {formatINR(used)}</span>
                    <span>Limit: {formatINR(limit)} ({pct}%)</span>
                  </div>
                  <div className="h-1.5 bg-slate-100 rounded-full overflow-hidden">
                    <div
                      className={`h-full rounded-full ${pct >= 90 ? 'bg-rose-600' : pct >= 70 ? 'bg-amber-500' : 'bg-cyan-600'}`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="bg-white rounded-lg border border-slate-200 p-4 space-y-3">
          <h2 className="text-sm font-semibold text-slate-900">Price Change History</h2>
          <div className="space-y-2 text-xs max-h-72 overflow-y-auto">
            {history.map((h) => (
              <div key={h.id} className="p-2 rounded bg-slate-50 border border-slate-200 flex justify-between gap-2">
                <div>
                  <div className="font-mono font-semibold text-slate-900">{h.sku}</div>
                  <div className="text-[11px] text-slate-600">{h.reason}</div>
                </div>
                <div className="text-right font-mono">
                  <div>{h.old_price_inr ? formatINR(h.old_price_inr) : 'New'} → {formatINR(h.new_price_inr)}</div>
                  <div className="text-[10px] text-slate-500">{formatLocaleDate(h.changed_at, language)}</div>
                </div>
              </div>
            ))}
            {history.length === 0 && (
              <p className="text-xs text-slate-400 py-6 text-center">No manual price revisions recorded yet.</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
