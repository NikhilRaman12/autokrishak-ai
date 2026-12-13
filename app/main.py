from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1.router import router as v1_router
from app.config import (
    BASE_DIR,
    CORS_ORIGINS,
    DEFAULT_DB_PATH,
    DEFAULT_LIVE_MODEL,
    DEFAULT_VOICE_NAME,
)
from app.core.auth import authenticate_access_token, resolve_scoped_distributor
from app.core.middleware import ObservabilityAndSecurityMiddleware
from app.db.seed import init_db
from app.live_agent import run_gemini_live_bridge

FRONTEND_DIST = BASE_DIR / "frontend" / "dist"


def create_app(db_path: Path | str = DEFAULT_DB_PATH) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        init_db(db_path=db_path, seed=True)
        yield

    application = FastAPI(
        title="AutoKirshak-AI Enterprise API",
        description=(
            "India Multilingual Agentic Agricultural Input Distributor Operations Platform "
            "(English, Hindi, Telugu, Tamil, Marathi across 5 states)."
        ),
        version="2.0.0",
        lifespan=lifespan,
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/v1/docs",
        redoc_url="/api/v1/redoc",
    )

    application.state.db_path = db_path
    application.add_middleware(ObservabilityAndSecurityMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Correlation-ID"],
    )

    @application.exception_handler(HTTPException)
    async def http_exc_handler(request: Request, exc: HTTPException) -> JSONResponse:
        corr = getattr(request.state, "correlation_id", None)
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "ok": False,
                "error": {
                    "code": f"HTTP_{exc.status_code}",
                    "message": exc.detail,
                },
                "correlation_id": corr,
            },
        )

    @application.exception_handler(Exception)
    async def unhandled_exc_handler(request: Request, exc: Exception) -> JSONResponse:
        corr = getattr(request.state, "correlation_id", None)
        return JSONResponse(
            status_code=500,
            content={
                "ok": False,
                "error": {
                    "code": "INTERNAL_SERVER_ERROR",
                    "message": "An unexpected internal error occurred.",
                },
                "correlation_id": corr,
            },
        )

    application.include_router(v1_router)

    @application.websocket("/ws/live")
    async def websocket_live(websocket: WebSocket) -> None:
        await websocket.accept()
        try:
            init_raw = await websocket.receive_text()
            init_cfg = json.loads(init_raw) if init_raw else {}
            if init_cfg.get("type") != "start":
                await websocket.send_json(
                    {
                        "type": "session_status",
                        "status": "HANDSHAKE_ERROR",
                        "live": False,
                        "fallback_to_text": True,
                        "message": "Expected 'start' handshake.",
                    }
                )
                await websocket.close(code=4400)
                return

            auth_header = websocket.headers.get("authorization", "")
            header_token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
            raw_token = (
                header_token
                or str(websocket.query_params.get("token") or "").strip()
                or str(init_cfg.get("token") or "").strip()
            )
            try:
                current_user = authenticate_access_token(raw_token, db_path=db_path)
            except HTTPException as auth_exc:
                await websocket.send_json(
                    {
                        "type": "session_status",
                        "status": "AUTH_REQUIRED",
                        "live": False,
                        "fallback_to_text": True,
                        "message": auth_exc.detail,
                    }
                )
                await websocket.close(code=4401)
                return

            if not current_user.has_permission("conversations:use"):
                await websocket.send_json(
                    {
                        "type": "session_status",
                        "status": "FORBIDDEN",
                        "live": False,
                        "fallback_to_text": True,
                        "message": "Role lacks conversations:use permission for live voice sessions.",
                    }
                )
                await websocket.close(code=4403)
                return

            try:
                scoped_distributor = resolve_scoped_distributor(current_user, init_cfg.get("distributor_id"))
            except HTTPException as tenant_exc:
                await websocket.send_json(
                    {
                        "type": "session_status",
                        "status": "TENANT_FORBIDDEN",
                        "live": False,
                        "fallback_to_text": True,
                        "message": tenant_exc.detail,
                    }
                )
                await websocket.close(code=4403)
                return

            dealer_lock = (
                current_user.dealer_code
                if current_user.role_code == "RETAILER" and current_user.dealer_code
                else init_cfg.get("dealer_code")
            )

            await run_gemini_live_bridge(
                websocket,
                distributor_id=scoped_distributor,
                actor_user_id=current_user.user_id,
                actor_role=current_user.role_code,
                dealer_code_lock=dealer_lock,
                model_id=init_cfg.get("model") or DEFAULT_LIVE_MODEL,
                voice_name=init_cfg.get("voice") or DEFAULT_VOICE_NAME,
                ui_language=init_cfg.get("ui_language") or current_user.preferred_language,
                state_code=init_cfg.get("state_code") or current_user.preferred_state,
                conversation_id=init_cfg.get("conversation_id"),
                idempotency_key=init_cfg.get("idempotency_key"),
                resumption_handle=init_cfg.get("resumption_handle"),
                vad_mode=init_cfg.get("vad_mode") or "auto",
                client_factory=getattr(application.state, "live_client_factory", None),
                db_path=db_path,
            )
        except WebSocketDisconnect:
            return
        except Exception as exc:
            try:
                await websocket.send_json(
                    {
                        "type": "session_status",
                        "status": "WS_ERROR",
                        "live": False,
                        "fallback_to_text": True,
                        "message": str(exc),
                    }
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
                    "service": "AutoKirshak-AI Enterprise API",
                    "docs": "/api/v1/docs",
                    "message": "Frontend build not found yet. Run npm run build in frontend/.",
                }
            )

    return application


app = create_app()
