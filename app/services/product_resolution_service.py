from __future__ import annotations

import json
import math
import re
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from app.config import DEFAULT_DB_PATH
from app.db.connection import db_transaction, get_connection, utc_now_iso
from app.services.audit_service import record_audit_event

# Multilingual unit normalization across all 5 languages
UNIT_ALIASES: dict[str, str] = {
    # English
    "bag": "bags",
    "bags": "bags",
    "sack": "bags",
    "sacks": "bags",
    "packet": "packets",
    "packets": "packets",
    "pkt": "packets",
    "pkts": "packets",
    "pack": "packets",
    "packs": "packets",
    "bottle": "bottles",
    "bottles": "bottles",
    "btl": "bottles",
    "btls": "bottles",
    "can": "bottles",
    "cans": "bottles",
    # Hindi
    "बोरी": "bags",
    "बोरियां": "bags",
    "बोरियाँ": "bags",
    "बस्ता": "bags",
    "बस्ते": "bags",
    "पैकेट": "packets",
    "बोतल": "bottles",
    "बोतलें": "bottles",
    # Marathi
    "गोणी": "bags",
    "गोण्या": "bags",
    "पिशवी": "bags",
    "बाटली": "bottles",
    "बाटल्या": "bottles",
    "पुडी": "packets",
    "पुड्या": "packets",
    # Telugu
    "బస్తా": "bags",
    "బస్తాలు": "bags",
    "సంచి": "bags",
    "సంచులు": "bags",
    "ప్యాకెట్": "packets",
    "ప్యాకెట్లు": "packets",
    "సీసా": "bottles",
    "సీసాలు": "bottles",
    # Tamil
    "மூட்டை": "bags",
    "மூட்டைகள்": "bags",
    "பை": "bags",
    "பாக்கெட்": "packets",
    "பாக்கெட்டுகள்": "packets",
    "பாட்டில்": "bottles",
    "பாட்டில்கள்": "bottles",
    # Romanized Indian terms
    "bori": "bags",
    "goni": "bags",
    "gonya": "bags",
    "basta": "bags",
    "bastalu": "bags",
    "moottai": "bags",
}

PACK_SIZE_PATTERN = re.compile(r"\b(500\s*ml|500\s*मिली|1\s*l|1\s*litre|1\s*liter|1\s*लिटर|250\s*ml|450\s*g|100\s*g|45\s*kg|50\s*kg|25\s*kg|40\s*kg|10\s*kg|5\s*kg)\b", re.IGNORECASE)


def normalize_unicode_text(text: str) -> str:
    """NFC normalize and clean punctuation while preserving Indic Unicode scripts."""
    norm = unicodedata.normalize("NFC", text or "").strip().lower()
    norm = re.sub(r"[\"'`?!,।]+", " ", norm)
    norm = re.sub(r"\s+", " ", norm).strip()
    return norm


def normalize_unit(unit: str) -> str:
    cleaned = normalize_unicode_text(unit)
    return UNIT_ALIASES.get(cleaned, cleaned)


