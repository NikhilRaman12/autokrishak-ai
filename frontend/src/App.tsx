import React, { useCallback, useEffect, useState } from 'react';
import { api } from './api';
import type {
  AuditLog,
  Dealer,
  HealthInfo,
  InventoryItem,
  NavTab,
  OrderRecord,
  ProductSKU,
} from './types';
import { Sidebar } from './components/Sidebar';
import { DashboardView } from './components/DashboardView';
import { VoiceAssistantView } from './components/VoiceAssistantView';
import { DealersView } from './components/DealersView';
import { CatalogueView } from './components/CatalogueView';
import { InventoryView } from './components/InventoryView';
import { OrdersView } from './components/OrdersView';
import { AuditView } from './components/AuditView';
import { RoiView } from './components/RoiView';
import { SettingsModal } from './components/SettingsModal';

export function App() {
  const [activeTab, setActiveTab] = useState<NavTab>('dashboard');
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [dashboardData, setDashboardData] = useState<Awaited<ReturnType<typeof api.dashboard>> | null>(null);
  const [dealers, setDealers] = useState<Dealer[]>([]);
  const [products, setProducts] = useState<ProductSKU[]>([]);
  const [inventory, setInventory] = useState<InventoryItem[]>([]);
  const [orders, setOrders] = useState<OrderRecord[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([]);

  const [liveConnected, setLiveConnected] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [apiKey, setApiKey] = useState('');
  const [modelId, setModelId] = useState('gemini-2.5-flash-native-audio-preview-12-2025');
  const [voiceName, setVoiceName] = useState('Aoede');

  const refreshAll = useCallback(async () => {
    try {
      const [h, dash, dlr, prod, inv, ord, aud] = await Promise.all([
        api.health(),
        api.dashboard(),
        api.dealers(),
        api.products(),
        api.inventory(),
        api.orders(),
        api.auditLogs(),
      ]);
      setHealth(h);
      setModelId((prev) => prev || h.live_model);
      setVoiceName((prev) => prev || h.voice_name);
      setDashboardData(dash);
      setDealers(dlr.dealers);
      setProducts(prod.products);
      setInventory(inv.inventory);
      setOrders(ord.orders);
      setAuditLogs(aud.audit_logs);
    } catch (err) {
      console.error('Failed to load operational data:', err);
    }
  }, []);

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  return (
    <div className="min-h-screen flex bg-[#f6f6f2] text-slate-900">
      <Sidebar
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        liveConnected={liveConnected}
        apiKeyConfigured={Boolean(health?.api_key_configured || apiKey)}
        onOpenSettings={() => setSettingsOpen(true)}
      />

      <div className="flex-1 flex flex-col min-w-0">
        <header className="bg-white border-b border-stone-200 px-6 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="text-xs text-slate-600 flex items-center gap-2">
            <span className="px-2 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200 font-medium">
              SYNTHETIC DEMO DATA
            </span>
            <span>All dealers, SKUs, stock, and sample orders are synthetic demonstration records.</span>
          </div>
          <div className="text-xs font-mono text-slate-500">
            Model: {modelId}
          </div>
        </header>

        <main className="flex-1 p-6 max-w-7xl w-full mx-auto">
          {activeTab === 'dashboard' && (
            <DashboardView
              kpis={dashboardData?.kpis ?? null}
              lowStock={dashboardData?.low_stock_items ?? []}
              recentOrders={dashboardData?.recent_orders ?? []}
              recentAudits={dashboardData?.recent_audits ?? []}
              onNavigate={setActiveTab}
            />
          )}
          {activeTab === 'voice' && (
            <VoiceAssistantView
              apiKey={apiKey}
              modelId={modelId}
              voiceName={voiceName}
              apiKeyConfigured={Boolean(health?.api_key_configured)}
              liveConnected={liveConnected}
              onLiveConnectedChange={setLiveConnected}
              onOrderCompleted={() => void refreshAll()}
            />
          )}
          {activeTab === 'dealers' && <DealersView dealers={dealers} />}
          {activeTab === 'catalogue' && <CatalogueView products={products} />}
          {activeTab === 'inventory' && <InventoryView inventory={inventory} />}
          {activeTab === 'orders' && <OrdersView orders={orders} />}
          {activeTab === 'audit' && <AuditView logs={auditLogs} />}
          {activeTab === 'roi' && <RoiView />}
        </main>
      </div>

      <SettingsModal
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        apiKey={apiKey}
        modelId={modelId}
        voiceName={voiceName}
        onSave={(cfg) => {
          setApiKey(cfg.apiKey);
          setModelId(cfg.modelId);
          setVoiceName(cfg.voiceName);
        }}
      />
    </div>
  );
}

export default App;
