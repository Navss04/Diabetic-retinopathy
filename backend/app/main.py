"""FastAPI application entrypoint for Off-by-One 2.0."""

import ipaddress
import logging

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse, RedirectResponse

from app.config import Settings, get_settings
from app.logging_config import configure_logging
from app.routers import auth, cases, health, predict, reports, screening

logger = logging.getLogger(__name__)


def _is_trusted_proxy_ip(
    client_host: str | None,
    trusted_networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network],
) -> bool:
    if not client_host or not trusted_networks:
        return False
    try:
        addr = ipaddress.ip_address(client_host.strip())
    except ValueError:
        return False
    return any(addr in net for net in trusted_networks)


def create_app(custom_settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    active_settings = custom_settings or get_settings()
    configure_logging(active_settings.LOG_LEVEL)

    application = FastAPI(
        title=active_settings.APP_NAME,
        version="2.0.0-phase1",
        description="Research-oriented Diabetic Retinopathy screening backend.",
        debug=active_settings.DEBUG,
    )

    if active_settings.allowed_host_list:
        application.add_middleware(
            TrustedHostMiddleware,
            allowed_hosts=active_settings.allowed_host_list,
        )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=active_settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    if active_settings.ENFORCE_HTTPS:

        @application.middleware("http")
        async def enforce_https_middleware(request: Request, call_next):
            direct_host = request.client.host if request.client else None
            effective_proto = request.url.scheme.lower()
            if _is_trusted_proxy_ip(direct_host, active_settings.trusted_proxy_networks):
                forwarded_proto = request.headers.get("x-forwarded-proto", "")
                if forwarded_proto.strip():
                    effective_proto = forwarded_proto.split(",")[0].strip().lower()

            if effective_proto != "https":
                https_url = request.url.replace(scheme="https")
                return RedirectResponse(
                    url=str(https_url),
                    status_code=status.HTTP_307_TEMPORARY_REDIRECT,
                )
            return await call_next(request)

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        """Catch unhandled errors without leaking stack traces to clients."""
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error"},
        )

    application.include_router(health.router)
    application.include_router(auth.router)
    application.include_router(screening.router)
    application.include_router(cases.router)
    application.include_router(predict.router)
    application.include_router(reports.router)
    return application


app = create_app()
