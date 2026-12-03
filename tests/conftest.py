"""Shared fixtures: one populated test repository, served by both Butler
backends.

Every test that takes ``butler`` (or ``client``) runs twice: once against
a DirectButler and once against a RemoteButler talking to daf_butler's real
Butler server, in-process.  No network, no Docker, no production data.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from lsst.daf.butler import Butler
from lsst.daf.butler.tests.server import create_test_server

from lsst.dax.butlerquery.config import Config, CredentialsMode
from lsst.dax.butlerquery.main import create_app
from lsst.dax.butlerquery.testing import FixedButlerFactory, populate

TEST_DIR = Path(__file__).parent
REPO_LABEL = "testrepo"
BACKENDS = ("direct", "remote")


@pytest.fixture(scope="session")
def direct_butler(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Butler]:
    """Read-only DirectButler over an on-disk SQLite repository holding the
    test content, opened the way direct mode opens a real repository.

    `lsst.daf.butler.tests.utils.create_populated_sqlite_registry` is not
    used here: its ``sqlite://`` in-memory database is per connection, and
    FastAPI runs Butler calls in worker threads, which then see an empty
    database.
    """
    root = tmp_path_factory.mktemp("direct_repo")
    Butler.makeRepo(str(root))
    with Butler.from_config(str(root), writeable=True) as writer:
        populate(writer)
    with Butler.from_config(str(root), writeable=False) as butler:
        yield butler


@pytest.fixture(scope="session")
def remote_butler() -> Iterator[Butler]:
    """RemoteButler served in-process by daf_butler's Butler server.

    The repository is populated through the server's own DirectButler with
    the same export files and the same build-out, so both backends see
    identical content.
    """
    with create_test_server(str(TEST_DIR)) as server:
        populate(server.direct_butler)
        yield server.remote_butler


@pytest.fixture(scope="session", params=BACKENDS)
def backend(request: pytest.FixtureRequest) -> str:
    """Name of the Butler backend under test."""
    return request.param


@pytest.fixture(scope="session")
def butler(backend: str, request: pytest.FixtureRequest) -> Butler:
    """The test repository through the backend under test."""
    return request.getfixturevalue(f"{backend}_butler")


@pytest.fixture
def client(butler: Butler) -> Iterator[TestClient]:
    """TestClient for the service, serving ``butler`` as ``testrepo``.

    The app runs in direct credentials mode so no token is needed; the
    RemoteButler already carries the test server's mock token.
    """
    app = create_app(
        Config(credentials=CredentialsMode.direct),
        butler_factory=FixedButlerFactory({REPO_LABEL: butler}),
    )
    with TestClient(app) as test_client:
        yield test_client
