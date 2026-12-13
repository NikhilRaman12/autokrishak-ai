export type LanguageCode = 'en-IN' | 'hi-IN' | 'te-IN' | 'ta-IN' | 'mr-IN';
export type StateCode = 'TN' | 'AP' | 'MH' | 'MP' | 'UP';

export type NavTab =
  | 'command-centre'
  | 'business-overview'
  | 'orders'
  | 'voice'
  | 'inventory'
  | 'catalogue'
  | 'pricing-credit'
  | 'fulfilment'
  | 'dealers'
  | 'analytics'
  | 'regional-insights'
  | 'agent-control'
  | 'agent-traces'
  | 'voice-analytics'
  | 'approvals'
  | 'audit'
  | 'users-roles'
  | 'integrations'
  | 'system-health'
  | 'settings';

export type OrderStatus =
  | 'DRAFT'
  | 'NEEDS_CLARIFICATION'
  | 'VALIDATING'
  | 'PENDING_APPROVAL'
  | 'APPROVED'
  | 'CONFIRMED'
  | 'PARTIALLY_FULFILLED'
  | 'FULFILLED'
  | 'CANCELLED'
  | 'REJECTED';

export interface UserProfile {
  user_id: string;
  username: string;
  full_name: string;
  role_code:
    | 'PLATFORM_ADMIN'
    | 'DISTRIBUTOR_ADMIN'
    | 'DISTRIBUTOR_MANAGER'
    | 'ORDER_STAFF'
    | 'SALES_REP'
    | 'RETAILER';
  distributor_id: string | null;
  dealer_code: string | null;
  preferred_language: LanguageCode;
  preferred_state: StateCode;
  permissions: string[];
}

export interface ManagedUser {
  id: string;
  username: string;
  full_name: string;
  email: string;
  phone: string;
  role_code: string;
  preferred_language: LanguageCode;
  preferred_state: StateCode;
  is_active: number;
  distributor_id: string | null;
  dealer_code: string | null;
}

export interface HealthInfo {
  status: string;
  service: string;
  version: string;
  database_ready: boolean;
  gemini: {
    api_key_configured: boolean;
    text_model: string;
    live_model: string;
    voice_name: string;
    circuit_breaker_state: string;
    mode: string;
  };
  synthetic_demo_data: boolean;
}

export interface Dealer {
  dealer_code: string;
  distributor_id: string;
  business_name: string;
  owner_name: string;
  phone: string;
  email: string;
  district: string;
  state: string;
  state_code: StateCode;
  preferred_language: LanguageCode;
  delivery_hub: string;
  tier: 'Gold' | 'Silver' | 'Standard';
  payment_terms: string;
  credit_limit_inr: string;
  credit_used_inr: string;
  available_credit_inr: string;
  gstin: string;
  status: 'ACTIVE' | 'INACTIVE' | 'HOLD';
  provenance: string;
  is_synthetic: boolean;
}

export interface ProductAlias {
  language_code: LanguageCode;
  alias_text: string;
  is_ambiguous_group: string | null;
  confidence_weight: number;
}

export interface ProductSKU {
  sku: string;
  name: string;
  category: 'Fertilizer' | 'Seed' | 'Crop Protection' | 'Micronutrient' | 'Other';
  manufacturer: string;
  brand: string;
  active_ingredient: string;
  pack_size: number;
  unit: string;
  allowed_units: string[];
  gst_percent: number;
  min_order_qty: number;
  max_order_qty: number;
  aliases: ProductAlias[];
  crops: Array<{ crop_code: string; crop_name: string; stage_note: string }>;
  available_qty?: number | null;
  unit_price_inr?: string | null;
  provenance: string;
  is_synthetic: boolean;
}

export interface InventoryItem {
  id: number;
  sku: string;
  product_name: string;
  category: string;
  brand: string;
  warehouse_code: string;
  warehouse_name: string;
  state_code: StateCode;
  batch_no: string;
  available_qty: number;
  reserved_qty: number;
  damaged_qty: number;
  on_hand_qty: number;
  reorder_threshold: number;
  low_stock: boolean;
  unit: string;
  updated_at: string;
  is_synthetic: boolean;
}

export interface InventoryMovement {
  movement_id: string;
  sku: string;
  warehouse_code: string;
  movement_type: string;
  quantity_delta: number;
  reference_type: string;
  reference_id: string;
  notes: string;
  created_at: string;
}

export interface ProductPriceRecord {
  id: number;
  price_list_id: string;
  price_list_name: string;
  distributor_id: string;
  sku: string;
  product_name: string;
  unit: string;
  unit_price_inr: string;
  discount_percent: string;
  tax_percent: string;
  effective_from: string;
  effective_to: string | null;
  provenance: string;
}

export interface PriceHistoryRecord {
  id: number;
  distributor_id: string;
  sku: string;
  old_price_inr: string | null;
  new_price_inr: string;
  changed_by: string;
  reason: string;
  changed_at: string;
}

export interface OrderItemRecord {
  id: number;
  sku: string;
  product_name: string;
  category: string;
  requested_qty: number;
  allocated_qty: number;
  backorder_qty: number;
  unit: string;
  unit_price_inr: string;
  discount_percent: string;
  gst_percent: string;
  line_subtotal_inr: string;
  line_tax_inr: string;
  line_total_inr: string;
  resolution_confidence: number;
  matched_alias: string;
}

