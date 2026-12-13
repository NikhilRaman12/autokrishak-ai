from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import DEFAULT_DB_PATH
from app.core.security import ROLE_DEFINITIONS, decode_jwt
from app.db.connection import get_connection

bearer_scheme = HTTPBearer(auto_error=False)


class CurrentUser:
    def __init__(
        self,
        *,
        user_id: str,
        username: str,
        full_name: str,
        role_code: str,
        distributor_id: str | None,
        dealer_code: str | None,
        preferred_language: str,
        preferred_state: str,
        permissions: set[str],
    ) -> None:
        self.user_id = user_id
        self.username = username
        self.full_name = full_name
        self.role_code = role_code
        self.distributor_id = distributor_id
        self.dealer_code = dealer_code
        self.preferred_language = preferred_language
        self.preferred_state = preferred_state
        self.permissions = permissions

    def has_permission(self, permission: str) -> bool:
        return permission in self.permissions

    def is_platform_admin(self) -> bool:
        return self.role_code == "PLATFORM_ADMIN"

    def to_dict(self) -> dict[str, Any]:
        return {
            "user_id": self.user_id,
            "username": self.username,
            "full_name": self.full_name,
            "role_code": self.role_code,
            "distributor_id": self.distributor_id,
            "dealer_code": self.dealer_code,
            "preferred_language": self.preferred_language,
            "preferred_state": self.preferred_state,
            "permissions": sorted(self.permissions),
        }


def authenticate_access_token(
    token: str,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> CurrentUser:
    """Validate a Bearer access token and hydrate CurrentUser from active DB state."""
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials required.",
        )
    try:
        payload = decode_jwt(token)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired token: {exc}",
        ) from exc

    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token required.",
        )

    conn = get_connection(db_path)
    try:
        user_row = conn.execute(
            "SELECT * FROM users WHERE id = ? AND is_active = 1",
            (payload["sub"],),
        ).fetchone()
        if not user_row:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account inactive or not found.",
            )
        du_row = conn.execute(
            "SELECT distributor_id, dealer_code FROM distributor_users WHERE user_id = ? AND is_primary = 1",
            (user_row["id"],),
        ).fetchone()
        perm_rows = conn.execute(
            "SELECT permission_code FROM role_permissions WHERE role_code = ?",
            (user_row["role_code"],),
        ).fetchall()
    finally:
        conn.close()

    perms = {r["permission_code"] for r in perm_rows}
    if not perms and user_row["role_code"] in ROLE_DEFINITIONS:
        perms = set(ROLE_DEFINITIONS[user_row["role_code"]]["permissions"])

    return CurrentUser(
        user_id=user_row["id"],
        username=user_row["username"],
        full_name=user_row["full_name"],
        role_code=user_row["role_code"],
        distributor_id=du_row["distributor_id"] if du_row else payload.get("distributor_id"),
        dealer_code=du_row["dealer_code"] if du_row else payload.get("dealer_code"),
        preferred_language=user_row["preferred_language"],
        preferred_state=user_row["preferred_state"],
        permissions=perms,
    )


def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> CurrentUser:
    if not creds or not creds.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials required.",
        )
    db_path = getattr(request.app.state, "db_path", DEFAULT_DB_PATH)
    return authenticate_access_token(creds.credentials, db_path=db_path)


def require_permission(permission: str):
    def _checker(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if not user.has_permission(permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission '{permission}' for role '{user.role_code}'.",
            )
        return user

    return _checker


def resolve_scoped_distributor(
    user: CurrentUser,
    requested_distributor_id: str | None = None,
) -> str:
    """Enforce tenant isolation across distributors."""
    if user.is_platform_admin():
        return requested_distributor_id or user.distributor_id or "DIST-WEST-01"
    if not user.distributor_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User is not associated with any distributor.",
        )
    if requested_distributor_id and requested_distributor_id != user.distributor_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-distributor access denied.",
        )
    return user.distributor_id
