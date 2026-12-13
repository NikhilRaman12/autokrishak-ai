from __future__ import annotations

import json
import math
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.config import DEFAULT_DB_PATH, DEFAULT_LIVE_MODEL, DEFAULT_TEXT_MODEL
from app.db.connection import get_connection


def compute_descriptive_analytics(
    *,
    distributor_id: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    state_code: str | None = None,
    district: str | None = None,
    warehouse_code: str | None = None,
    crop_code: str | None = None,
    category: str | None = None,
    order_status: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Compute real operational descriptive analytics directly from database records with optional filters."""
    conn = get_connection(db_path)
    try:
        where_parts: list[str] = []
        params_o: list[Any] = []
        if distributor_id:
            where_parts.append("distributor_id = ?")
            params_o.append(distributor_id)
        if date_from:
            where_parts.append("SUBSTR(created_at, 1, 10) >= ?")
            params_o.append(date_from)
        if date_to:
            where_parts.append("SUBSTR(created_at, 1, 10) <= ?")
            params_o.append(date_to)
        if state_code:
            where_parts.append("state_code = ?")
            params_o.append(state_code.upper())
        if district:
            where_parts.append("LOWER(district) = ?")
            params_o.append(district.strip().lower())
        if crop_code:
            where_parts.append("crop_code = ?")
            params_o.append(crop_code.upper())
        if order_status:
            where_parts.append("status = ?")
            params_o.append(order_status.upper())

        where_o = f"WHERE {' AND '.join(where_parts)}" if where_parts else ""
        orders = [dict(r) for r in conn.execute(f"SELECT * FROM orders {where_o} ORDER BY created_at", params_o).fetchall()]

        # Optional category filter on items
        all_order_ids = [o["order_id"] for o in orders]
        items: list[dict[str, Any]] = []
        if all_order_ids:
            placeholders = ",".join("?" for _ in all_order_ids)
            item_sql = f"SELECT * FROM order_items WHERE order_id IN ({placeholders})"
            item_params: list[Any] = list(all_order_ids)
            if category and category.lower() != "all":
                item_sql += " AND LOWER(category) = ?"
                item_params.append(category.strip().lower())
            items = [dict(r) for r in conn.execute(item_sql, item_params).fetchall()]
            if category and category.lower() != "all":
                matched_oids = {it["order_id"] for it in items}
                orders = [o for o in orders if o["order_id"] in matched_oids]

        inv_where = ["1=1"]
        inv_params: list[Any] = []
        if distributor_id:
            inv_where.append("i.distributor_id = ?")
            inv_params.append(distributor_id)
        if warehouse_code:
            inv_where.append("i.warehouse_code = ?")
            inv_params.append(warehouse_code)
        if state_code:
            inv_where.append("w.state_code = ?")
            inv_params.append(state_code.upper())
        if category and category.lower() != "all":
            inv_where.append("LOWER(p.category) = ?")
            inv_params.append(category.strip().lower())

        inventory = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT i.*, p.name AS product_name, p.category, w.state_code
                FROM inventory i
                JOIN products p ON p.sku = i.sku
                JOIN warehouses w ON w.warehouse_code = i.warehouse_code
                WHERE {' AND '.join(inv_where)}
                """,
                inv_params,
            ).fetchall()
        ]

        ful_where = ["1=1"]
        ful_params: list[Any] = []
        if distributor_id:
            ful_where.append("distributor_id = ?")
            ful_params.append(distributor_id)
        if warehouse_code:
            ful_where.append("warehouse_code = ?")
            ful_params.append(warehouse_code)
        fulfilments = [
            dict(r)
            for r in conn.execute(f"SELECT * FROM fulfilments WHERE {' AND '.join(ful_where)}", ful_params).fetchall()
        ]

        app_where = "WHERE distributor_id = ?" if distributor_id else ""
        approvals = [
            dict(r)
            for r in conn.execute(f"SELECT * FROM order_approvals {app_where}", (distributor_id,) if distributor_id else ()).fetchall()
        ]

        dealers_where = ["deleted_at IS NULL"]
        dealers_params: list[Any] = []
        if distributor_id:
            dealers_where.append("distributor_id = ?")
            dealers_params.append(distributor_id)
        if state_code:
            dealers_where.append("state_code = ?")
            dealers_params.append(state_code.upper())
        dealers = [
            dict(r)
            for r in conn.execute(f"SELECT * FROM dealers WHERE {' AND '.join(dealers_where)}", dealers_params).fetchall()
        ]

        today_prefix = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        orders_today = sum(1 for o in orders if str(o["created_at"]).startswith(today_prefix))
        pending_approvals = sum(1 for o in orders if o["status"] == "PENDING_APPROVAL")
        confirmed_orders = sum(1 for o in orders if o["status"] in {"APPROVED", "CONFIRMED"})
        needs_clarification = sum(1 for o in orders if o["status"] == "NEEDS_CLARIFICATION")
        active_retailers = sum(1 for d in dealers if d["status"] == "ACTIVE")
        hold_retailers = sum(1 for d in dealers if d["status"] == "HOLD")

        stock_exceptions = [
            {
                "sku": r["sku"],
                "product_name": r["product_name"],
                "category": r["category"],
                "warehouse_code": r["warehouse_code"],
                "available_qty": float(r["available_qty"]),
                "reserved_qty": float(r["reserved_qty"]),
                "reorder_threshold": float(r["reorder_threshold"]),
                "status": "OUT_OF_STOCK" if float(r["available_qty"]) <= 0 else "LOW_STOCK",
            }
            for r in inventory
            if float(r["available_qty"]) <= float(r["reorder_threshold"])
        ]
        stock_out_count = sum(1 for s in stock_exceptions if s["status"] == "OUT_OF_STOCK")
        backorders = sum(1 for it in items if float(it["backorder_qty"]) > 0)

        orders_by_day: dict[str, int] = defaultdict(int)
        value_by_day: dict[str, float] = defaultdict(float)
        orders_by_state: dict[str, dict[str, Any]] = {}
        orders_by_district: dict[str, int] = defaultdict(int)
        orders_by_crop: dict[str, dict[str, Any]] = {}
        status_counts: dict[str, int] = defaultdict(int)
        dealer_activity: dict[str, dict[str, Any]] = {}

        total_gmv = Decimal("0.00")
        for o in orders:
            day = str(o["created_at"])[:10]
            orders_by_day[day] += 1
            val = Decimal(str(o["grand_total_inr"]))
            value_by_day[day] += float(val)
            if o["status"] not in {"CANCELLED", "REJECTED"}:
                total_gmv += val

            st = o["state_code"]
            if st not in orders_by_state:
                orders_by_state[st] = {"state_code": st, "order_count": 0, "order_value_inr": 0.0}
            orders_by_state[st]["order_count"] += 1
            orders_by_state[st]["order_value_inr"] = round(orders_by_state[st]["order_value_inr"] + float(val), 2)

            orders_by_district[f"{o['district']} ({o['state_code']})"] += 1
            crop_key = o["crop_code"] or "UNSPECIFIED"
            if crop_key not in orders_by_crop:
                orders_by_crop[crop_key] = {"crop_code": crop_key, "order_count": 0, "order_value_inr": 0.0}
            orders_by_crop[crop_key]["order_count"] += 1
            orders_by_crop[crop_key]["order_value_inr"] = round(orders_by_crop[crop_key]["order_value_inr"] + float(val), 2)

            status_counts[o["status"]] += 1

            dc = o["dealer_code"]
            if dc not in dealer_activity:
                dealer_activity[dc] = {
                    "dealer_code": dc,
                    "dealer_name": o["dealer_name"],
                    "order_count": 0,
                    "total_value_inr": 0.0,
                }
            dealer_activity[dc]["order_count"] += 1
            dealer_activity[dc]["total_value_inr"] = round(dealer_activity[dc]["total_value_inr"] + float(val), 2)

        sku_demand: dict[str, dict[str, Any]] = {}
        for it in items:
            sku = it["sku"]
            if sku not in sku_demand:
                sku_demand[sku] = {
                    "sku": sku,
                    "product_name": it["product_name"],
                    "requested_qty": 0.0,
                    "allocated_qty": 0.0,
                    "backorder_qty": 0.0,
                }
            sku_demand[sku]["requested_qty"] += float(it["requested_qty"])
            sku_demand[sku]["allocated_qty"] += float(it["allocated_qty"])
            sku_demand[sku]["backorder_qty"] += float(it["backorder_qty"])

        partial_count = sum(1 for o in orders if o["status"] == "PARTIALLY_FULFILLED" or bool(o["is_partial_proposal"]))
        partial_rate = round((partial_count / len(orders)) * 100.0, 2) if orders else 0.0
        clarification_rate = round((needs_clarification / len(orders)) * 100.0, 2) if orders else 0.0

        order_created = {o["order_id"]: o["created_at"] for o in orders}
        approval_hours: list[float] = []
        for ap in approvals:
            c_ts = order_created.get(ap["order_id"])
            if not c_ts:
                continue
            try:
                dt1 = datetime.fromisoformat(c_ts.replace("Z", "+00:00"))
                dt2 = datetime.fromisoformat(ap["decided_at"].replace("Z", "+00:00"))
                approval_hours.append(max(0.0, (dt2 - dt1).total_seconds() / 3600.0))
            except Exception:
                pass
        avg_approval_hours = round(sum(approval_hours) / len(approval_hours), 2) if approval_hours else None

        fulfilment_breakdown: dict[str, int] = defaultdict(int)
        pending_fulfilment = 0
        for f in fulfilments:
            fulfilment_breakdown[f["status"]] += 1
            if f["status"] in {"PENDING", "DISPATCH_PREPARED", "IN_TRANSIT", "BACKORDERED"}:
                pending_fulfilment += 1

        # Operational exceptions feed built strictly from database records
        exceptions: list[dict[str, Any]] = []
        for o in orders:
            if o["status"] == "PENDING_APPROVAL":
                exceptions.append({
                    "id": f"EXC-ORD-{o['order_id']}",
                    "severity": "WARNING",
                    "type": "PENDING_APPROVAL",
                    "title": f"Order {o['order_ref']} awaiting manager approval",
                    "subtitle": f"{o['dealer_name']} ({o['state_code']}) • ₹{o['grand_total_inr']}",
                    "entity_type": "ORDER",
                    "entity_id": o["order_id"],
                    "target_tab": "orders",
                })
            elif o["status"] == "NEEDS_CLARIFICATION":
                exceptions.append({
                    "id": f"EXC-CLR-{o['order_id']}",
                    "severity": "INFO",
                    "type": "NEEDS_CLARIFICATION",
                    "title": f"Order {o['order_ref']} requires product clarification",
                    "subtitle": f"{o['dealer_name']} ({o['source_language']})",
                    "entity_type": "ORDER",
                    "entity_id": o["order_id"],
                    "target_tab": "orders",
                })
        for s in stock_exceptions:
            exceptions.append({
                "id": f"EXC-INV-{s['warehouse_code']}-{s['sku']}",
                "severity": "CRITICAL" if s["status"] == "OUT_OF_STOCK" else "WARNING",
                "type": s["status"],
                "title": f"{s['product_name']} ({s['status'].replace('_', ' ')})",
                "subtitle": f"{s['warehouse_code']} • Available {s['available_qty']} / Threshold {s['reorder_threshold']}",
                "entity_type": "INVENTORY",
                "entity_id": s["sku"],
                "target_tab": "inventory",
            })
        for d in dealers:
            if d["status"] == "HOLD":
                exceptions.append({
                    "id": f"EXC-DLR-{d['dealer_code']}",
                    "severity": "CRITICAL",
                    "type": "DEALER_HOLD",
                    "title": f"Dealer {d['business_name']} on credit/compliance HOLD",
                    "subtitle": f"{d['dealer_code']} • {d['district']}, {d['state_code']}",
                    "entity_type": "DEALER",
                    "entity_id": d["dealer_code"],
                    "target_tab": "dealers",
                })

        return {
            "data_notice": "Measured metrics computed directly from persisted database records. Seeded records are labelled synthetic demo data.",
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "kpis": {
                "total_orders": len(orders),
                "orders_today": orders_today,
                "pending_approvals": pending_approvals,
                "confirmed_orders": confirmed_orders,
                "pending_fulfilment": pending_fulfilment,
                "needs_clarification": needs_clarification,
                "inventory_exceptions_count": len(stock_exceptions),
                "stock_out_count": stock_out_count,
                "active_retailers": active_retailers,
                "hold_retailers": hold_retailers,
                "backorder_lines": backorders,
                "partial_fulfilment_rate_pct": partial_rate,
                "order_correction_rate_pct": clarification_rate,
                "avg_approval_hours": avg_approval_hours,
                "total_order_value_inr": str(total_gmv.quantize(Decimal("0.01"))),
            },
            "orders_per_day": [
                {"date": d, "order_count": orders_by_day[d], "order_value_inr": round(value_by_day[d], 2)}
                for d in sorted(orders_by_day)
            ],
            "orders_by_state": sorted(orders_by_state.values(), key=lambda x: x["order_count"], reverse=True),
            "orders_by_district": [{"district": k, "order_count": v} for k, v in sorted(orders_by_district.items())],
            "orders_by_crop": sorted(orders_by_crop.values(), key=lambda x: x["order_count"], reverse=True),
            "order_status_counts": dict(status_counts),
            "fulfilment_status_counts": dict(fulfilment_breakdown),
            "sku_demand": sorted(sku_demand.values(), key=lambda x: x["requested_qty"], reverse=True),
            "inventory_exceptions": stock_exceptions,
            "inventory_risk_matrix": sorted(
                [
                    {
                        "sku": r["sku"],
                        "product_name": r["product_name"],
                        "category": r["category"],
                        "warehouse_code": r["warehouse_code"],
                        "available_qty": float(r["available_qty"]),
                        "reserved_qty": float(r["reserved_qty"]),
                        "reorder_threshold": float(r["reorder_threshold"]),
                        "risk_level": (
                            "OUT_OF_STOCK"
                            if float(r["available_qty"]) <= 0
                            else "LOW_STOCK"
                            if float(r["available_qty"]) <= float(r["reorder_threshold"])
                            else "HEALTHY"
                        ),
                    }
                    for r in inventory
                ],
                key=lambda x: (0 if x["risk_level"] == "OUT_OF_STOCK" else 1 if x["risk_level"] == "LOW_STOCK" else 2, x["available_qty"]),
            ),
            "dealer_activity": sorted(dealer_activity.values(), key=lambda x: x["total_value_inr"], reverse=True),
            "exceptions": exceptions[:25],
        }
    finally:
        conn.close()


