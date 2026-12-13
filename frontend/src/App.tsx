import React, { Suspense, lazy, useCallback, useEffect, useState } from 'react';
import { api } from './api';
import { AuthProvider, useAuth } from './context/AuthContext';
import { LocaleProvider, useLocale } from './context/LocaleContext';
import { ToastProvider, useToast } from './context/ToastContext';
import type {
  AgentTelemetry,
  AuditEvent,
  CropCalendarRecord,
  Dealer,
  DescriptiveAnalytics,
  FulfilmentRecord,
  HealthInfo,
  InventoryItem,
  InventoryMovement,
  NavTab,
  OrderRecord,
  PriceHistoryRecord,
  ProductPriceRecord,
  ProductSKU,
  StateCode,
  StateConfig,
  StateCropProfile,
  UserProfile,
} from './types';
import { ErrorBoundary } from './components/ui/ErrorBoundary';
import { LoadingSkeleton } from './components/ui/StateBoxes';
import { Sidebar } from './components/Sidebar';
import { TopHeader } from './components/TopHeader';
import { LoginView } from './components/LoginView';
import { CommandCentreView } from './components/CommandCentreView';

const BusinessOverviewView = lazy(() =>
  import('./components/BusinessOverviewView').then((m) => ({ default: m.BusinessOverviewView }))
);
const OrdersView = lazy(() =>
  import('./components/OrdersView').then((m) => ({ default: m.OrdersView }))
);
const VoiceOrderWorkspace = lazy(() =>
  import('./components/VoiceOrderWorkspace').then((m) => ({ default: m.VoiceOrderWorkspace }))
);
const InventoryView = lazy(() =>
  import('./components/InventoryView').then((m) => ({ default: m.InventoryView }))
);
const CatalogueView = lazy(() =>
  import('./components/CatalogueView').then((m) => ({ default: m.CatalogueView }))
);
const PricingCreditView = lazy(() =>
  import('./components/PricingCreditView').then((m) => ({ default: m.PricingCreditView }))
);
const FulfilmentView = lazy(() =>
  import('./components/FulfilmentView').then((m) => ({ default: m.FulfilmentView }))
);
const DealersView = lazy(() =>
  import('./components/DealersView').then((m) => ({ default: m.DealersView }))
);
const AnalyticsView = lazy(() =>
  import('./components/AnalyticsView').then((m) => ({ default: m.AnalyticsView }))
);
const CropStateView = lazy(() =>
  import('./components/CropStateView').then((m) => ({ default: m.CropStateView }))
);
const AgentControlCentreView = lazy(() =>
  import('./components/AgentControlCentreView').then((m) => ({ default: m.AgentControlCentreView }))
);
const GovernanceAdminView = lazy(() =>
  import('./components/GovernanceAdminView').then((m) => ({ default: m.GovernanceAdminView }))
);

