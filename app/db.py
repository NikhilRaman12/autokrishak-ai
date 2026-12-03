from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator

from app.config import DEFAULT_DB_PATH


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_connection(db_path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), check_same_thread=False, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


@contextmanager
def db_transaction(db_path: Path | str = DEFAULT_DB_PATH) -> Iterator[sqlite3.Connection]:
    conn = get_connection(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS dealers (
    dealer_code TEXT PRIMARY KEY,
    business_name TEXT NOT NULL,
    owner_name TEXT NOT NULL,
    phone TEXT NOT NULL,
    district TEXT NOT NULL,
    state TEXT NOT NULL,
    delivery_hub TEXT NOT NULL,
    tier TEXT NOT NULL CHECK (tier IN ('Gold', 'Silver', 'Standard')),
    credit_limit_inr REAL NOT NULL,
    credit_used_inr REAL NOT NULL DEFAULT 0.0,
    gstin TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('ACTIVE', 'HOLD')),
    is_synthetic INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS products (
    sku TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('Fertilizer', 'Seed', 'Crop Protection')),
    brand TEXT NOT NULL,
    active_ingredient TEXT NOT NULL,
    pack_size REAL NOT NULL,
    unit TEXT NOT NULL,
    allowed_units_json TEXT NOT NULL,
    unit_price_inr REAL NOT NULL,
    gst_percent REAL NOT NULL,
    min_order_qty REAL NOT NULL,
    max_order_qty REAL NOT NULL,
    requires_whole_units INTEGER NOT NULL DEFAULT 1,
    synonyms_json TEXT NOT NULL DEFAULT '[]',
    is_synthetic INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS inventory (
    sku TEXT PRIMARY KEY REFERENCES products(sku) ON DELETE CASCADE,
    warehouse_code TEXT NOT NULL,
    warehouse_name TEXT NOT NULL,
    on_hand_qty REAL NOT NULL,
    reserved_qty REAL NOT NULL DEFAULT 0.0,
    reorder_level REAL NOT NULL,
    unit TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    is_synthetic INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS order_drafts (
    confirmation_token TEXT PRIMARY KEY,
    idempotency_key TEXT UNIQUE NOT NULL,
    dealer_code TEXT NOT NULL REFERENCES dealers(dealer_code),
    items_json TEXT NOT NULL,
    delivery_location TEXT NOT NULL,
    delivery_date TEXT NOT NULL,
    priority TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    subtotal_inr REAL NOT NULL,
    discount_inr REAL NOT NULL,
    tax_inr REAL NOT NULL,
    grand_total_inr REAL NOT NULL,
    voice_readback_script TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('PENDING_CONFIRMATION', 'CONFIRMED', 'CANCELLED')),
    created_at TEXT NOT NULL,
    is_synthetic INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    confirmation_token TEXT UNIQUE NOT NULL,
    idempotency_key TEXT UNIQUE NOT NULL,
    dealer_code TEXT NOT NULL REFERENCES dealers(dealer_code),
    dealer_name TEXT NOT NULL,
    delivery_location TEXT NOT NULL,
    delivery_date TEXT NOT NULL,
    priority TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    subtotal_inr REAL NOT NULL,
    discount_inr REAL NOT NULL,
    tax_inr REAL NOT NULL,
    grand_total_inr REAL NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('CONFIRMED', 'DISPATCHED', 'DELIVERED', 'CANCELLED')),
    confirmation_utterance TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    is_synthetic INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id TEXT NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
    sku TEXT NOT NULL REFERENCES products(sku),
    product_name TEXT NOT NULL,
    category TEXT NOT NULL,
    quantity REAL NOT NULL,
    unit TEXT NOT NULL,
    unit_price_inr REAL NOT NULL,
    discount_percent REAL NOT NULL,
    gst_percent REAL NOT NULL,
    line_subtotal_inr REAL NOT NULL,
    line_tax_inr REAL NOT NULL,
    line_total_inr REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS dispatch_requests (
    dispatch_id TEXT PRIMARY KEY,
    order_id TEXT UNIQUE NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
    dealer_code TEXT NOT NULL REFERENCES dealers(dealer_code),
    warehouse_code TEXT NOT NULL,
    delivery_location TEXT NOT NULL,
    target_dispatch_date TEXT NOT NULL,
    priority TEXT NOT NULL,
    assigned_vehicle TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('SCHEDULED', 'LOADING', 'IN_TRANSIT', 'DELIVERED')),
    created_at TEXT NOT NULL,
    is_synthetic INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    idempotency_key TEXT,
    status TEXT NOT NULL,
    details_json TEXT NOT NULL,
    is_synthetic INTEGER NOT NULL DEFAULT 1
);
"""


def init_db(db_path: Path | str = DEFAULT_DB_PATH, seed: bool = True) -> None:
    conn = get_connection(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
        if seed:
            seed_synthetic_data(conn)
    finally:
        conn.close()


def seed_synthetic_data(conn: sqlite3.Connection) -> None:
    existing = conn.execute("SELECT COUNT(*) FROM dealers").fetchone()[0]
    if existing > 0:
        return

    now = utc_now_iso()
    tomorrow = (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%d")
    day_after = (datetime.now(timezone.utc) + timedelta(days=2)).strftime("%Y-%m-%d")
    yesterday = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")

    dealers = [
        (
            "DLR-101",
            "Kisan Seva Agro Kendra",
            "Rajesh Deshmukh",
            "+91-9822011221",
            "Nashik",
            "Maharashtra",
            "Nashik APMC Yard, Gate 4, Nashik",
            "Gold",
            1500000.0,
            245000.0,
            "27AABCK1234A1Z5",
            "ACTIVE",
            1,
        ),
        (
            "DLR-102",
            "Malwa Krishi Bhandar",
            "Suresh Patidar",
            "+91-9826044552",
            "Indore",
            "Madhya Pradesh",
            "Dewas Naka Agri Hub, Plot 18, Indore",
            "Gold",
            1200000.0,
            180000.0,
            "23AABCM5678B1Z2",
            "ACTIVE",
            1,
        ),
        (
            "DLR-103",
            "Doaba Fertilizers & Seeds",
            "Harpreet Gill",
            "+91-9814077883",
            "Ludhiana",
            "Punjab",
            "Grain Market Godown 12, Khanna Road, Ludhiana",
            "Silver",
            900000.0,
            120000.0,
            "03AABCD9012C1Z9",
            "ACTIVE",
            1,
        ),
        (
            "DLR-104",
            "Guntur Green Inputs",
            "Venkata Rao",
            "+91-9848022334",
            "Guntur",
            "Andhra Pradesh",
            "Mirchi Yard Road, Warehouse 7, Guntur",
            "Silver",
            850000.0,
            95000.0,
            "37AABCG3456D1Z4",
            "ACTIVE",
            1,
        ),
        (
            "DLR-105",
            "Haryana Beej & Khad Depot",
            "Mahender Singh",
            "+91-9812055665",
            "Karnal",
            "Haryana",
            "New Anaj Mandi, Shop 42, Karnal",
            "Standard",
            600000.0,
            85000.0,
            "06AABCH7890E1Z1",
            "ACTIVE",
            1,
        ),
        (
            "DLR-106",
            "Deccan Crop Care Traders",
            "Prakash Reddy",
            "+91-9849066776",
            "Warangal",
            "Telangana",
            "Enumamula Agri Market, Block B, Warangal",
            "Standard",
            400000.0,
            395000.0,
            "36AABCD1122F1Z8",
            "HOLD",
            1,
        ),
    ]
    conn.executemany(
        """
        INSERT INTO dealers (
            dealer_code, business_name, owner_name, phone, district, state,
            delivery_hub, tier, credit_limit_inr, credit_used_inr, gstin, status, is_synthetic
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        dealers,
    )

    products = [
        (
            "FERT-UREA-45",
            "Krishak Neem-Coated Urea 45kg",
            "Fertilizer",
            "Krishak Gold",
            "Nitrogen 46% (Neem Coated)",
            45.0,
            "bags",
            json.dumps(["bags", "bag"]),
            266.50,
            5.0,
            10.0,
            2000.0,
            1,
            json.dumps(["urea", "neem urea", "nitrogen", "45kg urea", "khad"]),
            1,
        ),
        (
            "FERT-DAP-50",
            "Krishak Diammonium Phosphate (DAP) 50kg",
            "Fertilizer",
            "Krishak Gold",
            "18-46-0 N-P-K",
            50.0,
            "bags",
            json.dumps(["bags", "bag"]),
            1350.00,
            5.0,
            5.0,
            1500.0,
            1,
            json.dumps(["dap", "18-46-0", "diammonium phosphate", "50kg dap"]),
            1,
        ),
        (
            "FERT-MOP-50",
            "Krishak Muriate of Potash (MOP) 50kg",
            "Fertilizer",
            "Krishak Gold",
            "Potassium Oxide 60%",
            50.0,
            "bags",
            json.dumps(["bags", "bag"]),
            1650.00,
            5.0,
            5.0,
            1000.0,
            1,
            json.dumps(["mop", "potash", "muriate of potash"]),
            1,
        ),
        (
            "FERT-NPK-19",
            "Krishak Water-Soluble NPK 19:19:19 25kg",
            "Fertilizer",
            "Krishak Pro",
            "19-19-19 + Micro",
            25.0,
            "bags",
            json.dumps(["bags", "bag"]),
            2100.00,
            5.0,
            2.0,
            500.0,
            1,
            json.dumps(["npk", "19 19 19", "water soluble npk", "npk 19"]),
            1,
        ),
        (
            "SEED-MZ-900",
            "Kaveri-Synth Hybrid Maize Seed 5kg",
            "Seed",
            "BhumiBeej",
            "Single-Cross Hybrid Maize (105 days)",
            5.0,
            "packets",
            json.dumps(["packets", "packet", "pkts"]),
            1450.00,
            0.0,
            5.0,
            600.0,
            1,
            json.dumps(["maize seed", "corn seed", "hybrid maize", "makka beej"]),
            1,
        ),
        (
            "SEED-CT-450",
            "BhumiBeej BG-II Cotton Seed 450g",
            "Seed",
            "BhumiBeej",
            "BG-II Bollgard Hybrid Cotton",
            450.0,
            "packets",
            json.dumps(["packets", "packet", "pkts"]),
            864.00,
            0.0,
            10.0,
            800.0,
            1,
            json.dumps(["cotton seed", "kapas beej", "bg2 cotton"]),
            1,
        ),
        (
            "SEED-PD-10",
            "Swarna-Synth High-Yield Paddy Seed 10kg",
            "Seed",
            "BhumiBeej",
            "Drought-Tolerant Rice Variety",
            10.0,
            "bags",
            json.dumps(["bags", "bag"]),
            620.00,
            0.0,
            10.0,
            1000.0,
            1,
            json.dumps(["paddy seed", "rice seed", "dhan beej"]),
            1,
        ),
        (
            "CROP-FUNG-500",
            "Suraksha Azoxy-Tebu Fungicide 500ml",
            "Crop Protection",
            "Rakshak CropScience",
            "Azoxystrobin 11% + Tebuconazole 18.3% SC",
            500.0,
            "bottles",
            json.dumps(["bottles", "bottle"]),
            780.00,
            18.0,
            4.0,
            400.0,
            1,
            json.dumps(["fungicide 500ml", "azoxy 500ml", "tebuconazole 500ml", "suraksha 500ml", "blight spray 500ml"]),
            1,
        ),
        (
            "CROP-FUNG-1L",
            "Suraksha Azoxy-Tebu Fungicide 1L",
            "Crop Protection",
            "Rakshak CropScience",
            "Azoxystrobin 11% + Tebuconazole 18.3% SC",
            1000.0,
            "bottles",
            json.dumps(["bottles", "bottle"]),
            1480.00,
            18.0,
            2.0,
            300.0,
            1,
            json.dumps(["fungicide 1l", "azoxy 1l", "suraksha 1l"]),
            1,
        ),
        (
            "CROP-INSC-250",
            "Kavach Imidacloprid 17.8% SL 250ml",
            "Crop Protection",
            "Rakshak CropScience",
            "Imidacloprid 17.8% SL",
            250.0,
            "bottles",
            json.dumps(["bottles", "bottle"]),
            420.00,
            18.0,
            5.0,
            500.0,
            1,
            json.dumps(["imidacloprid", "insecticide", "kavach", "sucking pest"]),
            1,
        ),
        (
            "CROP-HERB-1L",
            "Safai Glyphosate 41% SL Herbicide 1L",
            "Crop Protection",
            "Rakshak CropScience",
            "Glyphosate 41% SL",
            1000.0,
            "bottles",
            json.dumps(["bottles", "bottle"]),
            510.00,
            18.0,
            4.0,
            400.0,
            1,
            json.dumps(["glyphosate", "herbicide", "weedicide", "safai"]),
            1,
        ),
    ]
    conn.executemany(
        """
        INSERT INTO products (
            sku, name, category, brand, active_ingredient, pack_size, unit,
            allowed_units_json, unit_price_inr, gst_percent, min_order_qty,
            max_order_qty, requires_whole_units, synonyms_json, is_synthetic
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        products,
    )

    inventory_rows = [
        ("FERT-UREA-45", "WH-WEST-01", "Nashik Regional Depot", 1400.0, 120.0, 250.0, "bags", now, 1),
        ("FERT-DAP-50", "WH-WEST-01", "Nashik Regional Depot", 650.0, 80.0, 150.0, "bags", now, 1),
        ("FERT-MOP-50", "WH-CENT-02", "Indore Central Depot", 320.0, 40.0, 100.0, "bags", now, 1),
        ("FERT-NPK-19", "WH-WEST-01", "Nashik Regional Depot", 95.0, 15.0, 50.0, "bags", now, 1),
        ("SEED-MZ-900", "WH-CENT-02", "Indore Central Depot", 420.0, 30.0, 80.0, "packets", now, 1),
        ("SEED-CT-450", "WH-SOUTH-03", "Guntur Seed Vault", 580.0, 50.0, 100.0, "packets", now, 1),
        ("SEED-PD-10", "WH-NORTH-04", "Karnal Agri Hub", 710.0, 60.0, 120.0, "bags", now, 1),
        ("CROP-FUNG-500", "WH-WEST-01", "Nashik Regional Depot", 280.0, 24.0, 60.0, "bottles", now, 1),
        ("CROP-FUNG-1L", "WH-WEST-01", "Nashik Regional Depot", 140.0, 10.0, 40.0, "bottles", now, 1),
        ("CROP-INSC-250", "WH-SOUTH-03", "Guntur Seed Vault", 310.0, 20.0, 75.0, "bottles", now, 1),
        ("CROP-HERB-1L", "WH-CENT-02", "Indore Central Depot", 48.0, 12.0, 50.0, "bottles", now, 1),
    ]
    conn.executemany(
        """
        INSERT INTO inventory (
            sku, warehouse_code, warehouse_name, on_hand_qty, reserved_qty,
            reorder_level, unit, updated_at, is_synthetic
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        inventory_rows,
    )

    # Seed 2 sample historical orders + dispatches + audit logs
    sample_orders = [
        (
            "ORD-2026-1001",
            "SEED-TOK-1001",
            "SEED-IDEM-1001",
            "DLR-101",
            "Kisan Seva Agro Kendra",
            "Nashik APMC Yard, Gate 4, Nashik",
            tomorrow,
            "standard",
            "Morning unloading before 10 AM",
            109350.0,
            3280.50,
            5303.48,
            111372.98,
            "DISPATCHED",
            "Confirmed by Rajesh Deshmukh (Sample)",
            yesterday + "T09:15:00Z",
            1,
        ),
        (
            "ORD-2026-1002",
            "SEED-TOK-1002",
            "SEED-IDEM-1002",
            "DLR-102",
            "Malwa Krishi Bhandar",
            "Dewas Naka Agri Hub, Plot 18, Indore",
            day_after,
            "urgent",
            "Pre-monsoon stock replenishment",
            58500.0,
            1755.0,
            1417.50,
            58162.50,
            "CONFIRMED",
            "Confirmed by Suresh Patidar (Sample)",
            now,
            1,
        ),
    ]
    conn.executemany(
        """
        INSERT INTO orders (
            order_id, confirmation_token, idempotency_key, dealer_code, dealer_name,
            delivery_location, delivery_date, priority, notes,
            subtotal_inr, discount_inr, tax_inr, grand_total_inr,
            status, confirmation_utterance, created_at, is_synthetic
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        sample_orders,
    )

    sample_items = [
        (
            "ORD-2026-1001",
            "FERT-UREA-45",
            "Krishak Neem-Coated Urea 45kg",
            "Fertilizer",
            120.0,
            "bags",
            266.50,
            3.0,
            5.0,
            31020.60,
            1551.03,
            32571.63,
        ),
        (
            "ORD-2026-1001",
            "FERT-DAP-50",
            "Krishak Diammonium Phosphate (DAP) 50kg",
            "Fertilizer",
            58.0,
            "bags",
            1350.00,
            3.0,
            5.0,
            75951.00,
            3797.55,
            79748.55,
        ),
        (
            "ORD-2026-1002",
            "SEED-MZ-900",
            "Kaveri-Synth Hybrid Maize Seed 5kg",
            "Seed",
            30.0,
            "packets",
            1450.00,
            3.0,
            0.0,
            42195.00,
            0.0,
            42195.00,
        ),
        (
            "ORD-2026-1002",
            "CROP-FUNG-500",
            "Suraksha Azoxy-Tebu Fungicide 500ml",
            "Crop Protection",
            20.0,
            "bottles",
            780.00,
            3.0,
            18.0,
            15132.00,
            2723.76,
            17855.76,
        ),
    ]
    conn.executemany(
        """
        INSERT INTO order_items (
            order_id, sku, product_name, category, quantity, unit,
            unit_price_inr, discount_percent, gst_percent,
            line_subtotal_inr, line_tax_inr, line_total_inr
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        sample_items,
    )

    sample_dispatches = [
        (
            "DSP-2026-2001",
            "ORD-2026-1001",
            "DLR-101",
            "WH-WEST-01",
            "Nashik APMC Yard, Gate 4, Nashik",
            tomorrow,
            "standard",
            "MH-15-TR-4410 (10T Agri-Flatbed)",
            "IN_TRANSIT",
            yesterday + "T09:20:00Z",
            1,
        ),
        (
            "DSP-2026-2002",
            "ORD-2026-1002",
            "DLR-102",
            "WH-CENT-02",
            "Dewas Naka Agri Hub, Plot 18, Indore",
            day_after,
            "urgent",
            "MP-09-AK-8821 (6T Covered Van)",
            "SCHEDULED",
            now,
            1,
        ),
    ]
    conn.executemany(
        """
        INSERT INTO dispatch_requests (
            dispatch_id, order_id, dealer_code, warehouse_code,
            delivery_location, target_dispatch_date, priority,
            assigned_vehicle, status, created_at, is_synthetic
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        sample_dispatches,
    )

    conn.execute(
        """
        INSERT INTO audit_logs (
            event_id, timestamp, actor, action, entity_type, entity_id,
            idempotency_key, status, details_json, is_synthetic
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "AUD-SEED-001",
            now,
            "SYSTEM_SEED",
            "INITIALIZE_SYNTHETIC_DEMO_DATA",
            "DATABASE",
            "auto_krishak.db",
            None,
            "SUCCESS",
            json.dumps({"note": "Synthetic demonstration dealers, SKUs, inventory, and sample orders seeded."}),
            1,
        ),
    )
    conn.commit()
