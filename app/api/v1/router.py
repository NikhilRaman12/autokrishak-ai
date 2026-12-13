from __future__ import annotations

import base64
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.agent.orchestrator import get_conversation_history, run_agent_turn
from app.config import (
    DEFAULT_DB_PATH,
    DEFAULT_LIVE_MODEL,
    DEFAULT_TEXT_MODEL,
    DEFAULT_VOICE_NAME,
    REFRESH_TOKEN_EXPIRE_DAYS,
    get_gemini_api_key,
)
from app.core.auth import (
    CurrentUser,
    get_current_user,
    require_permission,
    resolve_scoped_distributor,
)
from app.core.security import (
    ROLE_DEFINITIONS,
    create_access_token,
    create_refresh_token,
    decode_jwt,
    hash_password,
    hash_token,
    verify_password,
)
from app.db.connection import db_transaction, get_connection, new_id, utc_now_iso
from app.models import (
    ConversationTurnRequest,
    CropCalendarCreateRequest,
    DealerCreateRequest,
    DealerUpdateRequest,
    FulfilmentActionRequest,
    InventoryMovementRequest,
    LoginRequest,
    OrderApprovalRequest,
    OrderCancelRequest,
    OrderCreateRequest,
    PriceUpdateRequest,
    ProductAliasCreateRequest,
    ProductCreateRequest,
    RefreshTokenRequest,
    RoiInput,
    RoiOutput,
    StateCropConfigUpdate,
    UserCreateRequest,
    UserPreferencesUpdate,
)
from app.services.analytics_service import (
    compute_agent_telemetry,
    compute_descriptive_analytics,
    evaluate_forecasting_readiness,
)
from app.services.audit_service import query_audit_events, record_audit_event
from app.services.dealer_service import create_dealer, list_dealers, update_dealer
from app.services.domain_service import (
    create_crop_calendar,
    list_crop_calendars,
    list_crops_with_profiles,
    list_districts,
    list_languages,
    list_states,
    update_state_crop_profile,
)
from app.services.fulfilment_service import advance_fulfilment, list_fulfilments
from app.services.gemini_service import gemini_circuit_breaker
from app.services.inventory_service import (
    list_inventory,
    list_inventory_movements,
    list_warehouses,
    record_inventory_movement,
)
from app.services.order_service import (
    approve_or_reject_order,
    cancel_order,
    get_order_detail,
    list_orders,
    validate_and_stage_order,
)
from app.services.pricing_service import (
    calculate_order_quote,
    list_price_history,
    list_product_prices,
    update_product_price,
)
from app.services.product_resolution_service import (
    add_product_alias,
    create_product,
    list_products,
    resolve_product_phrase,
)

router = APIRouter(prefix="/api/v1")


def _db(request: Request) -> Path | str:
    return getattr(request.app.state, "db_path", DEFAULT_DB_PATH)


def _corr(request: Request) -> str | None:
    return getattr(request.state, "correlation_id", None)


def _ok(data: Any, request: Request, meta: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "ok": True,
        "data": data,
        "meta": {"correlation_id": _corr(request), **(meta or {})},
    }


# ---------------------------------------------------------------------------
# 1. /api/v1/health
# ---------------------------------------------------------------------------
@router.get("/health", tags=["Health"])
def v1_health(request: Request) -> dict[str, Any]:
    db_ok = False
    try:
        conn = get_connection(_db(request))
        conn.execute("SELECT 1").fetchone()
        conn.close()
        db_ok = True
    except Exception:
        db_ok = False

    has_key = bool(get_gemini_api_key())
    return _ok(
        {
            "status": "ok" if db_ok else "degraded",
            "service": "autokirshak-ai",
            "version": "2.0.0",
            "database_ready": db_ok,
            "gemini": {
                "api_key_configured": has_key,
                "text_model": DEFAULT_TEXT_MODEL,
                "live_model": DEFAULT_LIVE_MODEL,
                "voice_name": DEFAULT_VOICE_NAME,
                "circuit_breaker_state": gemini_circuit_breaker.state(),
                "mode": "GEMINI_ENABLED" if has_key else "DETERMINISTIC_ADAPTER",
            },
            "synthetic_demo_data": True,
        },
        request,
    )