function ControlTowerShell() {
  const { user, authChecked, sessionNotice, logout } = useAuth();
  const { language, setLanguage, setActiveState, strings } = useLocale();
  const { notify } = useToast();

  const [activeTab, setActiveTab] = useState<NavTab>('command-centre');
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [businessDate, setBusinessDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [globalSearch, setGlobalSearch] = useState('');
  const [loading, setLoading] = useState(false);

  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [analytics, setAnalytics] = useState<DescriptiveAnalytics | null>(null);
  const [agentTelemetry, setAgentTelemetry] = useState<AgentTelemetry | null>(null);
  const [distributors, setDistributors] = useState<Array<{ id: string; code: string; name: string }>>([]);
  const [dealers, setDealers] = useState<Dealer[]>([]);
  const [products, setProducts] = useState<ProductSKU[]>([]);
  const [inventory, setInventory] = useState<InventoryItem[]>([]);
  const [warehouses, setWarehouses] = useState<Array<{ warehouse_code: string; name: string; state_code: StateCode; district: string }>>([]);
  const [movements, setMovements] = useState<InventoryMovement[]>([]);
  const [prices, setPrices] = useState<ProductPriceRecord[]>([]);
  const [priceHistory, setPriceHistory] = useState<PriceHistoryRecord[]>([]);
  const [orders, setOrders] = useState<OrderRecord[]>([]);
  const [selectedOrder, setSelectedOrder] = useState<OrderRecord | null>(null);
  const [fulfilments, setFulfilments] = useState<FulfilmentRecord[]>([]);
  const [states, setStates] = useState<StateConfig[]>([]);
  const [districts, setDistricts] = useState<Array<{ id: string; state_code: StateCode; name: string; district_stats_status: string }>>([]);
  const [profiles, setProfiles] = useState<StateCropProfile[]>([]);
  const [calendars, setCalendars] = useState<CropCalendarRecord[]>([]);
  const [sources, setSources] = useState<Array<{ id: string; title: string; publisher: string; publication_year: number; url_or_citation: string; scope_notes: string }>>([]);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [liveConnected, setLiveConnected] = useState(false);

  const loadOperationalData = useCallback(
    async (currentUser: UserProfile) => {
      setLoading(true);
      const perms = new Set(currentUser.permissions);
      try {
        const [h, st, dist, cr, cal, distribs] = await Promise.all([
          api.health(),
          api.states(),
          api.districts(),
          api.crops(),
          api.cropCalendars(),
          api.distributors(),
        ]);
        setHealth(h);
        setStates(st.states);
        setDistricts(dist.districts);
        setProfiles(cr.state_crop_profiles);
        setCalendars(cal.crop_calendars);
        setSources(cr.source_references);
        setDistributors(distribs.distributors);

        const tasks: Array<Promise<void>> = [];
        if (perms.has('analytics:read')) {
          tasks.push(api.analyticsDescriptive().then(setAnalytics).catch(() => {}));
          tasks.push(api.analyticsAgentTelemetry().then(setAgentTelemetry).catch(() => {}));
        }
        if (perms.has('dealers:read') || currentUser.role_code === 'RETAILER') {
          tasks.push(api.dealers().then((d) => setDealers(d.dealers)).catch(() => {}));
        }
        if (perms.has('products:read')) {
          tasks.push(api.products().then((p) => setProducts(p.products)).catch(() => {}));
        }
        if (perms.has('inventory:read')) {
          tasks.push(
            api.inventory().then((inv) => {
              setInventory(inv.inventory);
              setWarehouses(inv.warehouses);
              setMovements(inv.movements);
            }).catch(() => {})
          );
        }
        if (perms.has('pricing:read')) {
          tasks.push(
            api.pricing().then((pr) => {
              setPrices(pr.prices);
              setPriceHistory(pr.history);
            }).catch(() => {})
          );
        }
        if (perms.has('orders:read')) {
          tasks.push(api.orders().then((o) => setOrders(o.orders)).catch(() => {}));
        }
        if (perms.has('fulfilment:read')) {
          tasks.push(api.fulfilment().then((f) => setFulfilments(f.fulfilments)).catch(() => {}));
        }
        if (perms.has('audit:read')) {
          tasks.push(api.auditEvents().then((a) => setAuditEvents(a.audit_events)).catch(() => {}));
        }
        await Promise.all(tasks);
      } catch (err) {
        notify('error', err instanceof Error ? err.message : 'Failed to load operational workspace');
      } finally {
        setLoading(false);
      }
    },
    [notify]
  );

  useEffect(() => {
    if (user) {
      setLanguage(user.preferred_language || 'en-IN');
      setActiveState(user.preferred_state || 'MH');
      void loadOperationalData(user);
    }
  }, [user, loadOperationalData, setLanguage, setActiveState]);

  const handleGlobalSearch = () => {
    const q = globalSearch.trim().toLowerCase();
    if (!q) return;
    if (q.startsWith('ak-') || q.startsWith('ord-')) {
      const match = orders.find((o) => o.order_ref.toLowerCase().includes(q) || o.order_id.toLowerCase().includes(q));
      if (match) setSelectedOrder(match);
      setActiveTab('orders');
    } else if (q.startsWith('dlr-')) {
      setActiveTab('dealers');
    } else if (q.startsWith('fert-') || q.startsWith('seed-') || q.startsWith('crop-')) {
      setActiveTab('catalogue');
    } else {
      setActiveTab('orders');
    }
  };

  if (!authChecked) {
    return (
      <div className="min-h-screen bg-[#0b1426] flex items-center justify-center text-slate-300 text-sm">
        Initializing AutoKirshak-AI Control Tower...
      </div>
    );
  }

  if (!user) {
    return (
      <LoginView
        language={language}
        onLanguageChange={setLanguage}
        sessionNotice={sessionNotice}
        onAuthenticated={(loggedUser) => {
          setLanguage(loggedUser.preferred_language || 'en-IN');
          setActiveState(loggedUser.preferred_state || 'MH');
          setActiveTab('command-centre');
        }}
      />
    );
  }

  const refreshAll = () => {
    void loadOperationalData(user);
  };

  const inspectOrder = (ord: OrderRecord) => {
    setSelectedOrder(ord);
    setActiveTab('orders');
  };

  return (
    <div className="min-h-screen flex bg-[#f4f7fb] text-slate-900">
      <Sidebar
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        user={user}
        strings={strings}
        liveConnected={liveConnected}
        geminiConfigured={Boolean(health?.gemini.api_key_configured)}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
        onLogout={() => {
          setLiveConnected(false);
          logout();
        }}
      />

      <div className="flex-1 flex flex-col min-w-0">
        <TopHeader
          activeTab={activeTab}
          user={user}
          businessDate={businessDate}
          onBusinessDateChange={setBusinessDate}
          globalSearch={globalSearch}
          onGlobalSearchChange={setGlobalSearch}
          onGlobalSearchSubmit={handleGlobalSearch}
          exceptions={analytics?.exceptions || []}
          onSelectException={setActiveTab}
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
          onLogout={() => {
            setLiveConnected(false);
            logout();
          }}
        />

        <main className="flex-1 p-4 lg:p-6 max-w-[1440px] w-full mx-auto">
          <ErrorBoundary>
            <Suspense fallback={<LoadingSkeleton rows={6} />}>
              {activeTab === 'command-centre' && (
                <CommandCentreView
                  analytics={analytics}
                  orders={orders}
                  states={states}
                  districts={districts}
                  warehouses={warehouses}
                  distributors={distributors}
                  user={user}
                  loading={loading}
                  onNavigate={setActiveTab}
                  onSelectOrder={inspectOrder}
                  onAnalyticsFiltered={setAnalytics}
                />
              )}
              {activeTab === 'business-overview' && (
                <BusinessOverviewView
                  analytics={analytics}
                  orders={orders}
                  onNavigate={setActiveTab}
                />
              )}
              {activeTab === 'orders' && (
                <OrdersView
                  orders={orders}
                  user={user}
                  loading={loading}
                  selectedOrder={selectedOrder}
                  onSelectOrder={setSelectedOrder}
                  onRefresh={refreshAll}
                />
              )}
              {activeTab === 'voice' && (
                <VoiceOrderWorkspace
                  user={user}
                  geminiConfigured={Boolean(health?.gemini.api_key_configured)}
                  liveModel={health?.gemini.live_model || ''}
                  voiceName={health?.gemini.voice_name || 'Aoede'}
                  liveConnected={liveConnected}
                  onLiveConnectedChange={setLiveConnected}
                  onOrderMutated={refreshAll}
                />
              )}
              {activeTab === 'inventory' && (
                <InventoryView
                  inventory={inventory}
                  products={products}
                  warehouses={warehouses}
                  movements={movements}
                  user={user}
                  loading={loading}
                  onRefresh={refreshAll}
                />
              )}
              {activeTab === 'catalogue' && <CatalogueView products={products} />}
              {activeTab === 'pricing-credit' && (
                <PricingCreditView
                  prices={prices}
                  history={priceHistory}
                  dealers={dealers}
                  user={user}
                  loading={loading}
                  onRefresh={refreshAll}
                />
              )}
              {activeTab === 'fulfilment' && (
                <FulfilmentView fulfilments={fulfilments} user={user} onRefresh={refreshAll} />
              )}
              {activeTab === 'dealers' && (
                <DealersView
                  dealers={dealers}
                  orders={orders}
                  user={user}
                  loading={loading}
                  onRefresh={refreshAll}
                />
              )}
              {activeTab === 'analytics' && <AnalyticsView analytics={analytics} />}
              {activeTab === 'regional-insights' && (
                <CropStateView
                  states={states}
                  districts={districts}
                  profiles={profiles}
                  calendars={calendars}
                  sources={sources}
                  activeState={user.preferred_state || 'MH'}
                />
              )}
              {(activeTab === 'agent-control' ||
                activeTab === 'agent-traces' ||
                activeTab === 'voice-analytics') && (
                <AgentControlCentreView
                  telemetry={agentTelemetry}
                  health={health}
                  focusMode={activeTab}
                  loading={loading}
                />
              )}
              {(activeTab === 'approvals' ||
                activeTab === 'audit' ||
                activeTab === 'users-roles' ||
                activeTab === 'integrations' ||
                activeTab === 'system-health' ||
                activeTab === 'settings') && (
                <GovernanceAdminView
                  mode={activeTab}
                  user={user}
                  orders={orders}
                  auditEvents={auditEvents}
                  health={health}
                  onRefresh={refreshAll}
                  onSelectOrder={inspectOrder}
                />
              )}
            </Suspense>
          </ErrorBoundary>
        </main>
      </div>
    </div>
  );
}

export function App() {
  return (
    <ToastProvider>
      <LocaleProvider>
        <AuthProvider>
          <ControlTowerShell />
        </AuthProvider>
      </LocaleProvider>
    </ToastProvider>
  );
}

export default App;