export interface OrderRecord {
  order_id: string;
  order_ref: string;
  distributor_id: string;
  dealer_code: string;
  dealer_name: string;
  idempotency_key: string;
  source_language: LanguageCode;
  state_code: StateCode;
  district: string;
  crop_code?: string | null;
  delivery_location: string;
  delivery_date: string;
  priority: string;
  notes: string;
  status: OrderStatus;
  subtotal_inr: string;
  discount_inr: string;
  tax_inr: string;
  grand_total_inr: string;
  readback_script: string;
  is_partial_proposal: boolean;
  is_synthetic: boolean;
  created_by_user_id?: string | null;
  created_at: string;
  updated_at: string;
  items: OrderItemRecord[];
  approvals: Array<{
    approval_id: string;
    approver_name: string;
    approver_role: string;
    decision: string;
    notes: string;
    decided_at: string;
  }>;
  status_history: Array<{
    from_status: string | null;
    to_status: string;
    changed_by: string;
    reason: string;
    created_at: string;
  }>;
}

export interface FulfilmentRecord {
  fulfilment_id: string;
  order_id: string;
  order_ref: string;
  dealer_code: string;
  dealer_name: string;
  order_status: OrderStatus;
  warehouse_code: string;
  warehouse_name: string;
  status: string;
  delivery_location: string;
  target_dispatch_date: string;
  vehicle_ref: string;
  notes: string;
  created_at: string;
  items: Array<{
    sku: string;
    product_name: string;
    dispatched_qty: number;
    backordered_qty: number;
    unit: string;
  }>;
}

export interface StateConfig {
  code: StateCode;
  name: string;
  primary_language_code: LanguageCode;
  additional_language_code: LanguageCode;
  region: string;
}

export interface LanguageConfig {
  code: LanguageCode;
  name: string;
  native_name: string;
  script: string;
}

export interface StateCropProfile {
  id: string;
  state_code: StateCode;
  state_name: string;
  crop_code: string;
  crop_name: string;
  significance_level: 'MAJOR' | 'MODERATE' | 'MINOR' | 'NEGLIGIBLE';
  is_supported: number;
  district_ranking_status: string;
  production_metric_status: string;
  source_title: string;
  source_publisher: string;
  source_publication_year: number;
  data_confidence: string;
  verification_status: string;
  notes: string;
  provenance: string;
}

export interface CropCalendarRecord {
  id: string;
  state_code: StateCode;
  state_name: string;
  crop_code: string;
  crop_name: string;
  season: string;
  sowing_window: string;
  growing_window: string;
  harvest_window: string;
  source_title: string;
  source_publication_year: number;
  data_confidence: string;
  verification_status: string;
  notes: string;
}

export interface AnalyticsFilters {
  date_from?: string;
  date_to?: string;
  state_code?: string;
  district?: string;
  distributor_id?: string;
  warehouse_code?: string;
  crop_code?: string;
  category?: string;
  order_status?: string;
}

export interface OperationalException {
  id: string;
  severity: 'CRITICAL' | 'WARNING' | 'INFO';
  type: string;
  title: string;
  subtitle: string;
  entity_type: string;
  entity_id: string;
  target_tab: NavTab;
}

export interface DescriptiveAnalytics {
  data_notice: string;
  generated_at?: string;
  kpis: {
    total_orders: number;
    orders_today: number;
    pending_approvals: number;
    confirmed_orders?: number;
    pending_fulfilment?: number;
    needs_clarification: number;
    inventory_exceptions_count: number;
    stock_out_count?: number;
    active_retailers?: number;
    hold_retailers?: number;
    backorder_lines: number;
    partial_fulfilment_rate_pct: number;
    order_correction_rate_pct: number;
    avg_approval_hours: number | null;
    total_order_value_inr: string;
  };
  orders_per_day: Array<{ date: string; order_count: number; order_value_inr: number }>;
  orders_by_state: Array<{ state_code: string; order_count: number; order_value_inr?: number }>;
  orders_by_district: Array<{ district: string; order_count: number }>;
  orders_by_crop: Array<{ crop_code: string; order_count: number; order_value_inr?: number }>;
  order_status_counts: Record<string, number>;
  fulfilment_status_counts: Record<string, number>;
  sku_demand: Array<{ sku: string; product_name: string; requested_qty: number; allocated_qty: number; backorder_qty: number }>;
  inventory_exceptions: Array<{ sku: string; product_name: string; category?: string; warehouse_code: string; available_qty: number; reserved_qty?: number; reorder_threshold: number; status: string }>;
  inventory_risk_matrix?: Array<{ sku: string; product_name: string; category: string; warehouse_code: string; available_qty: number; reserved_qty: number; reorder_threshold: number; risk_level: 'OUT_OF_STOCK' | 'LOW_STOCK' | 'HEALTHY' }>;
  dealer_activity: Array<{ dealer_code: string; dealer_name: string; order_count: number; total_value_inr: number }>;
  exceptions?: OperationalException[];
}

export interface AgentTraceItem {
  trace_id: string;
  conversation_id: string;
  dealer_code: string | null;
  state_code: string | null;
  detected_language: LanguageCode;
  channel: string;
  current_node: string;
  node_count: number;
  nodes: Array<{ node: string; status: string; [k: string]: unknown }>;
  created_at: string;
}

export interface AgentTelemetry {
  generated_at: string;
  models: { text_model: string; live_model: string };
  summary: {
    total_conversations: number;
    total_executions: number;
    successful_executions: number;
    failed_executions: number;
    total_node_steps: number;
    node_error_rate_pct: number;
  };
  language_distribution: Array<{ language_code: string; count: number }>;
  node_statistics: Array<{ node: string; count: number }>;
  traces: AgentTraceItem[];
}

export interface AuditEvent {
  event_id: string;
  correlation_id?: string | null;
  conversation_id?: string | null;
  order_id?: string | null;
  distributor_id?: string | null;
  actor_user_id?: string | null;
  actor_role?: string | null;
  action: string;
  entity_type: string;
  entity_id: string;
  status: string;
  details: Record<string, unknown>;
  provenance: string;
  created_at: string;
}
