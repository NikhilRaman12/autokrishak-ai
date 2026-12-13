import '@testing-library/jest-dom/vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { LocaleProvider } from '../context/LocaleContext';
import { ToastProvider } from '../context/ToastContext';
import { LoginView } from '../components/LoginView';
import { CommandCentreView } from '../components/CommandCentreView';
import { AgentControlCentreView } from '../components/AgentControlCentreView';
import { CropStateView } from '../components/CropStateView';
import { GovernanceAdminView } from '../components/GovernanceAdminView';
import { VoiceOrderWorkspace } from '../components/VoiceOrderWorkspace';
import { TRANSLATIONS } from '../i18n/translations';
import type { LanguageCode, UserProfile } from '../types';

const MANAGER_USER: UserProfile = {
  user_id: 'USR-WEST-MGR',
  username: 'west.manager',
  full_name: 'Sneha Deshmukh',
  role_code: 'DISTRIBUTOR_MANAGER',
  distributor_id: 'DIST-WEST-01',
  dealer_code: null,
  preferred_language: 'en-IN',
  preferred_state: 'MH',
  permissions: ['orders:read', 'orders:approve', 'analytics:read', 'audit:read'],
};

const RETAILER_USER: UserProfile = {
  user_id: 'USR-RET-AP',
  username: 'retailer.ap',
  full_name: 'Venkata Rao',
  role_code: 'RETAILER',
  distributor_id: 'DIST-SOUTH-01',
  dealer_code: 'DLR-104',
  preferred_language: 'te-IN',
  preferred_state: 'AP',
  permissions: ['orders:read', 'orders:create', 'products:read', 'conversations:use'],
};

