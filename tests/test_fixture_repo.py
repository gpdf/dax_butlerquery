"""Check that the shared test repository has the structure later endpoint
tests rely on, through both backends.
"""

from __future__ import annotations

from lsst.daf.butler import Butler, CollectionType

from lsst.dax.butlerquery.testing import (
    CALIBRATION_COLLECTION,
    CHAIN_INNER,
    CHAIN_OUTER,
    DOCUMENTED_COLLECTIONS,
    RUN_G,
    RUN_R,
    TAGGED_COLLECTION,
)


def test_collection_types(butler: Butler) -> None:
    expected = {
        RUN_G: CollectionType.RUN,
        RUN_R: CollectionType.RUN,
        CALIBRATION_COLLECTION: CollectionType.CALIBRATION,
        TAGGED_COLLECTION: CollectionType.TAGGED,
        CHAIN_INNER: CollectionType.CHAINED,
        CHAIN_OUTER: CollectionType.CHAINED,
    }
    for name, collection_type in expected.items():
        assert butler.collections.get_info(name).type is collection_type, name


def test_nested_chain(butler: Butler) -> None:
    assert butler.collections.get_info(CHAIN_INNER).children == (RUN_R, RUN_G)
    assert butler.collections.get_info(CHAIN_OUTER).children == (
        CHAIN_INNER,
        CALIBRATION_COLLECTION,
        TAGGED_COLLECTION,
    )
    assert list(butler.collections.query(CHAIN_OUTER, flatten_chains=True)) == [
        RUN_R,
        RUN_G,
        CALIBRATION_COLLECTION,
        TAGGED_COLLECTION,
    ]
    # Parents are reported for a run inside the nested chain.
    info = butler.collections.get_info(RUN_G, include_parents=True)
    assert info.parents == {CHAIN_INNER}


def test_collection_docs(butler: Butler) -> None:
    infos = {info.name: info for info in butler.collections.query_info("*", include_doc=True)}
    for name, doc in DOCUMENTED_COLLECTIONS.items():
        assert infos[name].doc == doc
    assert infos[RUN_R].doc == ""


def test_tagged(butler: Butler) -> None:
    refs = butler.query_datasets("bias", collections=TAGGED_COLLECTION)
    assert sorted((ref.run, ref.dataId["detector"]) for ref in refs) == [
        (RUN_G, 1),
        (RUN_R, 2),
        (RUN_R, 3),
        (RUN_R, 4),
    ]


def test_calibration_validity_ranges(butler: Butler) -> None:
    with butler.query() as query:
        rows = list(
            query.join_dataset_search("bias", [CALIBRATION_COLLECTION]).general(
                ["instrument", "detector"],
                dataset_fields={"bias": {"timespan", "run"}},
                find_first=False,
            )
        )
    by_detector: dict[int, list[tuple[str, str | None, str | None]]] = {}
    for row in rows:
        timespan = row["bias.timespan"]
        begin = None if timespan.begin is None else timespan.begin.isot[:10]
        end = None if timespan.end is None else timespan.end.isot[:10]
        by_detector.setdefault(row["detector"], []).append((row["bias.run"], begin, end))
    for ranges in by_detector.values():
        ranges.sort(key=lambda r: r[1] or "")
    # Detector 1: open start, then an adjacent bounded range.
    assert by_detector[1] == [(RUN_G, None, "2020-01-01"), (RUN_G, "2020-01-01", "2020-06-01")]
    # Detectors 2 and 3: adjacent ranges from different runs, the second
    # open-ended.
    for detector in (2, 3):
        assert by_detector[detector] == [(RUN_G, "2020-01-01", "2020-06-01"), (RUN_R, "2020-06-01", None)]
    assert by_detector[4] == [(RUN_R, "2020-06-01", None)]


def test_calibration_flats_overlap_by_data_id(butler: Butler) -> None:
    refs = butler.query_datasets("flat", collections=CALIBRATION_COLLECTION, find_first=False)
    assert {ref.dataId["physical_filter"] for ref in refs} == {"Cam1-G", "Cam1-R1", "Cam1-R2"}
