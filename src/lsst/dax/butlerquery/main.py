"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from safir.logging import configure_logging
from safir.middleware.x_forwarded import XForwardedMiddleware

from . import __version__
from .config import Config, CredentialsMode
from .dependencies.butler import ButlerFactory, ButlerSource
from .handlers.external import external_router
from .handlers.internal import internal_router

__all__ = ["create_app"]


def create_app(config: Config | None = None, *, butler_factory: ButlerFactory | None = None) -> FastAPI:
    """Create the butler-query FastAPI application.

    Parameters
    ----------
    config : `Config`, optional
        Configuration; read from the environment if not given.
    butler_factory : `ButlerFactory`, optional
        Butler factory to use instead of a `LabeledButlerFactory` built
        from ``config``.  Tests use this to supply pre-built Butlers.
    """
    if config is None:
        config = Config()
    configure_logging(profile=config.log_profile, log_level=config.log_level, name="lsst.dax.butlerquery")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        logger = structlog.get_logger("lsst.dax.butlerquery")
        source = ButlerSource(config, butler_factory)
        app.state.butler_source = source
        if config.credentials is CredentialsMode.static:
            # Fail fast on an expired token or missing scope rather than on
            # the first query.
            await run_in_threadpool(source.check_repositories, config.repositories or {})
        logger.info("Started butler-query", credentials=config.credentials.value)
        try:
            yield
        finally:
            source.close()

    app = FastAPI(
        title="butler-query",
        description="Butler-native queries as VOTables with DataLink service descriptors.",
        version=__version__,
        openapi_url=f"{config.path_prefix}/openapi.json",
        docs_url=f"{config.path_prefix}/docs",
        redoc_url=f"{config.path_prefix}/redoc",
        lifespan=lifespan,
    )
    app.state.config = config
    app.include_router(internal_router)
    app.include_router(external_router, prefix=config.path_prefix)
    app.add_middleware(XForwardedMiddleware)
    return app