def compute_agent_telemetry(
    *,
    distributor_id: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Compute real AI agent execution telemetry and sanitized traces from conversations & audit_events."""
    conn = get_connection(db_path)
    try:
        where_c = "WHERE distributor_id = ?" if distributor_id else ""
        params_c = (distributor_id,) if distributor_id else ()
        convs = [dict(r) for r in conn.execute(f"SELECT * FROM conversations {where_c} ORDER BY updated_at DESC", params_c).fetchall()]

        conv_ids = [c["conversation_id"] for c in convs]
        messages: list[dict[str, Any]] = []
        if conv_ids:
            placeholders = ",".join("?" for _ in conv_ids)
            messages = [
                dict(r)
                for r in conn.execute(
                    f"SELECT * FROM conversation_messages WHERE conversation_id IN ({placeholders}) ORDER BY id DESC",
                    conv_ids,
                ).fetchall()
            ]

        node_counts: dict[str, int] = defaultdict(int)
        node_failures = 0
        total_node_steps = 0
        language_dist: dict[str, int] = defaultdict(int)
        traces: list[dict[str, Any]] = []

        for c in convs:
            language_dist[c["detected_language"]] += 1

        conv_map = {c["conversation_id"]: c for c in convs}
        for m in messages:
            if m["role"] != "assistant":
                continue
            meta = json.loads(m.get("metadata_json") or "{}")
            trace_nodes = meta.get("node_trace") or []
            for n in trace_nodes:
                node_name = str(n.get("node", "Unknown"))
                node_status = str(n.get("status", "OK"))
                node_counts[node_name] += 1
                total_node_steps += 1
                if "ERROR" in node_status or "BLOCKED" in node_status or "FAILED" in node_status:
                    node_failures += 1

            c = conv_map.get(m["conversation_id"], {})
            traces.append({
                "trace_id": f"TRC-{m['id']}",
                "conversation_id": m["conversation_id"],
                "dealer_code": c.get("dealer_code"),
                "state_code": c.get("state_code"),
                "detected_language": m["language_code"],
                "channel": c.get("channel", "TEXT"),
                "current_node": c.get("current_node", "AuditNode"),
                "node_count": len(trace_nodes),
                "nodes": trace_nodes,
                "created_at": m["created_at"],
            })

        total_exec = len(traces)
        error_rate = round((node_failures / max(1, total_node_steps)) * 100.0, 2) if total_node_steps else 0.0

        return {
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "models": {
                "text_model": DEFAULT_TEXT_MODEL,
                "live_model": DEFAULT_LIVE_MODEL,
            },
            "summary": {
                "total_conversations": len(convs),
                "total_executions": total_exec,
                "successful_executions": max(0, total_exec - sum(1 for t in traces if any("ERROR" in str(n.get("status", "")) for n in t["nodes"]))),
                "failed_executions": sum(1 for t in traces if any("ERROR" in str(n.get("status", "")) for n in t["nodes"])),
                "total_node_steps": total_node_steps,
                "node_error_rate_pct": error_rate,
            },
            "language_distribution": [{"language_code": k, "count": v} for k, v in sorted(language_dist.items())],
            "node_statistics": [{"node": k, "count": v} for k, v in sorted(node_counts.items())],
            "traces": traces[:40],
        }
    finally:
        conn.close()


def evaluate_forecasting_readiness(
    *,
    series: list[float] | None = None,
    distributor_id: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """
    Forecasting-ready baseline comparison module.
    Uses chronological train/test splits (never random splits, zero target leakage)
    comparing Naive Last-Value vs Moving-Average baseline across MAE, RMSE, WAPE, and Bias.
    """
    if series is None:
        conn = get_connection(db_path)
        try:
            where = "WHERE o.distributor_id = ?" if distributor_id else ""
            params = (distributor_id,) if distributor_id else ()
            rows = conn.execute(
                f"""
                SELECT SUBSTR(o.created_at, 1, 10) AS day, COALESCE(SUM(oi.requested_qty), 0) AS qty
                FROM orders o
                JOIN order_items oi ON oi.order_id = o.order_id
                {where}
                GROUP BY day
                ORDER BY day ASC
                """,
                params,
            ).fetchall()
            series = [float(r["qty"]) for r in rows]
        finally:
            conn.close()

    if len(series) < 8:
        return {
            "status": "INSUFFICIENT_HISTORY",
            "is_production_forecast": False,
            "observations_count": len(series),
            "minimum_required": 8,
            "candidate_features": [
                "historical_sku_demand",
                "calendar_season",
                "state_and_district",
                "crop_season",
                "previous_order_frequency",
                "stock_availability",
                "supplier_lead_time",
            ],
            "message": (
                f"Only {len(series)} historical daily observation(s) present (minimum 8 required for chronological train/test evaluation). "
                "Synthetic demo records are never presented as a validated national demand model."
            ),
        }

    split_idx = max(4, int(len(series) * 0.75))
    train = series[:split_idx]
    test = series[split_idx:]

    naive_preds = [train[-1]] + test[:-1]
    ma_preds: list[float] = []
    history = list(train)
    for actual in test:
        window = history[-3:]
        ma_preds.append(sum(window) / len(window))
        history.append(actual)

    def _metrics(actuals: list[float], preds: list[float]) -> dict[str, float]:
        n = len(actuals)
        abs_errs = [abs(a - p) for a, p in zip(actuals, preds)]
        sq_errs = [(a - p) ** 2 for a, p in zip(actuals, preds)]
        signed_errs = [p - a for a, p in zip(actuals, preds)]
        sum_actual = sum(abs(a) for a in actuals)
        mae = round(sum(abs_errs) / n, 4)
        rmse = round(math.sqrt(sum(sq_errs) / n), 4)
        wape = round((sum(abs_errs) / sum_actual) * 100.0, 2) if sum_actual > 0 else 0.0
        bias = round(sum(signed_errs) / n, 4)
        return {"mae": mae, "rmse": rmse, "wape_pct": wape, "forecast_bias": bias}

    return {
        "status": "BASELINE_EVALUATED",
        "is_production_forecast": False,
        "disclaimer": "Experimental chronological baseline evaluation only — not a validated national demand forecast.",
        "train_points": len(train),
        "test_points": len(test),
        "models": {
            "naive_persistence": _metrics(test, naive_preds),
            "moving_average_3": _metrics(test, ma_preds),
        },
    }
