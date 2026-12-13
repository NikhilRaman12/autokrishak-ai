from __future__ import annotations

import time
import uuid
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import RATE_LIMIT_RPM
from app.db.connection import SlidingWindowRateLimiter, log_structured

rate_limiter = SlidingWindowRateLimiter(max_requests=RATE_LIMIT_RPM, window_seconds=60)


class ObservabilityAndSecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        correlation_id = request.headers.get("X-Correlation-ID") or f"CORR-{uuid.uuid4().hex[:12].upper()}"
        request.state.correlation_id = correlation_id

        client_ip = request.client.host if request.client else "unknown"
        allowed, retry_after = rate_limiter.allow(client_ip)
        if not allowed and request.url.path.startswith("/api/"):
            return JSONResponse(
                status_code=429,
                headers={"Retry-After": str(retry_after), "X-Correlation-ID": correlation_id},
                content={
                    "ok": False,
                    "error": {
                        "code": "RATE_LIMITED",
                        "message": "Too many requests. Please slow down.",
                    },
                    "correlation_id": correlation_id,
                },
            )

        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)

        response.headers["X-Correlation-ID"] = correlation_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), geolocation=()"

        if request.url.path.startswith("/api/"):
            log_structured(
                "info",
                "http_request",
                correlation_id=correlation_id,
                method=request.method,
                path=request.url.path,
                status_code=response.status_code,
                latency_ms=elapsed_ms,
            )
        return response
