"""NEXCHAIN AI FastAPI application entrypoint with OWASP security middlewares."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from api.routes import router
from src.config import BASE_DIR, settings
from src.database.queries import dispose_engines, get_engine
from src.logger import get_logger

logger = get_logger(__name__)

# Lightweight in-memory sliding-window rate limiter (per client IP)
_rate_lock = threading.Lock()
_request_timestamps: dict[str, deque[float]] = defaultdict(deque)


def reset_rate_limiter() -> None:
    """Clear rate limiter state (used by automated tests)."""
    with _rate_lock:
        _request_timestamps.clear()


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    dispose_engines()


app = FastAPI(
    title="NEXCHAIN AI API",
    description=(
        "Predictive Supply Chain Intelligence, Delivery Risk Forecasting, "
        "Profit Leakage Analytics, and Safe AI Copilot API."
    ),
    version=settings.app_version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.allowed_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-API-Key"],
)


@app.middleware("http")
async def security_guard_middleware(request: Request, call_next):
    # 1. Request body size limit (mitigate oversized payload DoS)
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > settings.max_request_body_bytes:
                return JSONResponse(
                    status_code=413,
                    content={"detail": f"Request body exceeds limit ({settings.max_request_body_bytes} bytes)."},
                )
        except ValueError:
            return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header."})

    # 2. Sliding-window rate limiting (exempt /health & static web assets)
    exempt_paths = ("/health", "/", "/favicon.ico")
    if request.url.path not in exempt_paths and not request.url.path.startswith("/static/"):
        client_ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        window_start = now - 60.0
        with _rate_lock:
            dq = _request_timestamps[client_ip]
            while dq and dq[0] < window_start:
                dq.popleft()
            if len(dq) >= settings.rate_limit_per_minute:
                return JSONResponse(
                    status_code=429,
                    headers={"Retry-After": "60"},
                    content={"detail": "Rate limit exceeded. Please retry shortly."},
                )
            dq.append(now)

    response = await call_next(request)

    # 3. OWASP defense-in-depth security headers
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    response.headers["X-XSS-Protection"] = "0"
    response.headers["Cache-Control"] = (
        "public, max-age=300" if request.url.path.startswith("/static/") else "no-store"
    )
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; "
            "img-src 'self' data:; "
            "connect-src 'self'; "
            "frame-ancestors 'none'"
        )
    elif not request.url.path.startswith(("/docs", "/redoc")):
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    return response


app.include_router(router)

WEB_DIR = BASE_DIR / "web"
if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_web_app():
    index_path = WEB_DIR / "index.html"
    if not index_path.exists():
        return JSONResponse(
            status_code=404,
            content={"detail": "Web UI not found. API docs available at /docs."},
        )
    return FileResponse(index_path)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Unhandled API exception at %s: %s", request.url.path, exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error. Check server logs for details."},
    )


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str | bool]:
    db_ok = False
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM fact_order_items LIMIT 1"))
        db_ok = True
    except Exception as exc:
        logger.warning("Health check DB ping failed: %s", exc)

    model_ok = (settings.model_artifacts_dir / "delivery_risk_champion.joblib").exists()
    forecast_ok = (settings.model_artifacts_dir / "forecast_artifacts.json").exists()
    checksum_ok = (settings.model_artifacts_dir / "delivery_risk_champion.sha256").exists()
    return {
        "status": "ok" if (db_ok and model_ok) else "degraded",
        "service": settings.app_name,
        "version": settings.app_version,
        "database_connected": db_ok,
        "model_artifact_ready": model_ok,
        "model_integrity_checksum_present": checksum_ok,
        "forecast_artifact_ready": forecast_ok,
    }
