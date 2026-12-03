"""Test support: a small, fully populated Butler repository and helpers
for serving it through both Butler backends.

This lives in the package (rather than only under ``tests/``) so that a
later local demo or Firefly smoke test can build the same repository.
"""

from ._factory import FixedButlerFactory
from ._repo import (
    CALIBRATION_COLLECTION,
    CHAIN_INNER,
    CHAIN_OUTER,
    DOCUMENTED_COLLECTIONS,
    REGISTRY_DATA_FILES,
    RUN_G,
    RUN_R,
    TAGGED_COLLECTION,
    build_out_collections,
    populate,
)

__all__ = [
    "CALIBRATION_COLLECTION",
    "CHAIN_INNER",
    "CHAIN_OUTER",
    "DOCUMENTED_COLLECTIONS",
    "REGISTRY_DATA_FILES",
    "RUN_G",
    "RUN_R",
    "TAGGED_COLLECTION",
    "FixedButlerFactory",
    "build_out_collections",
    "populate",
]
