-- AutoKirshak-AI Initial Relational Schema (SQLite WAL)
-- Version: 001

CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS roles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS permissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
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
    is_active INTEGER NOT NULL DEFAULT 1,
    provenance TEXT NOT NULL DEFAULT 'SYNTHETIC_DEMO',
    is_synthetic INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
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
    is_active INTEGER NOT NULL DEFAULT 1,
    provenance TEXT NOT NULL DEFAULT 'SYNTHETIC_DEMO',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS distributor_users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    distributor_id TEXT NOT NULL REFERENCES distributors(id) ON DELETE CASCADE,
    dealer_code TEXT,
    is_primary INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    UNIQUE(user_id, distributor_id)
);

CREATE TABLE IF NOT EXISTS user_sessions (
    session_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    refresh_token_hash TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    revoked INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS languages (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    native_name TEXT NOT NULL,
    script TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS states (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    primary_language_code TEXT NOT NULL REFERENCES languages(code),
    additional_language_code TEXT NOT NULL REFERENCES languages(code),
    region TEXT NOT NULL,
    provenance TEXT NOT NULL DEFAULT 'VERIFIED_CONFIGURATION',
    is_active INTEGER NOT NULL DEFAULT 1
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
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS state_crop_profiles (
    id TEXT PRIMARY KEY,
    state_code TEXT NOT NULL REFERENCES states(code) ON DELETE CASCADE,
    crop_code TEXT NOT NULL REFERENCES crops(code) ON DELETE CASCADE,
    significance_level TEXT NOT NULL CHECK (significance_level IN ('MAJOR', 'MODERATE', 'MINOR', 'NEGLIGIBLE')),
    is_supported INTEGER NOT NULL DEFAULT 1,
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
    credit_limit_inr TEXT NOT NULL,
    credit_used_inr TEXT NOT NULL DEFAULT '0.00',
    gstin TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('ACTIVE', 'INACTIVE', 'HOLD')),
    provenance TEXT NOT NULL DEFAULT 'SYNTHETIC_DEMO',
    is_synthetic INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);

CREATE TABLE IF NOT EXISTS products (
    sku TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('Fertilizer', 'Seed', 'Crop Protection', 'Micronutrient', 'Other')),
    manufacturer TEXT NOT NULL,
    brand TEXT NOT NULL,
    active_ingredient TEXT NOT NULL,
    pack_size REAL NOT NULL,
    unit TEXT NOT NULL,
    allowed_units_json TEXT NOT NULL,
    gst_percent TEXT NOT NULL,
    min_order_qty REAL NOT NULL,
    max_order_qty REAL NOT NULL,
    requires_whole_units INTEGER NOT NULL DEFAULT 1,
    batch_reference_required INTEGER NOT NULL DEFAULT 0,
    compliance_metadata_json TEXT NOT NULL DEFAULT '{}',
    is_active INTEGER NOT NULL DEFAULT 1,
    provenance TEXT NOT NULL DEFAULT 'SYNTHETIC_DEMO',
    is_synthetic INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS product_aliases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sku TEXT NOT NULL REFERENCES products(sku) ON DELETE CASCADE,
    language_code TEXT NOT NULL REFERENCES languages(code),
    alias_text TEXT NOT NULL,
    normalized_alias TEXT NOT NULL,
    is_ambiguous_group TEXT,
    confidence_weight REAL NOT NULL DEFAULT 1.0,
    provenance TEXT NOT NULL DEFAULT 'VERIFIED_CONFIGURATION',
    UNIQUE(sku, language_code, normalized_alias)
);

CREATE TABLE IF NOT EXISTS product_crop_associations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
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
    is_active INTEGER NOT NULL DEFAULT 1,
    provenance TEXT NOT NULL DEFAULT 'SYNTHETIC_DEMO',
    is_synthetic INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS inventory (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sku TEXT NOT NULL REFERENCES products(sku) ON DELETE CASCADE,
    warehouse_code TEXT NOT NULL REFERENCES warehouses(warehouse_code) ON DELETE CASCADE,
    distributor_id TEXT NOT NULL REFERENCES distributors(id),
    batch_no TEXT NOT NULL DEFAULT 'BATCH-STD-01',
    available_qty REAL NOT NULL DEFAULT 0.0,
    reserved_qty REAL NOT NULL DEFAULT 0.0,
    damaged_qty REAL NOT NULL DEFAULT 0.0,
    reorder_threshold REAL NOT NULL DEFAULT 25.0,
    unit TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    provenance TEXT NOT NULL DEFAULT 'SYNTHETIC_DEMO',
    is_synthetic INTEGER NOT NULL DEFAULT 1,
    UNIQUE(sku, warehouse_code, batch_no)
);

CREATE TABLE IF NOT EXISTS inventory_movements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    movement_id TEXT UNIQUE NOT NULL,
    inventory_id INTEGER NOT NULL REFERENCES inventory(id) ON DELETE CASCADE,
    sku TEXT NOT NULL REFERENCES products(sku),
    warehouse_code TEXT NOT NULL REFERENCES warehouses(warehouse_code),
    distributor_id TEXT NOT NULL REFERENCES distributors(id),
    movement_type TEXT NOT NULL CHECK (movement_type IN ('GOODS_RECEIVED', 'RESERVE', 'RELEASE', 'DISPATCH', 'DAMAGED', 'ADJUSTMENT')),
    quantity_delta REAL NOT NULL,
    reference_type TEXT NOT NULL,
    reference_id TEXT NOT NULL,
    actor_user_id TEXT,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS price_lists (
    id TEXT PRIMARY KEY,
    distributor_id TEXT NOT NULL REFERENCES distributors(id),
    name TEXT NOT NULL,
    currency TEXT NOT NULL DEFAULT 'INR',
    effective_from TEXT NOT NULL,
    effective_to TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    provenance TEXT NOT NULL DEFAULT 'SYNTHETIC_DEMO'
);

CREATE TABLE IF NOT EXISTS product_prices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    price_list_id TEXT NOT NULL REFERENCES price_lists(id) ON DELETE CASCADE,
    distributor_id TEXT NOT NULL REFERENCES distributors(id),
    sku TEXT NOT NULL REFERENCES products(sku) ON DELETE CASCADE,
    unit_price_inr TEXT NOT NULL,
    discount_percent TEXT NOT NULL DEFAULT '0.00',
    tax_percent TEXT NOT NULL,
    effective_from TEXT NOT NULL,
    effective_to TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    provenance TEXT NOT NULL DEFAULT 'SYNTHETIC_DEMO',
    UNIQUE(price_list_id, sku, effective_from)
);

