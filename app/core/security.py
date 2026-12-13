from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

from app.config import ACCESS_TOKEN_EXPIRE_MINUTES, AUTH_SECRET_KEY, REFRESH_TOKEN_EXPIRE_DAYS

ROLE_DEFINITIONS: dict[str, dict[str, Any]] = {
    "PLATFORM_ADMIN": {
        "name": "Platform Administrator",
        "description": "Cross-tenant platform configuration, states, crops, and system governance.",
        "permissions": [
            "platform:manage",
            "users:manage",
            "distributors:read",
            "distributors:write",
            "dealers:read",
            "dealers:write",
            "products:read",
            "products:write",
            "inventory:read",
            "inventory:write",
            "pricing:read",
            "pricing:write",
            "orders:read",
            "orders:create",
            "orders:approve",
            "orders:cancel",
            "fulfilment:read",
            "fulfilment:write",
            "analytics:read",
            "audit:read",
            "conversations:use",
        ],
    },
    "DISTRIBUTOR_ADMIN": {
        "name": "Distributor Administrator",
        "description": "Full operational and administrative control within assigned distributor.",
        "permissions": [
            "users:manage",
            "distributors:read",
            "dealers:read",
            "dealers:write",
            "products:read",
            "products:write",
            "inventory:read",
            "inventory:write",
            "pricing:read",
            "pricing:write",
            "orders:read",
            "orders:create",
            "orders:approve",
            "orders:cancel",
            "fulfilment:read",
            "fulfilment:write",
            "analytics:read",
            "audit:read",
            "conversations:use",
        ],
    },
    "DISTRIBUTOR_MANAGER": {
        "name": "Distributor Manager",
        "description": "Approves or rejects orders, oversees inventory, pricing, and fulfilment.",
        "permissions": [
            "distributors:read",
            "dealers:read",
            "dealers:write",
            "products:read",
            "inventory:read",
            "inventory:write",
            "pricing:read",
            "orders:read",
            "orders:create",
            "orders:approve",
            "orders:cancel",
            "fulfilment:read",
            "fulfilment:write",
            "analytics:read",
            "audit:read",
            "conversations:use",
        ],
    },
    "ORDER_STAFF": {
        "name": "Order Processing Staff",
        "description": "Captures and validates orders, manages fulfilment queues, cannot approve high-control transactions.",
        "permissions": [
            "dealers:read",
            "products:read",
            "inventory:read",
            "pricing:read",
            "orders:read",
            "orders:create",
            "fulfilment:read",
            "fulfilment:write",
            "analytics:read",
            "conversations:use",
        ],
    },
    "SALES_REP": {
        "name": "Sales Representative",
        "description": "Assists retailers in the field via multilingual voice/text capture.",
        "permissions": [
            "dealers:read",
            "products:read",
            "inventory:read",
            "pricing:read",
            "orders:read",
            "orders:create",
            "conversations:use",
        ],
    },
    "RETAILER": {
        "name": "Retailer",
        "description": "Registered agricultural input retailer placing and tracking own orders.",
        "permissions": [
            "products:read",
            "orders:read",
            "orders:create",
            "conversations:use",
        ],
    },
}


def hash_password(password: str, salt: str | None = None) -> str:
    salt_val = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 200_000)
    return f"pbkdf2_sha256$200000${salt_val}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, iter_str, salt_val, expected_hex = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iters = int(iter_str)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), iters)
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    pad = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + pad)


def create_jwt(payload: dict[str, Any], expires_seconds: int) -> str:
    header = {"alg": "HS256", "typ": "JWT"}
    now = int(time.time())
    full_payload = {
        **payload,
        "iat": now,
        "exp": now + expires_seconds,
        "jti": secrets.token_hex(12),
    }
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(full_payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    sig = hmac.new(AUTH_SECRET_KEY.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(sig)}"


def decode_jwt(token: str) -> dict[str, Any]:
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("Malformed token")
    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(AUTH_SECRET_KEY.encode("utf-8"), signing_input, hashlib.sha256).digest()
    actual_sig = _b64url_decode(sig_b64)
    if not hmac.compare_digest(expected_sig, actual_sig):
        raise ValueError("Invalid token signature")
    payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    if int(payload.get("exp", 0)) < int(time.time()):
        raise ValueError("Token expired")
    return payload


def create_access_token(
    *,
    user_id: str,
    username: str,
    role_code: str,
    distributor_id: str | None,
    dealer_code: str | None = None,
) -> str:
    return create_jwt(
        {
            "sub": user_id,
            "username": username,
            "role": role_code,
            "distributor_id": distributor_id,
            "dealer_code": dealer_code,
            "type": "access",
        },
        expires_seconds=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


def create_refresh_token(*, user_id: str, session_id: str) -> str:
    return create_jwt(
        {
            "sub": user_id,
            "sid": session_id,
            "type": "refresh",
        },
        expires_seconds=REFRESH_TOKEN_EXPIRE_DAYS * 86400,
    )


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
