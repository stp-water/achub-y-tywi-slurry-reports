"""The Achub y Tywi slurry-reporting API.

Run locally:  uvicorn app.main:create_app --factory --reload
"""
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from . import errors
from .db import init_db, make_engine
from .errors import error_body
from .ratelimit import RateLimiter
from .routes import admin, public
from .services.email import SmtpSender
from .services.nrw import NrwClient
from .services.place import PlaceLookup
from .settings import Settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


def create_app(settings: Settings | None = None, *, email_sender=None, nrw_client=None, place_lookup=None) -> FastAPI:
    s = settings or Settings()
    app = FastAPI(title="Achub y Tywi slurry reports API", version="0.1.0",
                  openapi_url="/api/openapi.json", docs_url="/api/docs", redoc_url=None)

    engine = make_engine(s.database_url)
    app.state.settings = s
    app.state.SessionLocal = init_db(engine)
    app.state.email_sender = email_sender or SmtpSender(s)
    app.state.nrw_client = nrw_client or (NrwClient(s.nrw_api_base, s.nrw_api_key) if s.nrw_api_key else None)
    app.state.place_lookup = place_lookup or PlaceLookup(s.reference_data_dir)
    app.state.report_limiter = RateLimiter(*s.rate(s.report_rate_limit))
    app.state.login_limiter = RateLimiter(*s.rate(s.login_rate_limit))

    errors.install(app)
    app.add_middleware(GZipMiddleware, minimum_size=1000)  # smaller replies on weak signal
    app.add_middleware(CORSMiddleware, allow_origins=[s.frontend_origin], allow_credentials=True,
                       allow_methods=["GET", "POST", "PUT", "PATCH"], allow_headers=["Content-Type", "X-CSRF-Token"],
                       expose_headers=["Content-Disposition", "Retry-After"])

    @app.middleware("http")
    async def limits_and_headers(request: Request, call_next):
        length = request.headers.get("content-length")
        if length is None and "chunked" in request.headers.get("transfer-encoding", "").lower():
            # Browsers always state the size of a report; without it the size limit could be skipped.
            return JSONResponse(error_body("LENGTH_REQUIRED", None, request.query_params.get("lang")), status_code=411)
        if length and length.isdigit() and int(length) > s.max_request_mb * 1024 * 1024:
            return JSONResponse(error_body("REQUEST_TOO_LARGE", None, request.query_params.get("lang")), status_code=413)
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("X-Frame-Options", "DENY")
        if s.app_env == "production":
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        return response

    @app.get("/api/health")
    def health():
        return {"ok": True}

    app.include_router(public.router)
    app.include_router(admin.router)
    return app
