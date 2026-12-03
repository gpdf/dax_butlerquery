"""Butler-native query services that return VOTables with DataLink
service descriptors, for use from Firefly.
"""

from importlib.metadata import PackageNotFoundError, version

__all__ = ["__version__"]

try:
    __version__ = version("lsst-dax-butlerquery")
except PackageNotFoundError:  # pragma: no cover - running from a source tree
    __version__ = "0.0.0"
