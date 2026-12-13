import type {
  AgentTelemetry,
  AnalyticsFilters,
  AuditEvent,
  CropCalendarRecord,
  Dealer,
  DescriptiveAnalytics,
  FulfilmentRecord,
  HealthInfo,
  InventoryItem,
  InventoryMovement,
  LanguageCode,
  LanguageConfig,
  ManagedUser,
  OrderRecord,
  PriceHistoryRecord,
  ProductPriceRecord,
  ProductSKU,
  StateCode,
  StateConfig,
  StateCropProfile,
  UserProfile,
} from './types';

const ACCESS_KEY = 'ak_access_token';
const REFRESH_KEY = 'ak_refresh_token';

export function getStoredAccessToken(): string | null {
  return sessionStorage.getItem(ACCESS_KEY) || localStorage.getItem(ACCESS_KEY);
}

export function setStoredTokens(access: string, refresh: string): void {
  sessionStorage.setItem(ACCESS_KEY, access);
  sessionStorage.setItem(REFRESH_KEY, refresh);
  localStorage.removeItem(ACCESS_KEY);
  localStorage.removeItem(REFRESH_KEY);
}

export function clearStoredTokens(): void {
  sessionStorage.removeItem(ACCESS_KEY);
  sessionStorage.removeItem(REFRESH_KEY);
  localStorage.removeItem(ACCESS_KEY);
  localStorage.removeItem(REFRESH_KEY);
}

let onSessionExpiredHandler: (() => void) | null = null;
export function registerSessionExpiredHandler(fn: () => void): void {
  onSessionExpiredHandler = fn;
}

interface Envelope<T> {
  ok: boolean;
  data: T;
  meta?: Record<string, unknown>;
  error?: { code: string; message: string };
}

async function fetchApi<T>(url: string, init?: RequestInit, retry = true): Promise<T> {
  const token = getStoredAccessToken();
  const refresh = sessionStorage.getItem(REFRESH_KEY) || localStorage.getItem(REFRESH_KEY);
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...((init?.headers as Record<string, string>) || {}),
  };

  const res = await fetch(url, { ...init, headers });
  if (res.status === 401 && retry && refresh) {
    const rRes = await fetch('/api/v1/auth/refresh', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refresh }),
    });
    if (rRes.ok) {
      const rJson = (await rRes.json()) as Envelope<{ access_token: string }>;
      sessionStorage.setItem(ACCESS_KEY, rJson.data.access_token);
      return fetchApi<T>(url, init, false);
    }
    clearStoredTokens();
    onSessionExpiredHandler?.();
  } else if (res.status === 401 && !retry) {
    clearStoredTokens();
    onSessionExpiredHandler?.();
  }

  const text = await res.text();
  let parsed: Envelope<T> | null = null;
  try {
    parsed = JSON.parse(text) as Envelope<T>;
  } catch {
    // non-JSON fallback
  }
  if (!res.ok) {
    const msg = parsed?.error?.message || text || `HTTP ${res.status}`;
    throw new Error(msg);
  }
  if (!parsed || !parsed.ok) {
    throw new Error(parsed?.error?.message || 'Unexpected API response');
  }
  return parsed.data;
}