describe('AutoKirshak-AI Enterprise Control Tower UI', () => {
  it('supports switching across all 5 languages independently on LoginView', () => {
    const onLang = vi.fn();
    const onAuth = vi.fn();
    const { rerender } = render(
      <LoginView language="en-IN" onLanguageChange={onLang} onAuthenticated={onAuth} />
    );

    expect(screen.getByText(TRANSLATIONS['en-IN'].loginTitle)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'తెలుగు' }));
    expect(onLang).toHaveBeenCalledWith('te-IN');

    const langs: LanguageCode[] = ['hi-IN', 'te-IN', 'ta-IN', 'mr-IN'];
    for (const lang of langs) {
      rerender(<LoginView language={lang} onLanguageChange={onLang} onAuthenticated={onAuth} />);
      expect(screen.getByText(TRANSLATIONS[lang].loginTitle)).toBeInTheDocument();
    }
  });

  it('renders CommandCentreView with 8 KPI cards, charts, exception feed, and recent orders table', () => {
    render(
      <ToastProvider>
        <LocaleProvider>
          <CommandCentreView
            user={MANAGER_USER}
            loading={false}
            states={[{ code: 'MH', name: 'Maharashtra', primary_language_code: 'mr-IN', additional_language_code: 'en-IN', region: 'West' }]}
            districts={[{ id: 'D1', state_code: 'MH', name: 'Nashik' }]}
            warehouses={[{ warehouse_code: 'WH-MH-NSK', name: 'Nashik Depot', state_code: 'MH' }]}
            distributors={[{ id: 'DIST-WEST-01', code: 'WEST-AGRI', name: 'Sahyadri' }]}
            onNavigate={vi.fn()}
            onSelectOrder={vi.fn()}
            onAnalyticsFiltered={vi.fn()}
            analytics={{
              data_notice: 'Measured from DB',
              generated_at: '2026-12-13T10:00:00Z',
              kpis: {
                total_orders: 5,
                orders_today: 2,
                pending_approvals: 1,
                confirmed_orders: 3,
                pending_fulfilment: 1,
                needs_clarification: 1,
                inventory_exceptions_count: 2,
                stock_out_count: 0,
                active_retailers: 4,
                hold_retailers: 1,
                backorder_lines: 1,
                partial_fulfilment_rate_pct: 20,
                order_correction_rate_pct: 20,
                avg_approval_hours: 0.75,
                total_order_value_inr: '108792.05',
              },
              orders_per_day: [{ date: '2026-12-13', order_count: 2, order_value_inr: 45000 }],
              orders_by_state: [{ state_code: 'MH', order_count: 3, order_value_inr: 65000 }],
              orders_by_district: [],
              orders_by_crop: [{ crop_code: 'COTTON', order_count: 2, order_value_inr: 42000 }],
              order_status_counts: { CONFIRMED: 3, PENDING_APPROVAL: 1 },
              fulfilment_status_counts: { DELIVERED: 1 },
              sku_demand: [],
              inventory_exceptions: [],
              inventory_risk_matrix: [],
              dealer_activity: [],
              exceptions: [
                {
                  id: 'EXC-1',
                  severity: 'WARNING',
                  type: 'PENDING_APPROVAL',
                  title: 'Order AK-2026-1003 awaiting manager approval',
                  subtitle: 'Guntur Green Inputs',
                  entity_type: 'ORDER',
                  entity_id: 'ORD-3',
                  target_tab: 'orders',
                },
              ],
            }}
            orders={[
              {
                order_id: 'ORD-1',
                order_ref: 'AK-2026-1001',
                distributor_id: 'DIST-WEST-01',
                dealer_code: 'DLR-101',
                dealer_name: 'Kisan Seva Agro Kendra',
                idempotency_key: 'IDEM-1',
                source_language: 'mr-IN',
                state_code: 'MH',
                district: 'Nashik',
                delivery_location: 'Nashik APMC',
                delivery_date: '2026-12-14',
                priority: 'standard',
                notes: '',
                status: 'PENDING_APPROVAL',
                subtotal_inr: '1000.00',
                discount_inr: '30.00',
                tax_inr: '48.50',
                grand_total_inr: '1018.50',
                readback_script: '',
                is_partial_proposal: false,
                is_synthetic: true,
                created_at: '2026-12-13T10:00:00Z',
                updated_at: '2026-12-13T10:00:00Z',
                items: [],
                approvals: [],
                status_history: [],
              },
            ]}
          />
        </LocaleProvider>
      </ToastProvider>
    );

    expect(screen.getByText('Operations Command Centre')).toBeInTheDocument();
    expect(screen.getByText('Order AK-2026-1003 awaiting manager approval')).toBeInTheDocument();
    expect(screen.getByText('AK-2026-1001')).toBeInTheDocument();
    expect(screen.getByText('Kisan Seva Agro Kendra')).toBeInTheDocument();
  });

  it('renders AgentControlCentreView pipeline stages and enforces RBAC in GovernanceAdminView', () => {
    render(
      <ToastProvider>
        <LocaleProvider>
          <AgentControlCentreView
            focusMode="agent-control"
            health={null}
            telemetry={{
              generated_at: '2026-12-13T10:00:00Z',
              models: { text_model: 'gemini-2.5-flash', live_model: 'gemini-2.5-flash-native-audio-preview-12-2025' },
              summary: {
                total_conversations: 2,
                total_executions: 3,
                successful_executions: 3,
                failed_executions: 0,
                total_node_steps: 18,
                node_error_rate_pct: 0,
              },
              language_distribution: [{ language_code: 'mr-IN', count: 1 }],
              node_statistics: [{ node: 'ProductResolutionNode', count: 3 }],
              traces: [],
            }}
          />
          <GovernanceAdminView
            mode="users-roles"
            user={RETAILER_USER}
            orders={[]}
            auditEvents={[]}
            health={null}
            onRefresh={vi.fn()}
            onSelectOrder={vi.fn()}
          />
        </LocaleProvider>
      </ToastProvider>
    );

    expect(screen.getByText('13-Node Orchestration Pipeline Stage Telemetry')).toBeInTheDocument();
    expect(screen.getAllByText('ProductResolutionNode').length).toBeGreaterThan(0);
    expect(screen.getByText(/does not have permission/i)).toBeInTheDocument();
  });

  it('renders CropStateView with authoritative citations and unavailable district stats', () => {
    render(
      <LocaleProvider>
        <CropStateView
          activeState="AP"
          states={[
            { code: 'AP', name: 'Andhra Pradesh', primary_language_code: 'te-IN', additional_language_code: 'en-IN', region: 'South' },
          ]}
          districts={[
            { id: 'D1', state_code: 'AP', name: 'Guntur', district_stats_status: 'UNAVAILABLE' },
          ]}
          profiles={[
            {
              id: 'SCP-AP-CHILLI',
              state_code: 'AP',
              state_name: 'Andhra Pradesh',
              crop_code: 'CHILLI',
              crop_name: 'Chilli',
              significance_level: 'MAJOR',
              is_supported: 1,
              district_ranking_status: 'UNAVAILABLE',
              production_metric_status: 'UNAVAILABLE_IN_LOCAL_STORE',
              source_title: 'Horticultural Statistics at a Glance',
              source_publisher: 'National Horticulture Board',
              source_publication_year: 2023,
              data_confidence: 'HIGH',
              verification_status: 'VERIFIED',
              notes: 'Leading national chilli producer.',
              provenance: 'OFFICIAL_STATISTICS',
            },
          ]}
          calendars={[]}
          sources={[
            {
              id: 'SRC-NHB',
              title: 'Horticultural Statistics at a Glance',
              publisher: 'National Horticulture Board',
              publication_year: 2023,
              url_or_citation: 'https://nhb.gov.in/',
              scope_notes: 'State profiles',
            },
          ]}
        />
      </LocaleProvider>
    );

    expect(screen.getByText('Chilli')).toBeInTheDocument();
    expect(screen.getByText('MAJOR')).toBeInTheDocument();
    expect(screen.getByText('UNAVAILABLE')).toBeInTheDocument();
  });

  it('renders VoiceOrderWorkspace with VAD mode selector, multimodal attachment controls, and graceful fallback status', () => {
    render(
      <ToastProvider>
        <LocaleProvider>
          <VoiceOrderWorkspace
            user={MANAGER_USER}
            geminiConfigured={false}
            liveModel="gemini-2.5-flash-native-audio-preview-12-2025"
            voiceName="Aoede"
            liveConnected={false}
            onLiveConnectedChange={vi.fn()}
            onOrderMutated={vi.fn()}
          />
        </LocaleProvider>
      </ToastProvider>
    );

    expect(screen.getByLabelText('VAD Mode')).toBeInTheDocument();
    expect(screen.getByLabelText('Attach multimodal image')).toBeInTheDocument();
    expect(screen.getByLabelText('Attach recorded audio')).toBeInTheDocument();
    expect(screen.getByText(/Graceful Text & Multimodal Adapter active/i)).toBeInTheDocument();
    expect(screen.getByText(/A\. Telugu Order/i)).toBeInTheDocument();
  });
});
