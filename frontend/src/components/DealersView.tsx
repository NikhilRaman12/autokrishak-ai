import React, { useState } from 'react';
import { Plus } from 'lucide-react';
import { api } from '../api';
import { useLocale } from '../context/LocaleContext';
import { useToast } from '../context/ToastContext';
import { formatINR } from '../i18n/translations';
import type { Dealer, LanguageCode, OrderRecord, StateCode, UserProfile } from '../types';
import { DataTable, type DataTableColumn } from './ui/DataTable';
import { DetailDrawer } from './ui/DetailDrawer';
import { PageHeader } from './ui/PageHeader';
import { StatusBadge } from './ui/StatusBadge';

interface DealersViewProps {
  dealers: Dealer[];
  orders: OrderRecord[];
  user: UserProfile;
  loading?: boolean;
  onRefresh: () => void;
}

export const DealersView: React.FC<DealersViewProps> = ({
  dealers,
  orders,
  user,
  loading = false,
  onRefresh,
}) => {
  const { strings } = useLocale();
  const { notify } = useToast();
  const [showAdd, setShowAdd] = useState(false);
  const [selectedDealer, setSelectedDealer] = useState<Dealer | null>(null);
  const [form, setForm] = useState({
    business_name: '',
    owner_name: '',
    phone: '',
    district: '',
    state_code: 'MH' as StateCode,
    preferred_language: 'mr-IN' as LanguageCode,
    delivery_hub: '',
    tier: 'Standard' as 'Gold' | 'Silver' | 'Standard',
    payment_terms: 'NET_30',
    credit_limit_inr: 500000,
    gstin: '27AABCT1234Z1Z5',
  });

  const canWrite = user.permissions.includes('dealers:write');

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.createDealer(form);
      setShowAdd(false);
      notify('success', `Registered dealer ${form.business_name}`);
      onRefresh();
    } catch (err) {
      notify('error', err instanceof Error ? err.message : 'Failed to create dealer');
    }
  };

  const toggleStatus = async (d: Dealer) => {
    const next = d.status === 'ACTIVE' ? 'HOLD' : 'ACTIVE';
    try {
      await api.updateDealer(d.dealer_code, { status: next });
      notify('info', `Updated ${d.dealer_code} status to ${next}`);
      onRefresh();
    } catch (err) {
      notify('error', err instanceof Error ? err.message : 'Failed to update dealer');
    }
  };

  const columns: DataTableColumn<Dealer>[] = [
    {
      key: 'code',
      header: 'Dealer Code',
      sortable: true,
      sortValue: (r) => r.dealer_code,
      render: (r) => (
        <div>
          <span className="font-mono font-semibold text-slate-900">{r.dealer_code}</span>
          {r.is_synthetic && <div className="text-[9px] font-mono text-amber-700">SYNTHETIC</div>}
        </div>
      ),
    },
    {
      key: 'business',
      header: 'Retailer & Owner',
      sortable: true,
      sortValue: (r) => r.business_name,
      render: (r) => (
        <div>
          <div className="font-medium text-slate-900">{r.business_name}</div>
          <div className="text-[11px] text-slate-500">{r.owner_name} • {r.phone}</div>
        </div>
      ),
    },
    {
      key: 'region',
      header: 'State / District',
      sortable: true,
      sortValue: (r) => r.state_code,
      render: (r) => (
        <div>
          <div>{r.district}, {r.state_code}</div>
          <div className="font-mono text-[10px] text-slate-500">Pref: {r.preferred_language}</div>
        </div>
      ),
    },
    {
      key: 'tier',
      header: 'Tier & Terms',
      render: (r) => <span className="text-xs">{r.tier} • <span className="font-mono">{r.payment_terms}</span></span>,
    },
    {
      key: 'credit',
      header: 'Available Credit',
      align: 'right',
      sortable: true,
      sortValue: (r) => Number(r.available_credit_inr),
      render: (r) => (
        <div className="font-mono">
          <div className="font-semibold text-slate-900">{formatINR(r.available_credit_inr)}</div>
          <div className="text-[10px] text-slate-500">of {formatINR(r.credit_limit_inr)}</div>
        </div>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (r) => <StatusBadge status={r.status} />,
    },
    ...(canWrite
      ? [
          {
            key: 'action',
            header: 'Control',
            render: (r: Dealer) => (
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  void toggleStatus(r);
                }}
                className="px-2.5 py-1 rounded border border-slate-300 hover:bg-slate-100 text-[11px] font-medium"
              >
                {r.status === 'ACTIVE' ? 'Place Hold' : 'Activate'}
              </button>
            ),
          },
        ]
      : []),
  ];

  return (
    <div className="space-y-4">
      <PageHeader
        breadcrumbs={[strings.groups.operations, strings.nav.dealers]}
        title={strings.nav.dealers}
        subtitle="Distributor-scoped retailer directory, credit policy controls, and historical order drill-down."
        actions={
          canWrite ? (
            <button
              type="button"
              onClick={() => setShowAdd((v) => !v)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-cyan-600 hover:bg-cyan-700 text-white text-xs font-medium"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Register Retailer</span>
            </button>
          ) : undefined
        }
      />

      {showAdd && canWrite && (
        <form onSubmit={handleCreate} className="bg-white rounded-lg border border-slate-200 p-4 grid grid-cols-1 md:grid-cols-3 gap-2.5 text-xs">
          <input required placeholder="Business Name" value={form.business_name} onChange={(e) => setForm({ ...form, business_name: e.target.value })} className="px-3 py-1.5 border border-slate-300 rounded-md" />
          <input required placeholder="Owner Name" value={form.owner_name} onChange={(e) => setForm({ ...form, owner_name: e.target.value })} className="px-3 py-1.5 border border-slate-300 rounded-md" />
          <input required placeholder="Phone (+91-...)" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} className="px-3 py-1.5 border border-slate-300 rounded-md" />
          <input required placeholder="District" value={form.district} onChange={(e) => setForm({ ...form, district: e.target.value })} className="px-3 py-1.5 border border-slate-300 rounded-md" />
          <select value={form.state_code} onChange={(e) => setForm({ ...form, state_code: e.target.value as StateCode })} className="px-3 py-1.5 border border-slate-300 rounded-md bg-white">
            <option value="MH">Maharashtra (MH)</option>
            <option value="MP">Madhya Pradesh (MP)</option>
            <option value="AP">Andhra Pradesh (AP)</option>
            <option value="TN">Tamil Nadu (TN)</option>
            <option value="UP">Uttar Pradesh (UP)</option>
          </select>
          <input required placeholder="Delivery Hub Address" value={form.delivery_hub} onChange={(e) => setForm({ ...form, delivery_hub: e.target.value })} className="px-3 py-1.5 border border-slate-300 rounded-md" />
          <input required type="number" placeholder="Credit Limit (INR)" value={form.credit_limit_inr} onChange={(e) => setForm({ ...form, credit_limit_inr: Number(e.target.value) })} className="px-3 py-1.5 border border-slate-300 rounded-md font-mono" />
          <input required placeholder="GSTIN" value={form.gstin} onChange={(e) => setForm({ ...form, gstin: e.target.value })} className="px-3 py-1.5 border border-slate-300 rounded-md font-mono" />
          <div className="flex items-center gap-2">
            <button type="submit" className="px-4 py-1.5 rounded-md bg-[#0b1426] text-white font-medium">Save</button>
            <button type="button" onClick={() => setShowAdd(false)} className="px-3 py-1.5 rounded-md border border-slate-300">Cancel</button>
          </div>
        </form>
      )}

      <DataTable
        rows={dealers}
        columns={columns}
        rowKey={(r) => r.dealer_code}
        loading={loading}
        onRowClick={(d) => setSelectedDealer(d)}
        selectedRowKey={selectedDealer?.dealer_code || null}
        searchPlaceholder="Search dealer code, business, district..."
        searchPredicate={(r, q) =>
          r.dealer_code.toLowerCase().includes(q) ||
          r.business_name.toLowerCase().includes(q) ||
          r.district.toLowerCase().includes(q) ||
          r.state.toLowerCase().includes(q)
        }
      />

      <DetailDrawer
        open={Boolean(selectedDealer)}
        onClose={() => setSelectedDealer(null)}
        title={selectedDealer?.business_name || ''}
        subtitle={selectedDealer ? `${selectedDealer.dealer_code} • ${selectedDealer.district}, ${selectedDealer.state}` : ''}
      >
        {selectedDealer && (
          <div className="space-y-4 text-xs">
            <div className="p-3 rounded-md bg-slate-50 border border-slate-200 space-y-1">
              <div><span className="text-slate-500">Owner:</span> {selectedDealer.owner_name} ({selectedDealer.phone})</div>
              <div><span className="text-slate-500">Delivery Hub:</span> {selectedDealer.delivery_hub}</div>
              <div className="font-mono"><span className="text-slate-500">GSTIN:</span> {selectedDealer.gstin}</div>
              <div className="font-mono"><span className="text-slate-500">Credit Used:</span> {formatINR(selectedDealer.credit_used_inr)} / {formatINR(selectedDealer.credit_limit_inr)}</div>
            </div>

            <div className="space-y-2">
              <h3 className="font-semibold text-slate-800 uppercase tracking-wider text-[11px]">Order History</h3>
              {orders
                .filter((o) => o.dealer_code === selectedDealer.dealer_code)
                .map((o) => (
                  <div key={o.order_id} className="p-2.5 rounded border border-slate-200 flex justify-between items-center">
                    <div>
                      <div className="font-mono font-semibold">{o.order_ref}</div>
                      <div className="text-[11px] text-slate-500">{o.delivery_date}</div>
                    </div>
                    <div className="text-right space-y-1">
                      <div className="font-mono font-semibold">{formatINR(o.grand_total_inr)}</div>
                      <StatusBadge status={o.status} />
                    </div>
                  </div>
                ))}
            </div>
          </div>
        )}
      </DetailDrawer>
    </div>
  );
};
