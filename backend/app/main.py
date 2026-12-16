"""FastAPI application factory."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api import UPLOAD_PATHS, router
from app.config import Settings, get_settings
from app.errors import install_error_handlers
from app.limits import BodySizeLimitMiddleware
from app.services.container import Services, build_services

logger = logging.getLogger("speakbloom")


def create_app(settings: Settings | None = None, services: Services | None = None) -> FastAPI:
    """Build the app. Tests pass ``services`` with mocked providers."""
    settings = settings or get_settings()
    logging.basicConfig(
        level=settings.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if services is not None:
            app.state.services = services
            yield
            return
        async with httpx.AsyncClient() as client:
            app.state.services = build_services(settings, client)
            logger.info(
                "SpeakBloom %s started (transcription configured=%s, analysis configured=%s)",
                __version__,
                settings.transcription_configured,
                settings.analysis_configured,
            )
            yield

    app = FastAPI(
        title="SpeakBloom API",
        version=__version__,
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
    )
    install_error_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        allow_credentials=False,
    )
    # Added last so it runs first and rejects oversized bodies before parsing.
    app.add_middleware(
        BodySizeLimitMiddleware,
        default_limit=settings.max_json_body_bytes,
        # Multipart framing adds a little overhead on top of the file itself.
        upload_limit=settings.max_upload_bytes + 64 * 1024,
        upload_paths=UPLOAD_PATHS,
    )
    app.include_router(router)

    dist = settings.frontend_dist_dir
    if dist is not None and (dist / "index.html").is_file():
        app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")

    return app


app = create_app()