# ---------------------------------------------------------------------------
# 2. /api/v1/auth
# ---------------------------------------------------------------------------
@router.post("/auth/login", tags=["Auth"])
def login(req: LoginRequest, request: Request) -> dict[str, Any]:
    db_path = _db(request)
    conn = get_connection(db_path)
    try:
        user = conn.execute(
            "SELECT * FROM users WHERE (username = ? OR email = ?) AND is_active = 1",
            (req.username.strip(), req.username.strip()),
        ).fetchone()
        if not user or not verify_password(req.password, user["password_hash"]):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid username or password.",
            )
        du = conn.execute(
            "SELECT distributor_id, dealer_code FROM distributor_users WHERE user_id = ? AND is_primary = 1",
            (user["id"],),
        ).fetchone()
        perms = [
            r["permission_code"]
            for r in conn.execute(
                "SELECT permission_code FROM role_permissions WHERE role_code = ?",
                (user["role_code"],),
            ).fetchall()
        ]
    finally:
        conn.close()

    dist_id = du["distributor_id"] if du else None
    dealer_code = du["dealer_code"] if du else None
    session_id = new_id("SES")
    access_token = create_access_token(
        user_id=user["id"],
        username=user["username"],
        role_code=user["role_code"],
        distributor_id=dist_id,
        dealer_code=dealer_code,
    )
    refresh_token = create_refresh_token(user_id=user["id"], session_id=session_id)
    expires_at = (datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")

    with db_transaction(db_path) as tconn:
        tconn.execute(
            "INSERT INTO user_sessions (session_id, user_id, refresh_token_hash, expires_at, revoked, created_at) VALUES (?, ?, ?, ?, 0, ?)",
            (session_id, user["id"], hash_token(refresh_token), expires_at, utc_now_iso()),
        )
        record_audit_event(
            tconn,
            action="USER_LOGIN",
            entity_type="USER",
            entity_id=user["id"],
            status="SUCCESS",
            distributor_id=dist_id,
            actor_user_id=user["id"],
            actor_role=user["role_code"],
            correlation_id=_corr(request),
            details={"username": user["username"]},
        )

    return _ok(
        {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "user": {
                "user_id": user["id"],
                "username": user["username"],
                "full_name": user["full_name"],
                "role_code": user["role_code"],
                "distributor_id": dist_id,
                "dealer_code": dealer_code,
                "preferred_language": user["preferred_language"],
                "preferred_state": user["preferred_state"],
                "permissions": perms,
            },
        },
        request,
    )


@router.post("/auth/refresh", tags=["Auth"])
def refresh_auth_token(req: RefreshTokenRequest, request: Request) -> dict[str, Any]:
    try:
        payload = decode_jwt(req.refresh_token)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=f"Invalid refresh token: {exc}") from exc
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Refresh token required.")

    db_path = _db(request)
    conn = get_connection(db_path)
    try:
        ses = conn.execute(
            "SELECT * FROM user_sessions WHERE session_id = ? AND revoked = 0",
            (payload["sid"],),
        ).fetchone()
        if not ses or ses["refresh_token_hash"] != hash_token(req.refresh_token):
            raise HTTPException(status_code=401, detail="Refresh session revoked or invalid.")
        user = conn.execute("SELECT * FROM users WHERE id = ? AND is_active = 1", (payload["sub"],)).fetchone()
        if not user:
            raise HTTPException(status_code=401, detail="User inactive.")
        du = conn.execute(
            "SELECT distributor_id, dealer_code FROM distributor_users WHERE user_id = ? AND is_primary = 1",
            (user["id"],),
        ).fetchone()
    finally:
        conn.close()

    access_token = create_access_token(
        user_id=user["id"],
        username=user["username"],
        role_code=user["role_code"],
        distributor_id=du["distributor_id"] if du else None,
        dealer_code=du["dealer_code"] if du else None,
    )
    return _ok({"access_token": access_token, "token_type": "bearer"}, request)


@router.post("/auth/logout", tags=["Auth"])
def logout(req: RefreshTokenRequest, request: Request, user: CurrentUser = Depends(get_current_user)) -> dict[str, Any]:
    try:
        payload = decode_jwt(req.refresh_token)
        sid = payload.get("sid")
    except Exception:
        sid = None
    if sid:
        with db_transaction(_db(request)) as conn:
            conn.execute("UPDATE user_sessions SET revoked = 1 WHERE session_id = ? AND user_id = ?", (sid, user.user_id))
    return _ok({"logged_out": True}, request)


@router.get("/auth/me", tags=["Auth"])
def auth_me(request: Request, user: CurrentUser = Depends(get_current_user)) -> dict[str, Any]:
    return _ok({"user": user.to_dict(), "roles_catalog": ROLE_DEFINITIONS}, request)


