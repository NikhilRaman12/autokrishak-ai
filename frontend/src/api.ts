import type {
  AuditLog,
  Dealer,
  HealthInfo,
  InventoryItem,
  OrderExecution,
  OrderPreview,
  OrderRecord,
  ProductSKU,
  RoiInput,
  RoiOutput,
} from './types';

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`API error (${res.status}): ${text}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => fetchJson<HealthInfo>('/api/health'),
  dashboard: () =>
    fetchJson<{
      kpis: {
        total_dealers: number;
        active_dealers: number;
        total_skus: number;
        low_stock_count: number;
        total_orders: number;
        pending_dispatches: number;
        order_value_inr: number;
      };
      low_stock_items: InventoryItem[];
      recent_orders: OrderRecord[];
      recent_audits: AuditLog[];
      synthetic_data_notice: string;
    }>('/api/dashboard'),
  dealers: () => fetchJson<{ dealers: Dealer[] }>('/api/dealers'),
  products: (category?: string, search?: string) => {
    const params = new URLSearchParams();
    if (category && category !== 'All') params.set('category', category);
    if (search) params.set('search', search);
    const qs = params.toString();
    return fetchJson<{ products: ProductSKU[] }>(`/api/products${qs ? `?${qs}` : ''}`);
  },
  inventory: () => fetchJson<{ inventory: InventoryItem[] }>('/api/inventory'),
  orders: () => fetchJson<{ orders: OrderRecord[] }>('/api/orders'),
  auditLogs: () => fetchJson<{ audit_logs: AuditLog[] }>('/api/audit-logs'),
  confirmOrder: (confirmation_token: string, idempotency_key: string, utterance = 'Confirmed in UI') =>
    fetchJson<OrderExecution>('/api/orders/confirm', {
      method: 'POST',
      body: JSON.stringify({
        confirmation_token,
        dealer_confirmed: true,
        confirmation_utterance: utterance,
        idempotency_key,
      }),
    }),
  calculateRoi: (input: RoiInput) =>
    fetchJson<RoiOutput>('/api/roi/calculate', {
      method: 'POST',
      body: JSON.stringify(input),
    }),
  demoTurn: (session_id: string, utterance: string) =>
    fetchJson<{
      mode: string;
      assistant_reply: string;
      tool_events: Array<{ tool: string; args: Record<string, unknown>; result: Record<string, unknown> }>;
      order_preview?: OrderPreview | null;
      order_execution?: OrderExecution | null;
    }>('/api/demo/turn', {
      method: 'POST',
      body: JSON.stringify({ session_id, utterance }),
    }),
  demoReset: (session_id: string) =>
    fetchJson<{ status: string }>(`/api/demo/reset?session_id=${encodeURIComponent(session_id)}`, {
      method: 'POST',
    }),
};
