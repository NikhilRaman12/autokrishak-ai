-- AutoKirshak-AI Production PostgreSQL Schema
-- Version: 001

CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS roles (
    id SERIAL PRIMARY KEY,
    code TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS permissions (
    id SERIAL PRIMARY KEY,
    code TEXT UNIQUE NOT NULL,
    description TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS role_permissions (
    role_code TEXT NOT NULL REFERENCES roles(code) ON DELETE CASCADE,
    permission_code TEXT NOT NULL REFERENCES permissions(code) ON DELETE CASCADE,
    PRIMARY KEY (role_code, permission_code)
);

CREATE TABLE IF NOT EXISTS distributors (
    id TEXT PRIMARY KEY,
    code TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    primary_state_code TEXT NOT NULL,
    gstin TEXT NOT NULL,
    contact_email TEXT NOT NULL,
    contact_phone TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    provenance TEXT NOT NULL DEFAULT 'SYNTHETIC_DEMO',
    is_synthetic BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    phone TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role_code TEXT NOT NULL REFERENCES roles(code),
    preferred_language TEXT NOT NULL DEFAULT 'en-IN',
    preferred_state TEXT NOT NULL DEFAULT 'MH',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    provenance TEXT NOT NULL DEFAULT 'SYNTHETIC_DEMO',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS distributor_users (
    id SERIAL PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    distributor_id TEXT NOT NULL REFERENCES distributors(id) ON DELETE CASCADE,
    dealer_code TEXT,
    is_primary BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(user_id, distributor_id)
);

CREATE TABLE IF NOT EXISTS user_sessions (
    session_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    refresh_token_hash TEXT NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    revoked BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS languages (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    native_name TEXT NOT NULL,
    script TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS states (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    primary_language_code TEXT NOT NULL REFERENCES languages(code),
    additional_language_code TEXT NOT NULL REFERENCES languages(code),
    region TEXT NOT NULL,
    provenance TEXT NOT NULL DEFAULT 'VERIFIED_CONFIGURATION',
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS districts (
    id TEXT PRIMARY KEY,
    state_code TEXT NOT NULL REFERENCES states(code) ON DELETE CASCADE,
    name TEXT NOT NULL,
    lgd_code TEXT,
    district_stats_status TEXT NOT NULL DEFAULT 'UNAVAILABLE',
    provenance TEXT NOT NULL DEFAULT 'VERIFIED_CONFIGURATION',
    UNIQUE(state_code, name)
);

CREATE TABLE IF NOT EXISTS crops (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    botanical_name TEXT NOT NULL,
    crop_group TEXT NOT NULL,
    provenance TEXT NOT NULL DEFAULT 'VERIFIED_CONFIGURATION'
);

CREATE TABLE IF NOT EXISTS source_references (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    publisher TEXT NOT NULL,
    publication_year INTEGER,
    url_or_citation TEXT NOT NULL,
    scope_notes TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS state_crop_profiles (
    id TEXT PRIMARY KEY,
    state_code TEXT NOT NULL REFERENCES states(code) ON DELETE CASCADE,
    crop_code TEXT NOT NULL REFERENCES crops(code) ON DELETE CASCADE,
    significance_level TEXT NOT NULL CHECK (significance_level IN ('MAJOR', 'MODERATE', 'MINOR', 'NEGLIGIBLE')),
    is_supported BOOLEAN NOT NULL DEFAULT TRUE,
    district_ranking_status TEXT NOT NULL DEFAULT 'UNAVAILABLE',
    production_metric_status TEXT NOT NULL DEFAULT 'UNAVAILABLE_IN_LOCAL_STORE',
    source_reference_id TEXT NOT NULL REFERENCES source_references(id),
    source_publication_year INTEGER,
    data_confidence TEXT NOT NULL CHECK (data_confidence IN ('HIGH', 'MEDIUM', 'LOW', 'UNAVAILABLE')),
    verification_status TEXT NOT NULL CHECK (verification_status IN ('VERIFIED', 'CONFIGURED', 'UNAVAILABLE')),
    notes TEXT NOT NULL,
    provenance TEXT NOT NULL DEFAULT 'OFFICIAL_STATISTICS',
    UNIQUE(state_code, crop_code)
);

CREATE TABLE IF NOT EXISTS crop_calendars (
    id TEXT PRIMARY KEY,
    state_code TEXT NOT NULL REFERENCES states(code) ON DELETE CASCADE,
    district_id TEXT REFERENCES districts(id) ON DELETE SET NULL,
    crop_code TEXT NOT NULL REFERENCES crops(code) ON DELETE CASCADE,
    season TEXT NOT NULL CHECK (season IN ('Kharif', 'Rabi', 'Summer', 'Perennial/Annual')),
    sowing_window TEXT NOT NULL,
    growing_window TEXT NOT NULL,
    harvest_window TEXT NOT NULL,
    source_reference_id TEXT NOT NULL REFERENCES source_references(id),
    source_publication_year INTEGER,
    data_confidence TEXT NOT NULL CHECK (data_confidence IN ('HIGH', 'MEDIUM', 'LOW', 'UNAVAILABLE')),
    verification_status TEXT NOT NULL CHECK (verification_status IN ('VERIFIED', 'CONFIGURED', 'UNAVAILABLE')),
    notes TEXT NOT NULL DEFAULT '',
    provenance TEXT NOT NULL DEFAULT 'OFFICIAL_STATISTICS'
);

CREATE TABLE IF NOT EXISTS dealers (
    dealer_code TEXT PRIMARY KEY,
    distributor_id TEXT NOT NULL REFERENCES distributors(id),
    business_name TEXT NOT NULL,
    owner_name TEXT NOT NULL,
    phone TEXT NOT NULL,
    email TEXT NOT NULL DEFAULT '',
    district TEXT NOT NULL,
    state TEXT NOT NULL,
    state_code TEXT NOT NULL REFERENCES states(code),
    preferred_language TEXT NOT NULL DEFAULT 'en-IN' REFERENCES languages(code),
    delivery_hub TEXT NOT NULL,
    tier TEXT NOT NULL CHECK (tier IN ('Gold', 'Silver', 'Standard')),
    payment_terms TEXT NOT NULL DEFAULT 'NET_30',
    credit_limit_inr NUMERIC(14,2) NOT NULL,
    credit_used_inr NUMERIC(14,2) NOT NULL DEFAULT 0.00,
    gstin TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('ACTIVE', 'INACTIVE', 'HOLD')),
    provenance TEXT NOT NULL DEFAULT 'SYNTHETIC_DEMO',
    is_synthetic BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS products (
    sku TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('Fertilizer', 'Seed', 'Crop Protection', 'Micronutrient', 'Other')),
    manufacturer TEXT NOT NULL,
    brand TEXT NOT NULL,
    active_ingredient TEXT NOT NULL,
    pack_size NUMERIC(12,3) NOT NULL,
    unit TEXT NOT NULL,
    allowed_units_json JSONB NOT NULL,
    gst_percent NUMERIC(5,2) NOT NULL,
    min_order_qty NUMERIC(12,2) NOT NULL,
    max_order_qty NUMERIC(12,2) NOT NULL,
    requires_whole_units BOOLEAN NOT NULL DEFAULT TRUE,
    batch_reference_required BOOLEAN NOT NULL DEFAULT FALSE,
    compliance_metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    provenance TEXT NOT NULL DEFAULT 'SYNTHETIC_DEMO',
    is_synthetic BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS product_aliases (
    id SERIAL PRIMARY KEY,
    sku TEXT NOT NULL REFERENCES products(sku) ON DELETE CASCADE,
    language_code TEXT NOT NULL REFERENCES languages(code),
    alias_text TEXT NOT NULL,
    normalized_alias TEXT NOT NULL,
    is_ambiguous_group TEXT,
    confidence_weight NUMERIC(4,3) NOT NULL DEFAULT 1.000,
    provenance TEXT NOT NULL DEFAULT 'VERIFIED_CONFIGURATION',
    UNIQUE(sku, language_code, normalized_alias)
);

CREATE TABLE IF NOT EXISTS product_crop_associations (
    id SERIAL PRIMARY KEY,
    sku TEXT NOT NULL REFERENCES products(sku) ON DELETE CASCADE,
    crop_code TEXT NOT NULL REFERENCES crops(code) ON DELETE CASCADE,
    stage_note TEXT NOT NULL DEFAULT '',
    provenance TEXT NOT NULL DEFAULT 'VERIFIED_CONFIGURATION',
    UNIQUE(sku, crop_code)
);

CREATE TABLE IF NOT EXISTS warehouses (
    warehouse_code TEXT PRIMARY KEY,
    distributor_id TEXT NOT NULL REFERENCES distributors(id),
    name TEXT NOT NULL,
    state_code TEXT NOT NULL REFERENCES states(code),
    district TEXT NOT NULL,
    address TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    provenance TEXT NOT NULL DEFAULT 'SYNTHETIC_DEMO',
    is_synthetic BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS inventory (
    id SERIAL PRIMARY KEY,
    sku TEXT NOT NULL REFERENCES products(sku) ON DELETE CASCADE,
    warehouse_code TEXT NOT NULL REFERENCES warehouses(warehouse_code) ON DELETE CASCADE,
    distributor_id TEXT NOT NULL REFERENCES distributors(id),
    batch_no TEXT NOT NULL DEFAULT 'BATCH-STD-01',
    available_qty NUMERIC(14,2) NOT NULL DEFAULT 0.00,
    reserved_qty NUMERIC(14,2) NOT NULL DEFAULT 0.00,
    damaged_qty NUMERIC(14,2) NOT NULL DEFAULT 0.00,
    reorder_threshold NUMERIC(14,2) NOT NULL DEFAULT 25.00,
    unit TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    provenance TEXT NOT NULL DEFAULT 'SYNTHETIC_DEMO',
    is_synthetic BOOLEAN NOT NULL DEFAULT TRUE,
    UNIQUE(sku, warehouse_code, batch_no)
);

CREATE TABLE IF NOT EXISTS inventory_movements (
    id SERIAL PRIMARY KEY,
    movement_id TEXT UNIQUE NOT NULL,
    inventory_id INTEGER NOT NULL REFERENCES inventory(id) ON DELETE CASCADE,
    sku TEXT NOT NULL REFERENCES products(sku),
    warehouse_code TEXT NOT NULL REFERENCES warehouses(warehouse_code),
    distributor_id TEXT NOT NULL REFERENCES distributors(id),
    movement_type TEXT NOT NULL,
    quantity_delta NUMERIC(14,2) NOT NULL,
    reference_type TEXT NOT NULL,
    reference_id TEXT NOT NULL,
    actor_user_id TEXT,
    notes TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS price_lists (
    id TEXT PRIMARY KEY,
    distributor_id TEXT NOT NULL REFERENCES distributors(id),
    name TEXT NOT NULL,
    currency TEXT NOT NULL DEFAULT 'INR',
    effective_from DATE NOT NULL,
    effective_to DATE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    provenance TEXT NOT NULL DEFAULT 'SYNTHETIC_DEMO'
);

CREATE TABLE IF NOT EXISTS product_prices (
    id SERIAL PRIMARY KEY,
    price_list_id TEXT NOT NULL REFERENCES price_lists(id) ON DELETE CASCADE,
    distributor_id TEXT NOT NULL REFERENCES distributors(id),
    sku TEXT NOT NULL REFERENCES products(sku) ON DELETE CASCADE,
    unit_price_inr NUMERIC(14,2) NOT NULL,
    discount_percent NUMERIC(5,2) NOT NULL DEFAULT 0.00,
    tax_percent NUMERIC(5,2) NOT NULL,
    effective_from DATE NOT NULL,
    effective_to DATE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    provenance TEXT NOT NULL DEFAULT 'SYNTHETIC_DEMO',
    UNIQUE(price_list_id, sku, effective_from)
);

CREATE TABLE IF NOT EXISTS price_history (
    id SERIAL PRIMARY KEY,
    distributor_id TEXT NOT NULL REFERENCES distributors(id),
    sku TEXT NOT NULL REFERENCES products(sku),
    old_price_inr NUMERIC(14,2),
    new_price_inr NUMERIC(14,2) NOT NULL,
    changed_by TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    changed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS conversations (
    conversation_id TEXT PRIMARY KEY,
    distributor_id TEXT NOT NULL REFERENCES distributors(id),
    dealer_code TEXT REFERENCES dealers(dealer_code),
    user_id TEXT REFERENCES users(id),
    ui_language TEXT NOT NULL DEFAULT 'en-IN',
    detected_language TEXT NOT NULL DEFAULT 'en-IN',
    state_code TEXT NOT NULL DEFAULT 'MH',
    channel TEXT NOT NULL DEFAULT 'TEXT',
    current_node TEXT NOT NULL DEFAULT 'ConversationInputNode',
    workflow_state_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS conversation_messages (
    id SERIAL PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations(conversation_id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    language_code TEXT NOT NULL,
    content TEXT NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    order_ref TEXT UNIQUE NOT NULL,
    distributor_id TEXT NOT NULL REFERENCES distributors(id),
    dealer_code TEXT NOT NULL REFERENCES dealers(dealer_code),
    dealer_name TEXT NOT NULL,
    conversation_id TEXT REFERENCES conversations(conversation_id),
    idempotency_key TEXT UNIQUE NOT NULL,
    source_language TEXT NOT NULL DEFAULT 'en-IN',
    state_code TEXT NOT NULL,
    district TEXT NOT NULL,
    crop_code TEXT REFERENCES crops(code),
    delivery_location TEXT NOT NULL,
    delivery_date DATE NOT NULL,
    priority TEXT NOT NULL DEFAULT 'standard',
    notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    subtotal_inr NUMERIC(14,2) NOT NULL,
    discount_inr NUMERIC(14,2) NOT NULL,
    tax_inr NUMERIC(14,2) NOT NULL,
    grand_total_inr NUMERIC(14,2) NOT NULL,
    policy_snapshot_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    readback_script TEXT NOT NULL DEFAULT '',
    is_partial_proposal BOOLEAN NOT NULL DEFAULT FALSE,
    created_by_user_id TEXT REFERENCES users(id),
    provenance TEXT NOT NULL DEFAULT 'SYNTHETIC_DEMO',
    is_synthetic BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS order_items (
    id SERIAL PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
    sku TEXT NOT NULL REFERENCES products(sku),
    product_name TEXT NOT NULL,
    category TEXT NOT NULL,
    requested_qty NUMERIC(12,2) NOT NULL,
    allocated_qty NUMERIC(12,2) NOT NULL DEFAULT 0.00,
    backorder_qty NUMERIC(12,2) NOT NULL DEFAULT 0.00,
    unit TEXT NOT NULL,
    unit_price_inr NUMERIC(14,2) NOT NULL,
    discount_percent NUMERIC(5,2) NOT NULL,
    gst_percent NUMERIC(5,2) NOT NULL,
    line_subtotal_inr NUMERIC(14,2) NOT NULL,
    line_tax_inr NUMERIC(14,2) NOT NULL,
    line_total_inr NUMERIC(14,2) NOT NULL,
    resolution_confidence NUMERIC(4,3) NOT NULL DEFAULT 1.000,
    matched_alias TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS order_approvals (
    id SERIAL PRIMARY KEY,
    approval_id TEXT UNIQUE NOT NULL,
    order_id TEXT NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
    distributor_id TEXT NOT NULL REFERENCES distributors(id),
    approver_user_id TEXT NOT NULL REFERENCES users(id),
    approver_role TEXT NOT NULL,
    decision TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    decided_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS order_status_history (
    id SERIAL PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
    from_status TEXT,
    to_status TEXT NOT NULL,
    changed_by TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS fulfilments (
    fulfilment_id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
    distributor_id TEXT NOT NULL REFERENCES distributors(id),
    warehouse_code TEXT NOT NULL REFERENCES warehouses(warehouse_code),
    status TEXT NOT NULL,
    delivery_location TEXT NOT NULL,
    target_dispatch_date DATE NOT NULL,
    vehicle_ref TEXT NOT NULL DEFAULT 'INTERNAL-FLEET-UNASSIGNED',
    notes TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS fulfilment_items (
    id SERIAL PRIMARY KEY,
    fulfilment_id TEXT NOT NULL REFERENCES fulfilments(fulfilment_id) ON DELETE CASCADE,
    sku TEXT NOT NULL REFERENCES products(sku),
    dispatched_qty NUMERIC(12,2) NOT NULL DEFAULT 0.00,
    backordered_qty NUMERIC(12,2) NOT NULL DEFAULT 0.00,
    unit TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS idempotency_records (
    idempotency_key TEXT PRIMARY KEY,
    distributor_id TEXT NOT NULL,
    operation TEXT NOT NULL,
    request_hash TEXT NOT NULL,
    response_status TEXT NOT NULL,
    order_id TEXT,
    response_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS audit_events (
    id SERIAL PRIMARY KEY,
    event_id TEXT UNIQUE NOT NULL,
    correlation_id TEXT,
    conversation_id TEXT,
    order_id TEXT,
    distributor_id TEXT,
    actor_user_id TEXT,
    actor_role TEXT,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    status TEXT NOT NULL,
    details_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    provenance TEXT NOT NULL DEFAULT 'SYSTEM',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
