"""Routes outside the public path prefix, used by Kubernetes probes."""

from fastapi import APIRouter
from safir.metadata import Metadata, get_metadata

__all__ = ["internal_router"]

internal_router = APIRouter()


@internal_router.get(
    "/",
    response_model_exclude_none=True,
    summary="Application metadata",
    include_in_schema=False,
)
async def get_index() -> Metadata:
    """Return Safir-style application metadata.

    Not exposed through the ingress; Kubernetes uses it as a liveness probe.
    """
    return get_metadata(package_name="lsst-dax-butlerquery", application_name="butler-query")