def list_products(
    *,
    category: str | None = None,
    search: str | None = None,
    distributor_id: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        where = ["p.is_active = 1"]
        params: list[Any] = []
        if category and category.lower() != "all":
            where.append("LOWER(p.category) = ?")
            params.append(category.strip().lower())
        if search:
            like = f"%{normalize_unicode_text(search)}%"
            where.append(
                "(LOWER(p.sku) LIKE ? OR LOWER(p.name) LIKE ? OR LOWER(p.active_ingredient) LIKE ? "
                "OR EXISTS (SELECT 1 FROM product_aliases pa WHERE pa.sku = p.sku AND pa.normalized_alias LIKE ?))"
            )
            params.extend([like, like, like, like])

        rows = conn.execute(
            f"SELECT p.* FROM products p WHERE {' AND '.join(where)} ORDER BY p.category, p.sku",
            params,
        ).fetchall()

        products_out = []
        for r in rows:
            aliases = [
                dict(a)
                for a in conn.execute(
                    "SELECT language_code, alias_text, is_ambiguous_group, confidence_weight FROM product_aliases WHERE sku = ? ORDER BY language_code",
                    (r["sku"],),
                ).fetchall()
            ]
            crops = [
                dict(c)
                for c in conn.execute(
                    "SELECT pca.crop_code, c.name AS crop_name, pca.stage_note FROM product_crop_associations pca JOIN crops c ON c.code = pca.crop_code WHERE pca.sku = ?",
                    (r["sku"],),
                ).fetchall()
            ]
            avail_qty = None
            unit_price = None
            if distributor_id:
                inv_row = conn.execute(
                    "SELECT COALESCE(SUM(available_qty), 0) AS avail FROM inventory WHERE sku = ? AND distributor_id = ?",
                    (r["sku"], distributor_id),
                ).fetchone()
                avail_qty = float(inv_row["avail"]) if inv_row else 0.0
                pr_row = conn.execute(
                    "SELECT unit_price_inr FROM product_prices WHERE sku = ? AND distributor_id = ? AND is_active = 1 LIMIT 1",
                    (r["sku"], distributor_id),
                ).fetchone()
                unit_price = pr_row["unit_price_inr"] if pr_row else None

            products_out.append(
                {
                    "sku": r["sku"],
                    "name": r["name"],
                    "category": r["category"],
                    "manufacturer": r["manufacturer"],
                    "brand": r["brand"],
                    "active_ingredient": r["active_ingredient"],
                    "pack_size": float(r["pack_size"]),
                    "unit": r["unit"],
                    "allowed_units": json.loads(r["allowed_units_json"]),
                    "gst_percent": float(r["gst_percent"]),
                    "min_order_qty": float(r["min_order_qty"]),
                    "max_order_qty": float(r["max_order_qty"]),
                    "requires_whole_units": bool(r["requires_whole_units"]),
                    "compliance_metadata": json.loads(r["compliance_metadata_json"] or "{}"),
                    "aliases": aliases,
                    "crops": crops,
                    "available_qty": avail_qty,
                    "unit_price_inr": unit_price,
                    "provenance": r["provenance"],
                    "is_synthetic": bool(r["is_synthetic"]),
                }
            )
        return products_out
    finally:
        conn.close()


def create_product(
    *,
    data: dict[str, Any],
    actor_user_id: str,
    actor_role: str,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    now = utc_now_iso()
    sku = data["sku"].strip().upper()
    with db_transaction(db_path) as conn:
        exists = conn.execute("SELECT 1 FROM products WHERE sku = ?", (sku,)).fetchone()
        if exists:
            raise ValueError(f"SKU '{sku}' already exists.")
        conn.execute(
            """
            INSERT INTO products (
                sku, name, category, manufacturer, brand, active_ingredient,
                pack_size, unit, allowed_units_json, gst_percent,
                min_order_qty, max_order_qty, requires_whole_units,
                batch_reference_required, compliance_metadata_json, is_active,
                provenance, is_synthetic, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, '{}', 1, 'USER_ENTERED', 0, ?, ?)
            """,
            (
                sku,
                data["name"].strip(),
                data["category"],
                data["manufacturer"].strip(),
                data["brand"].strip(),
                data["active_ingredient"].strip(),
                float(data["pack_size"]),
                data["unit"].strip(),
                json.dumps(data.get("allowed_units") or [data["unit"].strip()]),
                str(data.get("gst_percent", 5.0)),
                float(data.get("min_order_qty", 1.0)),
                float(data.get("max_order_qty", 1000.0)),
                1 if data.get("requires_whole_units", True) else 0,
                now,
                now,
            ),
        )
        conn.execute(
            "INSERT OR IGNORE INTO product_aliases (sku, language_code, alias_text, normalized_alias, confidence_weight, provenance) VALUES (?, 'en-IN', ?, ?, 1.0, 'USER_ENTERED')",
            (sku, data["name"].strip(), normalize_unicode_text(data["name"])),
        )
        record_audit_event(
            conn,
            action="CREATE_PRODUCT",
            entity_type="PRODUCT",
            entity_id=sku,
            status="CREATED",
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            details={"sku": sku, "name": data["name"]},
            provenance="USER_ENTERED",
        )
    return list_products(search=sku, db_path=db_path)[0]


def add_product_alias(
    *,
    sku: str,
    language_code: str,
    alias_text: str,
    is_ambiguous_group: str | None,
    actor_user_id: str,
    actor_role: str,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    norm = normalize_unicode_text(alias_text)
    with db_transaction(db_path) as conn:
        prod = conn.execute("SELECT sku FROM products WHERE sku = ?", (sku.upper(),)).fetchone()
        if not prod:
            raise ValueError(f"SKU '{sku}' not found.")
        conn.execute(
            """
            INSERT OR REPLACE INTO product_aliases (sku, language_code, alias_text, normalized_alias, is_ambiguous_group, confidence_weight, provenance)
            VALUES (?, ?, ?, ?, ?, 1.0, 'USER_ENTERED')
            """,
            (sku.upper(), language_code, alias_text.strip(), norm, is_ambiguous_group),
        )
        record_audit_event(
            conn,
            action="ADD_PRODUCT_ALIAS",
            entity_type="PRODUCT_ALIAS",
            entity_id=f"{sku.upper()}:{language_code}",
            status="CREATED",
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            details={"alias_text": alias_text, "language_code": language_code},
            provenance="USER_ENTERED",
        )
    return {"sku": sku.upper(), "language_code": language_code, "alias_text": alias_text.strip(), "normalized_alias": norm}


def resolve_product_phrase(
    query: str,
    *,
    language_code: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """
    Multilingual product resolution layer:
    1. Exact SKU match
    2. Exact localized alias match (with ambiguity group detection!)
    3. Substring / token overlap against aliases and canonical names
    4. Fuzzy SequenceMatcher fallback with calibrated threshold (>= 0.72)
    Never guesses brand, grade, concentration, or pack size when ambiguous.
    """
    norm_q = normalize_unicode_text(query)
    if not norm_q:
        return {
            "status": "NEEDS_CLARIFICATION",
            "confidence": 0.0,
            "needs_human_review": True,
            "candidates": [],
            "message": "Product phrase is empty.",
        }

    conn = get_connection(db_path)
    try:
        prod_rows = conn.execute("SELECT * FROM products WHERE is_active = 1 ORDER BY sku").fetchall()
        alias_rows = conn.execute("SELECT * FROM product_aliases ORDER BY id").fetchall()
    finally:
        conn.close()

    products_by_sku = {r["sku"]: dict(r) for r in prod_rows}

    # 1. Exact SKU match
    if norm_q.upper() in products_by_sku:
        p = products_by_sku[norm_q.upper()]
        return {
            "status": "RESOLVED",
            "sku": p["sku"],
            "product": p,
            "matched_alias": p["sku"],
            "confidence": 1.0,
            "needs_human_review": False,
            "candidates": [p],
            "message": f"Exact SKU match: {p['sku']} ({p['name']}).",
        }

    # 2. Exact alias matches (including ambiguous aliases mapping to >1 SKU!)
    exact_alias_hits: list[tuple[dict[str, Any], float, str]] = []
    for a in alias_rows:
        if a["normalized_alias"] == norm_q:
            sku = a["sku"]
            if sku in products_by_sku:
                lang_boost = 0.02 if language_code and a["language_code"] == language_code else 0.0
                exact_alias_hits.append((products_by_sku[sku], min(1.0, float(a["confidence_weight"]) + lang_boost), a["alias_text"]))

    if exact_alias_hits:
        unique_skus = {}
        for prod, conf, alias_txt in exact_alias_hits:
            if prod["sku"] not in unique_skus or conf > unique_skus[prod["sku"]][1]:
                unique_skus[prod["sku"]] = (prod, conf, alias_txt)
        if len(unique_skus) > 1:
            cands = [v[0] for v in unique_skus.values()]
            return {
                "status": "AMBIGUOUS",
                "confidence": 0.65,
                "needs_human_review": True,
                "matched_alias": norm_q,
                "candidates": cands,
                "message": f"Multiple catalogue products match '{query}'. Clarification required before selecting SKU.",
            }
        prod, conf, alias_txt = next(iter(unique_skus.values()))
        return {
            "status": "RESOLVED",
            "sku": prod["sku"],
            "product": prod,
            "matched_alias": alias_txt,
            "confidence": round(conf, 3),
            "needs_human_review": conf < 0.8,
            "candidates": [prod],
            "message": f"Resolved '{query}' to {prod['sku']} via verified alias '{alias_txt}'.",
        }

    # 3. Token + Fuzzy similarity matching across canonical names & aliases
    q_tokens = [t for t in re.split(r"[\s:/-]+", norm_q) if len(t) >= 2]
    has_size_hint = bool(PACK_SIZE_PATTERN.search(norm_q))
    sku_scores: dict[str, tuple[float, str]] = {}

    for a in alias_rows:
        sku = a["sku"]
        if sku not in products_by_sku:
            continue
        alias_norm = a["normalized_alias"]
        sim = SequenceMatcher(None, norm_q, alias_norm).ratio()
        token_hits = sum(1 for t in q_tokens if t in alias_norm)
        token_score = (token_hits / max(1, len(q_tokens))) * 0.9 if token_hits else 0.0
        substr_score = 0.86 if (len(norm_q) >= 3 and (norm_q in alias_norm or alias_norm in norm_q)) else 0.0
        score = max(sim, token_score, substr_score) * float(a["confidence_weight"])
        if language_code and a["language_code"] == language_code:
            score = min(0.99, score + 0.03)
        if score >= 0.72:
            prev = sku_scores.get(sku)
            if not prev or score > prev[0]:
                sku_scores[sku] = (score, a["alias_text"])

    for sku, prod in products_by_sku.items():
        name_norm = normalize_unicode_text(prod["name"])
        sim = SequenceMatcher(None, norm_q, name_norm).ratio()
        token_hits = sum(1 for t in q_tokens if t in name_norm)
        token_score = (token_hits / max(1, len(q_tokens))) * 0.88 if token_hits else 0.0
        score = max(sim, token_score)
        if score >= 0.72:
            prev = sku_scores.get(sku)
            if not prev or score > prev[0]:
                sku_scores[sku] = (score, prod["name"])

    if not sku_scores:
        return {
            "status": "NOT_FOUND",
            "confidence": 0.0,
            "needs_human_review": True,
            "candidates": [],
            "message": f"No product in the catalogue matched '{query}'.",
        }

    ranked = sorted(sku_scores.items(), key=lambda kv: kv[1][0], reverse=True)
    top_sku, (top_score, top_alias) = ranked[0]
    close_candidates = [
        products_by_sku[s]
        for s, (sc, _) in ranked
        if sc >= top_score - 0.08
    ]

    if len(close_candidates) > 1 and not has_size_hint:
        return {
            "status": "AMBIGUOUS",
            "confidence": round(top_score, 3),
            "needs_human_review": True,
            "matched_alias": top_alias,
            "candidates": close_candidates,
            "message": f"Multiple products closely match '{query}'. Please select exact SKU / pack size.",
        }

    prod = products_by_sku[top_sku]
    return {
        "status": "RESOLVED",
        "sku": prod["sku"],
        "product": prod,
        "matched_alias": top_alias,
        "confidence": round(top_score, 3),
        "needs_human_review": top_score < 0.82,
        "candidates": [prod],
        "message": f"Matched '{query}' to {prod['sku']} ({prod['name']}) with confidence {top_score:.2f}.",
    }


def validate_quantity_and_unit(
    sku: str,
    quantity: float,
    unit: str,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    if quantity is None or not math.isfinite(quantity) or quantity <= 0:
        return {
            "status": "INVALID_QUANTITY",
            "message": "Quantity must be a positive finite number greater than zero.",
        }

    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT * FROM products WHERE sku = ? AND is_active = 1", (sku.upper(),)).fetchone()
    finally:
        conn.close()
    if not row:
        return {"status": "INVALID_SKU", "message": f"Active SKU '{sku}' not found."}

    norm_unit = normalize_unit(unit or row["unit"])
    allowed = [normalize_unit(u) for u in json.loads(row["allowed_units_json"])]
    if norm_unit not in allowed:
        return {
            "status": "INVALID_PACK_UNIT",
            "message": f"Unit '{unit}' is invalid for {row['name']} ({row['sku']}). Accepted unit: {row['unit']} ({row['pack_size']:g}).",
            "expected_unit": row["unit"],
        }

    if bool(row["requires_whole_units"]) and float(quantity) != int(quantity):
        return {
            "status": "INVALID_QUANTITY",
            "message": f"{row['name']} must be ordered in whole {row['unit']}, not fractional quantities ({quantity}).",
        }

    min_q = float(row["min_order_qty"])
    max_q = float(row["max_order_qty"])
    if quantity < min_q:
        return {
            "status": "BELOW_MIN_ORDER",
            "message": f"Minimum order quantity for {row['name']} is {min_q:g} {row['unit']}.",
        }
    if quantity > max_q:
        return {
            "status": "ABOVE_MAX_ORDER",
            "message": f"Maximum single-order limit for {row['name']} is {max_q:g} {row['unit']}.",
        }

    return {
        "status": "VALID",
        "sku": row["sku"],
        "quantity": float(quantity),
        "unit": row["unit"],
    }