# ---------------------------------------------------------------------------
# 3. /api/v1/users
# ---------------------------------------------------------------------------
@router.get("/users", tags=["Users"])
def get_users(
    request: Request,
    user: CurrentUser = Depends(require_permission("users:manage")),
) -> dict[str, Any]:
    conn = get_connection(_db(request))
    try:
        if user.is_platform_admin():
            rows = conn.execute(
                """
                SELECT u.id, u.username, u.full_name, u.email, u.phone, u.role_code,
                       u.preferred_language, u.preferred_state, u.is_active, du.distributor_id, du.dealer_code
                FROM users u
                LEFT JOIN distributor_users du ON du.user_id = u.id AND du.is_primary = 1
                ORDER BY u.role_code, u.username
                """
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT u.id, u.username, u.full_name, u.email, u.phone, u.role_code,
                       u.preferred_language, u.preferred_state, u.is_active, du.distributor_id, du.dealer_code
                FROM users u
                JOIN distributor_users du ON du.user_id = u.id AND du.distributor_id = ?
                ORDER BY u.role_code, u.username
                """,
                (user.distributor_id,),
            ).fetchall()
        return _ok({"users": [dict(r) for r in rows], "roles": ROLE_DEFINITIONS}, request)
    finally:
        conn.close()


@router.post("/users", tags=["Users"])
def create_user(
    req: UserCreateRequest,
    request: Request,
    user: CurrentUser = Depends(require_permission("users:manage")),
) -> dict[str, Any]:
    dist_id = resolve_scoped_distributor(user, req.distributor_id)
    if req.role_code == "PLATFORM_ADMIN" and not user.is_platform_admin():
        raise HTTPException(status_code=403, detail="Only Platform Administrator can create PLATFORM_ADMIN accounts.")
    uid = new_id("USR")
    now = utc_now_iso()
    with db_transaction(_db(request)) as conn:
        exists = conn.execute("SELECT 1 FROM users WHERE username = ? OR email = ?", (req.username, req.email)).fetchone()
        if exists:
            raise HTTPException(status_code=409, detail="Username or email already exists.")
        conn.execute(
            """
            INSERT INTO users (id, username, full_name, email, phone, password_hash, role_code, preferred_language, preferred_state, is_active, provenance, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 'USER_ENTERED', ?, ?)
            """,
            (uid, req.username, req.full_name, req.email, req.phone, hash_password(req.password), req.role_code, req.preferred_language, req.preferred_state, now, now),
        )
        conn.execute(
            "INSERT INTO distributor_users (user_id, distributor_id, dealer_code, is_primary, created_at) VALUES (?, ?, ?, 1, ?)",
            (uid, dist_id, req.dealer_code, now),
        )
        record_audit_event(
            conn,
            action="CREATE_USER",
            entity_type="USER",
            entity_id=uid,
            status="CREATED",
            distributor_id=dist_id,
            actor_user_id=user.user_id,
            actor_role=user.role_code,
            details={"username": req.username, "role_code": req.role_code},
            provenance="USER_ENTERED",
        )
    return _ok({"user_id": uid, "username": req.username, "role_code": req.role_code, "distributor_id": dist_id}, request)


@router.patch("/users/me/preferences", tags=["Users"])
def update_my_preferences(
    req: UserPreferencesUpdate,
    request: Request,
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, Any]:
    with db_transaction(_db(request)) as conn:
        if req.preferred_language:
            conn.execute(
                "UPDATE users SET preferred_language = ?, updated_at = ? WHERE id = ?",
                (req.preferred_language, utc_now_iso(), user.user_id),
            )
        if req.preferred_state:
            conn.execute(
                "UPDATE users SET preferred_state = ?, updated_at = ? WHERE id = ?",
                (req.preferred_state, utc_now_iso(), user.user_id),
            )
    return _ok({"updated": True, "preferred_language": req.preferred_language, "preferred_state": req.preferred_state}, request)


# ---------------------------------------------------------------------------
# 4. /api/v1/distributors
# ---------------------------------------------------------------------------
@router.get("/distributors", tags=["Distributors"])
def get_distributors(
    request: Request,
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, Any]:
    conn = get_connection(_db(request))
    try:
        if user.is_platform_admin():
            rows = conn.execute("SELECT * FROM distributors ORDER BY id").fetchall()
        else:
            rows = conn.execute("SELECT * FROM distributors WHERE id = ?", (user.distributor_id,)).fetchall()
        return _ok({"distributors": [dict(r) for r in rows]}, request)
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# 5. /api/v1/dealers
# ---------------------------------------------------------------------------
@router.get("/dealers", tags=["Dealers"])
def get_dealers(
    request: Request,
    distributor_id: str | None = None,
    state_code: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = None,
    user: CurrentUser = Depends(get_current_user),
) -> dict[str, Any]:
    dist_id = resolve_scoped_distributor(user, distributor_id)
    dealer_only = user.dealer_code if user.role_code == "RETAILER" else None
    items = list_dealers(
        distributor_id=dist_id,
        state_code=state_code,
        status=status_filter,
        search=search,
        dealer_code_only=dealer_only,
        db_path=_db(request),
    )
    return _ok({"dealers": items}, request, meta={"count": len(items), "distributor_id": dist_id})


@router.post("/dealers", tags=["Dealers"])
def post_dealer(
    req: DealerCreateRequest,
    request: Request,
    distributor_id: str | None = None,
    user: CurrentUser = Depends(require_permission("dealers:write")),
) -> dict[str, Any]:
    dist_id = resolve_scoped_distributor(user, distributor_id)
    try:
        dealer = create_dealer(
            distributor_id=dist_id,
            data=req.model_dump(),
            actor_user_id=user.user_id,
            actor_role=user.role_code,
            db_path=_db(request),
        )
        return _ok({"dealer": dealer}, request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/dealers/{dealer_code}", tags=["Dealers"])
def patch_dealer(
    dealer_code: str,
    req: DealerUpdateRequest,
    request: Request,
    distributor_id: str | None = None,
    user: CurrentUser = Depends(require_permission("dealers:write")),
) -> dict[str, Any]:
    dist_id = resolve_scoped_distributor(user, distributor_id)
    try:
        dealer = update_dealer(
            dealer_code=dealer_code,
            distributor_id=dist_id,
            updates=req.model_dump(exclude_none=True),
            actor_user_id=user.user_id,
            actor_role=user.role_code,
            db_path=_db(request),
        )
        return _ok({"dealer": dealer}, request)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# 6-10. /api/v1/languages, /states, /districts, /crops, /crop-calendars
# ---------------------------------------------------------------------------
@router.get("/languages", tags=["Domain Configuration"])
def get_languages(request: Request) -> dict[str, Any]:
    return _ok({"languages": list_languages(_db(request))}, request)


@router.get("/states", tags=["Domain Configuration"])
def get_states(request: Request) -> dict[str, Any]:
    return _ok({"states": list_states(_db(request))}, request)


@router.get("/districts", tags=["Domain Configuration"])
def get_districts(request: Request, state_code: str | None = None) -> dict[str, Any]:
    return _ok({"districts": list_districts(state_code=state_code, db_path=_db(request))}, request)


@router.get("/crops", tags=["Domain Configuration"])
def get_crops(request: Request, state_code: str | None = None) -> dict[str, Any]:
    return _ok(list_crops_with_profiles(state_code=state_code, db_path=_db(request)), request)


@router.patch("/crops/profiles/{state_code}/{crop_code}", tags=["Domain Configuration"])
def patch_crop_profile(
    state_code: str,
    crop_code: str,
    req: StateCropConfigUpdate,
    request: Request,
    user: CurrentUser = Depends(require_permission("platform:manage")),
) -> dict[str, Any]:
    try:
        prof = update_state_crop_profile(
            state_code=state_code,
            crop_code=crop_code,
            is_supported=req.is_supported,
            significance_level=req.significance_level,
            notes=req.notes,
            actor_user_id=user.user_id,
            actor_role=user.role_code,
            db_path=_db(request),
        )
        return _ok({"profile": prof}, request)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/crop-calendars", tags=["Domain Configuration"])
def get_crop_calendars(
    request: Request,
    state_code: str | None = None,
    crop_code: str | None = None,
) -> dict[str, Any]:
    return _ok(
        {"crop_calendars": list_crop_calendars(state_code=state_code, crop_code=crop_code, db_path=_db(request))},
        request,
    )


@router.post("/crop-calendars", tags=["Domain Configuration"])
def post_crop_calendar(
    req: CropCalendarCreateRequest,
    request: Request,
    user: CurrentUser = Depends(require_permission("platform:manage")),
) -> dict[str, Any]:
    cal = create_crop_calendar(
        state_code=req.state_code,
        crop_code=req.crop_code,
        season=req.season,
        sowing_window=req.sowing_window,
        growing_window=req.growing_window,
        harvest_window=req.harvest_window,
        notes=req.notes,
        actor_user_id=user.user_id,
        actor_role=user.role_code,
        db_path=_db(request),
    )
    return _ok({"crop_calendar": cal}, request)


# ---------------------------------------------------------------------------
# 11. /api/v1/products
# ---------------------------------------------------------------------------
@router.get("/products", tags=["Products"])
def get_products(
    request: Request,
    category: str | None = None,
    search: str | None = None,
    distributor_id: str | None = None,
    user: CurrentUser = Depends(require_permission("products:read")),
) -> dict[str, Any]:
    dist_id = resolve_scoped_distributor(user, distributor_id)
    prods = list_products(category=category, search=search, distributor_id=dist_id, db_path=_db(request))
    return _ok({"products": prods}, request, meta={"count": len(prods)})


@router.post("/products", tags=["Products"])
def post_product(
    req: ProductCreateRequest,
    request: Request,
    user: CurrentUser = Depends(require_permission("products:write")),
) -> dict[str, Any]:
    try:
        prod = create_product(
            data=req.model_dump(),
            actor_user_id=user.user_id,
            actor_role=user.role_code,
            db_path=_db(request),
        )
        return _ok({"product": prod}, request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/products/{sku}/aliases", tags=["Products"])
def post_product_alias(
    sku: str,
    req: ProductAliasCreateRequest,
    request: Request,
    user: CurrentUser = Depends(require_permission("products:write")),
) -> dict[str, Any]:
    try:
        alias = add_product_alias(
            sku=sku,
            language_code=req.language_code,
            alias_text=req.alias_text,
            is_ambiguous_group=req.is_ambiguous_group,
            actor_user_id=user.user_id,
            actor_role=user.role_code,
            db_path=_db(request),
        )
        return _ok({"alias": alias}, request)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/products/resolve", tags=["Products"])
def test_resolve_product(
    request: Request,
    q: str = Query(..., min_length=1),
    language_code: str | None = None,
    user: CurrentUser = Depends(require_permission("products:read")),
) -> dict[str, Any]:
    return _ok(resolve_product_phrase(q, language_code=language_code, db_path=_db(request)), request)


# ---------------------------------------------------------------------------
# 12. /api/v1/inventory
# ---------------------------------------------------------------------------
@router.get("/inventory", tags=["Inventory"])
def get_inventory(
    request: Request,
    warehouse_code: str | None = None,
    low_stock_only: bool = False,
    distributor_id: str | None = None,
    user: CurrentUser = Depends(require_permission("inventory:read")),
) -> dict[str, Any]:
    dist_id = resolve_scoped_distributor(user, distributor_id)
    inv = list_inventory(
        distributor_id=dist_id,
        warehouse_code=warehouse_code,
        low_stock_only=low_stock_only,
        db_path=_db(request),
    )
    whs = list_warehouses(distributor_id=dist_id, db_path=_db(request))
    movs = list_inventory_movements(distributor_id=dist_id, limit=50, db_path=_db(request))
    return _ok({"inventory": inv, "warehouses": whs, "movements": movs}, request, meta={"count": len(inv)})


@router.post("/inventory/movements", tags=["Inventory"])
def post_inventory_movement(
    req: InventoryMovementRequest,
    request: Request,
    distributor_id: str | None = None,
    user: CurrentUser = Depends(require_permission("inventory:write")),
) -> dict[str, Any]:
    dist_id = resolve_scoped_distributor(user, distributor_id)
    try:
        updated = record_inventory_movement(
            distributor_id=dist_id,
            sku=req.sku,
            warehouse_code=req.warehouse_code,
            movement_type=req.movement_type,
            quantity=req.quantity,
            batch_no=req.batch_no,
            notes=req.notes,
            actor_user_id=user.user_id,
            actor_role=user.role_code,
            db_path=_db(request),
        )
        return _ok({"inventory": updated}, request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# 13. /api/v1/pricing
# ---------------------------------------------------------------------------
@router.get("/pricing", tags=["Pricing"])
def get_pricing(
    request: Request,
    sku: str | None = None,
    distributor_id: str | None = None,
    user: CurrentUser = Depends(require_permission("pricing:read")),
) -> dict[str, Any]:
    dist_id = resolve_scoped_distributor(user, distributor_id)
    prices = list_product_prices(distributor_id=dist_id, sku=sku, db_path=_db(request))
    history = list_price_history(distributor_id=dist_id, sku=sku, db_path=_db(request))
    return _ok({"prices": prices, "history": history}, request)


@router.post("/pricing", tags=["Pricing"])
def post_pricing_update(
    req: PriceUpdateRequest,
    request: Request,
    distributor_id: str | None = None,
    user: CurrentUser = Depends(require_permission("pricing:write")),
) -> dict[str, Any]:
    dist_id = resolve_scoped_distributor(user, distributor_id)
    try:
        updated = update_product_price(
            distributor_id=dist_id,
            sku=req.sku,
            unit_price_inr=req.unit_price_inr,
            discount_percent=req.discount_percent,
            tax_percent=req.tax_percent,
            reason=req.reason,
            actor_user_id=user.user_id,
            actor_role=user.role_code,
            db_path=_db(request),
        )
        return _ok({"price": updated}, request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/pricing/quote", tags=["Pricing"])
def post_pricing_quote(
    req: OrderCreateRequest,
    request: Request,
    distributor_id: str | None = None,
    user: CurrentUser = Depends(require_permission("pricing:read")),
) -> dict[str, Any]:
    dist_id = resolve_scoped_distributor(user, distributor_id)
    items = [{"sku": it.sku_query.upper(), "quantity": it.quantity} for it in req.items]
    quote = calculate_order_quote(
        distributor_id=dist_id,
        dealer_code=req.dealer_query,
        items=items,
        db_path=_db(request),
    )
    return _ok(quote, request)


# ---------------------------------------------------------------------------
# 14. /api/v1/conversations
# ---------------------------------------------------------------------------
_MAX_MEDIA_BYTES = 5 * 1024 * 1024


def _decode_b64_media(raw_b64: str | None, mime_type: str, expected_prefix: str) -> bytes | None:
    if not raw_b64:
        return None
    if not mime_type.lower().startswith(expected_prefix):
        raise HTTPException(status_code=400, detail=f"Unsupported MIME type '{mime_type}'. Expected {expected_prefix}*.")
    cleaned = raw_b64.split(",", 1)[-1].strip()
    try:
        decoded = base64.b64decode(cleaned, validate=True)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid base64 media payload.") from exc
    if len(decoded) > _MAX_MEDIA_BYTES:
        raise HTTPException(status_code=413, detail="Media payload exceeds 5 MB limit.")
    return decoded


def _execute_conversation_turn(
    req: ConversationTurnRequest,
    request: Request,
    distributor_id: str | None,
    user: CurrentUser,
) -> dict[str, Any]:
    dist_id = resolve_scoped_distributor(user, distributor_id)
    scoped_dealer = user.dealer_code if user.role_code == "RETAILER" else req.dealer_code
    audio_bytes = _decode_b64_media(req.audio_b64, req.audio_mime_type, "audio/")
    image_bytes = _decode_b64_media(req.image_b64, req.image_mime_type, "image/")
    if not req.utterance.strip() and not audio_bytes and not image_bytes:
        raise HTTPException(status_code=422, detail="Provide utterance text, audio_b64, or image_b64.")

    res = run_agent_turn(
        distributor_id=dist_id,
        utterance=req.utterance,
        ui_language=req.ui_language,
        state_code=req.state_code,
        dealer_code=scoped_dealer,
        conversation_id=req.conversation_id,
        idempotency_key=req.idempotency_key,
        allow_partial_fulfilment=req.allow_partial_fulfilment,
        channel="MULTIMODAL" if (audio_bytes or image_bytes) and req.channel == "TEXT" else req.channel,
        audio_bytes=audio_bytes,
        audio_mime_type=req.audio_mime_type,
        image_bytes=image_bytes,
        image_mime_type=req.image_mime_type,
        actor_user_id=user.user_id,
        actor_role=user.role_code,
        correlation_id=_corr(request),
        db_path=_db(request),
    )
    return _ok(res, request)


@router.post("/conversations/turn", tags=["Conversations"])
def post_conversation_turn(
    req: ConversationTurnRequest,
    request: Request,
    distributor_id: str | None = None,
    user: CurrentUser = Depends(require_permission("conversations:use")),
) -> dict[str, Any]:
    return _execute_conversation_turn(req, request, distributor_id, user)


@router.post("/conversations/turn-multimodal", tags=["Conversations"])
def post_conversation_multimodal_turn(
    req: ConversationTurnRequest,
    request: Request,
    distributor_id: str | None = None,
    user: CurrentUser = Depends(require_permission("conversations:use")),
) -> dict[str, Any]:
    return _execute_conversation_turn(req, request, distributor_id, user)


@router.get("/conversations/{conversation_id}", tags=["Conversations"])
def get_conversation(
    conversation_id: str,
    request: Request,
    distributor_id: str | None = None,
    user: CurrentUser = Depends(require_permission("conversations:use")),
) -> dict[str, Any]:
    dist_id = resolve_scoped_distributor(user, distributor_id)
    conv = get_conversation_history(conversation_id, distributor_id=dist_id, db_path=_db(request))
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return _ok({"conversation": conv}, request)


# ---------------------------------------------------------------------------
# 15. /api/v1/orders
# ---------------------------------------------------------------------------
@router.get("/orders", tags=["Orders"])
def get_orders(
    request: Request,
    status_filter: str | None = Query(default=None, alias="status"),
    state_code: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    distributor_id: str | None = None,
    user: CurrentUser = Depends(require_permission("orders:read")),
) -> dict[str, Any]:
    dist_id = resolve_scoped_distributor(user, distributor_id)
    dealer_only = user.dealer_code if user.role_code == "RETAILER" else None
    orders, total = list_orders(
        distributor_id=dist_id,
        dealer_code=dealer_only,
        status=status_filter,
        state_code=state_code,
        limit=limit,
        offset=offset,
        db_path=_db(request),
    )
    return _ok({"orders": orders}, request, meta={"total": total, "limit": limit, "offset": offset})


@router.get("/orders/{order_id}", tags=["Orders"])
def get_single_order(
    order_id: str,
    request: Request,
    distributor_id: str | None = None,
    user: CurrentUser = Depends(require_permission("orders:read")),
) -> dict[str, Any]:
    dist_id = resolve_scoped_distributor(user, distributor_id)
    dealer_only = user.dealer_code if user.role_code == "RETAILER" else None
    order = get_order_detail(order_id, distributor_id=dist_id, dealer_code=dealer_only, db_path=_db(request))
    if not order:
        raise HTTPException(status_code=404, detail="Order not found.")
    return _ok({"order": order}, request)


@router.post("/orders", tags=["Orders"])
def post_create_order(
    req: OrderCreateRequest,
    request: Request,
    distributor_id: str | None = None,
    user: CurrentUser = Depends(require_permission("orders:create")),
) -> dict[str, Any]:
    dist_id = resolve_scoped_distributor(user, distributor_id)
    dealer_query = user.dealer_code if user.role_code == "RETAILER" and user.dealer_code else req.dealer_query
    res = validate_and_stage_order(
        distributor_id=dist_id,
        dealer_query=dealer_query,
        items=[it.model_dump() for it in req.items],
        source_language=req.source_language,
        delivery_location=req.delivery_location,
        delivery_date=req.delivery_date,
        priority=req.priority,
        crop_code=req.crop_code,
        notes=req.notes,
        idempotency_key=req.idempotency_key,
        allow_partial_fulfilment=req.allow_partial_fulfilment,
        conversation_id=req.conversation_id,
        actor_user_id=user.user_id,
        actor_role=user.role_code,
        correlation_id=_corr(request),
        db_path=_db(request),
    )
    return _ok(res, request)


@router.post("/orders/{order_id}/approve", tags=["Orders"])
def post_approve_order(
    order_id: str,
    req: OrderApprovalRequest,
    request: Request,
    distributor_id: str | None = None,
    user: CurrentUser = Depends(require_permission("orders:approve")),
) -> dict[str, Any]:
    dist_id = resolve_scoped_distributor(user, distributor_id)
    try:
        order = approve_or_reject_order(
            order_id=order_id,
            distributor_id=dist_id,
            decision=req.decision,
            notes=req.notes,
            approver_user_id=user.user_id,
            approver_role=user.role_code,
            correlation_id=_corr(request),
            db_path=_db(request),
        )
        return _ok({"order": order}, request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/orders/{order_id}/cancel", tags=["Orders"])
def post_cancel_order(
    order_id: str,
    req: OrderCancelRequest,
    request: Request,
    distributor_id: str | None = None,
    user: CurrentUser = Depends(require_permission("orders:cancel")),
) -> dict[str, Any]:
    dist_id = resolve_scoped_distributor(user, distributor_id)
    try:
        order = cancel_order(
            order_id=order_id,
            distributor_id=dist_id,
            reason=req.reason,
            actor_user_id=user.user_id,
            actor_role=user.role_code,
            correlation_id=_corr(request),
            db_path=_db(request),
        )
        return _ok({"order": order}, request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# 16. /api/v1/fulfilment
# ---------------------------------------------------------------------------
@router.get("/fulfilment", tags=["Fulfilment"])
def get_fulfilment_queue(
    request: Request,
    status_filter: str | None = Query(default=None, alias="status"),
    distributor_id: str | None = None,
    user: CurrentUser = Depends(require_permission("fulfilment:read")),
) -> dict[str, Any]:
    dist_id = resolve_scoped_distributor(user, distributor_id)
    items = list_fulfilments(distributor_id=dist_id, status=status_filter, db_path=_db(request))
    return _ok({"fulfilments": items}, request, meta={"count": len(items)})


@router.post("/fulfilment/{fulfilment_id}/action", tags=["Fulfilment"])
def post_fulfilment_action(
    fulfilment_id: str,
    req: FulfilmentActionRequest,
    request: Request,
    distributor_id: str | None = None,
    user: CurrentUser = Depends(require_permission("fulfilment:write")),
) -> dict[str, Any]:
    dist_id = resolve_scoped_distributor(user, distributor_id)
    try:
        updated = advance_fulfilment(
            fulfilment_id=fulfilment_id,
            distributor_id=dist_id,
            action=req.action,
            vehicle_ref=req.vehicle_ref,
            notes=req.notes,
            actor_user_id=user.user_id,
            actor_role=user.role_code,
            db_path=_db(request),
        )
        return _ok({"fulfilment": updated}, request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# 17. /api/v1/analytics
# ---------------------------------------------------------------------------
@router.get("/analytics/descriptive", tags=["Analytics"])
def get_descriptive_analytics(
    request: Request,
    distributor_id: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    state_code: str | None = None,
    district: str | None = None,
    warehouse_code: str | None = None,
    crop_code: str | None = None,
    category: str | None = None,
    order_status: str | None = None,
    user: CurrentUser = Depends(require_permission("analytics:read")),
) -> dict[str, Any]:
    dist_id = resolve_scoped_distributor(user, distributor_id)
    return _ok(
        compute_descriptive_analytics(
            distributor_id=dist_id,
            date_from=date_from,
            date_to=date_to,
            state_code=state_code,
            district=district,
            warehouse_code=warehouse_code,
            crop_code=crop_code,
            category=category,
            order_status=order_status,
            db_path=_db(request),
        ),
        request,
    )


@router.get("/analytics/agent-telemetry", tags=["Analytics"])
def get_agent_telemetry(
    request: Request,
    distributor_id: str | None = None,
    user: CurrentUser = Depends(require_permission("analytics:read")),
) -> dict[str, Any]:
    dist_id = resolve_scoped_distributor(user, distributor_id)
    return _ok(compute_agent_telemetry(distributor_id=dist_id, db_path=_db(request)), request)


@router.get("/analytics/forecast-readiness", tags=["Analytics"])
def get_forecast_readiness(
    request: Request,
    distributor_id: str | None = None,
    user: CurrentUser = Depends(require_permission("analytics:read")),
) -> dict[str, Any]:
    dist_id = resolve_scoped_distributor(user, distributor_id)
    return _ok(evaluate_forecasting_readiness(distributor_id=dist_id, db_path=_db(request)), request)


@router.post("/analytics/roi", tags=["Analytics"])
def post_roi_estimate(roi_in: RoiInput, request: Request) -> dict[str, Any]:
    annual_orders = int(round(roi_in.orders_per_day * roi_in.working_days_per_year))
    annual_manual_hours = round((annual_orders * roi_in.manual_minutes_per_order) / 60.0, 2)
    annual_assisted_hours = round((annual_orders * roi_in.assisted_minutes_per_order) / 60.0, 2)
    saved = round(annual_manual_hours - annual_assisted_hours, 2)
    pct = round((saved / annual_manual_hours) * 100.0, 2) if annual_manual_hours > 0 else 0.0
    out = RoiOutput(
        annual_orders=annual_orders,
        annual_manual_hours=annual_manual_hours,
        annual_assisted_hours=annual_assisted_hours,
        estimated_hours_saved=saved,
        estimated_time_savings_percent=pct,
    )
    return _ok(out.model_dump(), request)


# ---------------------------------------------------------------------------
# 18. /api/v1/audit
# ---------------------------------------------------------------------------
@router.get("/audit", tags=["Audit"])
def get_audit(
    request: Request,
    order_id: str | None = None,
    action: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    distributor_id: str | None = None,
    user: CurrentUser = Depends(require_permission("audit:read")),
) -> dict[str, Any]:
    dist_id = resolve_scoped_distributor(user, distributor_id)
    items, total = query_audit_events(
        distributor_id=dist_id,
        order_id=order_id,
        action=action,
        limit=limit,
        offset=offset,
        db_path=_db(request),
    )
    return _ok({"audit_events": items}, request, meta={"total": total, "limit": limit, "offset": offset})
