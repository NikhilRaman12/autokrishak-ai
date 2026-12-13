import React from 'react';
import { Truck } from 'lucide-react';
import { api } from '../api';
import { useLocale } from '../context/LocaleContext';
import { useToast } from '../context/ToastContext';
import type { FulfilmentRecord, UserProfile } from '../types';
import { PageHeader } from './ui/PageHeader';
import { EmptyState } from './ui/StateBoxes';
import { StatusBadge } from './ui/StatusBadge';

interface FulfilmentViewProps {
  fulfilments: FulfilmentRecord[];
  user: UserProfile;
  onRefresh: () => void;
}

export const FulfilmentView: React.FC<FulfilmentViewProps> = ({ fulfilments, user, onRefresh }) => {
  const { strings } = useLocale();
  const { notify } = useToast();
  const canWrite = user.permissions.includes('fulfilment:write');

  const triggerAction = async (id: string, action: string) => {
    try {
      const res = await api.fulfilmentAction(id, action, undefined, `${action} via Control Tower`);
      notify('success', `Fulfilment ${res.fulfilment.fulfilment_id} -> ${res.fulfilment.status}`);
      onRefresh();
    } catch (err) {
      notify('error', err instanceof Error ? err.message : 'Fulfilment action failed');
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader
        breadcrumbs={[strings.groups.operations, strings.nav.fulfilment]}
        title={strings.nav.fulfilment}
        subtitle="Internal depot queue, picking/packing preparation, partial dispatches, backorders, and verified delivery confirmation."
      />

      <div className="space-y-3">
        {fulfilments.map((f) => (
          <div key={f.fulfilment_id} className="bg-white rounded-lg border border-slate-200 p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <Truck className="w-4 h-4 text-cyan-600 shrink-0" />
                <div>
                  <div className="text-sm font-semibold text-slate-900 font-mono">
                    {f.fulfilment_id} <span className="text-slate-400">•</span> {f.order_ref}
                  </div>
                  <div className="text-xs text-slate-500">
                    {f.dealer_name} ({f.dealer_code}) • {f.warehouse_name} → {f.delivery_location}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <span className="font-mono text-[11px] text-slate-500">Target: {f.target_dispatch_date}</span>
                <StatusBadge status={f.status} />
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-xs">
              {f.items.map((it, idx) => (
                <div key={idx} className="p-2 rounded bg-slate-50 border border-slate-200 flex justify-between">
                  <span>{it.product_name} ({it.sku})</span>
                  <span className="font-mono">
                    Disp: {it.dispatched_qty} {it.unit}
                    {it.backordered_qty > 0 && <span className="text-amber-700 ml-2">Backorder: {it.backordered_qty}</span>}
                  </span>
                </div>
              ))}
            </div>

            {canWrite && !['DELIVERED', 'PARTIALLY_DELIVERED', 'CANCELLED'].includes(f.status) && (
              <div className="flex flex-wrap gap-2 pt-1">
                {f.status === 'PENDING' && (
                  <button
                    type="button"
                    onClick={() => void triggerAction(f.fulfilment_id, 'PREPARE_DISPATCH')}
                    className="px-3 py-1.5 rounded-md bg-[#0b1426] text-white text-xs font-medium"
                  >
                    Prepare Dispatch
                  </button>
                )}
                {['PENDING', 'DISPATCH_PREPARED'].includes(f.status) && (
                  <button
                    type="button"
                    onClick={() => void triggerAction(f.fulfilment_id, 'MARK_IN_TRANSIT')}
                    className="px-3 py-1.5 rounded-md bg-blue-600 text-white text-xs font-medium"
                  >
                    Mark In Transit
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => void triggerAction(f.fulfilment_id, 'CONFIRM_DELIVERY')}
                  className="px-3 py-1.5 rounded-md bg-emerald-600 text-white text-xs font-medium"
                >
                  Confirm Delivery
                </button>
              </div>
            )}
          </div>
        ))}
        {fulfilments.length === 0 && (
          <EmptyState title="No fulfilment records" subtitle="Confirmed orders queued for dispatch will appear here." />
        )}
      </div>
    </div>
  );
};
