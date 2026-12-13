import React, { useState } from 'react';
import { AlertTriangle, ArrowDownUp, Package, PackageX, Warehouse } from 'lucide-react';
import { api } from '../api';
import { useLocale } from '../context/LocaleContext';
import { useToast } from '../context/ToastContext';
import { formatLocaleDate } from '../i18n/translations';
import type { InventoryItem, InventoryMovement, ProductSKU, UserProfile } from '../types';
import { DataTable, type DataTableColumn } from './ui/DataTable';
import { DetailDrawer } from './ui/DetailDrawer';
import { KpiCard } from './ui/KpiCard';
import { PageHeader } from './ui/PageHeader';
import { StatusBadge } from './ui/StatusBadge';

interface InventoryViewProps {
  inventory: InventoryItem[];
  products: ProductSKU[];
  warehouses: Array<{ warehouse_code: string; name: string; state_code: string; district: string }>;
  movements: InventoryMovement[];
  user: UserProfile;
  loading?: boolean;
  onRefresh: () => void;
}

export const InventoryView: React.FC<InventoryViewProps> = ({
  inventory,
  products,
  warehouses,
  movements,
  user,
  loading = false,
  onRefresh,
}) => {
  const { language, strings } = useLocale();
  const { notify } = useToast();
  const [whFilter, setWhFilter] = useState('ALL');
  const [selectedItem, setSelectedItem] = useState<InventoryItem | null>(null);

  const [sku, setSku] = useState(inventory[0]?.sku || 'FERT-UREA-45');
  const [wh, setWh] = useState(warehouses[0]?.warehouse_code || 'WH-MH-NSK');
  const [movType, setMovType] = useState<'GOODS_RECEIVED' | 'ADJUSTMENT' | 'DAMAGED'>('GOODS_RECEIVED');
  const [qty, setQty] = useState(50);
  const [batchNo, setBatchNo] = useState('B-UR-2601');
  const [notes, setNotes] = useState('Depot replenishment');

  const canWrite = user.permissions.includes('inventory:write');

  const cropLookup = new Map(
    products.map((p) => [p.sku, p.crops.map((c) => c.crop_name).join(', ') || 'General'])
  );

  const filtered = inventory.filter((i) => whFilter === 'ALL' || i.warehouse_code === whFilter);
  const totalAvail = filtered.reduce((s, i) => s + i.available_qty, 0);
  const totalRes = filtered.reduce((s, i) => s + i.reserved_qty, 0);
  const lowStockCount = filtered.filter((i) => i.low_stock && i.available_qty > 0).length;
  const outOfStockCount = filtered.filter((i) => i.available_qty <= 0).length;

  const submitMovement = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.recordInventoryMovement({ sku, warehouse_code: wh, movement_type: movType, quantity: qty, batch_no: batchNo, notes });
      notify('success', `Recorded ${movType} (${qty}) for ${sku}.`);
      onRefresh();
    } catch (err) {
      notify('error', err instanceof Error ? err.message : 'Inventory update failed');
    }
  };

  const columns: DataTableColumn<InventoryItem>[] = [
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
      render: (r) => (
        <div>
          <div className="font-medium text-slate-900">{r.product_name}</div>
          <div className="font-mono text-[10px] text-slate-500">Batch: {r.batch_no}</div>
        </div>
      ),
    },
    {
      key: 'category',
      header: 'Category',
      sortable: true,
      sortValue: (r) => r.category,
      render: (r) => <span className="text-xs text-slate-700">{r.category}</span>,
    },
    {
      key: 'crop',
      header: 'Crops',
      render: (r) => <span className="text-xs text-slate-600">{cropLookup.get(r.sku) || 'General'}</span>,
    },
    {
      key: 'warehouse',
      header: 'Warehouse',
      sortable: true,
      sortValue: (r) => r.warehouse_code,
      render: (r) => (
        <div>
          <div className="text-xs text-slate-800">{r.warehouse_name}</div>
          <div className="font-mono text-[10px] text-slate-500">{r.warehouse_code}</div>
        </div>
      ),
    },
    {
      key: 'available',
      header: 'Available',
      align: 'right',
      sortable: true,
      sortValue: (r) => r.available_qty,
      render: (r) => <span className="font-mono font-semibold text-slate-900">{r.available_qty} {r.unit}</span>,
    },
    {
      key: 'reserved',
      header: 'Reserved',
      align: 'right',
      sortable: true,
      sortValue: (r) => r.reserved_qty,
      render: (r) => <span className="font-mono text-blue-700">{r.reserved_qty}</span>,
    },
    {
      key: 'threshold',
      header: 'Threshold',
      align: 'right',
      render: (r) => <span className="font-mono text-slate-500">{r.reorder_threshold}</span>,
    },
    {
      key: 'status',
      header: 'Stock Status',
      render: (r) => (
        <StatusBadge
          status={r.available_qty <= 0 ? 'OUT_OF_STOCK' : r.low_stock ? 'LOW_STOCK' : 'HEALTHY'}
        />
      ),
    },
    {
      key: 'updated',
      header: 'Last Updated',
      defaultHidden: true,
      render: (r) => <span className="text-xs text-slate-500">{formatLocaleDate(r.updated_at, language)}</span>,
    },
  ];

  return (
    <div className="space-y-4">
      <PageHeader
        breadcrumbs={[strings.groups.operations, strings.nav.inventory]}
        title={strings.nav.inventory}
        subtitle="Warehouse stock ledger, reorder threshold alerts, transactional reservations, and movement history."
        actions={
          <select
            value={whFilter}
            onChange={(e) => setWhFilter(e.target.value)}
            aria-label="Filter by warehouse"
            className="px-2.5 py-1.5 text-xs border border-slate-300 rounded-md bg-white font-medium"
          >
            <option value="ALL">All Warehouses</option>
            {warehouses.map((w) => (
              <option key={w.warehouse_code} value={w.warehouse_code}>
                {w.name} ({w.warehouse_code})
              </option>
            ))}
          </select>
        }
      />

      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        <KpiCard label="Total SKU Batches" value={filtered.length} icon={<Package className="w-4 h-4" />} />
        <KpiCard label="Available Units" value={totalAvail} icon={<Warehouse className="w-4 h-4" />} tone="info" />
        <KpiCard label="Reserved Units" value={totalRes} sublabel="Committed orders" />
        <KpiCard label="Low-Stock Items" value={lowStockCount} tone={lowStockCount > 0 ? 'warning' : 'success'} icon={<AlertTriangle className="w-4 h-4" />} />
        <KpiCard label="Out-of-Stock Items" value={outOfStockCount} tone={outOfStockCount > 0 ? 'critical' : 'success'} icon={<PackageX className="w-4 h-4" />} />
      </div>

      {canWrite && (
        <form onSubmit={(e) => void submitMovement(e)} className="bg-white rounded-lg border border-slate-200 p-4 space-y-2.5 text-xs">
          <div className="flex items-center gap-2 font-semibold text-slate-800">
            <ArrowDownUp className="w-4 h-4 text-cyan-600" />
            <span>Post Stock Movement (Goods Receipt / Adjustment / Damaged)</span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2">
            <select value={sku} onChange={(e) => setSku(e.target.value)} className="px-2.5 py-1.5 border border-slate-300 rounded-md bg-white font-mono">
              {Array.from(new Set(inventory.map((i) => i.sku))).map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
            <select value={wh} onChange={(e) => setWh(e.target.value)} className="px-2.5 py-1.5 border border-slate-300 rounded-md bg-white font-mono">
              {warehouses.map((w) => (
                <option key={w.warehouse_code} value={w.warehouse_code}>{w.warehouse_code} ({w.state_code})</option>
              ))}
            </select>
            <select value={movType} onChange={(e) => setMovType(e.target.value as 'GOODS_RECEIVED' | 'ADJUSTMENT' | 'DAMAGED')} className="px-2.5 py-1.5 border border-slate-300 rounded-md bg-white">
              <option value="GOODS_RECEIVED">GOODS_RECEIVED</option>
              <option value="ADJUSTMENT">ADJUSTMENT</option>
              <option value="DAMAGED">DAMAGED</option>
            </select>
            <input type="number" min={1} value={qty} onChange={(e) => setQty(Number(e.target.value))} className="px-2.5 py-1.5 border border-slate-300 rounded-md font-mono" />
            <input type="text" value={batchNo} onChange={(e) => setBatchNo(e.target.value)} placeholder="Batch No" className="px-2.5 py-1.5 border border-slate-300 rounded-md font-mono" />
            <button type="submit" className="px-3 py-1.5 rounded-md bg-[#0b1426] text-white font-medium hover:bg-slate-800">
              Post Movement
            </button>
          </div>
          <input type="text" value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Movement audit notes" className="w-full px-2.5 py-1.5 border border-slate-300 rounded-md" />
        </form>
      )}

      <DataTable
        rows={filtered}
        columns={columns}
        rowKey={(r) => String(r.id)}
        loading={loading}
        onRowClick={(r) => setSelectedItem(r)}
        selectedRowKey={selectedItem ? String(selectedItem.id) : null}
        searchPlaceholder="Search SKU, product, warehouse..."
        searchPredicate={(r, q) =>
          r.sku.toLowerCase().includes(q) ||
          r.product_name.toLowerCase().includes(q) ||
          r.warehouse_code.toLowerCase().includes(q)
        }
      />

      <DetailDrawer
        open={Boolean(selectedItem)}
        onClose={() => setSelectedItem(null)}
        title={selectedItem ? `${selectedItem.product_name}` : ''}
        subtitle={selectedItem ? `${selectedItem.sku} • ${selectedItem.warehouse_code} • Batch ${selectedItem.batch_no}` : ''}
      >
        {selectedItem && (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-3 gap-2.5">
              <div className="p-3 rounded bg-slate-50 border border-slate-200 font-mono">
                <div className="text-[10px] text-slate-500">Available</div>
                <div className="text-lg font-bold">{selectedItem.available_qty} {selectedItem.unit}</div>
              </div>
              <div className="p-3 rounded bg-slate-50 border border-slate-200 font-mono">
                <div className="text-[10px] text-slate-500">Reserved</div>
                <div className="text-lg font-bold text-blue-700">{selectedItem.reserved_qty}</div>
              </div>
              <div className="p-3 rounded bg-slate-50 border border-slate-200 font-mono">
                <div className="text-[10px] text-slate-500">Reorder Min</div>
                <div className="text-lg font-bold">{selectedItem.reorder_threshold}</div>
              </div>
            </div>

            {selectedItem.low_stock && (
              <div className="p-3 rounded-md bg-amber-50 border border-amber-200 text-amber-900">
                Configured Reorder Recommendation: Available stock ({selectedItem.available_qty}) is at or below reorder threshold ({selectedItem.reorder_threshold}). Replenishment recommended.
              </div>
            )}

            <div className="space-y-2">
              <h3 className="font-semibold text-slate-800 uppercase tracking-wider text-[11px]">Movement History</h3>
              {movements
                .filter((m) => m.sku === selectedItem.sku && m.warehouse_code === selectedItem.warehouse_code)
                .map((m) => (
                  <div key={m.movement_id} className="p-2 rounded border border-slate-200 flex justify-between gap-2">
                    <div>
                      <div className="font-mono font-semibold">{m.movement_type}</div>
                      <div className="text-[11px] text-slate-600">{m.notes}</div>
                    </div>
                    <div className="text-right font-mono">
                      <div className="font-semibold">{m.quantity_delta > 0 ? `+${m.quantity_delta}` : m.quantity_delta}</div>
                      <div className="text-[10px] text-slate-500">{formatLocaleDate(m.created_at, language)}</div>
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
