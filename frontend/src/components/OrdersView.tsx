import React, { useState } from 'react';
import { CheckCircle2, ShieldAlert, XCircle } from 'lucide-react';
import { api } from '../api';
import { useLocale } from '../context/LocaleContext';
import { useToast } from '../context/ToastContext';
import { formatINR, formatLocaleDate } from '../i18n/translations';
import type { OrderRecord, OrderStatus, UserProfile } from '../types';
import { DataTable, type DataTableColumn } from './ui/DataTable';
import { DetailDrawer } from './ui/DetailDrawer';
import { PageHeader } from './ui/PageHeader';
import { StatusBadge } from './ui/StatusBadge';

interface OrdersViewProps {
  orders: OrderRecord[];
  user: UserProfile;
  loading?: boolean;
  initialStatusFilter?: 'ALL' | OrderStatus;
  selectedOrder: OrderRecord | null;
  onSelectOrder: (order: OrderRecord | null) => void;
  onRefresh: () => void;
}

const STATUS_FILTERS: Array<'ALL' | OrderStatus> = [
  'ALL',
  'PENDING_APPROVAL',
  'NEEDS_CLARIFICATION',
  'CONFIRMED',
  'PARTIALLY_FULFILLED',
  'FULFILLED',
  'CANCELLED',
  'REJECTED',
];

