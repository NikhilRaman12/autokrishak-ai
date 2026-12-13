from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.config import DEFAULT_DB_PATH
from app.core.security import ROLE_DEFINITIONS, hash_password
from app.db.connection import get_connection, run_migrations, utc_now_iso


def init_db(db_path: Path | str = DEFAULT_DB_PATH, seed: bool = True) -> None:
    run_migrations(db_path)
    if seed:
        conn = get_connection(db_path)
        try:
            seed_all(conn)
        finally:
            conn.close()


def seed_all(conn: sqlite3.Connection) -> None:
    existing = conn.execute("SELECT COUNT(*) FROM states").fetchone()[0]
    if existing > 0:
        return

    now = utc_now_iso()
    today_dt = datetime.now(timezone.utc)
    tomorrow = (today_dt + timedelta(days=1)).strftime("%Y-%m-%d")
    day_after = (today_dt + timedelta(days=2)).strftime("%Y-%m-%d")
    yesterday = (today_dt - timedelta(days=1)).strftime("%Y-%m-%d")
    two_days_ago = (today_dt - timedelta(days=2)).strftime("%Y-%m-%d")
    three_days_ago = (today_dt - timedelta(days=3)).strftime("%Y-%m-%d")

    # 1. Roles & Permissions
    all_perms: set[str] = set()
    for role_code, meta in ROLE_DEFINITIONS.items():
        conn.execute(
            "INSERT INTO roles (code, name, description, created_at) VALUES (?, ?, ?, ?)",
            (role_code, meta["name"], meta["description"], now),
        )
        for p in meta["permissions"]:
            all_perms.add(p)

    for perm in sorted(all_perms):
        conn.execute(
            "INSERT INTO permissions (code, description) VALUES (?, ?)",
            (perm, f"Permission for {perm}"),
        )

    for role_code, meta in ROLE_DEFINITIONS.items():
        for perm in meta["permissions"]:
            conn.execute(
                "INSERT INTO role_permissions (role_code, permission_code) VALUES (?, ?)",
                (role_code, perm),
            )

    # 2. Five Supported Languages
    languages = [
        ("en-IN", "English (India)", "English", "Latin", 1),
        ("hi-IN", "Hindi", "हिन्दी", "Devanagari", 1),
        ("te-IN", "Telugu", "తెలుగు", "Telugu", 1),
        ("ta-IN", "Tamil", "தமிழ்", "Tamil", 1),
        ("mr-IN", "Marathi", "मराठी", "Devanagari", 1),
    ]
    conn.executemany(
        "INSERT INTO languages (code, name, native_name, script, is_active) VALUES (?, ?, ?, ?, ?)",
        languages,
    )

    # 3. Five Supported States
    states = [
        ("TN", "Tamil Nadu", "ta-IN", "en-IN", "South", "VERIFIED_CONFIGURATION", 1),
        ("AP", "Andhra Pradesh", "te-IN", "en-IN", "South", "VERIFIED_CONFIGURATION", 1),
        ("MH", "Maharashtra", "mr-IN", "en-IN", "West", "VERIFIED_CONFIGURATION", 1),
        ("MP", "Madhya Pradesh", "hi-IN", "en-IN", "Central", "VERIFIED_CONFIGURATION", 1),
        ("UP", "Uttar Pradesh", "hi-IN", "en-IN", "North", "VERIFIED_CONFIGURATION", 1),
    ]
    conn.executemany(
        "INSERT INTO states (code, name, primary_language_code, additional_language_code, region, provenance, is_active) VALUES (?, ?, ?, ?, ?, ?, ?)",
        states,
    )

    # 4. Representative Districts (marked UNAVAILABLE for district-level statistical rankings)
    districts = [
        ("DIST-TN-CBE", "TN", "Coimbatore", "569", "UNAVAILABLE", "VERIFIED_CONFIGURATION"),
        ("DIST-TN-TNJ", "TN", "Thanjavur", "586", "UNAVAILABLE", "VERIFIED_CONFIGURATION"),
        ("DIST-TN-MDU", "TN", "Madurai", "578", "UNAVAILABLE", "VERIFIED_CONFIGURATION"),
        ("DIST-AP-GNT", "AP", "Guntur", "506", "UNAVAILABLE", "VERIFIED_CONFIGURATION"),
        ("DIST-AP-KNL", "AP", "Kurnool", "511", "UNAVAILABLE", "VERIFIED_CONFIGURATION"),
        ("DIST-AP-KRI", "AP", "Krishna", "510", "UNAVAILABLE", "VERIFIED_CONFIGURATION"),
        ("DIST-MH-NSK", "MH", "Nashik", "484", "UNAVAILABLE", "VERIFIED_CONFIGURATION"),
        ("DIST-MH-JAL", "MH", "Jalgaon", "472", "UNAVAILABLE", "VERIFIED_CONFIGURATION"),
        ("DIST-MH-NGP", "MH", "Nagpur", "482", "UNAVAILABLE", "VERIFIED_CONFIGURATION"),
        ("DIST-MP-IND", "MP", "Indore", "406", "UNAVAILABLE", "VERIFIED_CONFIGURATION"),
        ("DIST-MP-UJN", "MP", "Ujjain", "437", "UNAVAILABLE", "VERIFIED_CONFIGURATION"),
        ("DIST-MP-SHR", "MP", "Sehore", "427", "UNAVAILABLE", "VERIFIED_CONFIGURATION"),
        ("DIST-UP-LKO", "UP", "Lucknow", "156", "UNAVAILABLE", "VERIFIED_CONFIGURATION"),
        ("DIST-UP-VNS", "UP", "Varanasi", "187", "UNAVAILABLE", "VERIFIED_CONFIGURATION"),
        ("DIST-UP-MRT", "UP", "Meerut", "162", "UNAVAILABLE", "VERIFIED_CONFIGURATION"),
    ]
    conn.executemany(
        "INSERT INTO districts (id, state_code, name, lgd_code, district_stats_status, provenance) VALUES (?, ?, ?, ?, ?, ?)",
        districts,
    )

    # 5. Five Supported Crops
    crops = [
        ("RICE", "Rice", "Oryza sativa", "Cereal", "VERIFIED_CONFIGURATION"),
        ("WHEAT", "Wheat", "Triticum aestivum", "Cereal", "VERIFIED_CONFIGURATION"),
        ("COTTON", "Cotton", "Gossypium hirsutum", "Fibre / Cash Crop", "VERIFIED_CONFIGURATION"),
        ("CHILLI", "Chilli", "Capsicum annuum", "Spice / Horticulture", "VERIFIED_CONFIGURATION"),
        ("BANANA", "Banana", "Musa acuminata", "Fruit / Horticulture", "VERIFIED_CONFIGURATION"),
    ]
    conn.executemany(
        "INSERT INTO crops (code, name, botanical_name, crop_group, provenance) VALUES (?, ?, ?, ?, ?)",
        crops,
    )

    # 6. Authoritative Source References
    source_refs = [
        (
            "SRC-MOAFW-ASG",
            "Agricultural Statistics at a Glance",
            "Directorate of Economics and Statistics, Ministry of Agriculture & Farmers Welfare, Government of India",
            2023,
            "https://desagri.gov.in/",
            "Authoritative state-level production significance for Rice, Wheat, and Cotton. District-level rankings are not embedded and are marked unavailable.",
            now,
        ),
        (
            "SRC-NHB-HSG",
            "Horticultural Statistics at a Glance / NHB Crop Profiles",
            "National Horticulture Board (NHB), Ministry of Agriculture & Farmers Welfare, Government of India",
            2023,
            "https://nhb.gov.in/",
            "Authoritative state-level significance and planting profiles for Banana and Chilli.",
            now,
        ),
        (
            "SRC-ICAR-CAL",
            "ICAR Crop Calendars & Package of Practices",
            "Indian Council of Agricultural Research (ICAR) / State Agricultural Universities (including TNAU Agritech)",
            2024,
            "https://icar.org.in/",
            "Broad seasonal sowing, growing, and harvest windows across Kharif, Rabi, and horticultural cycles.",
            now,
        ),
    ]
    conn.executemany(
        "INSERT INTO source_references (id, title, publisher, publication_year, url_or_citation, scope_notes, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        source_refs,
    )

    # 7. State-Crop Profiles (no fabricated acreage/yield numbers; district rankings marked UNAVAILABLE)
    profiles = [
        # Tamil Nadu
        ("SCP-TN-RICE", "TN", "RICE", "MAJOR", 1, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-MOAFW-ASG", 2023, "HIGH", "VERIFIED", "Major staple cereal in Tamil Nadu (Cauvery delta & irrigated tracts).", "OFFICIAL_STATISTICS"),
        ("SCP-TN-WHEAT", "TN", "WHEAT", "NEGLIGIBLE", 0, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-MOAFW-ASG", 2023, "HIGH", "VERIFIED", "Tropical climate precludes commercial wheat cultivation in Tamil Nadu.", "OFFICIAL_STATISTICS"),
        ("SCP-TN-COTTON", "TN", "COTTON", "MINOR", 1, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-MOAFW-ASG", 2023, "HIGH", "VERIFIED", "Localized cotton cultivation with relatively high productivity in pockets.", "OFFICIAL_STATISTICS"),
        ("SCP-TN-CHILLI", "TN", "CHILLI", "MODERATE", 1, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-NHB-HSG", 2023, "MEDIUM", "VERIFIED", "Regional dry/green chilli cultivation across southern districts.", "OFFICIAL_STATISTICS"),
        ("SCP-TN-BANANA", "TN", "BANANA", "MAJOR", 1, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-NHB-HSG", 2023, "HIGH", "VERIFIED", "Top-tier national banana producing state across delta and western belts.", "OFFICIAL_STATISTICS"),
        # Andhra Pradesh
        ("SCP-AP-RICE", "AP", "RICE", "MAJOR", 1, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-MOAFW-ASG", 2023, "HIGH", "VERIFIED", "Primary staple cereal across Krishna-Godavari and coastal districts.", "OFFICIAL_STATISTICS"),
        ("SCP-AP-WHEAT", "AP", "WHEAT", "NEGLIGIBLE", 0, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-MOAFW-ASG", 2023, "HIGH", "VERIFIED", "Nil/negligible commercial wheat cultivation in Andhra Pradesh.", "OFFICIAL_STATISTICS"),
        ("SCP-AP-COTTON", "AP", "COTTON", "MODERATE", 1, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-MOAFW-ASG", 2023, "HIGH", "VERIFIED", "Key southern-zone cotton state (Guntur, Kurnool, Prakasam belts).", "OFFICIAL_STATISTICS"),
        ("SCP-AP-CHILLI", "AP", "CHILLI", "MAJOR", 1, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-NHB-HSG", 2023, "HIGH", "VERIFIED", "Leading national chilli producer (Guntur dry chilli hub).", "OFFICIAL_STATISTICS"),
        ("SCP-AP-BANANA", "AP", "BANANA", "MAJOR", 1, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-NHB-HSG", 2023, "HIGH", "VERIFIED", "Leading national banana producing state with high drip-irrigated yields.", "OFFICIAL_STATISTICS"),
        # Maharashtra
        ("SCP-MH-RICE", "MH", "RICE", "MODERATE", 1, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-MOAFW-ASG", 2023, "HIGH", "VERIFIED", "Cultivated in Konkan, eastern Vidarbha, and Western Ghats zones.", "OFFICIAL_STATISTICS"),
        ("SCP-MH-WHEAT", "MH", "WHEAT", "MINOR", 1, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-MOAFW-ASG", 2023, "MEDIUM", "VERIFIED", "Localized Rabi wheat pockets where winter irrigation is available.", "OFFICIAL_STATISTICS"),
        ("SCP-MH-COTTON", "MH", "COTTON", "MAJOR", 1, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-MOAFW-ASG", 2023, "HIGH", "VERIFIED", "Largest cotton acreage belt in India (Vidarbha, Marathwada, Khandesh).", "OFFICIAL_STATISTICS"),
        ("SCP-MH-CHILLI", "MH", "CHILLI", "MODERATE", 1, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-NHB-HSG", 2023, "MEDIUM", "VERIFIED", "Regional green and dry chilli cultivation.", "OFFICIAL_STATISTICS"),
        ("SCP-MH-BANANA", "MH", "BANANA", "MAJOR", 1, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-NHB-HSG", 2023, "HIGH", "VERIFIED", "Major commercial banana belt (notably Jalgaon / Khandesh).", "OFFICIAL_STATISTICS"),
        # Madhya Pradesh
        ("SCP-MP-RICE", "MP", "RICE", "MODERATE", 1, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-MOAFW-ASG", 2023, "HIGH", "VERIFIED", "Significant Kharif paddy cultivation in eastern & central MP.", "OFFICIAL_STATISTICS"),
        ("SCP-MP-WHEAT", "MP", "WHEAT", "MAJOR", 1, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-MOAFW-ASG", 2023, "HIGH", "VERIFIED", "Top-tier wheat producing state nationally (Malwa & Narmada valley).", "OFFICIAL_STATISTICS"),
        ("SCP-MP-COTTON", "MP", "COTTON", "MODERATE", 1, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-MOAFW-ASG", 2023, "HIGH", "VERIFIED", "Key central-zone cotton producer in western Malwa/Nimar tracts.", "OFFICIAL_STATISTICS"),
        ("SCP-MP-CHILLI", "MP", "CHILLI", "MAJOR", 1, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-NHB-HSG", 2023, "HIGH", "VERIFIED", "Major national chilli producer (Nimar belt).", "OFFICIAL_STATISTICS"),
        ("SCP-MP-BANANA", "MP", "BANANA", "MINOR", 1, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-NHB-HSG", 2023, "MEDIUM", "VERIFIED", "Localized horticultural banana cultivation (Burhanpur belt).", "OFFICIAL_STATISTICS"),
        # Uttar Pradesh
        ("SCP-UP-RICE", "UP", "RICE", "MAJOR", 1, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-MOAFW-ASG", 2023, "HIGH", "VERIFIED", "Top-tier rice producing state across Indo-Gangetic plains.", "OFFICIAL_STATISTICS"),
        ("SCP-UP-WHEAT", "UP", "WHEAT", "MAJOR", 1, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-MOAFW-ASG", 2023, "HIGH", "VERIFIED", "Largest wheat producing state in India across irrigated Gangetic plains.", "OFFICIAL_STATISTICS"),
        ("SCP-UP-COTTON", "UP", "COTTON", "NEGLIGIBLE", 0, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-MOAFW-ASG", 2023, "MEDIUM", "VERIFIED", "Minimal scattered cotton area; not a primary crop in UP.", "OFFICIAL_STATISTICS"),
        ("SCP-UP-CHILLI", "UP", "CHILLI", "MINOR", 1, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-NHB-HSG", 2023, "MEDIUM", "VERIFIED", "Regional vegetable/spice chilli pockets.", "OFFICIAL_STATISTICS"),
        ("SCP-UP-BANANA", "UP", "BANANA", "MODERATE", 1, "UNAVAILABLE", "UNAVAILABLE_IN_LOCAL_STORE", "SRC-NHB-HSG", 2023, "MEDIUM", "VERIFIED", "Growing tissue-culture banana pockets in eastern and central UP.", "OFFICIAL_STATISTICS"),
    ]
    conn.executemany(
        """
        INSERT INTO state_crop_profiles (
            id, state_code, crop_code, significance_level, is_supported,
            district_ranking_status, production_metric_status, source_reference_id,
            source_publication_year, data_confidence, verification_status, notes, provenance
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        profiles,
    )

    # 8. Crop Calendars (broad ICAR / NHB / SAU seasonal windows)
    calendars = [
        ("CAL-UP-RICE-KH", "UP", None, "RICE", "Kharif", "June – July", "July – September", "October – November", "SRC-ICAR-CAL", 2024, "HIGH", "VERIFIED", "Monsoon-aligned transplanting in Indo-Gangetic plain.", "OFFICIAL_STATISTICS"),
        ("CAL-UP-WHEAT-RB", "UP", None, "WHEAT", "Rabi", "November – mid-December", "December – February", "March – April", "SRC-ICAR-CAL", 2024, "HIGH", "VERIFIED", "Optimum sowing in mid-November.", "OFFICIAL_STATISTICS"),
        ("CAL-MP-WHEAT-RB", "MP", None, "WHEAT", "Rabi", "October – November", "December – February", "March – April", "SRC-ICAR-CAL", 2024, "HIGH", "VERIFIED", "Irrigated & conserved moisture sowing in Malwa/central tracts.", "OFFICIAL_STATISTICS"),
        ("CAL-MP-COTTON-KH", "MP", None, "COTTON", "Kharif", "June – July", "July – October", "October – January", "SRC-ICAR-CAL", 2024, "HIGH", "VERIFIED", "Monsoon-onset sowing in central black soils.", "OFFICIAL_STATISTICS"),
        ("CAL-MP-CHILLI-KH", "MP", None, "CHILLI", "Kharif", "June – July", "August – October", "October – January", "SRC-NHB-HSG", 2023, "MEDIUM", "VERIFIED", "Nursery transplanting with monsoon onset.", "OFFICIAL_STATISTICS"),
        ("CAL-MH-COTTON-KH", "MH", None, "COTTON", "Kharif", "June – July", "July – October", "October – February", "SRC-ICAR-CAL", 2024, "HIGH", "VERIFIED", "Rainfed & supplemental irrigated pickings.", "OFFICIAL_STATISTICS"),
        ("CAL-MH-BANANA-PA", "MH", None, "BANANA", "Perennial/Annual", "June – July (Mrig) / Sep – Oct (Kanda)", "11–12 month vegetative & bunch cycle", "March – May (peak Mrig harvest)", "SRC-NHB-HSG", 2023, "HIGH", "VERIFIED", "Drip-irrigated tissue culture cycles.", "OFFICIAL_STATISTICS"),
        ("CAL-AP-RICE-KH", "AP", None, "RICE", "Kharif", "June – August", "August – October", "November – December", "SRC-ICAR-CAL", 2024, "HIGH", "VERIFIED", "Primary Kharif paddy cycle; Rabi/Dalwa varies by canal release.", "OFFICIAL_STATISTICS"),
        ("CAL-AP-CHILLI-RB", "AP", None, "CHILLI", "Rabi", "September – November", "November – January", "January – April", "SRC-NHB-HSG", 2023, "HIGH", "VERIFIED", "Major dry red chilli season (Guntur belt).", "OFFICIAL_STATISTICS"),
        ("CAL-AP-BANANA-PA", "AP", None, "BANANA", "Perennial/Annual", "June – July & October – November", "11–12 month crop duration", "Year-round staggered harvest", "SRC-NHB-HSG", 2023, "HIGH", "VERIFIED", "High-density drip-managed orchards.", "OFFICIAL_STATISTICS"),
        ("CAL-TN-RICE-KH", "TN", None, "RICE", "Kharif", "June – July (Kuruvai) / Aug – Sep (Samba)", "Vegetative & panicle stages", "September – October / Jan – Feb", "SRC-ICAR-CAL", 2024, "HIGH", "VERIFIED", "TNAU regional Kuruvai and Samba schedules.", "OFFICIAL_STATISTICS"),
        ("CAL-TN-BANANA-PA", "TN", None, "BANANA", "Perennial/Annual", "August – September (or cultivar dependent)", "11–14 month duration", "11–14 months post-planting", "SRC-ICAR-CAL", 2024, "MEDIUM", "VERIFIED", "Timing varies across plains vs hill banana tracts.", "OFFICIAL_STATISTICS"),
    ]
    conn.executemany(
        """
        INSERT INTO crop_calendars (
            id, state_code, district_id, crop_code, season, sowing_window,
            growing_window, harvest_window, source_reference_id, source_publication_year,
            data_confidence, verification_status, notes, provenance
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        calendars,
    )

    # 9. Distributors (Synthetic Demo)
    distributors = [
        ("DIST-WEST-01", "WEST-AGRI", "Sahyadri Krishi Wholesale Pvt Ltd (Demo)", "MH", "27AABCS1111A1Z1", "ops-west@demo.autokirshak.local", "+91-253-2401100", 1, "SYNTHETIC_DEMO", 1, now, now),
        ("DIST-SOUTH-01", "SOUTH-AGRI", "Coromandel Delta Agri Inputs (Demo)", "AP", "37AABCC2222B1Z2", "ops-south@demo.autokirshak.local", "+91-863-2204400", 1, "SYNTHETIC_DEMO", 1, now, now),
        ("DIST-NORTH-01", "NORTH-AGRI", "Ganga-Yamuna Agri Distributors (Demo)", "UP", "09AABCG3333C1Z3", "ops-north@demo.autokirshak.local", "+91-522-2607700", 1, "SYNTHETIC_DEMO", 1, now, now),
    ]
    conn.executemany(
        """
        INSERT INTO distributors (id, code, name, primary_state_code, gstin, contact_email, contact_phone, is_active, provenance, is_synthetic, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        distributors,
    )

    # 10. Users & Distributor Memberships (Password for demo accounts: DemoPass@2026)
    demo_pw_hash = hash_password("DemoPass@2026")
    users = [
        ("USR-PLAT-01", "platform.admin", "Ananya Kulkarni (Platform Admin)", "platform@demo.autokirshak.local", "+91-9800000001", demo_pw_hash, "PLATFORM_ADMIN", "en-IN", "MH", 1, "SYNTHETIC_DEMO", now, now),
        ("USR-WEST-ADM", "west.admin", "Vikram Joshi (West Admin)", "west.admin@demo.autokirshak.local", "+91-9800000002", demo_pw_hash, "DISTRIBUTOR_ADMIN", "mr-IN", "MH", 1, "SYNTHETIC_DEMO", now, now),
        ("USR-WEST-MGR", "west.manager", "Sneha Deshmukh (West Manager)", "west.mgr@demo.autokirshak.local", "+91-9800000003", demo_pw_hash, "DISTRIBUTOR_MANAGER", "en-IN", "MH", 1, "SYNTHETIC_DEMO", now, now),
        ("USR-WEST-STF", "west.staff", "Rohan Patidar (Order Staff)", "west.staff@demo.autokirshak.local", "+91-9800000004", demo_pw_hash, "ORDER_STAFF", "hi-IN", "MP", 1, "SYNTHETIC_DEMO", now, now),
        ("USR-WEST-REP", "west.sales", "Manoj Shinde (Sales Rep)", "west.sales@demo.autokirshak.local", "+91-9800000005", demo_pw_hash, "SALES_REP", "mr-IN", "MH", 1, "SYNTHETIC_DEMO", now, now),
        ("USR-SOUTH-MGR", "south.manager", "Lakshmi Narayanan (South Manager)", "south.mgr@demo.autokirshak.local", "+91-9800000006", demo_pw_hash, "DISTRIBUTOR_MANAGER", "te-IN", "AP", 1, "SYNTHETIC_DEMO", now, now),
        ("USR-NORTH-MGR", "north.manager", "Alok Tiwari (North Manager)", "north.mgr@demo.autokirshak.local", "+91-9800000007", demo_pw_hash, "DISTRIBUTOR_MANAGER", "hi-IN", "UP", 1, "SYNTHETIC_DEMO", now, now),
        ("USR-RET-AP", "retailer.ap", "Venkata Rao (Guntur Green Inputs)", "ret.ap@demo.autokirshak.local", "+91-9848022334", demo_pw_hash, "RETAILER", "te-IN", "AP", 1, "SYNTHETIC_DEMO", now, now),
        ("USR-RET-MH", "retailer.mh", "Rajesh Deshmukh (Kisan Seva Agro)", "ret.mh@demo.autokirshak.local", "+91-9822011221", demo_pw_hash, "RETAILER", "mr-IN", "MH", 1, "SYNTHETIC_DEMO", now, now),
        ("USR-RET-TN", "retailer.tn", "Karthik Subramanian (Cauvery Agro)", "ret.tn@demo.autokirshak.local", "+91-9842211990", demo_pw_hash, "RETAILER", "ta-IN", "TN", 1, "SYNTHETIC_DEMO", now, now),
        ("USR-RET-UP", "retailer.up", "Mahendra Verma (Awadh Beej Bhandar)", "ret.up@demo.autokirshak.local", "+91-9415022881", demo_pw_hash, "RETAILER", "hi-IN", "UP", 1, "SYNTHETIC_DEMO", now, now),
    ]
    conn.executemany(
        """
        INSERT INTO users (id, username, full_name, email, phone, password_hash, role_code, preferred_language, preferred_state, is_active, provenance, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        users,
    )

    dist_users = [
        ("USR-PLAT-01", "DIST-WEST-01", None, 1, now),
        ("USR-WEST-ADM", "DIST-WEST-01", None, 1, now),
        ("USR-WEST-MGR", "DIST-WEST-01", None, 1, now),
        ("USR-WEST-STF", "DIST-WEST-01", None, 1, now),
        ("USR-WEST-REP", "DIST-WEST-01", None, 1, now),
        ("USR-SOUTH-MGR", "DIST-SOUTH-01", None, 1, now),
        ("USR-NORTH-MGR", "DIST-NORTH-01", None, 1, now),
        ("USR-RET-AP", "DIST-SOUTH-01", "DLR-104", 1, now),
        ("USR-RET-MH", "DIST-WEST-01", "DLR-101", 1, now),
        ("USR-RET-TN", "DIST-SOUTH-01", "DLR-107", 1, now),
        ("USR-RET-UP", "DIST-NORTH-01", "DLR-108", 1, now),
    ]
    conn.executemany(
        "INSERT INTO distributor_users (user_id, distributor_id, dealer_code, is_primary, created_at) VALUES (?, ?, ?, ?, ?)",
        dist_users,
    )

    # 11. Dealers / Retailers across all 5 states
    dealers = [
        ("DLR-101", "DIST-WEST-01", "Kisan Seva Agro Kendra", "Rajesh Deshmukh", "+91-9822011221", "dlr101@demo.local", "Nashik", "Maharashtra", "MH", "mr-IN", "Nashik APMC Yard, Gate 4, Nashik", "Gold", "NET_30", "1500000.00", "245000.00", "27AABCK1234A1Z5", "ACTIVE", "SYNTHETIC_DEMO", 1, now, now, None),
        ("DLR-102", "DIST-WEST-01", "Malwa Krishi Bhandar", "Suresh Patidar", "+91-9826044552", "dlr102@demo.local", "Indore", "Madhya Pradesh", "MP", "hi-IN", "Dewas Naka Agri Hub, Plot 18, Indore", "Gold", "NET_30", "1200000.00", "180000.00", "23AABCM5678B1Z2", "ACTIVE", "SYNTHETIC_DEMO", 1, now, now, None),
        ("DLR-104", "DIST-SOUTH-01", "Guntur Green Inputs", "Venkata Rao", "+91-9848022334", "dlr104@demo.local", "Guntur", "Andhra Pradesh", "AP", "te-IN", "Mirchi Yard Road, Warehouse 7, Guntur", "Silver", "NET_15", "850000.00", "95000.00", "37AABCG3456D1Z4", "ACTIVE", "SYNTHETIC_DEMO", 1, now, now, None),
        ("DLR-106", "DIST-SOUTH-01", "Deccan Crop Care Traders", "Prakash Reddy", "+91-9849066776", "dlr106@demo.local", "Kurnool", "Andhra Pradesh", "AP", "te-IN", "Adoni Road Agri Market, Block B, Kurnool", "Standard", "ADVANCE", "400000.00", "395000.00", "37AABCD1122F1Z8", "HOLD", "SYNTHETIC_DEMO", 1, now, now, None),
        ("DLR-107", "DIST-SOUTH-01", "Cauvery Agro Traders", "Karthik Subramanian", "+91-9842211990", "dlr107@demo.local", "Coimbatore", "Tamil Nadu", "TN", "ta-IN", "Mettupalayam Road Mandi, Bay 3, Coimbatore", "Gold", "NET_30", "1100000.00", "110000.00", "33AABCC7788K1Z3", "ACTIVE", "SYNTHETIC_DEMO", 1, now, now, None),
        ("DLR-108", "DIST-NORTH-01", "Awadh Beej & Khad Bhandar", "Mahendra Verma", "+91-9415022881", "dlr108@demo.local", "Lucknow", "Uttar Pradesh", "UP", "hi-IN", "Sitapur Road Krishi Mandi, Shop 14, Lucknow", "Silver", "NET_30", "950000.00", "140000.00", "09AABCA4455M1Z6", "ACTIVE", "SYNTHETIC_DEMO", 1, now, now, None),
        ("DLR-109", "DIST-NORTH-01", "Purvanchal Inactive Agro", "Ramesh Yadav", "+91-9415099887", "dlr109@demo.local", "Varanasi", "Uttar Pradesh", "UP", "hi-IN", "Paharia Mandi Gate 2, Varanasi", "Standard", "ADVANCE", "300000.00", "0.00", "09AABCP9988N1Z2", "INACTIVE", "SYNTHETIC_DEMO", 1, now, now, None),
    ]
    conn.executemany(
        """
        INSERT INTO dealers (
            dealer_code, distributor_id, business_name, owner_name, phone, email,
            district, state, state_code, preferred_language, delivery_hub,
            tier, payment_terms, credit_limit_inr, credit_used_inr, gstin, status,
            provenance, is_synthetic, created_at, updated_at, deleted_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        dealers,
    )

    # 12. Product Catalogue (Synthetic Demo SKUs, never inventing real registration numbers)
    products = [
        ("FERT-UREA-45", "Krishak Neem-Coated Urea 45kg", "Fertilizer", "Krishak Nutrients (Demo)", "Krishak Gold", "Nitrogen 46% (Neem Coated)", 45.0, "bags", json.dumps(["bags", "bag"]), "5.00", 5.0, 2000.0, 1, 1, json.dumps({"compliance_note": "Synthetic demo SKU; verify state FCO licence before commercial dispatch"}), 1, "SYNTHETIC_DEMO", 1, now, now),
        ("FERT-DAP-50", "Krishak Diammonium Phosphate (DAP) 50kg", "Fertilizer", "Krishak Nutrients (Demo)", "Krishak Gold", "18-46-0 N-P-K", 50.0, "bags", json.dumps(["bags", "bag"]), "5.00", 5.0, 1500.0, 1, 1, json.dumps({"compliance_note": "Synthetic demo SKU; verify state FCO licence before commercial dispatch"}), 1, "SYNTHETIC_DEMO", 1, now, now),
        ("FERT-MOP-50", "Krishak Muriate of Potash (MOP) 50kg", "Fertilizer", "Krishak Nutrients (Demo)", "Krishak Gold", "Potassium Oxide 60%", 50.0, "bags", json.dumps(["bags", "bag"]), "5.00", 5.0, 1000.0, 1, 1, json.dumps({"compliance_note": "Synthetic demo SKU"}), 1, "SYNTHETIC_DEMO", 1, now, now),
        ("FERT-NPK-19", "Krishak Water-Soluble NPK 19:19:19 25kg", "Fertilizer", "Krishak Nutrients (Demo)", "Krishak Pro", "19-19-19 + Micro", 25.0, "bags", json.dumps(["bags", "bag"]), "5.00", 2.0, 500.0, 1, 1, json.dumps({"compliance_note": "Synthetic demo SKU"}), 1, "SYNTHETIC_DEMO", 1, now, now),
        ("MICRO-ZINC-10", "BhumiChelate Zinc Sulphate Micronutrient 10kg", "Micronutrient", "Bhumi Nutrients (Demo)", "BhumiPlus", "Zinc EDTA / Sulphate Blend", 10.0, "bags", json.dumps(["bags", "bag"]), "12.00", 2.0, 400.0, 1, 1, json.dumps({"compliance_note": "Synthetic demo SKU"}), 1, "SYNTHETIC_DEMO", 1, now, now),
        ("SEED-PD-10", "Swarna-Synth High-Yield Paddy Seed 10kg", "Seed", "BhumiBeej (Demo)", "BhumiBeej", "Certified Paddy Seed", 10.0, "bags", json.dumps(["bags", "bag"]), "0.00", 5.0, 1000.0, 1, 1, json.dumps({"compliance_note": "Synthetic demo seed lot"}), 1, "SYNTHETIC_DEMO", 1, now, now),
        ("SEED-WH-40", "Malwa-Synth Certified Wheat Seed 40kg", "Seed", "BhumiBeej (Demo)", "BhumiBeej", "Certified Wheat Seed", 40.0, "bags", json.dumps(["bags", "bag"]), "0.00", 5.0, 1000.0, 1, 1, json.dumps({"compliance_note": "Synthetic demo seed lot"}), 1, "SYNTHETIC_DEMO", 1, now, now),
        ("SEED-CT-450", "BhumiBeej Hybrid Cotton Seed 450g", "Seed", "BhumiBeej (Demo)", "BhumiBeej", "Hybrid Cotton Seed", 450.0, "packets", json.dumps(["packets", "packet", "pkts"]), "0.00", 5.0, 800.0, 1, 1, json.dumps({"compliance_note": "Synthetic demo seed lot"}), 1, "SYNTHETIC_DEMO", 1, now, now),
        ("SEED-CH-100", "Guntur-Synth Hybrid Chilli Seed 100g", "Seed", "BhumiBeej (Demo)", "BhumiBeej", "Hybrid Chilli Seed", 100.0, "packets", json.dumps(["packets", "packet", "pkts"]), "0.00", 5.0, 500.0, 1, 1, json.dumps({"compliance_note": "Synthetic demo seed lot"}), 1, "SYNTHETIC_DEMO", 1, now, now),
        ("CROP-FUNG-500", "Suraksha Azoxy-Tebu Fungicide 500ml", "Crop Protection", "Rakshak CropScience (Demo)", "Rakshak", "Azoxystrobin + Tebuconazole (Demo)", 500.0, "bottles", json.dumps(["bottles", "bottle"]), "18.00", 2.0, 400.0, 1, 1, json.dumps({"compliance_note": "Synthetic demo SKU; registration metadata not claimed"}), 1, "SYNTHETIC_DEMO", 1, now, now),
        ("CROP-FUNG-1L", "Suraksha Azoxy-Tebu Fungicide 1L", "Crop Protection", "Rakshak CropScience (Demo)", "Rakshak", "Azoxystrobin + Tebuconazole (Demo)", 1000.0, "bottles", json.dumps(["bottles", "bottle"]), "18.00", 2.0, 300.0, 1, 1, json.dumps({"compliance_note": "Synthetic demo SKU; registration metadata not claimed"}), 1, "SYNTHETIC_DEMO", 1, now, now),
        ("CROP-INSC-250", "Kavach Imidacloprid 17.8% SL 250ml", "Crop Protection", "Rakshak CropScience (Demo)", "Rakshak", "Imidacloprid 17.8% SL (Demo)", 250.0, "bottles", json.dumps(["bottles", "bottle"]), "18.00", 4.0, 500.0, 1, 1, json.dumps({"compliance_note": "Synthetic demo SKU"}), 1, "SYNTHETIC_DEMO", 1, now, now),
        ("CROP-HERB-1L", "Safai Glyphosate 41% SL Herbicide 1L", "Crop Protection", "Rakshak CropScience (Demo)", "Rakshak", "Glyphosate 41% SL (Demo)", 1000.0, "bottles", json.dumps(["bottles", "bottle"]), "18.00", 4.0, 400.0, 1, 1, json.dumps({"compliance_note": "Synthetic demo SKU"}), 1, "SYNTHETIC_DEMO", 1, now, now),
        ("OTHER-BANANA-KIT", "Kela-Pro Banana Nutrition Booster Kit 5kg", "Other", "Bhumi Nutrients (Demo)", "BhumiPlus", "K+B+Mg Banana Booster Blend", 5.0, "packets", json.dumps(["packets", "packet", "pkts"]), "12.00", 2.0, 200.0, 1, 0, json.dumps({"compliance_note": "Synthetic demo kit; intentionally unpriced in NORTH-AGRI for missing-price testing"}), 1, "SYNTHETIC_DEMO", 1, now, now),
    ]
    conn.executemany(
        """
        INSERT INTO products (
            sku, name, category, manufacturer, brand, active_ingredient, pack_size, unit,
            allowed_units_json, gst_percent, min_order_qty, max_order_qty, requires_whole_units,
            batch_reference_required, compliance_metadata_json, is_active, provenance, is_synthetic,
            created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        products,
    )

    # 13. Multilingual Product Aliases across all 5 languages
    aliases = [
        # Urea
        ("FERT-UREA-45", "en-IN", "urea", None, 1.0),
        ("FERT-UREA-45", "en-IN", "neem urea", None, 1.0),
        ("FERT-UREA-45", "en-IN", "urea 45kg", None, 1.0),
        ("FERT-UREA-45", "te-IN", "యూరియా", None, 1.0),
        ("FERT-UREA-45", "ta-IN", "யூரியா", None, 1.0),
        ("FERT-UREA-45", "hi-IN", "यूरिया", None, 1.0),
        ("FERT-UREA-45", "hi-IN", "नीम यूरिया", None, 1.0),
        ("FERT-UREA-45", "mr-IN", "युरिया", None, 1.0),
        ("FERT-UREA-45", "mr-IN", "कडुलिंब युरिया", None, 1.0),
        # DAP
        ("FERT-DAP-50", "en-IN", "dap", None, 1.0),
        ("FERT-DAP-50", "en-IN", "18-46-0", None, 1.0),
        ("FERT-DAP-50", "en-IN", "diammonium phosphate", None, 1.0),
        ("FERT-DAP-50", "te-IN", "డిఎపి", None, 1.0),
        ("FERT-DAP-50", "te-IN", "డీఏపీ", None, 1.0),
        ("FERT-DAP-50", "ta-IN", "டிஏபி", None, 1.0),
        ("FERT-DAP-50", "hi-IN", "डीएपी", None, 1.0),
        ("FERT-DAP-50", "mr-IN", "डीएपी", None, 1.0),
        # MOP
        ("FERT-MOP-50", "en-IN", "mop", None, 1.0),
        ("FERT-MOP-50", "en-IN", "potash", None, 1.0),
        ("FERT-MOP-50", "te-IN", "పొటాష్", None, 1.0),
        ("FERT-MOP-50", "ta-IN", "பொட்டாஷ்", None, 1.0),
        ("FERT-MOP-50", "hi-IN", "पोटाश", None, 1.0),
        ("FERT-MOP-50", "mr-IN", "पोटॅश", None, 1.0),
        # NPK 19:19:19
        ("FERT-NPK-19", "en-IN", "npk", None, 0.95),
        ("FERT-NPK-19", "en-IN", "npk 19:19:19", None, 1.0),
        ("FERT-NPK-19", "en-IN", "19:19:19", None, 1.0),
        ("FERT-NPK-19", "te-IN", "ఎన్‌పికె 19:19:19", None, 1.0),
        ("FERT-NPK-19", "ta-IN", "என்பிகே 19:19:19", None, 1.0),
        ("FERT-NPK-19", "hi-IN", "एनपीके 19:19:19", None, 1.0),
        ("FERT-NPK-19", "hi-IN", "एनपीके", None, 0.95),
        ("FERT-NPK-19", "mr-IN", "एनपीके 19:19:19", None, 1.0),
        # Zinc Micronutrient
        ("MICRO-ZINC-10", "en-IN", "zinc", None, 1.0),
        ("MICRO-ZINC-10", "en-IN", "zinc sulphate", None, 1.0),
        ("MICRO-ZINC-10", "te-IN", "జింక్", None, 1.0),
        ("MICRO-ZINC-10", "ta-IN", "துத்தநாகம்", None, 1.0),
        ("MICRO-ZINC-10", "hi-IN", "जिंक", None, 1.0),
        ("MICRO-ZINC-10", "mr-IN", "झिंक", None, 1.0),
        # Seeds
        ("SEED-PD-10", "en-IN", "paddy seed", None, 1.0),
        ("SEED-PD-10", "en-IN", "rice seed", None, 1.0),
        ("SEED-PD-10", "te-IN", "వరి విత్తనాలు", None, 1.0),
        ("SEED-PD-10", "ta-IN", "நெல் விதை", None, 1.0),
        ("SEED-PD-10", "hi-IN", "धान बीज", None, 1.0),
        ("SEED-PD-10", "mr-IN", "भात बियाणे", None, 1.0),
        ("SEED-WH-40", "en-IN", "wheat seed", None, 1.0),
        ("SEED-WH-40", "hi-IN", "गेहूं बीज", None, 1.0),
        ("SEED-WH-40", "mr-IN", "गहू बियाणे", None, 1.0),
        ("SEED-WH-40", "te-IN", "గోధుమ విత్తనాలు", None, 1.0),
        ("SEED-WH-40", "ta-IN", "கோதுமை விதை", None, 1.0),
        ("SEED-CT-450", "en-IN", "cotton seed", None, 1.0),
        ("SEED-CT-450", "hi-IN", "कपास बीज", None, 1.0),
        ("SEED-CT-450", "mr-IN", "कापूस बियाणे", None, 1.0),
        ("SEED-CT-450", "te-IN", "పత్తి విత్తనాలు", None, 1.0),
        ("SEED-CT-450", "ta-IN", "பருத்தி விதை", None, 1.0),
        ("SEED-CH-100", "en-IN", "chilli seed", None, 1.0),
        ("SEED-CH-100", "te-IN", "మిరప విత్తనాలు", None, 1.0),
        ("SEED-CH-100", "ta-IN", "மிளகாய் விதை", None, 1.0),
        ("SEED-CH-100", "hi-IN", "मिर्च बीज", None, 1.0),
        ("SEED-CH-100", "mr-IN", "मिरची बियाणे", None, 1.0),
        # Deliberate Ambiguous Fungicide Group (500ml vs 1L) across ALL 5 languages!
        ("CROP-FUNG-500", "en-IN", "fungicide", "FUNGICIDE_PACK", 0.9),
        ("CROP-FUNG-500", "en-IN", "fungicide 500ml", None, 1.0),
        ("CROP-FUNG-500", "en-IN", "suraksha 500ml", None, 1.0),
        ("CROP-FUNG-500", "mr-IN", "बुरशीनाशक", "FUNGICIDE_PACK", 0.9),
        ("CROP-FUNG-500", "mr-IN", "बुरशीनाशक 500 मिली", None, 1.0),
        ("CROP-FUNG-500", "mr-IN", "सुरक्षा बुरशीनाशक 500ml", None, 1.0),
        ("CROP-FUNG-500", "hi-IN", "फफूंदनाशक", "FUNGICIDE_PACK", 0.9),
        ("CROP-FUNG-500", "hi-IN", "फफूंदनाशक 500ml", None, 1.0),
        ("CROP-FUNG-500", "te-IN", "ఫంగిసైడ్", "FUNGICIDE_PACK", 0.9),
        ("CROP-FUNG-500", "te-IN", "ఫంగిసైడ్ 500ml", None, 1.0),
        ("CROP-FUNG-500", "ta-IN", "பூஞ்சாணக் கொல்லி", "FUNGICIDE_PACK", 0.9),
        ("CROP-FUNG-500", "ta-IN", "பூஞ்சாணக் கொல்லி 500ml", None, 1.0),
        ("CROP-FUNG-1L", "en-IN", "fungicide", "FUNGICIDE_PACK", 0.9),
        ("CROP-FUNG-1L", "en-IN", "fungicide 1l", None, 1.0),
        ("CROP-FUNG-1L", "en-IN", "suraksha 1l", None, 1.0),
        ("CROP-FUNG-1L", "mr-IN", "बुरशीनाशक", "FUNGICIDE_PACK", 0.9),
        ("CROP-FUNG-1L", "mr-IN", "बुरशीनाशक 1 लिटर", None, 1.0),
        ("CROP-FUNG-1L", "mr-IN", "सुरक्षा बुरशीनाशक 1L", None, 1.0),
        ("CROP-FUNG-1L", "hi-IN", "फफूंदनाशक", "FUNGICIDE_PACK", 0.9),
        ("CROP-FUNG-1L", "hi-IN", "फफूंदनाशक 1l", None, 1.0),
        ("CROP-FUNG-1L", "te-IN", "ఫంగిసైడ్", "FUNGICIDE_PACK", 0.9),
        ("CROP-FUNG-1L", "te-IN", "ఫంగిసైడ్ 1l", None, 1.0),
        ("CROP-FUNG-1L", "ta-IN", "பூஞ்சாணக் கொல்லி", "FUNGICIDE_PACK", 0.9),
        ("CROP-FUNG-1L", "ta-IN", "பூஞ்சாணக் கொல்லி 1l", None, 1.0),
        # Insecticide & Herbicide
        ("CROP-INSC-250", "en-IN", "imidacloprid", None, 1.0),
        ("CROP-INSC-250", "en-IN", "insecticide", None, 1.0),
        ("CROP-INSC-250", "hi-IN", "कीटनाशक", None, 1.0),
        ("CROP-INSC-250", "mr-IN", "कीटकनाशक", None, 1.0),
        ("CROP-INSC-250", "te-IN", "పురుగుమందు", None, 1.0),
        ("CROP-INSC-250", "ta-IN", "பூச்சிக்கொல்லி", None, 1.0),
        ("CROP-HERB-1L", "en-IN", "glyphosate", None, 1.0),
        ("CROP-HERB-1L", "en-IN", "herbicide", None, 1.0),
        ("CROP-HERB-1L", "hi-IN", "खरपतवारनाशी", None, 1.0),
        ("CROP-HERB-1L", "mr-IN", "तणनाशक", None, 1.0),
        ("CROP-HERB-1L", "te-IN", "కలుపు మందు", None, 1.0),
        ("CROP-HERB-1L", "ta-IN", "களைக்கொல்லி", None, 1.0),
        # Banana kit
        ("OTHER-BANANA-KIT", "en-IN", "banana booster kit", None, 1.0),
        ("OTHER-BANANA-KIT", "mr-IN", "केळी बूस्टर किट", None, 1.0),
        ("OTHER-BANANA-KIT", "te-IN", "అరటి బూస్టర్ కిట్", None, 1.0),
        ("OTHER-BANANA-KIT", "ta-IN", "வாழை பூஸ்டர் கிட்", None, 1.0),
        ("OTHER-BANANA-KIT", "hi-IN", "केला बूस्टर किट", None, 1.0),
    ]
    conn.executemany(
        """
        INSERT INTO product_aliases (sku, language_code, alias_text, normalized_alias, is_ambiguous_group, confidence_weight, provenance)
        VALUES (?, ?, ?, ?, ?, ?, 'VERIFIED_CONFIGURATION')
        """,
        [(sku, lang, alias, alias.strip().lower(), grp, wt) for sku, lang, alias, grp, wt in aliases],
    )

    # 14. Product-Crop Associations
    prod_crops = [
        ("FERT-UREA-45", "RICE", "Basal and top-dressing nitrogen stage"),
        ("FERT-UREA-45", "WHEAT", "Crown root initiation & tillering stage"),
        ("FERT-UREA-45", "COTTON", "Vegetative & square formation stage"),
        ("FERT-DAP-50", "RICE", "Basal phosphorus application"),
        ("FERT-DAP-50", "WHEAT", "Basal sowing dose"),
        ("FERT-DAP-50", "CHILLI", "Transplanting basal nutrition"),
        ("FERT-MOP-50", "BANANA", "Potassium-intensive bunch development"),
        ("FERT-MOP-50", "CHILLI", "Fruit set and colour development"),
        ("FERT-NPK-19", "BANANA", "Drip fertigation cycle"),
        ("FERT-NPK-19", "CHILLI", "Foliar / fertigation vegetative boost"),
        ("MICRO-ZINC-10", "RICE", "Zinc deficiency management in paddy"),
        ("MICRO-ZINC-10", "WHEAT", "Micronutrient soil correction"),
        ("SEED-PD-10", "RICE", "Nursery & direct seeded paddy"),
        ("SEED-WH-40", "WHEAT", "Rabi sowing"),
        ("SEED-CT-450", "COTTON", "Kharif sowing"),
        ("SEED-CH-100", "CHILLI", "Nursery sowing"),
        ("CROP-FUNG-500", "CHILLI", "Anthracnose & powdery mildew protection"),
        ("CROP-FUNG-1L", "BANANA", "Sigatoka leaf spot protection"),
        ("CROP-INSC-250", "COTTON", "Sucking pest management"),
        ("CROP-HERB-1L", "COTTON", "Pre-plant weed control"),
        ("OTHER-BANANA-KIT", "BANANA", "Horticultural nutrition kit"),
    ]
    conn.executemany(
        "INSERT INTO product_crop_associations (sku, crop_code, stage_note, provenance) VALUES (?, ?, ?, 'VERIFIED_CONFIGURATION')",
        prod_crops,
    )

    # 15. Warehouses across the 3 distributors
    warehouses = [
        ("WH-MH-NSK", "DIST-WEST-01", "Nashik Regional Depot", "MH", "Nashik", "Nashik APMC Yard, Plot 12, Maharashtra", 1, "SYNTHETIC_DEMO", 1),
        ("WH-MP-IND", "DIST-WEST-01", "Indore Central Depot", "MP", "Indore", "Dewas Naka Logistics Park, Indore, MP", 1, "SYNTHETIC_DEMO", 1),
        ("WH-AP-GNT", "DIST-SOUTH-01", "Guntur Agri Depot", "AP", "Guntur", "Mirchi Yard Logistics Zone, Guntur, AP", 1, "SYNTHETIC_DEMO", 1),
        ("WH-TN-CBE", "DIST-SOUTH-01", "Coimbatore Hub", "TN", "Coimbatore", "Mettupalayam Agri Warehouse, Coimbatore, TN", 1, "SYNTHETIC_DEMO", 1),
        ("WH-UP-LKO", "DIST-NORTH-01", "Lucknow Central Godown", "UP", "Lucknow", "Sitapur Road Agri Depot, Lucknow, UP", 1, "SYNTHETIC_DEMO", 1),
    ]
    conn.executemany(
        "INSERT INTO warehouses (warehouse_code, distributor_id, name, state_code, district, address, is_active, provenance, is_synthetic) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        warehouses,
    )

    # 16. Inventory per distributor warehouse (Notice WH-UP-LKO NPK-19 has exactly 30 available for Scenario C!)
    inv_rows = [
        # DIST-WEST-01
        ("FERT-UREA-45", "WH-MH-NSK", "DIST-WEST-01", "B-UR-2601", 1200.0, 40.0, 5.0, 150.0, "bags"),
        ("FERT-DAP-50", "WH-MH-NSK", "DIST-WEST-01", "B-DP-2601", 600.0, 20.0, 2.0, 100.0, "bags"),
        ("FERT-MOP-50", "WH-MP-IND", "DIST-WEST-01", "B-MP-2601", 280.0, 10.0, 0.0, 80.0, "bags"),
        ("FERT-NPK-19", "WH-MH-NSK", "DIST-WEST-01", "B-NK-2601", 90.0, 5.0, 0.0, 40.0, "bags"),
        ("MICRO-ZINC-10", "WH-MH-NSK", "DIST-WEST-01", "B-ZN-2601", 160.0, 0.0, 0.0, 30.0, "bags"),
        ("SEED-CT-450", "WH-MH-NSK", "DIST-WEST-01", "B-CT-2601", 400.0, 20.0, 0.0, 80.0, "packets"),
        ("SEED-WH-40", "WH-MP-IND", "DIST-WEST-01", "B-WH-2601", 500.0, 0.0, 0.0, 100.0, "bags"),
        ("CROP-FUNG-500", "WH-MH-NSK", "DIST-WEST-01", "B-FG5-2601", 220.0, 10.0, 2.0, 40.0, "bottles"),
        ("CROP-FUNG-1L", "WH-MH-NSK", "DIST-WEST-01", "B-FG1-2601", 130.0, 5.0, 0.0, 30.0, "bottles"),
        ("CROP-INSC-250", "WH-MP-IND", "DIST-WEST-01", "B-IN-2601", 260.0, 10.0, 0.0, 50.0, "bottles"),
        ("CROP-HERB-1L", "WH-MP-IND", "DIST-WEST-01", "B-HB-2601", 32.0, 0.0, 1.0, 40.0, "bottles"),
        ("OTHER-BANANA-KIT", "WH-MH-NSK", "DIST-WEST-01", "B-BN-2601", 80.0, 0.0, 0.0, 15.0, "packets"),
        # DIST-SOUTH-01 (AP & TN)
        ("FERT-UREA-45", "WH-AP-GNT", "DIST-SOUTH-01", "B-UR-S26", 950.0, 25.0, 4.0, 150.0, "bags"),
        ("FERT-DAP-50", "WH-AP-GNT", "DIST-SOUTH-01", "B-DP-S26", 540.0, 15.0, 0.0, 100.0, "bags"),
        ("FERT-MOP-50", "WH-TN-CBE", "DIST-SOUTH-01", "B-MP-S26", 310.0, 10.0, 0.0, 60.0, "bags"),
        ("FERT-NPK-19", "WH-AP-GNT", "DIST-SOUTH-01", "B-NK-S26", 140.0, 0.0, 0.0, 40.0, "bags"),
        ("SEED-PD-10", "WH-TN-CBE", "DIST-SOUTH-01", "B-PD-S26", 480.0, 20.0, 0.0, 80.0, "bags"),
        ("SEED-CH-100", "WH-AP-GNT", "DIST-SOUTH-01", "B-CH-S26", 350.0, 10.0, 0.0, 60.0, "packets"),
        ("CROP-FUNG-500", "WH-AP-GNT", "DIST-SOUTH-01", "B-FG5-S26", 180.0, 0.0, 0.0, 40.0, "bottles"),
        ("CROP-FUNG-1L", "WH-TN-CBE", "DIST-SOUTH-01", "B-FG1-S26", 110.0, 0.0, 0.0, 25.0, "bottles"),
        ("CROP-INSC-250", "WH-AP-GNT", "DIST-SOUTH-01", "B-IN-S26", 240.0, 0.0, 0.0, 50.0, "bottles"),
        ("OTHER-BANANA-KIT", "WH-TN-CBE", "DIST-SOUTH-01", "B-BN-S26", 95.0, 0.0, 0.0, 20.0, "packets"),
        # DIST-NORTH-01 (UP) -> Note FERT-NPK-19 has 30 available for Scenario C Hindi Stock Shortage!
        ("FERT-UREA-45", "WH-UP-LKO", "DIST-NORTH-01", "B-UR-N26", 820.0, 30.0, 0.0, 150.0, "bags"),
        ("FERT-DAP-50", "WH-UP-LKO", "DIST-NORTH-01", "B-DP-N26", 410.0, 20.0, 0.0, 80.0, "bags"),
        ("FERT-NPK-19", "WH-UP-LKO", "DIST-NORTH-01", "B-NK-N26", 30.0, 0.0, 0.0, 40.0, "bags"),
        ("SEED-WH-40", "WH-UP-LKO", "DIST-NORTH-01", "B-WH-N26", 620.0, 40.0, 0.0, 100.0, "bags"),
        ("SEED-PD-10", "WH-UP-LKO", "DIST-NORTH-01", "B-PD-N26", 390.0, 0.0, 0.0, 80.0, "bags"),
        ("MICRO-ZINC-10", "WH-UP-LKO", "DIST-NORTH-01", "B-ZN-N26", 120.0, 0.0, 0.0, 25.0, "bags"),
        ("CROP-FUNG-500", "WH-UP-LKO", "DIST-NORTH-01", "B-FG5-N26", 90.0, 0.0, 0.0, 25.0, "bottles"),
        ("CROP-FUNG-1L", "WH-UP-LKO", "DIST-NORTH-01", "B-FG1-N26", 65.0, 0.0, 0.0, 20.0, "bottles"),
        ("OTHER-BANANA-KIT", "WH-UP-LKO", "DIST-NORTH-01", "B-BN-N26", 20.0, 0.0, 0.0, 10.0, "packets"),
    ]
    for sku, wh, dist_id, batch, avail, res, dmg, reord, unit in inv_rows:
        cur = conn.execute(
            """
            INSERT INTO inventory (sku, warehouse_code, distributor_id, batch_no, available_qty, reserved_qty, damaged_qty, reorder_threshold, unit, updated_at, provenance, is_synthetic)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'SYNTHETIC_DEMO', 1)
            """,
            (sku, wh, dist_id, batch, avail, res, dmg, reord, unit, now),
        )
        conn.execute(
            """
            INSERT INTO inventory_movements (movement_id, inventory_id, sku, warehouse_code, distributor_id, movement_type, quantity_delta, reference_type, reference_id, actor_user_id, notes, created_at)
            VALUES (?, ?, ?, ?, ?, 'GOODS_RECEIVED', ?, 'SEED', ?, 'USR-PLAT-01', 'Initial synthetic demo opening stock', ?)
            """,
            (f"MOV-SEED-{cur.lastrowid}", cur.lastrowid, sku, wh, dist_id, avail, batch, now),
        )

    # 17. Price Lists & Product Prices (Decimal strings; OTHER-BANANA-KIT omitted from DIST-NORTH-01 to allow missing-price failure scenario)
    eff_date = "2026-01-01"
    for dist_id, name in [
        ("DIST-WEST-01", "West India Kharif-Rabi Standard List 2026 (Demo)"),
        ("DIST-SOUTH-01", "South India Agro Inputs Standard List 2026 (Demo)"),
        ("DIST-NORTH-01", "North India Rabi-Kharif Standard List 2026 (Demo)"),
    ]:
        pl_id = f"PL-{dist_id}"
        conn.execute(
            "INSERT INTO price_lists (id, distributor_id, name, currency, effective_from, effective_to, is_active, provenance) VALUES (?, ?, ?, 'INR', ?, NULL, 1, 'SYNTHETIC_DEMO')",
            (pl_id, dist_id, name, eff_date),
        )

    base_prices = {
        "FERT-UREA-45": ("266.50", "5.00"),
        "FERT-DAP-50": ("1350.00", "5.00"),
        "FERT-MOP-50": ("1650.00", "5.00"),
        "FERT-NPK-19": ("2100.00", "5.00"),
        "MICRO-ZINC-10": ("720.00", "12.00"),
        "SEED-PD-10": ("620.00", "0.00"),
        "SEED-WH-40": ("1480.00", "0.00"),
        "SEED-CT-450": ("864.00", "0.00"),
        "SEED-CH-100": ("540.00", "0.00"),
        "CROP-FUNG-500": ("780.00", "18.00"),
        "CROP-FUNG-1L": ("1480.00", "18.00"),
        "CROP-INSC-250": ("420.00", "18.00"),
        "CROP-HERB-1L": ("510.00", "18.00"),
        "OTHER-BANANA-KIT": ("920.00", "12.00"),
    }
    for dist_id in ["DIST-WEST-01", "DIST-SOUTH-01", "DIST-NORTH-01"]:
        pl_id = f"PL-{dist_id}"
        for sku, (price, tax) in base_prices.items():
            if dist_id == "DIST-NORTH-01" and sku == "OTHER-BANANA-KIT":
                continue  # Deliberately unconfigured price for testing missing price config
            conn.execute(
                """
                INSERT INTO product_prices (price_list_id, distributor_id, sku, unit_price_inr, discount_percent, tax_percent, effective_from, effective_to, is_active, provenance)
                VALUES (?, ?, ?, ?, '0.00', ?, ?, NULL, 1, 'SYNTHETIC_DEMO')
                """,
                (pl_id, dist_id, sku, price, tax, eff_date),
            )

    # 18. Seed Orders across multiple states (for Dashboard, Orders, Fulfilment, Analytics, Audit)
    seeded_orders = [
        ("ORD-2026-1001", "AK-2026-1001", "DIST-WEST-01", "DLR-101", "Kisan Seva Agro Kendra", "IDEM-SEED-1001", "mr-IN", "MH", "Nashik", "COTTON", "Nashik APMC Yard, Gate 4, Nashik", tomorrow, "standard", "FULFILLED", "41790.00", "1253.70", "2026.82", "42563.12", "USR-WEST-REP", three_days_ago + "T09:15:00Z", three_days_ago + "T14:20:00Z"),
        ("ORD-2026-1002", "AK-2026-1002", "DIST-WEST-01", "DLR-102", "Malwa Krishi Bhandar", "IDEM-SEED-1002", "hi-IN", "MP", "Indore", "WHEAT", "Dewas Naka Agri Hub, Plot 18, Indore", tomorrow, "urgent", "CONFIRMED", "29600.00", "888.00", "0.00", "28712.00", "USR-WEST-STF", two_days_ago + "T11:00:00Z", two_days_ago + "T11:45:00Z"),
        ("ORD-2026-1003", "AK-2026-1003", "DIST-SOUTH-01", "DLR-104", "Guntur Green Inputs", "IDEM-SEED-1003", "te-IN", "AP", "Guntur", "CHILLI", "Mirchi Yard Road, Warehouse 7, Guntur", tomorrow, "standard", "PENDING_APPROVAL", "18830.00", "282.45", "927.38", "19474.93", "USR-RET-AP", yesterday + "T10:30:00Z", yesterday + "T10:30:00Z"),
        ("ORD-2026-1004", "AK-2026-1004", "DIST-SOUTH-01", "DLR-107", "Cauvery Agro Traders", "IDEM-SEED-1004", "ta-IN", "TN", "Coimbatore", "RICE", "Mettupalayam Road Mandi, Bay 3, Coimbatore", day_after, "standard", "PARTIALLY_FULFILLED", "18600.00", "558.00", "0.00", "18042.00", "USR-RET-TN", yesterday + "T15:10:00Z", now),
        ("ORD-2026-1005", "AK-2026-1005", "DIST-NORTH-01", "DLR-108", "Awadh Beej & Khad Bhandar", "IDEM-SEED-1005", "hi-IN", "UP", "Lucknow", "WHEAT", "Sitapur Road Krishi Mandi, Shop 14, Lucknow", tomorrow, "standard", "NEEDS_CLARIFICATION", "0.00", "0.00", "0.00", "0.00", "USR-RET-UP", now, now),
    ]
    for o in seeded_orders:
        conn.execute(
            """
            INSERT INTO orders (
                order_id, order_ref, distributor_id, dealer_code, dealer_name,
                idempotency_key, source_language, state_code, district, crop_code,
                delivery_location, delivery_date, priority, status,
                subtotal_inr, discount_inr, tax_inr, grand_total_inr,
                created_by_user_id, provenance, is_synthetic, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'SYNTHETIC_DEMO', 1, ?, ?)
            """,
            o,
        )
        conn.execute(
            "INSERT INTO order_status_history (order_id, from_status, to_status, changed_by, reason, created_at) VALUES (?, NULL, ?, 'SYSTEM_SEED', 'Seeded demonstration order', ?)",
            (o[0], o[13], o[19]),
        )

    seeded_items = [
        ("ORD-2026-1001", "FERT-UREA-45", "Krishak Neem-Coated Urea 45kg", "Fertilizer", 60.0, 60.0, 0.0, "bags", "266.50", "3.00", "5.00", "15510.30", "775.52", "16285.82", 1.0, "युरिया"),
        ("ORD-2026-1001", "FERT-DAP-50", "Krishak Diammonium Phosphate (DAP) 50kg", "Fertilizer", 19.0, 19.0, 0.0, "bags", "1350.00", "3.00", "5.00", "24880.50", "1244.03", "26124.53", 1.0, "डीएपी"),
        ("ORD-2026-1002", "SEED-WH-40", "Malwa-Synth Certified Wheat Seed 40kg", "Seed", 20.0, 20.0, 0.0, "bags", "1480.00", "3.00", "0.00", "28712.00", "0.00", "28712.00", 1.0, "गेहूं बीज"),
        ("ORD-2026-1003", "FERT-UREA-45", "Krishak Neem-Coated Urea 45kg", "Fertilizer", 20.0, 0.0, 0.0, "bags", "266.50", "1.50", "5.00", "5250.05", "262.50", "5512.55", 1.0, "యూరియా"),
        ("ORD-2026-1003", "FERT-DAP-50", "Krishak Diammonium Phosphate (DAP) 50kg", "Fertilizer", 10.0, 0.0, 0.0, "bags", "1350.00", "1.50", "5.00", "13297.50", "664.88", "13962.38", 1.0, "డిఎపి"),
        ("ORD-2026-1004", "SEED-PD-10", "Swarna-Synth High-Yield Paddy Seed 10kg", "Seed", 30.0, 20.0, 10.0, "bags", "620.00", "3.00", "0.00", "18042.00", "0.00", "18042.00", 1.0, "நெல் விதை"),
    ]
    conn.executemany(
        """
        INSERT INTO order_items (
            order_id, sku, product_name, category, requested_qty, allocated_qty, backorder_qty,
            unit, unit_price_inr, discount_percent, gst_percent,
            line_subtotal_inr, line_tax_inr, line_total_inr, resolution_confidence, matched_alias
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        seeded_items,
    )

    conn.execute(
        "INSERT INTO order_approvals (approval_id, order_id, distributor_id, approver_user_id, approver_role, decision, notes, decided_at) VALUES ('APR-SEED-1001', 'ORD-2026-1001', 'DIST-WEST-01', 'USR-WEST-MGR', 'DISTRIBUTOR_MANAGER', 'APPROVED', 'Approved seeded order', ?)",
        (three_days_ago + "T10:00:00Z",),
    )
    conn.execute(
        "INSERT INTO order_approvals (approval_id, order_id, distributor_id, approver_user_id, approver_role, decision, notes, decided_at) VALUES ('APR-SEED-1002', 'ORD-2026-1002', 'DIST-WEST-01', 'USR-WEST-MGR', 'DISTRIBUTOR_MANAGER', 'APPROVED', 'Approved urgent seed order', ?)",
        (two_days_ago + "T11:30:00Z",),
    )

    # Seed Fulfilments
    conn.execute(
        "INSERT INTO fulfilments (fulfilment_id, order_id, distributor_id, warehouse_code, status, delivery_location, target_dispatch_date, vehicle_ref, notes, created_at, updated_at) VALUES ('FUL-2026-1001', 'ORD-2026-1001', 'DIST-WEST-01', 'WH-MH-NSK', 'DELIVERED', 'Nashik APMC Yard, Gate 4, Nashik', ?, 'INTERNAL-TRUCK-MH15-4410', 'Delivered to Nashik APMC', ?, ?)",
        (tomorrow, three_days_ago + "T11:00:00Z", three_days_ago + "T14:20:00Z"),
    )
    conn.execute(
        "INSERT INTO fulfilment_items (fulfilment_id, sku, dispatched_qty, backordered_qty, unit) VALUES ('FUL-2026-1001', 'FERT-UREA-45', 60.0, 0.0, 'bags'), ('FUL-2026-1001', 'FERT-DAP-50', 19.0, 0.0, 'bags')"
    )
    conn.execute(
        "INSERT INTO fulfilments (fulfilment_id, order_id, distributor_id, warehouse_code, status, delivery_location, target_dispatch_date, vehicle_ref, notes, created_at, updated_at) VALUES ('FUL-2026-1002', 'ORD-2026-1002', 'DIST-WEST-01', 'WH-MP-IND', 'DISPATCH_PREPARED', 'Dewas Naka Agri Hub, Plot 18, Indore', ?, 'INTERNAL-VAN-MP09-8821', 'Staged for dispatch', ?, ?)",
        (tomorrow, two_days_ago + "T12:00:00Z", two_days_ago + "T12:00:00Z"),
    )
    conn.execute(
        "INSERT INTO fulfilment_items (fulfilment_id, sku, dispatched_qty, backordered_qty, unit) VALUES ('FUL-2026-1002', 'SEED-WH-40', 20.0, 0.0, 'bags')"
    )
    conn.execute(
        "INSERT INTO fulfilments (fulfilment_id, order_id, distributor_id, warehouse_code, status, delivery_location, target_dispatch_date, vehicle_ref, notes, created_at, updated_at) VALUES ('FUL-2026-1004', 'ORD-2026-1004', 'DIST-SOUTH-01', 'WH-TN-CBE', 'PARTIALLY_DELIVERED', 'Mettupalayam Road Mandi, Bay 3, Coimbatore', ?, 'INTERNAL-TRUCK-TN37-2219', '20 bags dispatched; 10 bags backordered', ?, ?)",
        (day_after, yesterday + "T16:00:00Z", now),
    )
    conn.execute(
        "INSERT INTO fulfilment_items (fulfilment_id, sku, dispatched_qty, backordered_qty, unit) VALUES ('FUL-2026-1004', 'SEED-PD-10', 20.0, 10.0, 'bags')"
    )

    # Seed Audit Event
    conn.execute(
        """
        INSERT INTO audit_events (event_id, correlation_id, distributor_id, actor_user_id, actor_role, action, entity_type, entity_id, status, details_json, provenance, created_at)
        VALUES ('AUD-SEED-001', 'CORR-SEED', 'DIST-WEST-01', 'USR-PLAT-01', 'PLATFORM_ADMIN', 'INITIALIZE_SYNTHETIC_DEMO_ENVIRONMENT', 'DATABASE', 'autokirshak', 'SUCCESS', ?, 'SYNTHETIC_DEMO', ?)
        """,
        (json.dumps({"states": 5, "languages": 5, "crops": 5, "distributors": 3, "note": "Synthetic demonstration records seeded cleanly alongside verified official crop-state statistics."}), now),
    )
    conn.commit()