CREATE TABLE IF NOT EXISTS price_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    distributor_id TEXT NOT NULL REFERENCES distributors(id),
    sku TEXT NOT NULL REFERENCES products(sku),
    old_price_inr TEXT,
    new_price_inr TEXT NOT NULL,
    changed_by TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    changed_at TEXT NOT NULL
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
    workflow_state_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS conversation_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL REFERENCES conversations(conversation_id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('retailer', 'assistant', 'system')),
    language_code TEXT NOT NULL,
    content TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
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
    delivery_date TEXT NOT NULL,
    priority TEXT NOT NULL DEFAULT 'standard',
    notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL CHECK (status IN (
        'DRAFT', 'NEEDS_CLARIFICATION', 'VALIDATING', 'PENDING_APPROVAL',
        'APPROVED', 'CONFIRMED', 'PARTIALLY_FULFILLED', 'FULFILLED',
        'CANCELLED', 'REJECTED'
    )),
    subtotal_inr TEXT NOT NULL,
    discount_inr TEXT NOT NULL,
    tax_inr TEXT NOT NULL,
    grand_total_inr TEXT NOT NULL,
    policy_snapshot_json TEXT NOT NULL DEFAULT '{}',
    readback_script TEXT NOT NULL DEFAULT '',
    is_partial_proposal INTEGER NOT NULL DEFAULT 0,
    created_by_user_id TEXT REFERENCES users(id),
    provenance TEXT NOT NULL DEFAULT 'SYNTHETIC_DEMO',
    is_synthetic INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id TEXT NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
    sku TEXT NOT NULL REFERENCES products(sku),
    product_name TEXT NOT NULL,
    category TEXT NOT NULL,
    requested_qty REAL NOT NULL,
    allocated_qty REAL NOT NULL DEFAULT 0.0,
    backorder_qty REAL NOT NULL DEFAULT 0.0,
    unit TEXT NOT NULL,
    unit_price_inr TEXT NOT NULL,
    discount_percent TEXT NOT NULL,
    gst_percent TEXT NOT NULL,
    line_subtotal_inr TEXT NOT NULL,
    line_tax_inr TEXT NOT NULL,
    line_total_inr TEXT NOT NULL,
    resolution_confidence REAL NOT NULL DEFAULT 1.0,
    matched_alias TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS order_approvals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    approval_id TEXT UNIQUE NOT NULL,
    order_id TEXT NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
    distributor_id TEXT NOT NULL REFERENCES distributors(id),
    approver_user_id TEXT NOT NULL REFERENCES users(id),
    approver_role TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('APPROVED', 'REJECTED')),
    notes TEXT NOT NULL DEFAULT '',
    decided_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS order_status_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id TEXT NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
    from_status TEXT,
    to_status TEXT NOT NULL,
    changed_by TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS fulfilments (
    fulfilment_id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
    distributor_id TEXT NOT NULL REFERENCES distributors(id),
    warehouse_code TEXT NOT NULL REFERENCES warehouses(warehouse_code),
    status TEXT NOT NULL CHECK (status IN ('PENDING', 'DISPATCH_PREPARED', 'IN_TRANSIT', 'PARTIALLY_DELIVERED', 'DELIVERED', 'BACKORDERED', 'CANCELLED')),
    delivery_location TEXT NOT NULL,
    target_dispatch_date TEXT NOT NULL,
    vehicle_ref TEXT NOT NULL DEFAULT 'INTERNAL-FLEET-UNASSIGNED',
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS fulfilment_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fulfilment_id TEXT NOT NULL REFERENCES fulfilments(fulfilment_id) ON DELETE CASCADE,
    sku TEXT NOT NULL REFERENCES products(sku),
    dispatched_qty REAL NOT NULL DEFAULT 0.0,
    backordered_qty REAL NOT NULL DEFAULT 0.0,
    unit TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS idempotency_records (
    idempotency_key TEXT PRIMARY KEY,
    distributor_id TEXT NOT NULL,
    operation TEXT NOT NULL,
    request_hash TEXT NOT NULL,
    response_status TEXT NOT NULL,
    order_id TEXT,
    response_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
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
    details_json TEXT NOT NULL DEFAULT '{}',
    provenance TEXT NOT NULL DEFAULT 'SYSTEM',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_dealers_distributor ON dealers(distributor_id);
CREATE INDEX IF NOT EXISTS idx_aliases_norm ON product_aliases(normalized_alias, language_code);
CREATE INDEX IF NOT EXISTS idx_inventory_dist_sku ON inventory(distributor_id, sku);
CREATE INDEX IF NOT EXISTS idx_orders_dist_status ON orders(distributor_id, status);
CREATE INDEX IF NOT EXISTS idx_orders_dealer ON orders(dealer_code);
CREATE INDEX IF NOT EXISTS idx_fulfilments_order ON fulfilments(order_id);
CREATE INDEX IF NOT EXISTS idx_audit_dist_created ON audit_events(distributor_id, created_at);
