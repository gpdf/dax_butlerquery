"""Pydantic models for the service's JSON responses.

Query endpoints will return VOTables; only the operational endpoints
(metadata and health) return JSON.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from .config import CredentialsMode

__all__ = ["DimensionUniverseInfo", "Health", "Index"]


class Index(BaseModel):
    """Service metadata returned at the path prefix."""

    name: str = Field(..., description="Application name.")
    version: str = Field(..., description="Package version.")
    credentials: CredentialsMode = Field(..., description="Credentials mode the service runs in.")
    daf_butler_version: str = Field(..., description="Version of lsst-daf-butler in use.")


class DimensionUniverseInfo(BaseModel):
    """Identity of a repository's dimension universe."""

    namespace: str
    version: int


class Health(BaseModel):
    """Result of a cheap round trip to one repository."""

    repository: str = Field(..., description="Repository label.")
    status: str = Field("ok", description="Always 'ok'; failures are HTTP errors.")
    butler_class: str = Field(..., description="Butler implementation: DirectButler or RemoteButler.")
    dimension_universe: DimensionUniverseInfo
    collection_count: int = Field(..., description="Number of collections visible to the caller.")