export const OrdersView: React.FC<OrdersViewProps> = ({
  orders,
  user,
  loading = false,
  initialStatusFilter = 'ALL',
  selectedOrder,
  onSelectOrder,
  onRefresh,
}) => {
  const { language, strings } = useLocale();
  const { notify } = useToast();
  const [statusFilter, setStatusFilter] = useState<'ALL' | OrderStatus>(initialStatusFilter);
  const [busy, setBusy] = useState(false);

  const canApprove = user.permissions.includes('orders:approve');
  const canCancel = user.permissions.includes('orders:cancel');

  const filtered = orders.filter((o) => statusFilter === 'ALL' || o.status === statusFilter);

  const handleDecision = async (orderId: string, decision: 'APPROVED' | 'REJECTED') => {
    setBusy(true);
    try {
      const res = await api.approveOrder(orderId, decision, `${decision} by ${user.full_name}`);
      onSelectOrder(res.order);
      notify('success', `Order ${res.order.order_ref} -> ${res.order.status}`);
      onRefresh();
    } catch (err) {
      notify('error', err instanceof Error ? err.message : 'Approval failed');
    } finally {
      setBusy(false);
    }
  };

  const handleCancel = async (orderId: string) => {
    setBusy(true);
    try {
      const res = await api.cancelOrder(orderId, `Cancelled by ${user.full_name}`);
      onSelectOrder(res.order);
      notify('warning', `Order ${res.order.order_ref} cancelled and reserved stock released.`);
      onRefresh();
    } catch (err) {
      notify('error', err instanceof Error ? err.message : 'Cancel failed');
    } finally {
      setBusy(false);
    }
  };

  const columns: DataTableColumn<OrderRecord>[] = [
    {
      key: 'order_ref',
      header: 'Order Ref',
      sortable: true,
      sortValue: (r) => r.order_ref,
      render: (r) => (
        <div>
          <div className="font-mono font-semibold text-slate-900">{r.order_ref}</div>
          <div className="font-mono text-[10px] text-slate-400 truncate max-w-[130px]">{r.idempotency_key}</div>
        </div>
      ),
    },
    {
      key: 'dealer',
      header: 'Retailer / Dealer',
      sortable: true,
      sortValue: (r) => r.dealer_name,
      render: (r) => (
        <div>
          <div className="font-medium text-slate-900">{r.dealer_name}</div>
          <div className="font-mono text-[11px] text-slate-500">{r.dealer_code} • {r.district}</div>
        </div>
      ),
    },
    {
      key: 'lang',
      header: 'State / Lang',
      sortable: true,
      sortValue: (r) => r.state_code,
      render: (r) => <span className="font-mono text-xs text-slate-700">{r.state_code} / {r.source_language}</span>,
    },
    {
      key: 'total',
      header: 'Total (INR)',
      align: 'right',
      sortable: true,
      sortValue: (r) => Number(r.grand_total_inr),
      render: (r) => <span className="font-mono font-semibold text-slate-900">{formatINR(r.grand_total_inr)}</span>,
    },
    {
      key: 'created',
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
  ];

  return (
    <div className="space-y-4">
      <PageHeader
        breadcrumbs={[strings.groups.operations, strings.nav.orders]}
        title={strings.nav.orders}
        subtitle="Order lifecycle management, idempotency verification, Decimal pricing breakdown, and authorized approval actions."
      />

      <div className="flex flex-wrap gap-1.5">
        {STATUS_FILTERS.map((st) => (
          <button
            key={st}
            type="button"
            onClick={() => setStatusFilter(st)}
            className={`px-3 py-1 rounded-md text-xs font-medium transition-colors ${
              statusFilter === st
                ? 'bg-[#0b1426] text-white'
                : 'bg-white border border-slate-200 text-slate-700 hover:bg-slate-50'
            }`}
          >
            {st === 'ALL' ? 'All Orders' : strings.statuses[st] || st}
          </button>
        ))}
      </div>

      <DataTable
        rows={filtered}
        columns={columns}
        rowKey={(r) => r.order_id}
        loading={loading}
        selectedRowKey={selectedOrder?.order_id || null}
        onRowClick={(r) => onSelectOrder(r)}
        searchPlaceholder="Search by Order Ref, Dealer, District, Idempotency Key..."
        searchPredicate={(r, q) =>
          r.order_ref.toLowerCase().includes(q) ||
          r.dealer_name.toLowerCase().includes(q) ||
          r.dealer_code.toLowerCase().includes(q) ||
          r.idempotency_key.toLowerCase().includes(q) ||
          r.district.toLowerCase().includes(q)
        }
      />

      <DetailDrawer
        open={Boolean(selectedOrder)}
        onClose={() => onSelectOrder(null)}
        title={selectedOrder ? `Order ${selectedOrder.order_ref}` : ''}
        subtitle={selectedOrder ? `${selectedOrder.order_id} • Idempotency: ${selectedOrder.idempotency_key}` : ''}
      >
        {selectedOrder && (
          <div className="space-y-5 text-xs">
            <div className="flex items-center justify-between p-3 rounded-lg bg-slate-50 border border-slate-200">
              <div>
                <div className="font-semibold text-sm text-slate-900">{selectedOrder.dealer_name}</div>
                <div className="text-slate-600">{selectedOrder.dealer_code} • {selectedOrder.delivery_location}</div>
                <div className="font-mono text-[11px] text-slate-500 mt-0.5">
                  Delivery Date: {selectedOrder.delivery_date} • Priority: {selectedOrder.priority}
                </div>
              </div>
              <StatusBadge status={selectedOrder.status} label={strings.statuses[selectedOrder.status]} />
            </div>

            <div className="space-y-2">
              <h3 className="font-semibold text-slate-800 uppercase tracking-wider text-[11px]">Line Items</h3>
              {selectedOrder.items.map((it) => (
                <div key={it.id} className="p-2.5 rounded-md border border-slate-200 flex justify-between gap-2">
                  <div>
                    <div className="font-medium text-slate-900">{it.product_name}</div>
                    <div className="font-mono text-[10px] text-slate-500">
                      {it.sku} • Req {it.requested_qty} • Alloc {it.allocated_qty} {it.unit} • GST {it.gst_percent}%
                    </div>
                  </div>
                  <div className="font-mono font-semibold text-right">{formatINR(it.line_total_inr)}</div>
                </div>
              ))}
            </div>

            <div className="p-3 rounded-md bg-slate-50 border border-slate-200 font-mono space-y-1">
              <div className="flex justify-between"><span>Subtotal</span><span>{formatINR(selectedOrder.subtotal_inr)}</span></div>
              <div className="flex justify-between"><span>Tier Discount</span><span>-{formatINR(selectedOrder.discount_inr)}</span></div>
              <div className="flex justify-between"><span>GST</span><span>{formatINR(selectedOrder.tax_inr)}</span></div>
              <div className="flex justify-between font-bold text-sm pt-1 border-t border-slate-200">
                <span>Grand Total</span><span>{formatINR(selectedOrder.grand_total_inr)}</span>
              </div>
            </div>

            {selectedOrder.status === 'PENDING_APPROVAL' && (
              <div className="space-y-2">
                {canApprove ? (
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleDecision(selectedOrder.order_id, 'APPROVED')}
                      className="flex-1 inline-flex items-center justify-center gap-1.5 py-2 px-3 rounded-md bg-emerald-600 hover:bg-emerald-700 text-white font-medium"
                    >
                      <CheckCircle2 className="w-4 h-4" />
                      <span>Approve & Confirm</span>
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleDecision(selectedOrder.order_id, 'REJECTED')}
                      className="inline-flex items-center justify-center gap-1.5 py-2 px-3 rounded-md bg-rose-600 hover:bg-rose-700 text-white font-medium"
                    >
                      <XCircle className="w-4 h-4" />
                      <span>Reject</span>
                    </button>
                  </div>
                ) : (
                  <div className="p-2.5 rounded-md bg-amber-50 border border-amber-200 text-amber-900 flex items-center gap-2">
                    <ShieldAlert className="w-4 h-4 shrink-0" />
                    <span>Only Distributor Manager or Administrator may approve or reject orders.</span>
                  </div>
                )}
              </div>
            )}

            {canCancel && !['FULFILLED', 'CANCELLED', 'REJECTED'].includes(selectedOrder.status) && (
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleCancel(selectedOrder.order_id)}
                className="w-full py-2 px-3 rounded-md border border-rose-300 text-rose-700 hover:bg-rose-50 font-medium"
              >
                Cancel Order & Release Reserved Stock
              </button>
            )}

            <div className="space-y-1.5">
              <h3 className="font-semibold text-slate-800 uppercase tracking-wider text-[11px]">Approval & Timeline</h3>
              {selectedOrder.approvals.map((a) => (
                <div key={a.approval_id} className="p-2 rounded bg-emerald-50/60 border border-emerald-200 text-[11px]">
                  <span className="font-semibold">{a.decision}</span> by {a.approver_name} ({a.approver_role}) • {a.decided_at}
                </div>
              ))}
              {selectedOrder.status_history.map((h, i) => (
                <div key={i} className="flex justify-between font-mono text-[11px] text-slate-600 py-1 border-b border-slate-100">
                  <span>{h.from_status || 'INIT'} → {h.to_status}</span>
                  <span>{formatLocaleDate(h.created_at, language)}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </DetailDrawer>
    </div>
  );
};
