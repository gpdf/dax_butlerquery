"""Build the shared test repository.

The registry content comes from the export files that daf_butler ships in
`lsst.daf.butler.tests.registry_data`.  Those contain only RUN collections,
so `build_out_collections` adds, in code, the collection structures the
service has to present: documentation, a nested CHAINED collection, a
TAGGED collection and a CALIBRATION collection with varied validity ranges.

Summary of what `populate` produces
-----------------------------------
Runs (from ``datasets.yaml``):
    ``imported_g``: bias for detectors 1-3; flat (Cam1-G) for detectors 2-4.
    ``imported_r``: bias for detectors 2-4; flat (Cam1-R1) for detectors 1-2
    and flat (Cam1-R2) for detectors 3-4.

``Cam1/calib`` (CALIBRATION):
    bias, imported_g, detectors 1-3: [2020-01-01, 2020-06-01)
    bias, imported_r, detectors 2-4: [2020-06-01, unbounded)
        Adjacent to the previous range for detectors 2 and 3, and open-ended.
    flat, imported_g, Cam1-G, detectors 2-4: [2020-01-01, 2020-09-01)
    flat, imported_r, Cam1-R1/R2, detectors 1-4: [2020-03-01, 2021-01-01)
        Overlaps the Cam1-G flats in time, for different data IDs.
    bias, imported_g, detector 1: also certified from (unbounded, 2020-01-01)
        so one data ID has an open start as well as an adjacent later range.

``Cam1/tagged/bias-best`` (TAGGED):
    bias detectors 1 (imported_g) and 2-4 (imported_r).

``Cam1/runs`` (CHAINED): [imported_r, imported_g]
``Cam1/defaults`` (CHAINED): [Cam1/runs, Cam1/calib, Cam1/tagged/bias-best]
    A chain containing a chain, for ordering, flattening and depth.

Documentation is set on every collection in `DOCUMENTED_COLLECTIONS`.
"""

from __future__ import annotations

from importlib.resources import files

from astropy.time import Time

from lsst.daf.butler import Butler, CollectionType, Timespan
from lsst.resources import ResourcePath

__all__ = [
    "CALIBRATION_COLLECTION",
    "CHAIN_INNER",
    "CHAIN_OUTER",
    "DOCUMENTED_COLLECTIONS",
    "REGISTRY_DATA_FILES",
    "RUN_G",
    "RUN_R",
    "TAGGED_COLLECTION",
    "build_out_collections",
    "populate",
]

REGISTRY_DATA_FILES = ("base.yaml", "datasets.yaml", "spatial.yaml", "lsstcam-subset.yaml")
"""Export files from `lsst.daf.butler.tests.registry_data`, in load order."""

RUN_G = "imported_g"
RUN_R = "imported_r"
CALIBRATION_COLLECTION = "Cam1/calib"
TAGGED_COLLECTION = "Cam1/tagged/bias-best"
CHAIN_INNER = "Cam1/runs"
CHAIN_OUTER = "Cam1/defaults"

DOCUMENTED_COLLECTIONS: dict[str, str] = {
    RUN_G: "Bias and g-band flats imported from datasets.yaml.",
    CALIBRATION_COLLECTION: "Certified Cam1 biases and flats with varied validity ranges.",
    TAGGED_COLLECTION: "Hand-picked best bias for each Cam1 detector.",
    CHAIN_INNER: "All Cam1 runs, r first.",
    CHAIN_OUTER: "Default Cam1 search path: runs (a nested chain), then calibrations and tags.",
}


def _tai(iso: str) -> Time:
    return Time(iso, scale="tai")


def registry_data_paths() -> list[ResourcePath]:
    """Return the export files to load, as resource paths."""
    root = files("lsst.daf.butler.tests.registry_data")
    return [ResourcePath(str(root.joinpath(name))) for name in REGISTRY_DATA_FILES]


def build_out_collections(butler: Butler) -> None:
    """Add docs, chains, a TAGGED and a CALIBRATION collection.

    Parameters
    ----------
    butler : `~lsst.daf.butler.Butler`
        A writeable DirectButler that already holds `REGISTRY_DATA_FILES`.
    """
    registry = butler.registry

    def refs(dataset_type: str, run: str, **where: object) -> list:
        return list(registry.queryDatasets(dataset_type, collections=run, dataId=where or None))

    def by_detector(dataset_refs: list, detectors: set[int]) -> list:
        return [ref for ref in dataset_refs if ref.dataId["detector"] in detectors]

    bias_g = refs("bias", RUN_G)
    bias_r = refs("bias", RUN_R)
    flat_g = refs("flat", RUN_G)
    flat_r = refs("flat", RUN_R)

    # CALIBRATION collection.
    registry.registerCollection(CALIBRATION_COLLECTION, CollectionType.CALIBRATION)
    t_open = Timespan(None, _tai("2020-01-01"))
    t_bias_1 = Timespan(_tai("2020-01-01"), _tai("2020-06-01"))
    t_bias_2 = Timespan(_tai("2020-06-01"), None)
    t_flat_g = Timespan(_tai("2020-01-01"), _tai("2020-09-01"))
    t_flat_r = Timespan(_tai("2020-03-01"), _tai("2021-01-01"))
    registry.certify(CALIBRATION_COLLECTION, bias_g, t_bias_1)
    registry.certify(CALIBRATION_COLLECTION, bias_r, t_bias_2)
    registry.certify(CALIBRATION_COLLECTION, flat_g, t_flat_g)
    registry.certify(CALIBRATION_COLLECTION, flat_r, t_flat_r)
    registry.certify(CALIBRATION_COLLECTION, by_detector(bias_g, {1}), t_open)

    # TAGGED collection.
    registry.registerCollection(TAGGED_COLLECTION, CollectionType.TAGGED)
    registry.associate(TAGGED_COLLECTION, by_detector(bias_g, {1}) + by_detector(bias_r, {2, 3, 4}))

    # Nested CHAINED collections.
    registry.registerCollection(CHAIN_INNER, CollectionType.CHAINED)
    registry.setCollectionChain(CHAIN_INNER, [RUN_R, RUN_G])
    registry.registerCollection(CHAIN_OUTER, CollectionType.CHAINED)
    registry.setCollectionChain(CHAIN_OUTER, [CHAIN_INNER, CALIBRATION_COLLECTION, TAGGED_COLLECTION])

    for name, doc in DOCUMENTED_COLLECTIONS.items():
        registry.setCollectionDocumentation(name, doc)


def populate(butler: Butler) -> None:
    """Load `REGISTRY_DATA_FILES` into ``butler`` (registry only) and then
    call `build_out_collections`.

    Parameters
    ----------
    butler : `~lsst.daf.butler.Butler`
        An empty, writeable DirectButler.
    """
    for path in registry_data_paths():
        butler.import_(filename=path, without_datastore=True)
    build_out_collections(butler)