export const api = {
  health: () => fetchApi<HealthInfo>('/api/v1/health'),
  login: (username: string, password: string) =>
    fetchApi<{ access_token: string; refresh_token: string; user: UserProfile }>('/api/v1/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    }),
  logout: () => {
    const refresh_token = sessionStorage.getItem(REFRESH_KEY) || localStorage.getItem(REFRESH_KEY) || '';
    return fetchApi<{ logged_out: boolean }>('/api/v1/auth/logout', {
      method: 'POST',
      body: JSON.stringify({ refresh_token }),
    });
  },
  me: () =>
    fetchApi<{
      user: UserProfile;
      roles_catalog: Record<string, { name: string; description: string; permissions: string[] }>;
    }>('/api/v1/auth/me'),
  users: () =>
    fetchApi<{
      users: ManagedUser[];
      roles: Record<string, { name: string; description: string; permissions: string[] }>;
    }>('/api/v1/users'),
  createUser: (payload: Record<string, unknown>) =>
    fetchApi<{ user_id: string; username: string; role_code: string; distributor_id: string }>('/api/v1/users', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updatePreferences: (prefs: { preferred_language?: LanguageCode; preferred_state?: StateCode }) =>
    fetchApi<{ updated: boolean }>('/api/v1/users/me/preferences', {
      method: 'PATCH',
      body: JSON.stringify(prefs),
    }),
  distributors: () =>
    fetchApi<{ distributors: Array<{ id: string; code: string; name: string; primary_state_code: StateCode }> }>(
      '/api/v1/distributors'
    ),
  languages: () => fetchApi<{ languages: LanguageConfig[] }>('/api/v1/languages'),
  states: () => fetchApi<{ states: StateConfig[] }>('/api/v1/states'),
  districts: (state_code?: StateCode) =>
    fetchApi<{ districts: Array<{ id: string; state_code: StateCode; name: string; district_stats_status: string }> }>(
      `/api/v1/districts${state_code ? `?state_code=${state_code}` : ''}`
    ),
  crops: (state_code?: StateCode) =>
    fetchApi<{
      crops: Array<{ code: string; name: string; botanical_name: string; crop_group: string }>;
      state_crop_profiles: StateCropProfile[];
      source_references: Array<{
        id: string;
        title: string;
        publisher: string;
        publication_year: number;
        url_or_citation: string;
        scope_notes: string;
      }>;
    }>(`/api/v1/crops${state_code ? `?state_code=${state_code}` : ''}`),
  cropCalendars: (state_code?: StateCode) =>
    fetchApi<{ crop_calendars: CropCalendarRecord[] }>(
      `/api/v1/crop-calendars${state_code ? `?state_code=${state_code}` : ''}`
    ),
  dealers: (distributor_id?: string, search?: string) => {
    const qs = new URLSearchParams();
    if (distributor_id) qs.set('distributor_id', distributor_id);
    if (search) qs.set('search', search);
    const s = qs.toString();
    return fetchApi<{ dealers: Dealer[] }>(`/api/v1/dealers${s ? `?${s}` : ''}`);
  },
  createDealer: (payload: Record<string, unknown>, distributor_id?: string) =>
    fetchApi<{ dealer: Dealer }>(`/api/v1/dealers${distributor_id ? `?distributor_id=${distributor_id}` : ''}`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateDealer: (dealer_code: string, payload: Record<string, unknown>, distributor_id?: string) =>
    fetchApi<{ dealer: Dealer }>(
      `/api/v1/dealers/${dealer_code}${distributor_id ? `?distributor_id=${distributor_id}` : ''}`,
      {
        method: 'PATCH',
        body: JSON.stringify(payload),
      }
    ),
  products: (distributor_id?: string, category?: string, search?: string) => {
    const qs = new URLSearchParams();
    if (distributor_id) qs.set('distributor_id', distributor_id);
    if (category && category !== 'All') qs.set('category', category);
    if (search) qs.set('search', search);
    const s = qs.toString();
    return fetchApi<{ products: ProductSKU[] }>(`/api/v1/products${s ? `?${s}` : ''}`);
  },
  createProduct: (payload: Record<string, unknown>) =>
    fetchApi<{ product: ProductSKU }>('/api/v1/products', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  addProductAlias: (sku: string, payload: { language_code: LanguageCode; alias_text: string }) =>
    fetchApi<{ alias: unknown }>(`/api/v1/products/${sku}/aliases`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  resolveProduct: (q: string, language_code?: LanguageCode) =>
    fetchApi<{
      status: string;
      confidence: number;
      needs_human_review: boolean;
      matched_alias?: string;
      message: string;
      candidates: ProductSKU[];
      product?: ProductSKU;
    }>(`/api/v1/products/resolve?q=${encodeURIComponent(q)}${language_code ? `&language_code=${language_code}` : ''}`),
  inventory: (distributor_id?: string) =>
    fetchApi<{
      inventory: InventoryItem[];
      warehouses: Array<{ warehouse_code: string; name: string; state_code: StateCode; district: string }>;
      movements: InventoryMovement[];
    }>(`/api/v1/inventory${distributor_id ? `?distributor_id=${distributor_id}` : ''}`),
  recordInventoryMovement: (
    payload: { sku: string; warehouse_code: string; movement_type: string; quantity: number; batch_no: string; notes: string },
    distributor_id?: string
  ) =>
    fetchApi<{ inventory: InventoryItem }>(
      `/api/v1/inventory/movements${distributor_id ? `?distributor_id=${distributor_id}` : ''}`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    ),
  pricing: (distributor_id?: string, sku?: string) => {
    const qs = new URLSearchParams();
    if (distributor_id) qs.set('distributor_id', distributor_id);
    if (sku) qs.set('sku', sku);
    const s = qs.toString();
    return fetchApi<{ prices: ProductPriceRecord[]; history: PriceHistoryRecord[] }>(`/api/v1/pricing${s ? `?${s}` : ''}`);
  },
  updatePrice: (
    payload: { sku: string; unit_price_inr: number; discount_percent: number; tax_percent: number; reason: string },
    distributor_id?: string
  ) =>
    fetchApi<{ price: ProductPriceRecord }>(`/api/v1/pricing${distributor_id ? `?distributor_id=${distributor_id}` : ''}`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  orders: (distributor_id?: string, status?: string, state_code?: string) => {
    const qs = new URLSearchParams();
    if (distributor_id) qs.set('distributor_id', distributor_id);
    if (status && status !== 'ALL') qs.set('status', status);
    if (state_code) qs.set('state_code', state_code);
    qs.set('limit', '150');
    const s = qs.toString();
    return fetchApi<{ orders: OrderRecord[] }>(`/api/v1/orders${s ? `?${s}` : ''}`);
  },
  approveOrder: (order_id: string, decision: 'APPROVED' | 'REJECTED', notes: string, distributor_id?: string) =>
    fetchApi<{ order: OrderRecord }>(
      `/api/v1/orders/${order_id}/approve${distributor_id ? `?distributor_id=${distributor_id}` : ''}`,
      {
        method: 'POST',
        body: JSON.stringify({ decision, notes }),
      }
    ),
  cancelOrder: (order_id: string, reason: string, distributor_id?: string) =>
    fetchApi<{ order: OrderRecord }>(
      `/api/v1/orders/${order_id}/cancel${distributor_id ? `?distributor_id=${distributor_id}` : ''}`,
      {
        method: 'POST',
        body: JSON.stringify({ reason }),
      }
    ),
  fulfilment: (distributor_id?: string) =>
    fetchApi<{ fulfilments: FulfilmentRecord[] }>(
      `/api/v1/fulfilment${distributor_id ? `?distributor_id=${distributor_id}` : ''}`
    ),
  fulfilmentAction: (fulfilment_id: string, action: string, vehicle_ref?: string, notes = '', distributor_id?: string) =>
    fetchApi<{ fulfilment: FulfilmentRecord }>(
      `/api/v1/fulfilment/${fulfilment_id}/action${distributor_id ? `?distributor_id=${distributor_id}` : ''}`,
      {
        method: 'POST',
        body: JSON.stringify({ action, vehicle_ref, notes }),
      }
    ),
  conversationTurn: (
    payload: {
      conversation_id?: string;
      utterance: string;
      ui_language: LanguageCode;
      state_code: StateCode;
      dealer_code?: string;
      idempotency_key?: string;
      allow_partial_fulfilment?: boolean;
      channel?: 'TEXT' | 'VOICE_TRANSCRIPT' | 'LIVE_AUDIO' | 'MULTIMODAL';
      audio_b64?: string;
      audio_mime_type?: string;
      image_b64?: string;
      image_mime_type?: string;
    },
    distributor_id?: string
  ) =>
    fetchApi<{
      conversation_id: string;
      detected_language: LanguageCode;
      current_node: string;
      status?: string;
      assistant_reply: string;
      readback_script?: string;
      extraction_source?: string;
      clarification?: {
        query: string;
        quantity: number;
        unit: string;
        candidates: Array<{ sku: string; name: string; pack_size: number; unit: string }>;
      };
      partial_proposals?: Array<{
        sku: string;
        product_name: string;
        requested_qty: number;
        available_qty: number;
        shortage_qty: number;
        unit: string;
        message: string;
      }>;
      node_trace: Array<{ node: string; status: string; [k: string]: unknown }>;
      order?: OrderRecord | null;
      approval_required?: boolean;
    }>(`/api/v1/conversations/turn${distributor_id ? `?distributor_id=${distributor_id}` : ''}`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  analyticsDescriptive: (filters?: AnalyticsFilters) => {
    const qs = new URLSearchParams();
    if (filters) {
      for (const [k, v] of Object.entries(filters)) {
        if (v && v !== 'ALL') qs.set(k, v);
      }
    }
    const s = qs.toString();
    return fetchApi<DescriptiveAnalytics>(`/api/v1/analytics/descriptive${s ? `?${s}` : ''}`);
  },
  analyticsAgentTelemetry: (distributor_id?: string) =>
    fetchApi<AgentTelemetry>(
      `/api/v1/analytics/agent-telemetry${distributor_id ? `?distributor_id=${distributor_id}` : ''}`
    ),
  analyticsForecastReadiness: (distributor_id?: string) =>
    fetchApi<Record<string, unknown>>(
      `/api/v1/analytics/forecast-readiness${distributor_id ? `?distributor_id=${distributor_id}` : ''}`
    ),
  analyticsRoi: (input: {
    orders_per_day: number;
    manual_minutes_per_order: number;
    assisted_minutes_per_order: number;
    working_days_per_year: number;
  }) =>
    fetchApi<{
      is_illustrative_estimate: boolean;
      disclaimer: string;
      annual_orders: number;
      annual_manual_hours: number;
      annual_assisted_hours: number;
      estimated_hours_saved: number;
      estimated_time_savings_percent: number;
    }>('/api/v1/analytics/roi', { method: 'POST', body: JSON.stringify(input) }),
  auditEvents: (distributor_id?: string) =>
    fetchApi<{ audit_events: AuditEvent[] }>(
      `/api/v1/audit${distributor_id ? `?distributor_id=${distributor_id}` : ''}`
    ),
};
