from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import BASE_DIR, DEFAULT_DB_PATH, DEFAULT_LIVE_MODEL, DEFAULT_VOICE_NAME, get_gemini_api_key
from app.db import init_db
from app.live_agent import demo_engine, run_gemini_live_bridge
from app.models import (
    ConfirmOrderRequest,
    DemoTurnRequest,
    OrderPreviewRequest,
    RoiInput,
)
from app.tools import (
    compute_roi,
    execute_confirmed_order,
    list_audit_logs,
    list_dealers,
    list_inventory,
    list_orders,
    lookup_product_catalogue,
    prepare_order_preview,
)

FRONTEND_DIST = BASE_DIR / "frontend" / "dist"


def create_app(db_path: Path | str = DEFAULT_DB_PATH) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        init_db(db_path=db_path, seed=True)
        yield

    application = FastAPI(
        title="Auto-Krishak API",
        description="Voice-Driven Agentic Operations for Agricultural Input Distribution",
        version="1.0.0",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.state.db_path = db_path

    @application.get("/api/health")
    def health() -> dict[str, Any]:
        has_key = bool(get_gemini_api_key())
        return {
            "status": "ok",
            "service": "auto-krishak",
            "live_model": DEFAULT_LIVE_MODEL,
            "voice_name": DEFAULT_VOICE_NAME,
            "api_key_configured": has_key,
            "synthetic_demo_data": True,
        }

    @application.get("/api/dashboard")
    def dashboard() -> dict[str, Any]:
        dealers = list_dealers(db_path)
        inventory = list_inventory(db_path)
        orders = list_orders(db_path)
        audits = list_audit_logs(limit=10, db_path=db_path)

        active_dealers = sum(1 for d in dealers if d["status"] == "ACTIVE")
        low_stock = [i for i in inventory if i["low_stock"]]
        total_revenue = round(sum(float(o["grand_total_inr"]) for o in orders), 2)
        pending_dispatches = sum(1 for o in orders if o.get("dispatch_status") in {"SCHEDULED", "LOADING", "IN_TRANSIT"})

        return {
            "kpis": {
                "total_dealers": len(dealers),
                "active_dealers": active_dealers,
                "total_skus": len(inventory),
                "low_stock_count": len(low_stock),
                "total_orders": len(orders),
                "pending_dispatches": pending_dispatches,
                "order_value_inr": total_revenue,
            },
            "low_stock_items": low_stock,
            "recent_orders": orders[:5],
            "recent_audits": audits[:5],
            "synthetic_data_notice": "All dealers, SKUs, inventory levels, and sample orders shown are synthetic demonstration data.",
        }

    @application.get("/api/dealers")
    def get_dealers() -> dict[str, Any]:
        return {"dealers": list_dealers(db_path), "is_synthetic": True}

    @application.get("/api/products")
    def get_products(category: str | None = None, search: str | None = None) -> dict[str, Any]:
        return lookup_product_catalogue(category=category, search=search, db_path=db_path)

    @application.get("/api/inventory")
    def get_inventory() -> dict[str, Any]:
        return {"inventory": list_inventory(db_path), "is_synthetic": True}

    @application.get("/api/orders")
    def get_orders() -> dict[str, Any]:
        return {"orders": list_orders(db_path), "is_synthetic": True}

    @application.get("/api/audit-logs")
    def get_audit_logs(limit: int = 100) -> dict[str, Any]:
        return {"audit_logs": list_audit_logs(limit=limit, db_path=db_path), "is_synthetic": True}

    @application.post("/api/orders/preview")
    def post_order_preview(req: OrderPreviewRequest) -> dict[str, Any]:
        res = prepare_order_preview(
            dealer_query=req.dealer_query,
            items=[it.model_dump() for it in req.items],
            delivery_location=req.delivery_location,
            delivery_date=req.delivery_date,
            priority=req.priority,
            notes=req.notes,
            idempotency_key=req.idempotency_key,
            db_path=db_path,
        )
        return res.model_dump()

    @application.post("/api/orders/confirm")
    def post_order_confirm(req: ConfirmOrderRequest) -> dict[str, Any]:
        res = execute_confirmed_order(
            confirmation_token=req.confirmation_token,
            dealer_confirmed=req.dealer_confirmed,
            confirmation_utterance=req.confirmation_utterance,
            idempotency_key=req.idempotency_key,
            db_path=db_path,
        )
        return res.model_dump()

    @application.post("/api/roi/calculate")
    def post_roi_calculate(req: RoiInput) -> dict[str, Any]:
        return compute_roi(req).model_dump()

    @application.post("/api/demo/turn")
    def post_demo_turn(req: DemoTurnRequest) -> dict[str, Any]:
        return demo_engine.handle_turn(req.session_id, req.utterance, db_path=db_path)

    @application.post("/api/demo/reset")
    def post_demo_reset(session_id: str = "demo-session-1") -> dict[str, str]:
        demo_engine.reset(session_id)
        return {"status": "reset", "session_id": session_id}

    @application.websocket("/ws/live")
    async def websocket_live(websocket: WebSocket) -> None:
        await websocket.accept()
        try:
            # Expect an initial JSON handshake config message from the client
            init_raw = await websocket.receive_text()
            init_cfg = json.loads(init_raw) if init_raw else {}
            if init_cfg.get("type") != "start":
                await websocket.send_json(
                    {"type": "session_status", "status": "HANDSHAKE_ERROR", "live": False, "message": "Expected 'start' handshake."}
                )
                return

            await run_gemini_live_bridge(
                websocket,
                api_key=init_cfg.get("api_key"),
                model_id=init_cfg.get("model") or DEFAULT_LIVE_MODEL,
                voice_name=init_cfg.get("voice") or DEFAULT_VOICE_NAME,
                db_path=db_path,
            )
        except WebSocketDisconnect:
            return
        except Exception as exc:
            try:
                await websocket.send_json(
                    {"type": "session_status", "status": "WS_ERROR", "live": False, "message": str(exc)}
                )
            except Exception:
                pass

    if FRONTEND_DIST.exists():
        assets_dir = FRONTEND_DIST / "assets"
        if assets_dir.exists():
            application.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @application.get("/{full_path:path}")
        def serve_spa(full_path: str):
            if full_path.startswith("api/") or full_path.startswith("ws/"):
                raise HTTPException(status_code=404, detail="Not found")
            target = FRONTEND_DIST / full_path
            if full_path and target.is_file():
                return FileResponse(str(target))
            return FileResponse(str(FRONTEND_DIST / "index.html"))
    else:
        @application.get("/")
        def root_status():
            return JSONResponse(
                {
                    "service": "Auto-Krishak API",
                    "message": "Frontend build not found yet. Run npm run build in frontend/.",
                }
            )

    return application


app = create_app()
