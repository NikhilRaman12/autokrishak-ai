export type NavTab =
  | 'dashboard'
  | 'voice'
  | 'dealers'
  | 'catalogue'
  | 'inventory'
  | 'orders'
  | 'audit'
  | 'roi';

export interface HealthInfo {
  status: string;
  service: string;
  live_model: string;
  voice_name: string;
  api_key_configured: boolean;
  synthetic_demo_data: boolean;
}

export interface Dealer {
  dealer_code: string;
  business_name: string;
  owner_name: string;
  phone: string;
  district: string;
  state: string;
  delivery_hub: string;
  tier: 'Gold' | 'Silver' | 'Standard';
  credit_limit_inr: number;
  credit_used_inr: number;
  gstin: string;
  status: 'ACTIVE' | 'HOLD';
  is_synthetic: boolean;
}

export interface ProductSKU {
  sku: string;
  name: string;
  category: 'Fertilizer' | 'Seed' | 'Crop Protection';
  brand: string;
  active_ingredient: string;
  pack_size: number;
  unit: string;
  allowed_units: string[];
  unit_price_inr: number;
  gst_percent: number;
  min_order_qty: number;
  max_order_qty: number;
  available_qty?: number;
  is_synthetic: boolean;
}

export interface InventoryItem {
  sku: string;
  product_name: string;
  category: string;
  brand: string;
  warehouse_code: string;
  warehouse_name: string;
  on_hand_qty: number;
  reserved_qty: number;
  available_qty: number;
  reorder_level: number;
  low_stock: boolean;
  unit: string;
  updated_at: string;
  is_synthetic: boolean;
}

export interface OrderItemValidated {
  sku: string;
  product_name: string;
  category: string;
  quantity: number;
  unit: string;
  unit_price_inr: number;
  discount_percent: number;
  gst_percent: number;
  line_subtotal_inr: number;
  line_tax_inr: number;
  line_total_inr: number;
}

export interface OrderPreview {
  status: 'READY_FOR_CONFIRMATION' | 'NEEDS_CLARIFICATION' | 'VALIDATION_ERROR';
  confirmation_token?: string | null;
  idempotency_key: string;
  dealer?: Dealer | null;
  items: OrderItemValidated[];
  delivery_location?: string | null;
  delivery_date?: string | null;
  priority: string;
  notes: string;
  subtotal_inr: number;
  discount_inr: number;
  tax_inr: number;
  grand_total_inr: number;
  voice_readback_script: string;
  clarification_questions: string[];
  errors: string[];
}

export interface OrderExecution {
  status: 'CONFIRMED' | 'DUPLICATE_PREVENTED' | 'CONFIRMATION_REQUIRED' | 'FAILED';
  order_id?: string | null;
  dispatch_id?: string | null;
  idempotency_key: string;
  dealer_code?: string | null;
  dealer_name?: string | null;
  grand_total_inr: number;
  delivery_location?: string | null;
  delivery_date?: string | null;
  dispatch_status?: string | null;
  message: string;
  items: OrderItemValidated[];
}

export interface OrderRecord {
  order_id: string;
  confirmation_token: string;
  idempotency_key: string;
  dealer_code: string;
  dealer_name: string;
  delivery_location: string;
  delivery_date: string;
  priority: string;
  notes: string;
  subtotal_inr: number;
  discount_inr: number;
  tax_inr: number;
  grand_total_inr: number;
  status: string;
  confirmation_utterance: string;
  created_at: string;
  dispatch_id?: string;
  dispatch_status?: string;
  assigned_vehicle?: string;
  warehouse_code?: string;
  items: OrderItemValidated[];
  is_synthetic: boolean;
}

export interface AuditLog {
  id: number;
  event_id: string;
  timestamp: string;
  actor: string;
  action: string;
  entity_type: string;
  entity_id: string;
  idempotency_key?: string | null;
  status: string;
  details: Record<string, unknown>;
  is_synthetic: boolean;
}

export interface RoiInput {
  orders_per_day: number;
  manual_minutes_per_order: number;
  assisted_minutes_per_order: number;
  working_days_per_year: number;
}

export interface RoiOutput {
  is_illustrative_estimate: boolean;
  disclaimer: string;
  annual_orders: number;
  annual_manual_hours: number;
  annual_assisted_hours: number;
  estimated_hours_saved: number;
  estimated_time_savings_percent: number;
}
