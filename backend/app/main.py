import logging
import time
from contextlib import asynccontextmanager
from urllib.parse import urlparse
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api import (
    auth,
    buyers,
    demand,
    discovery,
    emails,
    exports,
    jobs,
    operations,
    products,
    users,
)
from app.core.config import Settings
from app.core.database import make_engine, make_sessions
from app.core.middleware import BodyLimitMiddleware

logger = logging.getLogger("granite.http")


def _is_origin_allowed(origin: str, allowed_origins: list[str], allowed_hosts: list[str]) -> bool:
    if origin in allowed_origins:
        return True
    try:
        parsed = urlparse(origin)
        hostname = (parsed.hostname or "").lower()
        for host in allowed_hosts:
            host_pattern = host.lower()
            if host_pattern == "*" or host_pattern == hostname:
                return True
            if host_pattern.startswith("*."):
                suffix = host_pattern[2:]
                if hostname == suffix or hostname.endswith("." + suffix):
                    return True
    except Exception:
        return False
    return False


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings()
    engine = make_engine(config)

    @asynccontextmanager
    async def lifespan(application):
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT version_num FROM alembic_version"))
        except Exception as exc:
            raise RuntimeError("Database not initialized. Run 'granite init' first.") from exc
        yield
        engine.dispose()

    application = FastAPI(title="Granite Buyer Intelligence", version="0.1.0", lifespan=lifespan,
                          docs_url=None, redoc_url=None, openapi_url=None)
    application.state.settings = config
    application.state.engine = engine
    application.state.sessions = make_sessions(engine)
    application.add_middleware(BodyLimitMiddleware)
    application.add_middleware(TrustedHostMiddleware, allowed_hosts=config.allowed_hosts)

    @application.middleware("http")
    async def security_headers(request: Request, call_next):
        request_id, started = str(uuid4()), time.monotonic()
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            origin = request.headers.get("origin")
            if origin and not _is_origin_allowed(origin, config.allowed_origins, config.allowed_hosts):
                return JSONResponse({"detail": "Request origin is not allowed."}, status_code=403)
            if request.headers.get("sec-fetch-site") == "cross-site":
                return JSONResponse({"detail": "Cross-site requests are not allowed."}, status_code=403)
        content_length = request.headers.get("content-length", "0")
        if not content_length.isdigit() or int(content_length) > 128_000:
            return JSONResponse({"detail": "Request body too large."}, status_code=413)
        response = await call_next(request)
        response.headers.update({
            "X-Request-ID": request_id, "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self' wss: https:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
        })
        if request.url.path.startswith("/api"):
            response.headers["Cache-Control"] = "no-store"
        logger.info("request id=%s method=%s status=%s duration_ms=%.1f", request_id,
                    request.method, response.status_code, (time.monotonic() - started) * 1000)
        return response

    for router in [auth.router, products.router, demand.router, buyers.router, emails.router, jobs.router, operations.router, exports.router, discovery.router, users.router]:
        application.include_router(router, prefix="/api/v1")

    @application.get("/api/health")
    def health():
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "ok", "version": "0.1.0"}

    if (config.frontend_dist / "assets").is_dir():
        application.mount("/assets", StaticFiles(directory=config.frontend_dist / "assets"), name="assets")

    @application.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "API endpoint not found.")
        if path:
            candidate = (config.frontend_dist / path).resolve()
            dist_root = config.frontend_dist.resolve()
            try:
                candidate.relative_to(dist_root)
                if candidate.is_file():
                    return FileResponse(candidate)
            except ValueError:
                pass
        index = config.frontend_dist / "index.html"
        if not index.exists():
            return JSONResponse({"detail": "Frontend not built. Start Vite or run the frontend build."}, status_code=503)
        return FileResponse(index)

    return application


app = create_app()