"""Public routes, mounted under the configured path prefix."""

from __future__ import annotations

from importlib.metadata import version

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool

from lsst.daf.butler import Butler

from .. import __version__
from ..dependencies.butler import ButlerDep
from ..models import DimensionUniverseInfo, Health, Index

__all__ = ["external_router"]

external_router = APIRouter()


@external_router.get("/", summary="Service metadata")
async def get_service_index(request: Request) -> Index:
    """Return the service name, version and credentials mode.

    The per-repository DataLink landing document will live at
    ``/{repository}/``; this route only describes the service itself.
    """
    return Index(
        name=request.app.state.config.name,
        version=__version__,
        credentials=request.app.state.butler_source.mode,
        daf_butler_version=version("lsst-daf-butler"),
    )


def _health(label: str, butler: Butler) -> Health:
    universe = butler.dimensions
    collections = butler.collections.query("*")
    return Health(
        repository=label,
        butler_class=type(butler).__name__,
        dimension_universe=DimensionUniverseInfo(namespace=universe.namespace, version=universe.version),
        collection_count=len(collections),
    )


@external_router.get("/{repository}/health", summary="Repository health check")
async def get_health(repository: str, butler: ButlerDep) -> Health:
    """Make one cheap Butler call against ``repository`` and report on it.

    This exercises the whole path a query will take (label resolution,
    credentials, Butler construction and a registry round trip) without
    running a query.
    """
    # Butler calls are synchronous and may block on I/O.
    return await run_in_threadpool(_health, repository, butler)
